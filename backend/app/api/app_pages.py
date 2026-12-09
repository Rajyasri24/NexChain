import json
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.agents.workflow import build_recovery_graph
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.entities import Disruption, DispatchRun, ProductionOrder, RecoveryPlan, Shipment, User, Vehicle
from app.schemas.common import ApproveRecoveryRequest, CustomRecoveryRequest, LogisticsRunRequest, RecoveryRequest, VehicleAvailabilityRequest
from app.services.impact import calculate_impact
from app.services.optimization import allocate_shipments, optimize_route

router = APIRouter(tags=["app"])


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    disruptions = db.scalars(select(Disruption).order_by(Disruption.predicted_delay_days.desc())).all()
    shipments = db.scalars(select(Shipment)).all()
    vehicles = db.scalars(select(Vehicle)).all()
    production = db.scalars(select(ProductionOrder)).all()
    plans = db.scalars(select(RecoveryPlan).order_by(RecoveryPlan.created_at.desc())).all()
    latest_dispatch = db.scalars(select(DispatchRun).order_by(DispatchRun.created_at.desc())).first()
    avg_delay = round(sum(d.predicted_delay_days for d in disruptions) / max(len(disruptions), 1), 2)
    return {
        "metrics": {
            "active_disruptions": sum(1 for d in disruptions if d.predicted_delay_days > 0.25),
            "avg_delay_days": avg_delay,
            "production_orders": len(production),
            "ready_shipments": sum(1 for s in shipments if s.status == "READY"),
            "planned_shipments": sum(1 for s in shipments if s.status == "PLANNED"),
            "pending_recovery_approvals": sum(1 for p in plans if not p.approved),
            "active_vehicles": sum(1 for v in vehicles if v.available),
            "fleet_efficiency": round(sum(v.efficiency_pct for v in vehicles) / max(len(vehicles), 1)),
        },
        "top_disruptions": [serialize_disruption(d) for d in disruptions[:8]],
        "vehicles": [serialize_vehicle(v) for v in vehicles],
        "shipments": [serialize_shipment(s) for s in shipments],
        "recent_recovery_plans": [serialize_plan(p) for p in plans[:5]],
        "latest_dispatch": serialize_dispatch(latest_dispatch) if latest_dispatch else None,
    }


@router.get("/disruptions")
def disruptions(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.scalars(select(Disruption).order_by(Disruption.predicted_delay_days.desc())).all()
    return [serialize_disruption(d) for d in rows]


@router.get("/disruptions/{disruption_id}/impact")
def impact(disruption_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    try:
        return calculate_impact(db, disruption_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/recovery/run")
def run_recovery(body: RecoveryRequest, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    graph = build_recovery_graph(db)
    state = graph.invoke({"disruption_id": body.disruption_id})
    recovery = state.get("recovery")
    impact = state.get("impact")
    if not recovery:
        return {"requires_recovery": False, "predicted_delay_days": state.get("predicted_delay_days", 0), "impact": impact, "plans": []}

    plan = RecoveryPlan(
        disruption_id=body.disruption_id,
        plan_name=f"RP-{body.disruption_id}-{date.today().strftime('%m%d')}",
        completed_orders=recovery["completed_orders"],
        deferred_orders=recovery["deferred_orders"],
        material_used=recovery["material_used"],
        shortage_remaining=recovery["shortage_remaining"],
        feasible=True,
        details_json=json.dumps({**recovery, "source": "recommended"}),
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return {
        "requires_recovery": True,
        "predicted_delay_days": state.get("predicted_delay_days", 0),
        "impact": impact,
        "plans": [serialize_plan(plan)],
    }


@router.post("/recovery/custom")
def custom_recovery(body: CustomRecoveryRequest, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    impact = calculate_impact(db, body.disruption_id)
    order_map = {int(o["id"]): o for o in impact["affected_orders"]}
    submitted = {int(a.production_order_id): int(a.allocated_quantity) for a in body.allocations}

    unknown = [oid for oid in submitted if oid not in order_map]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown production order IDs: {unknown}")

    allocations = []
    total_used = 0
    completed = 0
    used_by_part: dict[str, int] = {}
    for oid, order in order_map.items():
        qty = int(order["quantity_required"])
        allocated = submitted.get(oid, 0)
        if allocated > qty:
            raise HTTPException(status_code=400, detail=f"Allocation for {order['order_number']} cannot exceed {qty} units")
        part_code = str(order["part_code"])
        used_by_part[part_code] = used_by_part.get(part_code, 0) + allocated
        total_used += allocated
        complete = allocated == qty
        completed += int(complete)
        allocations.append({**order, "allocated_quantity": allocated, "complete": complete})

    for part_code, used in used_by_part.items():
        available_for_part = int(impact.get("inventory_by_part", {}).get(part_code, 0))
        if used > available_for_part:
            raise HTTPException(status_code=400, detail=f"Custom allocation uses {used} units of {part_code}, but only {available_for_part} are available")

    total_required = sum(int(o["quantity_required"]) for o in order_map.values())
    plan = RecoveryPlan(
        disruption_id=body.disruption_id,
        plan_name=f"CP-{body.disruption_id}-{date.today().strftime('%m%d')}",
        completed_orders=completed,
        deferred_orders=len(order_map) - completed,
        material_used=total_used,
        shortage_remaining=max(total_required - total_used, 0),
        feasible=True,
        details_json=json.dumps({
            "allocations": allocations,
            "completed_orders": completed,
            "deferred_orders": len(order_map) - completed,
            "material_used": total_used,
            "shortage_remaining": max(total_required - total_used, 0),
            "source": "custom",
        }),
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return serialize_plan(plan)


@router.get("/recovery/plans")
def recovery_plans(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    plans = db.scalars(select(RecoveryPlan).order_by(RecoveryPlan.created_at.desc())).all()
    return [serialize_plan(p) for p in plans]


@router.post("/recovery/approve")
def approve_recovery(body: ApproveRecoveryRequest, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    plan = db.get(RecoveryPlan, body.plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")

    # Keep only one approved plan per disruption.
    siblings = db.scalars(select(RecoveryPlan).where(RecoveryPlan.disruption_id == plan.disruption_id)).all()
    for sibling in siblings:
        sibling.approved = sibling.id == plan.id

    details = json.loads(plan.details_json or "{}")
    completed_orders = []
    follow_up_orders = []
    released_shipments = []
    for allocation in details.get("allocations", []):
        po = db.get(ProductionOrder, allocation.get("id"))
        if not po:
            continue
        if allocation.get("complete"):
            po.status = "READY_FOR_DISPATCH"
            completed_orders.append(po.order_number)
            shipments = db.scalars(select(Shipment).where(Shipment.order_number == po.order_number)).all()
            for shipment in shipments:
                shipment.status = "READY"
                shipment.assigned_vehicle = None
                released_shipments.append(shipment.shipment_number)
        else:
            po.status = "FOLLOW_UP"
            follow_up_orders.append(po.order_number)
            shipments = db.scalars(select(Shipment).where(Shipment.order_number == po.order_number)).all()
            for shipment in shipments:
                shipment.status = "HOLD"
                shipment.assigned_vehicle = None

    plan.approved = True
    db.commit()
    db.refresh(plan)
    return {
        "plan": serialize_plan(plan),
        "handoff": {
            "ready_orders": completed_orders,
            "follow_up_orders": follow_up_orders,
            "released_shipments": released_shipments,
            "released_count": len(released_shipments),
            "message": f"Plan approved. {len(released_shipments)} shipment(s) are now ready for dispatch planning.",
        },
    }


@router.get("/logistics")
def logistics(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    shipments = db.scalars(select(Shipment).order_by(Shipment.status.desc(), Shipment.id)).all()
    vehicles = db.scalars(select(Vehicle)).all()
    latest_approved = db.scalars(select(RecoveryPlan).where(RecoveryPlan.approved.is_(True)).order_by(RecoveryPlan.created_at.desc())).first()
    latest_dispatch = db.scalars(select(DispatchRun).order_by(DispatchRun.created_at.desc())).first()
    return {
        "shipments": [serialize_shipment(s) for s in shipments],
        "vehicles": [serialize_vehicle(v) for v in vehicles],
        "latest_approved_plan": serialize_plan(latest_approved) if latest_approved else None,
        "latest_dispatch": serialize_dispatch(latest_dispatch) if latest_dispatch else None,
    }


@router.post("/logistics/vehicles/{vehicle_id}/availability")
def set_vehicle_availability(vehicle_id: int, body: VehicleAvailabilityRequest, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    vehicle.available = body.available
    if not body.available:
        # Clear planned assignments for this vehicle so the next dispatch run can re-plan them.
        affected = db.scalars(select(Shipment).where(Shipment.assigned_vehicle == vehicle.vehicle_number)).all()
        for shipment in affected:
            shipment.assigned_vehicle = None
            if shipment.status == "PLANNED":
                shipment.status = "READY"
    db.commit()
    db.refresh(vehicle)
    return serialize_vehicle(vehicle)


@router.post("/logistics/optimize")
def optimize_logistics_endpoint(body: LogisticsRunRequest, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    # A new dispatch run replaces the previous plan. Clear existing planned
    # assignments first so capacity is never double-counted across runs.
    previously_planned = db.scalars(select(Shipment).where(Shipment.status == "PLANNED")).all()
    for shipment in previously_planned:
        shipment.status = "READY"
        shipment.assigned_vehicle = None
    db.flush()

    query = select(Shipment).where(Shipment.status == "READY")
    if body.shipment_ids:
        query = query.where(Shipment.id.in_(body.shipment_ids))
    shipments = db.scalars(query).all()
    vehicle_query = select(Vehicle).where(Vehicle.available.is_(True))
    if body.vehicle_ids:
        vehicle_query = vehicle_query.where(Vehicle.id.in_(body.vehicle_ids))
    vehicles = db.scalars(vehicle_query).all()

    if not shipments:
        raise HTTPException(status_code=400, detail="No ready shipments are available for dispatch planning. Approve a recovery plan or upload READY shipments first.")
    if not vehicles:
        raise HTTPException(status_code=400, detail="No available vehicles are available for dispatch planning.")

    for shipment in shipments:
        shipment.assigned_vehicle = None
    db.flush()

    shipment_rows = [serialize_shipment(s) for s in shipments]
    vehicle_rows = [serialize_vehicle(v) for v in vehicles]
    assignments = allocate_shipments(shipment_rows, vehicle_rows)

    routes = []
    for vehicle in vehicle_rows:
        allocated = [a for a in assignments if a.get("vehicle_number") == vehicle["vehicle_number"]]
        if not allocated:
            continue
        route = optimize_route(allocated)
        route_stops = route.get("ordered_stops") or allocated
        total_load = round(sum(float(s.get("weight_kg", 0)) for s in allocated), 1)
        routes.append({
            "vehicle_number": vehicle["vehicle_number"],
            "vehicle_id": vehicle["id"],
            "capacity_kg": vehicle["capacity_kg"],
            "driver_name": vehicle["driver_name"],
            "total_load_kg": total_load,
            "utilization_pct": round((total_load / max(float(vehicle["capacity_kg"]), 1)) * 100),
            **route,
            "stops": route_stops,
        })

    for assignment in assignments:
        shipment = db.get(Shipment, assignment["id"])
        if assignment.get("assigned"):
            shipment.assigned_vehicle = assignment["vehicle_number"]
            shipment.status = "PLANNED"
        else:
            shipment.assigned_vehicle = None
            shipment.status = "READY"

    assigned = [a for a in assignments if a.get("assigned")]
    total_distance = round(sum(float(r.get("total_distance_km", 0)) for r in routes), 1)
    vehicle_count = len({a["vehicle_number"] for a in assigned if a.get("vehicle_number")})
    estimated_minutes = round((total_distance / 32.0) * 60 + len(assigned) * 20) if total_distance else 0
    summary = {
        "shipments_assigned": len(assigned),
        "shipments_unassigned": len(assignments) - len(assigned),
        "vehicles_used": vehicle_count,
        "total_distance_km": total_distance,
        "estimated_minutes": estimated_minutes,
    }
    run = DispatchRun(
        shipments_assigned=summary["shipments_assigned"],
        shipments_unassigned=summary["shipments_unassigned"],
        vehicles_used=summary["vehicles_used"],
        total_distance_km=summary["total_distance_km"],
        estimated_minutes=summary["estimated_minutes"],
        details_json=json.dumps({"assignments": assignments, "routes": routes}),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    return serialize_dispatch(run)


def serialize_disruption(d: Disruption):
    return {
        "id": d.id,
        "order_number": d.order_number,
        "scheduled_days": d.scheduled_days,
        "shipping_mode": d.shipping_mode,
        "order_quantity": d.order_quantity,
        "sales": d.sales,
        "order_region": d.order_region,
        "category_name": d.category_name,
        "predicted_delay_days": d.predicted_delay_days,
        "predicted_duration_days": round(d.scheduled_days + d.predicted_delay_days, 2),
        "status": d.status,
    }


def serialize_vehicle(v: Vehicle):
    return {
        "id": v.id,
        "vehicle_number": v.vehicle_number,
        "capacity_kg": v.capacity_kg,
        "available": v.available,
        "efficiency_pct": v.efficiency_pct,
        "driver_name": v.driver_name,
    }


def serialize_shipment(s: Shipment):
    return {
        "id": s.id,
        "shipment_number": s.shipment_number,
        "order_number": s.order_number,
        "destination": s.destination,
        "weight_kg": s.weight_kg,
        "lat": s.lat,
        "lon": s.lon,
        "status": s.status,
        "assigned_vehicle": s.assigned_vehicle,
        "time_window_start": s.time_window_start,
        "time_window_end": s.time_window_end,
    }


def serialize_plan(p: RecoveryPlan | None):
    if not p:
        return None
    details = json.loads(p.details_json or "{}")
    return {
        "id": p.id,
        "disruption_id": p.disruption_id,
        "plan_name": p.plan_name,
        "completed_orders": p.completed_orders,
        "deferred_orders": p.deferred_orders,
        "material_used": p.material_used,
        "shortage_remaining": p.shortage_remaining,
        "feasible": p.feasible,
        "approved": p.approved,
        "source": details.get("source", "recommended"),
        "allocations": details.get("allocations", []),
        "created_at": p.created_at.isoformat(),
    }


def serialize_dispatch(run: DispatchRun | None):
    if not run:
        return None
    details = json.loads(run.details_json or "{}")
    return {
        "id": run.id,
        "assignments": details.get("assignments", []),
        "routes": details.get("routes", []),
        "summary": {
            "shipments_assigned": run.shipments_assigned,
            "shipments_unassigned": run.shipments_unassigned,
            "vehicles_used": run.vehicles_used,
            "total_distance_km": run.total_distance_km,
            "estimated_minutes": run.estimated_minutes,
        },
        "created_at": run.created_at.isoformat(),
    }
