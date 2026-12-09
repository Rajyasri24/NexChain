from __future__ import annotations
from math import hypot
from ortools.sat.python import cp_model
from ortools.constraint_solver import pywrapcp, routing_enums_pb2


def optimize_recovery(orders: list[dict], available_inventory: int | dict[str, int]) -> dict:
    """Create a feasible allocation without weighted/composite scores.

    Business precedence is enforced as hard ordering constraints:
    CRITICAL -> HIGH -> NORMAL, then earlier deadline first. OR-Tools first
    maximizes the number of fully completed orders and, among those solutions,
    maximizes total material allocated. No weighted risk/priority score is used.
    """
    if not orders:
        return {"allocations": [], "completed_orders": 0, "deferred_orders": 0, "material_used": 0, "shortage_remaining": 0}

    priority_rank = {"CRITICAL": 0, "HIGH": 1, "NORMAL": 2}
    ordered = sorted(orders, key=lambda o: (priority_rank.get(o.get("priority", "NORMAL"), 2), o.get("deadline", "9999-12-31"), o["id"]))

    model = cp_model.CpModel()
    allocations: dict[int, cp_model.IntVar] = {}
    completed: dict[int, cp_model.BoolVar] = {}

    for order in ordered:
        oid = int(order["id"])
        qty = int(order["quantity_required"])
        allocations[oid] = model.NewIntVar(0, qty, f"alloc_{oid}")
        completed[oid] = model.NewBoolVar(f"complete_{oid}")
        model.Add(allocations[oid] == qty).OnlyEnforceIf(completed[oid])
        if qty > 0:
            model.Add(allocations[oid] <= qty - 1).OnlyEnforceIf(completed[oid].Not())

    if isinstance(available_inventory, dict):
        inventory_by_part = {str(k): int(v) for k, v in available_inventory.items()}
    else:
        only_part = str(ordered[0].get("part_code", "DEFAULT"))
        inventory_by_part = {only_part: int(available_inventory)}

    orders_by_part: dict[str, list[dict]] = {}
    for order in ordered:
        orders_by_part.setdefault(str(order.get("part_code", "DEFAULT")), []).append(order)

    for part_code, part_orders in orders_by_part.items():
        model.Add(sum(allocations[int(o["id"])] for o in part_orders) <= inventory_by_part.get(part_code, 0))
        for previous, current in zip(part_orders, part_orders[1:]):
            prev_id = int(previous["id"])
            cur_id = int(current["id"])
            cur_qty = int(current["quantity_required"])
            model.Add(completed[cur_id] <= completed[prev_id])
            model.Add(allocations[cur_id] <= cur_qty * completed[prev_id])

    model.Maximize(sum(completed.values()))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 2.0
    solver.parameters.num_search_workers = 2
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"allocations": [], "completed_orders": 0, "deferred_orders": len(orders), "material_used": 0, "shortage_remaining": sum(int(o["quantity_required"]) for o in orders)}

    best_completed = sum(int(solver.Value(v)) for v in completed.values())
    model.Add(sum(completed.values()) == best_completed)
    model.Maximize(sum(allocations.values()))
    solver2 = cp_model.CpSolver()
    solver2.parameters.max_time_in_seconds = 2.0
    solver2.parameters.num_search_workers = 2
    status2 = solver2.Solve(model)
    if status2 not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        solver2 = solver

    by_id = {int(o["id"]): o for o in orders}
    result = []
    used = 0
    complete_count = 0
    for order in ordered:
        oid = int(order["id"])
        alloc = int(solver2.Value(allocations[oid]))
        qty = int(order["quantity_required"])
        is_complete = alloc == qty
        used += alloc
        complete_count += int(is_complete)
        result.append({**by_id[oid], "allocated_quantity": alloc, "complete": is_complete})

    required = sum(int(o["quantity_required"]) for o in orders)
    return {
        "allocations": result,
        "completed_orders": complete_count,
        "deferred_orders": len(orders) - complete_count,
        "material_used": used,
        "shortage_remaining": max(required - used, 0),
    }


def allocate_shipments(shipments: list[dict], vehicles: list[dict]) -> list[dict]:
    """Assign shipments to vehicles using hard capacity constraints.

    Stage 1 maximizes the number of assigned shipments. Stage 2 keeps that
    assignment count and maximizes total assigned load. This is deliberately
    lexicographic rather than a weighted score.
    """
    available_vehicles = [v for v in vehicles if v.get("available")]
    if not shipments:
        return []
    if not available_vehicles:
        return [{**s, "vehicle_number": None, "assigned": False, "assignment_note": "No available vehicle"} for s in shipments]

    model = cp_model.CpModel()
    # CP-SAT is integer based; kilograms are rounded to whole kg for capacity planning.
    weights = {int(s["id"]): max(1, int(round(float(s["weight_kg"])))) for s in shipments}
    capacities = {int(v["id"]): max(1, int(round(float(v["capacity_kg"])))) for v in available_vehicles}
    x: dict[tuple[int, int], cp_model.BoolVar] = {}

    for s in shipments:
        sid = int(s["id"])
        for v in available_vehicles:
            vid = int(v["id"])
            x[(sid, vid)] = model.NewBoolVar(f"ship_{sid}_veh_{vid}")
        model.Add(sum(x[(sid, int(v["id"]))] for v in available_vehicles) <= 1)

    for v in available_vehicles:
        vid = int(v["id"])
        model.Add(sum(weights[int(s["id"])] * x[(int(s["id"]), vid)] for s in shipments) <= capacities[vid])

    assigned_terms = [x[key] for key in x]
    model.Maximize(sum(assigned_terms))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 2.0
    solver.parameters.num_search_workers = 2
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return [{**s, "vehicle_number": None, "assigned": False, "assignment_note": "No feasible capacity assignment"} for s in shipments]

    best_count = sum(int(solver.Value(var)) for var in assigned_terms)
    model.Add(sum(assigned_terms) == best_count)
    model.Maximize(sum(weights[sid] * x[(sid, vid)] for (sid, vid) in x))
    solver2 = cp_model.CpSolver()
    solver2.parameters.max_time_in_seconds = 2.0
    solver2.parameters.num_search_workers = 2
    status2 = solver2.Solve(model)
    if status2 not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        solver2 = solver

    vehicle_by_id = {int(v["id"]): v for v in available_vehicles}
    assignments = []
    for shipment in shipments:
        sid = int(shipment["id"])
        chosen = None
        for v in available_vehicles:
            vid = int(v["id"])
            if solver2.Value(x[(sid, vid)]) == 1:
                chosen = vehicle_by_id[vid]
                break
        assignments.append({
            **shipment,
            "vehicle_number": chosen["vehicle_number"] if chosen else None,
            "assigned": chosen is not None,
            "assignment_note": "Assigned within vehicle capacity" if chosen else "No remaining vehicle capacity",
        })
    return assignments


def optimize_route(stops: list[dict]) -> dict:
    """Find a single-vehicle route from the Bengaluru operations hub.

    Uses the OR-Tools Routing Solver. Coordinates are converted to an
    approximate road-distance proxy for demo/acceptance testing. No external
    routing API is required.
    """
    if not stops:
        return {"sequence": [], "ordered_stops": [], "total_distance_km": 0.0}

    depot = {"lat": 12.9716, "lon": 77.5946, "destination": "Operations Hub", "id": 0}
    nodes = [depot] + stops
    n = len(nodes)

    def distance_m(i: int, j: int) -> int:
        dx = (float(nodes[i]["lat"]) - float(nodes[j]["lat"])) * 111.0
        dy = (float(nodes[i]["lon"]) - float(nodes[j]["lon"])) * 105.0
        # 1.15 is a modest road-vs-straight-line adjustment for the demo network.
        return int(hypot(dx, dy) * 1000 * 1.15)

    manager = pywrapcp.RoutingIndexManager(n, 1, 0)
    routing = pywrapcp.RoutingModel(manager)

    def callback(from_index, to_index):
        return distance_m(manager.IndexToNode(from_index), manager.IndexToNode(to_index))

    transit_index = routing.RegisterTransitCallback(callback)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_index)

    search = pywrapcp.DefaultRoutingSearchParameters()
    search.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    search.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    search.time_limit.seconds = 1

    solution = routing.SolveWithParameters(search)
    if not solution:
        return {"sequence": [s["destination"] for s in stops], "ordered_stops": stops, "total_distance_km": 0.0}

    sequence: list[str] = []
    ordered_stops: list[dict] = []
    total_m = 0
    index = routing.Start(0)
    while not routing.IsEnd(index):
        node = manager.IndexToNode(index)
        if node != 0:
            sequence.append(nodes[node]["destination"])
            ordered_stops.append(nodes[node])
        nxt = solution.Value(routing.NextVar(index))
        total_m += routing.GetArcCostForVehicle(index, nxt, 0)
        index = nxt

    return {"sequence": sequence, "ordered_stops": ordered_stops, "total_distance_km": round(total_m / 1000.0, 1)}
