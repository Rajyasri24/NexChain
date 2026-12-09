"""End-to-end dispatch smoke test using only Python stdlib.

Run after the stack is up:
    docker compose exec backend python scripts/dispatch_smoke.py
"""
from __future__ import annotations

import json
from http.cookiejar import CookieJar
from urllib.request import HTTPCookieProcessor, Request, build_opener

BASE = "http://localhost:8000/api"
jar = CookieJar()
opener = build_opener(HTTPCookieProcessor(jar))


def call(path: str, method: str = "GET", payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(
        BASE + path,
        method=method,
        data=data,
        headers={"Content-Type": "application/json"},
    )
    with opener.open(req, timeout=20) as response:
        return json.loads(response.read().decode())


print("1/4 Login")
call("/auth/login", "POST", {"email": "planner@nexchain.com", "password": "Planner@123"})

print("2/4 Load logistics data")
workspace = call("/logistics")
shipments = [s["id"] for s in workspace["shipments"] if s["status"] in {"READY", "PLANNED"}][:12]
vehicles = [v["id"] for v in workspace["vehicles"] if v["available"]][:6]
assert shipments, "No READY/PLANNED shipments available"
assert vehicles, "No available vehicles"

print(f"3/4 Build dispatch for {len(shipments)} shipments / {len(vehicles)} vehicles")
run = call("/logistics/optimize", "POST", {"shipment_ids": shipments, "vehicle_ids": vehicles})
assert "summary" in run, run
assert run["summary"]["shipments_assigned"] > 0, run["summary"]
assert run["routes"], "Dispatch returned no routes"

print("4/4 Verify persisted result")
workspace2 = call("/logistics")
assert workspace2.get("latest_dispatch"), "Latest dispatch was not persisted"

print("PASS")
print(json.dumps(run["summary"], indent=2))
