# Client UX v4 — what changed

## Dispatch runtime bug fixed
The routing service now uses the correct OR-Tools Python API names:
- `RoutingIndexManager.IndexToNode(...)`
- `solution.Value(...)`

The dispatch flow also clears the previous plan before rebuilding, accepts selected shipment IDs and selected vehicle IDs, persists the new plan, and exposes an API to mark a vehicle ready/unavailable.

## User-page redesign

### Overview
- Action-first cards: delivery exceptions, recovery decisions, dispatch backlog.
- Richer dispatch snapshot.
- Interactive street map with expandable view.
- Readable delay chart with order IDs and duration labels.
- Subtle animated truck/route artwork.

### Operations
- Delivery watchlist + Data Management remain under the normal user workspace.
- Real search and status filtering.
- Selected-order panel plus downstream operational-effect preview.
- Data readiness strip across orders/materials/production/customers/shipments/vehicles.

### Recovery
- Recovery case selector.
- Recommended plan remains the dominant card.
- Plain-language allocation progress.
- Manual quantity override.
- Clear explanation of what happens after approval.
- Workflow explanation remains secondary on the right.

### Logistics
- Three-step flow: select shipments → select vehicles → review plan.
- Vehicles are interactive and can be included/excluded from the run.
- Users can mark vehicles ready/unavailable.
- Dispatch planning accepts the exact selected shipments and vehicles.
- Latest plan persists after refresh.
- Route cards are clickable and focus the map on a vehicle route.
- Unassigned shipments show a follow-up reason.
- Map supports Street/Light tiles, zoom, pan, numbered delivery pins and full-screen expansion.

## Acceptance check
After Docker starts, run:

```powershell
docker compose exec backend python scripts/dispatch_smoke.py
```

This exercises the same login → logistics data → dispatch optimization → persisted result path used by the UI.
