from datetime import date
from io import BytesIO

import polars as pl
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.entities import Customer, DataImport, Disruption, Material, ProductionOrder, Shipment, User, Vehicle
from app.schemas.common import CustomerUpsert
from app.services.prediction import delay_model

router = APIRouter(prefix="/data", tags=["data-management"])

IMPORT_SCHEMAS = {
    "disruptions": ["order_number", "scheduled_days", "shipping_mode", "order_quantity", "sales", "discount_rate", "order_region", "category_name"],
    "materials": ["part_code", "name", "available_qty", "incoming_qty", "incoming_date"],
    "production_orders": ["order_number", "disruption_order_number", "part_code", "quantity_required", "deadline", "priority"],
    "customers": ["client_code", "name", "destination", "contact_name", "contact_email", "service_window_start", "service_window_end", "priority", "lat", "lon", "active"],
    "shipments": ["shipment_number", "order_number", "client_code", "weight_kg", "status"],
    "vehicles": ["vehicle_number", "capacity_kg", "available", "efficiency_pct", "driver_name"],
}


def _bool(value, default=True):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y", "available", "active"}


def _date(value):
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def serialize_customer(c: Customer):
    return {
        "id": c.id,
        "client_code": c.client_code,
        "name": c.name,
        "destination": c.destination,
        "contact_name": c.contact_name,
        "contact_email": c.contact_email,
        "service_window_start": c.service_window_start,
        "service_window_end": c.service_window_end,
        "priority": c.priority,
        "lat": c.lat,
        "lon": c.lon,
        "active": c.active,
    }


@router.get("")
def data_overview(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    customers = db.scalars(select(Customer).order_by(Customer.name)).all()
    imports = db.scalars(select(DataImport).order_by(DataImport.uploaded_at.desc()).limit(12)).all()
    return {
        "metrics": {
            "orders": db.scalar(select(func.count()).select_from(Disruption)) or 0,
            "materials": db.scalar(select(func.count()).select_from(Material)) or 0,
            "production_orders": db.scalar(select(func.count()).select_from(ProductionOrder)) or 0,
            "customers": db.scalar(select(func.count()).select_from(Customer)) or 0,
            "shipments": db.scalar(select(func.count()).select_from(Shipment)) or 0,
            "vehicles": db.scalar(select(func.count()).select_from(Vehicle)) or 0,
        },
        "import_schemas": IMPORT_SCHEMAS,
        "imports": [
            {
                "id": i.id,
                "dataset_type": i.dataset_type,
                "file_name": i.file_name,
                "rows_loaded": i.rows_loaded,
                "status": i.status,
                "uploaded_at": i.uploaded_at.isoformat(),
            }
            for i in imports
        ],
        "customers": [serialize_customer(c) for c in customers],
    }


@router.post("/customers")
def upsert_customer(body: CustomerUpsert, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    code = body.client_code.strip().upper()
    customer = db.scalar(select(Customer).where(Customer.client_code == code))
    if not customer:
        customer = Customer(client_code=code, name=body.name.strip(), destination=body.destination.strip())
        db.add(customer)
    for field, value in body.model_dump().items():
        if field == "client_code":
            continue
        setattr(customer, field, value)
    customer.client_code = code
    db.commit()
    db.refresh(customer)
    return serialize_customer(customer)


@router.post("/customers/{customer_id}/toggle")
def toggle_customer(customer_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    customer = db.get(Customer, customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    customer.active = not customer.active
    db.commit()
    db.refresh(customer)
    return serialize_customer(customer)


@router.post("/imports/{dataset_type}")
async def import_csv(dataset_type: str, file: UploadFile = File(...), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if dataset_type not in IMPORT_SCHEMAS:
        raise HTTPException(status_code=400, detail=f"Unsupported dataset type. Choose: {', '.join(IMPORT_SCHEMAS)}")
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Upload a CSV file")

    raw = await file.read()
    try:
        frame = pl.read_csv(BytesIO(raw), infer_schema_length=2000)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read CSV: {exc}")

    required = IMPORT_SCHEMAS[dataset_type]
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing columns: {', '.join(missing)}")

    loaded = 0
    try:
        for row in frame.to_dicts():
            if dataset_type == "disruptions":
                key = str(row["order_number"]).strip()
                obj = db.scalar(select(Disruption).where(Disruption.order_number == key)) or Disruption(order_number=key)
                obj.scheduled_days = float(row["scheduled_days"])
                obj.shipping_mode = str(row["shipping_mode"])
                obj.order_quantity = int(row["order_quantity"])
                obj.sales = float(row["sales"])
                obj.discount_rate = float(row.get("discount_rate") or 0)
                obj.order_region = str(row["order_region"])
                obj.category_name = str(row["category_name"])
                obj.predicted_delay_days = delay_model.predict_delay(obj)
                obj.status = "NEEDS_ACTION" if obj.predicted_delay_days > 0.25 else "ON_TRACK"
                db.add(obj)

            elif dataset_type == "materials":
                key = str(row["part_code"]).strip().upper()
                obj = db.scalar(select(Material).where(Material.part_code == key)) or Material(part_code=key, name=str(row["name"]), available_qty=0)
                obj.name = str(row["name"])
                obj.available_qty = int(row["available_qty"])
                obj.incoming_qty = int(row.get("incoming_qty") or 0)
                obj.incoming_date = _date(row.get("incoming_date"))
                db.add(obj)

            elif dataset_type == "production_orders":
                key = str(row["order_number"]).strip()
                disruption_number = str(row["disruption_order_number"]).strip()
                disruption = db.scalar(select(Disruption).where(Disruption.order_number == disruption_number))
                if not disruption:
                    raise ValueError(f"Order {disruption_number} does not exist. Import delivery orders first.")
                part_code = str(row["part_code"]).strip().upper()
                if not db.scalar(select(Material).where(Material.part_code == part_code)):
                    raise ValueError(f"Material {part_code} does not exist. Import materials first.")
                obj = db.scalar(select(ProductionOrder).where(ProductionOrder.order_number == key)) or ProductionOrder(
                    order_number=key,
                    disruption_id=disruption.id,
                    part_code=part_code,
                    quantity_required=0,
                    deadline=_date(row["deadline"]) or date.today(),
                )
                obj.disruption_id = disruption.id
                obj.part_code = part_code
                obj.quantity_required = int(row["quantity_required"])
                obj.deadline = _date(row["deadline"]) or date.today()
                obj.priority = str(row["priority"]).strip().upper()
                db.add(obj)

            elif dataset_type == "customers":
                code = str(row["client_code"]).strip().upper()
                obj = db.scalar(select(Customer).where(Customer.client_code == code)) or Customer(client_code=code, name=str(row["name"]), destination=str(row["destination"]))
                obj.name = str(row["name"]).strip()
                obj.destination = str(row["destination"]).strip()
                obj.contact_name = str(row.get("contact_name") or "") or None
                obj.contact_email = str(row.get("contact_email") or "") or None
                obj.service_window_start = str(row["service_window_start"])
                obj.service_window_end = str(row["service_window_end"])
                obj.priority = str(row["priority"]).strip().upper()
                obj.lat = float(row["lat"]) if row.get("lat") not in (None, "") else None
                obj.lon = float(row["lon"]) if row.get("lon") not in (None, "") else None
                obj.active = _bool(row["active"])
                db.add(obj)

            elif dataset_type == "shipments":
                key = str(row["shipment_number"]).strip()
                client_code = str(row["client_code"]).strip().upper()
                customer = db.scalar(select(Customer).where(Customer.client_code == client_code))
                if not customer:
                    raise ValueError(f"Customer {client_code} does not exist. Import customers first.")
                if customer.lat is None or customer.lon is None:
                    raise ValueError(f"Customer {client_code} needs latitude and longitude before route planning.")
                order_number = str(row["order_number"]).strip()
                if not db.scalar(select(ProductionOrder).where(ProductionOrder.order_number == order_number)):
                    raise ValueError(f"Production order {order_number} does not exist. Import production orders first.")
                obj = db.scalar(select(Shipment).where(Shipment.shipment_number == key)) or Shipment(
                    shipment_number=key,
                    order_number=order_number,
                    destination=customer.destination,
                    weight_kg=0,
                    lat=customer.lat,
                    lon=customer.lon,
                )
                obj.order_number = order_number
                obj.destination = customer.destination
                obj.weight_kg = float(row["weight_kg"])
                obj.lat = float(customer.lat)
                obj.lon = float(customer.lon)
                obj.status = str(row["status"]).strip().upper()
                if obj.status not in {"READY", "HOLD", "PLANNED"}:
                    raise ValueError(f"Shipment status must be READY, HOLD or PLANNED; got {obj.status}")
                if obj.status != "PLANNED":
                    obj.assigned_vehicle = None
                db.add(obj)

            elif dataset_type == "vehicles":
                key = str(row["vehicle_number"]).strip().upper()
                obj = db.scalar(select(Vehicle).where(Vehicle.vehicle_number == key)) or Vehicle(vehicle_number=key, capacity_kg=0, driver_name=str(row["driver_name"]))
                obj.capacity_kg = float(row["capacity_kg"])
                obj.available = _bool(row["available"])
                obj.efficiency_pct = int(row["efficiency_pct"])
                obj.driver_name = str(row["driver_name"]).strip()
                db.add(obj)

            loaded += 1

        db.flush()
        db.add(DataImport(dataset_type=dataset_type, file_name=file.filename, rows_loaded=loaded, status="COMPLETED"))
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Import failed: {exc}")

    return {
        "dataset_type": dataset_type,
        "file_name": file.filename,
        "rows_loaded": loaded,
        "message": f"Loaded {loaded} row(s) successfully",
    }
