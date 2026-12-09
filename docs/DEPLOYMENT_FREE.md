# Free Prototype Deployment

This path uses only free prototype tiers. Free-tier terms can change, so check the provider pages before deployment.

## Architecture

```text
Vercel (React static frontend)
          ↓ HTTPS
Render Free (FastAPI + LangGraph + OR-Tools + LightGBM)
          ↓
Supabase Free PostgreSQL (database only)
```

## 1. Create Supabase project

1. Create a free project at https://supabase.com/.
2. Do **not** enable/use Supabase Auth for this app.
3. Open Project Settings → Database.
4. Copy the PostgreSQL connection string.
5. Use the direct/session-pool connection string compatible with SQLAlchemy/psycopg.

Backend environment:

```text
DATABASE_URL=postgresql+psycopg2://USER:PASSWORD@HOST:5432/postgres?sslmode=require
```

The backend creates MVP tables on startup and seeds demo users if tables are empty.

## 2. Push project to GitHub

Create a repository and push the project.

## 3. Deploy backend on Render

1. Go to https://render.com/.
2. New → Web Service.
3. Connect the GitHub repository.
4. Root directory: `backend`
5. Runtime: Docker **or** Python.
6. Free compute plan.
7. If using Python build:

Build command:

```bash
pip install -r requirements-runtime.txt
```

Start command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Environment variables:

```text
DATABASE_URL=<Supabase connection string>
SECRET_KEY=<long random secret>
FRONTEND_ORIGIN=https://YOUR-VERCEL-DOMAIN.vercel.app
COOKIE_SECURE=true
```

Health check path:

```text
/health
```

Important: Render free web services can sleep after inactivity. This is suitable for an academic/demo deployment, not production SLA usage.

## 4. Deploy frontend on Vercel

1. Go to https://vercel.com/.
2. Import the same GitHub repository.
3. Root directory: `frontend`
4. Framework: Vite
5. Environment variable:

```text
VITE_API_URL=https://YOUR-RENDER-SERVICE.onrender.com/api
```

6. Deploy.

## 5. Update backend CORS

Set `FRONTEND_ORIGIN` on Render to the Vercel URL and redeploy.

## 6. Cookie note for split domains

For a simple academic deployment, the backend uses `SameSite=None` when `COOKIE_SECURE=true` so the HTTPS frontend can send the HttpOnly session cookie to the Render API.

For a real production product, host frontend/backend under related custom domains and review CSRF controls before launch.

## 7. Model training

Do not train LightGBM on Render Free. Train locally, commit/upload only the small `delay_model.txt` model artifact, then deploy the runtime.
