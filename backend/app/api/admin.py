from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password, require_role
from app.db.session import get_db
from app.models.entities import Disruption, ProductionOrder, RecoveryPlan, Shipment, User, Vehicle
from app.schemas.common import UserCreate

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("")
def admin_overview(db: Session = Depends(get_db), _: User = Depends(require_role("ADMIN"))):
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    return {
        "metrics": {
            "users": db.scalar(select(func.count()).select_from(User)) or 0,
            "active_users": db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True))) or 0,
            "recovery_runs": db.scalar(select(func.count()).select_from(RecoveryPlan)) or 0,
            "vehicles": db.scalar(select(func.count()).select_from(Vehicle)) or 0,
            "shipments": db.scalar(select(func.count()).select_from(Shipment)) or 0,
            "orders": db.scalar(select(func.count()).select_from(Disruption)) or 0,
            "production_orders": db.scalar(select(func.count()).select_from(ProductionOrder)) or 0,
        },
        "system": {
            "prediction": "Delivery delay monitoring",
            "recovery": "Recovery planning",
            "dispatch": "Dispatch and route planning",
            "status": "Ready",
        },
        "users": [
            {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "is_active": u.is_active}
            for u in users
        ],
    }


@router.post("/users")
def create_user(body: UserCreate, db: Session = Depends(get_db), _: User = Depends(require_role("ADMIN"))):
    email = body.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="Email already exists")
    user = User(name=body.name.strip(), email=email, password_hash=hash_password(body.password), role=body.role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role, "is_active": user.is_active}
