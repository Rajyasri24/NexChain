from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import auth, app_pages, admin, data_management
from app.core.config import settings
from app.seed import seed

app = FastAPI(title=settings.app_name, version="4.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    seed()


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name}


app.include_router(auth.router, prefix="/api")
app.include_router(app_pages.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(data_management.router, prefix="/api")
