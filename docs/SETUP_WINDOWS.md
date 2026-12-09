# Windows setup

## Local testing: Docker Desktop only

For normal testing, install **Docker Desktop**. You do not need separate Python, Node.js or PostgreSQL installations.

### Clean first run

This release changes the database structure and significantly expands the acceptance dataset, so reset the old demo volume once:

```powershell
Copy-Item backend/.env.example backend/.env
docker compose down -v
docker compose up --build
```

The first build requires internet access so Docker/npm/pip can download dependencies and the browser can load OpenStreetMap tiles.

Open:
- App: `http://localhost:5173`
- API docs: `http://localhost:8000/docs`
- Health: `http://localhost:8000/health`

### Later restarts

```powershell
docker compose down
docker compose up
```

### Logins

Operations user:
```text
planner@nexchain.com
Planner@123
```

Administrator:
```text
admin@nexchain.com
Admin@123
```

Business CSVs and delivery customers are managed by the **operations user** under **Operations → Data management**. Admin is for user access and workspace status.

## Native development (optional)

Only use this if you want to develop outside Docker.

Install:
- Python 3.12.x
- Node.js 20+ / current LTS

Backend:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-runtime.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8000
```

Frontend:

```powershell
cd frontend
npm install
npm run dev
```

## ML training environment (separate)

Training is not required to test the app.

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements-train.txt
```

Then follow `DATASETS.md`.
