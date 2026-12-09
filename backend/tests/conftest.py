"""Isolated test DB; never read/write the application runtime SQLite file."""
import os
import tempfile
from pathlib import Path
from datetime import date

_test_dir = tempfile.TemporaryDirectory(prefix="nexchain-pytest-")
os.environ['DATABASE_URL'] = 'sqlite:///' + str(Path(_test_dir.name) / 'tests.db')
os.environ['SECRET_KEY'] = 'isolated-test-signing-key-not-for-production'
os.environ['COOKIE_SECURE'] = 'false'

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db.base import Base
from app.db.session import engine, SessionLocal
from app.core.security import hash_password
from app.models.entities import User, Disruption, Material, ProductionOrder, Shipment, Vehicle

@pytest.fixture()
def client():
    assert str(Path(_test_dir.name)) in str(engine.url), 'Refusing to test on non-isolated database'
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        db.add_all([User(id=1,name='Test Planner',email='planner@example.com',password_hash=hash_password('TestPass123'),role='USER'),
                    User(id=2,name='Test Admin',email='admin@example.com',password_hash=hash_password('TestPass123'),role='ADMIN'),
                    User(id=3,name='Inactive',email='inactive@example.com',password_hash=hash_password('TestPass123'),role='USER',is_active=False)])
        db.add(Disruption(id=1,order_number='TEST-ORDER',scheduled_days=3,shipping_mode='Standard Class',order_quantity=10,sales=100,discount_rate=0,order_region='South India',category_name='Electronics',predicted_delay_days=1,status='NEEDS_ACTION'))
        db.add(Material(part_code='TEST-PART',name='Part',available_qty=6))
        db.add_all([ProductionOrder(id=1,order_number='PO-A',disruption_id=1,part_code='TEST-PART',quantity_required=5,deadline=date(2030,1,2),priority='CRITICAL'),ProductionOrder(id=2,order_number='PO-B',disruption_id=1,part_code='TEST-PART',quantity_required=4,deadline=date(2030,1,1),priority='NORMAL')])
        db.add_all([Shipment(id=1,shipment_number='SH-A',order_number='PO-A',destination='Site A',lat=12.98,lon=77.61,weight_kg=50,status='HOLD'),Shipment(id=2,shipment_number='SH-B',order_number='PO-B',destination='Site B',lat=13.02,lon=77.65,weight_kg=40,status='HOLD')])
        db.add_all([Vehicle(id=1,vehicle_number='V-1',capacity_kg=60,available=True,driver_name='Test A'),Vehicle(id=2,vehicle_number='V-2',capacity_kg=100,available=False,driver_name='Test B')])
        db.commit()
    # Not using the startup context: fixtures above replace the demo seed data.
    with_client = TestClient(app)
    try:
        yield with_client
    finally:
        with_client.close()
        Base.metadata.drop_all(bind=engine)

@pytest.fixture()
def planner(client):
    response=client.post('/api/auth/login',json={'email':'planner@example.com','password':'TestPass123'})
    assert response.status_code==200, response.text
    return client
