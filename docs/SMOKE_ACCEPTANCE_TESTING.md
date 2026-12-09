# Smoke and Acceptance Testing

A clean start already seeds a substantial acceptance dataset:
- 100 delivery orders
- 100 materials
- 160 production orders
- 100 delivery customers
- 140 shipments
- 60 vehicles

Additional populated CSV files are available under `data/templates/`.

## Clean-start test

```powershell
Copy-Item backend/.env.example backend/.env
docker compose down -v
docker compose up --build
```

Open `http://localhost:5173` and sign in as the normal operations user:

```text
planner@nexchain.com
Planner@123
```

## Client data-management acceptance test

Open **Operations → Data management**.

If you want to re-upload the supplied CSV templates, use this dependency order:

1. `disruptions_template.csv` — 100 delivery orders
2. `materials_template.csv` — 100 materials
3. `production_orders_template.csv` — 160 production orders
4. `customers_template.csv` — 100 delivery customers/sites
5. `shipments_template.csv` — 140 shipments
6. `vehicles_template.csv` — 60 vehicles

Matching business keys are updated rather than blindly duplicated.

## End-to-end smoke test

1. Dashboard loads business KPIs, action queue and interactive delivery map.
2. Open **Operations → Delivery watchlist**.
3. Select an order and click **Check operational impact**.
4. In **Recovery**, confirm affected orders, available stock, required stock and shortfall are visible.
5. Click **Prepare recovery plan**.
6. Confirm the recommended plan explains quantities in plain language.
7. Optionally choose **Adjust manually** and save a custom allocation.
8. Click **Approve and release**.
9. Confirm the handoff message appears and open Logistics.
10. Confirm newly released shipments are visible in the dispatch workspace.
11. Select the shipments and vehicles to use for the run.
12. Click **Prepare dispatch plan**.
13. Confirm a persistent result appears with shipments assigned, vehicles used, route distance, completion time and unassigned count.
14. Click a route/vehicle card and confirm the map focuses on that route.
15. Set one vehicle unavailable and confirm it is excluded from the next plan.
16. Click **Rebuild with current selection** to confirm the action can be repeated after planning.
17. Pan/zoom the OpenStreetMap map, open delivery-point popups, switch map style, and use the expand button.
18. Refresh the browser and confirm the latest dispatch result remains visible.

## Acceptance rules

- Time durations must never appear as raw decimal days such as `1.3d` or `2.6 days`; use `1 day 7 hr`, `14 hr`, etc.
- No weighted risk score or artificial 0–100 score is displayed.
- Recovery cannot allocate more stock than is available.
- Complete orders approved in Recovery release their shipments for dispatch.
- HOLD shipments remain excluded until recovery releases them.
- Dispatch planning respects vehicle capacity.
- A dispatch plan can be regenerated for READY/PLANNED shipments.
- The latest dispatch plan survives page refresh.
- Delivery-customer coordinates determine map stops.
- Data management is accessible to the normal operations user, not restricted to Admin.
- Admin contains access/system administration, not business-data ownership.

## Important dataset distinction

These CSVs are synthetic operational **acceptance-test data**. They do not replace the official DataCo dataset used for the academic delay-model training experiment.

## Direct API dispatch smoke test

After the stack is running, execute:

```powershell
docker compose exec backend python scripts/dispatch_smoke.py
```

The script logs in as the demo operations user, loads current shipments/vehicles, runs the same `/api/logistics/optimize` endpoint used by the UI, verifies at least one route is returned, and confirms the dispatch result persisted.
