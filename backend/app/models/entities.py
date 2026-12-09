from datetime import date, datetime
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), index=True, default="USER")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Disruption(Base):
    __tablename__ = "disruptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_number: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    scheduled_days: Mapped[float] = mapped_column(Float)
    shipping_mode: Mapped[str] = mapped_column(String(60))
    order_quantity: Mapped[int] = mapped_column(Integer)
    sales: Mapped[float] = mapped_column(Float)
    discount_rate: Mapped[float] = mapped_column(Float, default=0.0)
    order_region: Mapped[str] = mapped_column(String(100))
    category_name: Mapped[str] = mapped_column(String(120))
    predicted_delay_days: Mapped[float] = mapped_column(Float, default=0.0)
    actual_delay_days: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="MONITORING")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Material(Base):
    __tablename__ = "materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    part_code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    available_qty: Mapped[int] = mapped_column(Integer)
    incoming_qty: Mapped[int] = mapped_column(Integer, default=0)
    incoming_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class ProductionOrder(Base):
    __tablename__ = "production_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_number: Mapped[str] = mapped_column(String(60), unique=True)
    disruption_id: Mapped[int | None] = mapped_column(ForeignKey("disruptions.id"), nullable=True, index=True)
    part_code: Mapped[str] = mapped_column(String(50), index=True)
    quantity_required: Mapped[int] = mapped_column(Integer)
    deadline: Mapped[date] = mapped_column(Date)
    priority: Mapped[str] = mapped_column(String(20), default="NORMAL")
    status: Mapped[str] = mapped_column(String(30), default="PLANNED")


class RecoveryPlan(Base):
    __tablename__ = "recovery_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    disruption_id: Mapped[int] = mapped_column(ForeignKey("disruptions.id"), index=True)
    plan_name: Mapped[str] = mapped_column(String(80))
    completed_orders: Mapped[int] = mapped_column(Integer)
    deferred_orders: Mapped[int] = mapped_column(Integer)
    material_used: Mapped[int] = mapped_column(Integer)
    shortage_remaining: Mapped[int] = mapped_column(Integer)
    feasible: Mapped[bool] = mapped_column(Boolean, default=True)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    client_code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(140))
    destination: Mapped[str] = mapped_column(String(160))
    contact_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    service_window_start: Mapped[str] = mapped_column(String(5), default="09:00")
    service_window_end: Mapped[str] = mapped_column(String(5), default="18:00")
    priority: Mapped[str] = mapped_column(String(20), default="NORMAL")
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DataImport(Base):
    __tablename__ = "data_imports"
    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_type: Mapped[str] = mapped_column(String(40), index=True)
    file_name: Mapped[str] = mapped_column(String(255))
    rows_loaded: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default="COMPLETED")
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Vehicle(Base):
    __tablename__ = "vehicles"
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_number: Mapped[str] = mapped_column(String(60), unique=True)
    capacity_kg: Mapped[float] = mapped_column(Float)
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    efficiency_pct: Mapped[int] = mapped_column(Integer, default=85)
    driver_name: Mapped[str] = mapped_column(String(120))


class Shipment(Base):
    __tablename__ = "shipments"
    id: Mapped[int] = mapped_column(primary_key=True)
    shipment_number: Mapped[str] = mapped_column(String(60), unique=True)
    order_number: Mapped[str] = mapped_column(String(60), index=True)
    destination: Mapped[str] = mapped_column(String(120))
    weight_kg: Mapped[float] = mapped_column(Float)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    time_window_start: Mapped[int] = mapped_column(Integer, default=480)
    time_window_end: Mapped[int] = mapped_column(Integer, default=1080)
    status: Mapped[str] = mapped_column(String(30), default="READY")
    assigned_vehicle: Mapped[str | None] = mapped_column(String(60), nullable=True)


class DispatchRun(Base):
    __tablename__ = "dispatch_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    shipments_assigned: Mapped[int] = mapped_column(Integer, default=0)
    shipments_unassigned: Mapped[int] = mapped_column(Integer, default=0)
    vehicles_used: Mapped[int] = mapped_column(Integer, default=0)
    total_distance_km: Mapped[float] = mapped_column(Float, default=0.0)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=0)
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
