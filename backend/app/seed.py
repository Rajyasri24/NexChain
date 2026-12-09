from datetime import date, timedelta
from math import sin, cos
from sqlalchemy import select

from app.db.base import Base
from app.db.session import engine, SessionLocal
from app.core.security import hash_password
from app.models.entities import Customer, Disruption, Material, ProductionOrder, Shipment, User, Vehicle
from app.services.prediction import delay_model


REGIONS = ["South India", "West India", "North India", "East India", "Southeast Asia", "Western Europe"]
CATEGORIES = ["Industrial Components", "Electronics", "Mechanical Parts", "Precision Parts", "Electricals", "Packaging"]
MODES = ["Standard Class", "Second Class", "First Class", "Same Day"]
PRIORITIES = ["NORMAL", "NORMAL", "HIGH", "HIGH", "CRITICAL"]
LOCATIONS = [
    ("Whitefield", 12.9698, 77.7500),
    ("Electronic City", 12.8399, 77.6770),
    ("Peenya", 13.0295, 77.5200),
    ("Hosur", 12.7409, 77.8253),
    ("Bommasandra", 12.8160, 77.6910),
    ("Hoskote", 13.0707, 77.7980),
    ("Devanahalli", 13.2437, 77.7140),
    ("Bidadi", 12.7986, 77.3860),
    ("Nelamangala", 13.0998, 77.3936),
    ("Hebbal", 13.0358, 77.5970),
]


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        demo_users = [
            ("Platform Admin", "admin@nexchain.com", "Admin@123", "ADMIN"),
            ("Operations User", "planner@nexchain.com", "Planner@123", "USER"),
        ]
        for name, email, password, role in demo_users:
            if not db.scalar(select(User).where(User.email == email)):
                db.add(User(name=name, email=email, password_hash=hash_password(password), role=role))
        db.flush()

        # Rich operational seed data: enough to exercise tables, maps, recovery and dispatch immediately.
        if not db.scalar(select(Material).limit(1)):
            for i in range(1, 101):
                db.add(Material(
                    part_code=f"P-{100+i:03d}",
                    name=f"Component {i:02d}",
                    available_qty=28 + (i * 7) % 95,
                    incoming_qty=8 + (i * 5) % 42,
                    incoming_date=date.today() + timedelta(days=1 + i % 8),
                ))
            db.flush()

        if not db.scalar(select(Disruption).limit(1)):
            disruptions = []
            for i in range(1, 101):
                d = Disruption(
                    order_number=f"ORD-{1000+i}",
                    scheduled_days=float(1 + (i % 5)),
                    shipping_mode=MODES[i % len(MODES)],
                    order_quantity=4 + (i * 3) % 28,
                    sales=float(1800 + (i * 337) % 12500),
                    discount_rate=round(((i * 2) % 12) / 100, 2),
                    order_region=REGIONS[i % len(REGIONS)],
                    category_name=CATEGORIES[i % len(CATEGORIES)],
                )
                d.predicted_delay_days = delay_model.predict_delay(d)
                d.status = "NEEDS_ACTION" if d.predicted_delay_days > 0.25 else "ON_TRACK"
                db.add(d)
                disruptions.append(d)
            db.flush()

            for i in range(1, 161):
                disruption = disruptions[(i - 1) % len(disruptions)]
                db.add(ProductionOrder(
                    order_number=f"PR-{7000+i}",
                    disruption_id=disruption.id,
                    part_code=f"P-{101 + ((i * 7) % 100):03d}",
                    quantity_required=8 + (i * 5) % 36,
                    deadline=date.today() + timedelta(days=1 + i % 12),
                    priority=PRIORITIES[i % len(PRIORITIES)],
                    status="PLANNED",
                ))
            db.flush()

        if not db.scalar(select(Customer).limit(1)):
            for i in range(1, 101):
                base_name, base_lat, base_lon = LOCATIONS[(i - 1) % len(LOCATIONS)]
                # Small deterministic offsets keep sites visually separated on the map.
                lat = base_lat + sin(i * 1.7) * 0.025
                lon = base_lon + cos(i * 1.3) * 0.025
                db.add(Customer(
                    client_code=f"CL-{i:03d}",
                    name=f"{base_name} Client Site {i:02d}",
                    destination=f"{base_name} Site {i:02d}",
                    contact_name=f"Receiving Desk {i:02d}",
                    contact_email=f"site{i:02d}@example.com",
                    service_window_start="08:30" if i % 3 else "09:00",
                    service_window_end="18:00" if i % 4 else "17:00",
                    priority=PRIORITIES[i % len(PRIORITIES)],
                    lat=round(lat, 6),
                    lon=round(lon, 6),
                    active=True,
                ))
            db.flush()

        if not db.scalar(select(Vehicle).limit(1)):
            for i in range(1, 61):
                db.add(Vehicle(
                    vehicle_number=f"TR-{i:03d}",
                    capacity_kg=float(850 + (i % 6) * 180),
                    available=(i % 7 != 0),
                    efficiency_pct=72 + (i * 3) % 25,
                    driver_name=f"Driver {i:02d}",
                ))
            db.flush()

        if not db.scalar(select(Shipment).limit(1)):
            customers = db.scalars(select(Customer).order_by(Customer.id)).all()
            production = db.scalars(select(ProductionOrder).order_by(ProductionOrder.id)).all()
            for i in range(1, 141):
                customer = customers[(i - 1) % len(customers)]
                po = production[(i * 3 - 1) % len(production)]
                status = "READY" if i <= 24 or i % 9 == 0 else "HOLD"
                db.add(Shipment(
                    shipment_number=f"SHP-{2000+i}",
                    order_number=po.order_number,
                    destination=customer.destination,
                    weight_kg=float(140 + (i * 83) % 620),
                    lat=float(customer.lat),
                    lon=float(customer.lon),
                    status=status,
                    assigned_vehicle=None,
                ))

        db.commit()
    finally:
        db.close()
