# Architecture

## Five-page client workflow

```text
/login
  ↓
/dashboard
  ↓
/operations
  ├─ Delivery watchlist
  └─ Data management
  ↓
/recovery
  ↓ approve recommended or manually adjusted plan
/logistics

/admin
  ├─ User access
  └─ Workspace status
```

## Product ownership model

Business data belongs to the operational user/client, not to the administrator. Normal users can upload and maintain operational records and delivery customers from **Operations → Data management**. Admin is restricted to access and system administration.

## Recovery flow

Internally, LangGraph remains the workflow framework. It coordinates delivery prediction, impact calculation and recovery preparation. OR-Tools performs constrained allocation and route planning. The UI intentionally presents these capabilities in business language rather than framework jargon.

## No composite risk scoring

There is no calibrated probability, 0–100 risk score, or weighted recovery score.

Recovery uses hard business precedence plus two-stage optimization:

1. maximize the number of fully completed orders;
2. among those feasible solutions, maximize material allocated.

Priority order is enforced as hard precedence: `CRITICAL → HIGH → NORMAL`, then earliest deadline.

## Approval handoff

When a user approves a recovery plan:

- fully recoverable production orders become `READY_FOR_DISPATCH`;
- their shipments become `READY`;
- partially recoverable orders remain on follow-up;
- Logistics automatically reads the new shipment state.

## Dispatch persistence

Users select the exact READY/previously PLANNED shipments and the available vehicles that are eligible for a dispatch run. A new run clears the previous planned assignments first, then rebuilds shipment-to-vehicle capacity allocation and per-vehicle routes. Each dispatch run is stored in `dispatch_runs`, so the latest shipment assignments, route sequence, route distance and completion estimate remain visible after refresh. Vehicle availability can also be changed directly from the Logistics page.

## Interactive maps

The dashboard and logistics pages use **React-Leaflet + Leaflet** with free **OpenStreetMap/CARTO** tiles. Users can zoom, pan, inspect numbered delivery pins, switch street/light basemaps, select a vehicle route, and expand maps into a large modal.

Shipment coordinates refresh from the backend every 30 seconds. The demo does not claim live GPS tracking; true moving-vehicle telemetry would require an external GPS/telematics feed.
