# NexChain — UI refresh and automated test package

This is an overlay for the supplied `nexchain_agentic_platform(1).zip` project. Extract its contents directly into the existing project root (the directory containing `docker-compose.yml`, `frontend`, and `backend`). Back up the original frontend first. Do not extract into an additional nested folder.

## Run the application

1. Start Docker Desktop.
2. Open the existing project root in VS Code. Run in PowerShell:

```powershell
docker compose up -d --build --renew-anon-volumes
docker compose ps
```

Open http://localhost:5173. Sign in with the existing account (the original seeded demo planner and administrator accounts still work if they have not been changed). The refreshed login no longer displays or pre-fills passwords.

For an already running backend, you can rebuild only the frontend with:

```powershell
docker compose up -d --build --no-deps --renew-anon-volumes frontend
```

Never run `docker compose down -v` on the normal project if you want to retain its SQLite volume. The overlay does not contain or overwrite `.env`, runtime databases, trained models, original datasets, original backend source, MLflow runs or the original `docker-compose.yml`.

## UI changes

- Login: split-screen teal logistics branding and minimal form; password visibility toggle and server validation retained.
- Dashboard: four clickable live-data KPI cards, shipment-status bar chart, control-tower map, action queue and dispatch summary. The map represents stored customer locations, not live GPS. Fleet efficiency remains the existing backend-provided efficiency value.
- Operations: delivery order search, status filtering, sorting, 15-record pagination and existing order-details drawer.
- Impact analysis: per-part demand, stock and shortfall cards alongside affected production orders. Located within Recovery, as in the original routes.
- Recovery: current-versus-adjusted allocation summary, per-order comparison, manual quantities and existing backend validation/approval.
- Logistics: map-first view, route/vehicle selection, stop sequence, capacity/efficiency indicators, existing shipment/vehicle selection and dispatch controls. Routes are the backend's estimated circuits, not live road navigation.
- Data management: drag/drop, browser preview of up to five complete records from the first 64 KiB, header checks, existing backend upload validation and downloadable copies of the six original CSV templates. A header check is not a full data validation.
- Administration: user directory search, read-only account details drawer, existing user-creation functionality and service overview. No edit/delete or new permissions endpoints introduced.

The existing palette (#0f766e teal, neutrals, and white) and original API contract remain. Backend business logic is unchanged.

## Automated tests (after the UI is started and reviewed)

Run in the original project root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\RUN_AUTOMATED_TESTS.ps1
```

The test project is called `nexchain-test`, with its own temporary SQLite DBs, container network and no published ports. It can run while the regular application is running. No production named volumes are mounted. The first run requires internet access to download images and dependencies. Reports appear in `test-reports/`. The script executes all suites independently and records exit codes; a nonzero code means that suite did not pass.

Alternatively, run the suites individually:

```powershell
docker compose -p nexchain-test -f compose.test.yml run --build --rm --no-deps backend-tests
docker compose -p nexchain-test -f compose.test.yml run --build --rm --no-deps frontend-tests
docker compose -p nexchain-test -f compose.test.yml up -d --build backend frontend
docker compose -p nexchain-test -f compose.test.yml run --build --rm --no-deps browser
docker compose -p nexchain-test -f compose.test.yml down --remove-orphans
```

### Automated coverage

- Backend Pytest (16 collected cases expected): recovery constraints, vehicle capacity and selection, route stop coverage, valid/invalid login, JWT cookie and expiry, inactive-user protected access, roles, user creation, CSV rejection/import/rollback, real deployed LightGBM prediction, conditional LangGraph branches, manual recovery, approval, dispatch persistence and vehicle unavailability. The threshold test stubs only the prediction value to make both branches deterministic; inference is tested separately with the real model.
- Frontend: seven native Node utility tests (threshold, duration and CSV preview); five Vitest shared UI rendering tests; production TypeScript/Vite build.
- Playwright: five browser scenarios for login/session, role restriction and navigation, CSV upload, admin detail, mobile viewport, and full recovery/approval/dispatch workflow. Browser screenshots are saved to the report folder. External map tiles are not required for test execution; route data and page interactions are tested instead.

### Evidence and limitations of this delivery

`test-reports/local-frontend-utilities.txt`: seven tests passed using Node 22.16.0 with type stripping. `local-typescript-syntax.txt`: 23 TS/TSX application/configuration files parsed without syntax errors (not a typecheck/build). Python test source compiled. `local-backend-collection.txt`: local Pytest collection blocked by missing `python-jose` and other original runtime dependencies. The npm registry was unreachable and Docker was not installed in the execution environment. Therefore the actual dependency-aware React build, Vitest component tests, backend tests and Playwright browser tests must be executed on your Docker Desktop laptop. No pass/fail claims are made for those suites. No live screenshot or visual verification is claimed.

Reports generated on your laptop: `backend.html`, `backend.xml`, `coverage/index.html`, `frontend.txt`, `frontend-components.txt`, `frontend-build.txt`, `browser.html`, `browser.xml`, browser PNG screenshots, `browser-services.log`, and `suite-exit-codes.json` (where the associated suite runs far enough to produce its output).
