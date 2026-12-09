# NexChain — Supply Chain Recovery & Logistics Platform

A five-page B2B SaaS workflow that connects operational data, delivery exceptions, recovery planning and dispatch execution.

## Five-page product structure

Normal user/client workspace:
- `/dashboard` — operations overview
- `/operations` — Delivery Watchlist + **Data Management**
- `/recovery` — impact and recovery planning
- `/logistics` — shipment assignment, vehicle planning and interactive map

Administrator:
- `/admin` — user access and workspace status only

`/disruptions` is retained only as a redirect to `/operations` for compatibility.

## Demo credentials

Operations user: `planner@nexchain.com` / `Planner@123`  
Administrator: `admin@nexchain.com` / `Admin@123`

## Local testing — Docker Desktop only

For the Docker workflow, Docker Desktop is the only local development/runtime installation required. Python, Node.js and backend libraries run inside containers.

First run of this release:

```powershell
Copy-Item backend/.env.example backend/.env
docker compose down -v
docker compose up --build
```

Open:
- App: `http://localhost:5173`
- API docs: `http://localhost:8000/docs`
- Health: `http://localhost:8000/health`

Later restarts:

```powershell
docker compose down
docker compose up
```

## End-to-end workflow

```text
Operations data uploaded/maintained by the client user
        ↓
Delivery watchlist
        ↓
Operational impact
        ↓
Recommended or manually adjusted recovery plan
        ↓
Planner approval
        ↓
Shipments released to dispatch
        ↓
Vehicle assignment + route planning
        ↓
Interactive OpenStreetMap view
```

## Built-in acceptance data

A clean database starts with a populated synthetic operational dataset so the UI is not empty:
- 100 delivery orders
- 100 materials
- 160 production orders
- 100 delivery customers/sites
- 140 shipments
- 60 vehicles

The same style of acceptance-test data is supplied as CSV templates in `data/templates/`.

These records are **application test data**, not the academic ML training dataset.

## Data management

The normal operations user manages business data from:

**Operations → Data management**

Supported CSV entities:
- delivery orders
- materials
- production orders
- delivery customers
- shipments
- vehicles

Delivery-customer records include service windows and latitude/longitude so the logistics page can place destinations on the interactive map.

## Interactive maps

The dashboard and logistics workspace use **Leaflet + OpenStreetMap** tiles, with zoom, pan, popups and an expandable full-screen view. Operational shipment coordinates are refreshed from the backend every 30 seconds.

This is an interactive operational map, not live GPS tracking. Real vehicle telemetry can later be connected without changing the page structure.

## Dispatch planning

`Prepare dispatch plan` is repeatable. Users can select the exact READY/previously PLANNED shipments and choose which available vehicles are eligible for the run. A new run replaces the previous plan, so old assignments are cleared before the new capacity plan is calculated. The latest dispatch result is persisted and remains visible after refresh.

The result shows:
- shipments assigned
- vehicles used
- unassigned shipments
- total route distance
- estimated completion time
- per-vehicle route sequence
- per-route load and capacity utilization
- manual vehicle availability control

## Research ML dataset

The app runs immediately using a bundled demo model. For the MSc experiment, train the delivery-delay model using the official DataCo SMART Supply Chain dataset documented in `docs/DATASETS.md`.

## Internal stack

- React + TypeScript + Vite
- Leaflet + React-Leaflet + OpenStreetMap
- FastAPI + SQLAlchemy
- LightGBM
- LangGraph
- Google OR-Tools
- Polars
- Docker / Docker Compose

No paid LLM/API key is required, and no composite/artificial risk score is used.

## Project Developers

NexChain was collaboratively developed by:

- [Rajyasri S](https://github.com/Rajyasri24)
- [Tanushree A](https://github.com/tanushreea2309-cmd)
