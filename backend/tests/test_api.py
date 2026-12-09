from datetime import datetime, timedelta, timezone
import math
from jose import jwt
from app.core.config import settings
from app.core.security import COOKIE_NAME, ALGORITHM
from app.services.prediction import delay_model
from app.db.session import SessionLocal
from app.models.entities import Disruption


def test_authentication_and_cookie(client):
    assert client.get('/api/dashboard').status_code==401
    assert client.post('/api/auth/login',json={'email':'planner@example.com','password':'WrongPass123'}).status_code==401
    r=client.post('/api/auth/login',json={'email':'planner@example.com','password':'TestPass123'})
    assert r.status_code==200
    assert 'httponly' in r.headers['set-cookie'].lower()
    assert COOKIE_NAME in client.cookies
    assert client.get('/api/auth/me').json()['role']=='USER'
    assert client.post('/api/auth/logout').status_code==200
    assert client.get('/api/auth/me').status_code==401

def test_expired_and_invalid_session(client):
    for token in ['bad-token', jwt.encode({'sub':'1','role':'USER','exp':datetime.now(timezone.utc)-timedelta(seconds=10)},settings.secret_key,algorithm=ALGORITHM)]:
        client.cookies.set(COOKIE_NAME,token)
        assert client.get('/api/auth/me').status_code==401

def test_inactive_user(client):
    # Current backend issues a login cookie but rejects inactive users on protected requests.
    client.post('/api/auth/login',json={'email':'inactive@example.com','password':'TestPass123'})
    assert client.get('/api/auth/me').status_code==401

def test_role_based_access(planner):
    assert planner.get('/api/admin').status_code==403
    planner.post('/api/auth/logout')
    assert planner.post('/api/auth/login',json={'email':'admin@example.com','password':'TestPass123'}).status_code==200
    assert planner.get('/api/admin').status_code==200
    new={'name':'New User','email':'new@example.com','password':'TestPass123','role':'USER'}
    assert planner.post('/api/admin/users',json=new).status_code==200
    assert planner.post('/api/admin/users',json=new).status_code==409

def test_import_validation_and_persistence(planner):
    before=planner.get('/api/data').json()['metrics']['materials']
    bad=planner.post('/api/data/imports/materials',files={'file':('bad.csv',b'part_code,name\nNEW,Part\n','text/csv')})
    assert bad.status_code==400
    assert planner.get('/api/data').json()['metrics']['materials']==before
    ok=planner.post('/api/data/imports/materials',files={'file':('valid.csv',b'part_code,name,available_qty,incoming_qty,incoming_date\nNEW,Part,12,0,2030-01-01\n','text/csv')})
    assert ok.status_code==200,ok.text
    assert ok.json()['rows_loaded']==1
    data=planner.get('/api/data').json()
    assert data['metrics']['materials']==before+1
    assert any(x['file_name']=='valid.csv' for x in data['imports'])
    # A row that fails after an earlier successful row should roll back the transaction.
    bad_rows=b'order_number,disruption_order_number,part_code,quantity_required,deadline,priority\nNEW-PO,TEST-ORDER,TEST-PART,2,2030-01-01,NORMAL\nBAD-PO,NOT-FOUND,TEST-PART,3,2030-01-01,NORMAL\n'
    count=data['metrics']['production_orders']
    assert planner.post('/api/data/imports/production_orders',files={'file':('rollback.csv',bad_rows,'text/csv')}).status_code==400
    assert planner.get('/api/data').json()['metrics']['production_orders']==count

def test_actual_model_prediction():
    # Test fixture is installed by client in other tests; this one uses an independent transient record.
    record=Disruption(order_number='X',scheduled_days=3,shipping_mode='Standard Class',order_quantity=5,sales=100,discount_rate=0,order_region='South India',category_name='Electronics')
    assert delay_model.models, 'Expected final deployed ensemble to load'
    value=delay_model.predict_delay(record)
    assert math.isfinite(value) and value>=0

def test_graph_threshold_and_recovery(planner,monkeypatch):
    # Control only the predicted delay; exercise real graph, impact, CP-SAT and API persistence.
    monkeypatch.setattr(delay_model,'predict_delay',lambda _:0.25)
    r=planner.post('/api/recovery/run',json={'disruption_id':1})
    assert r.status_code==200 and r.json()['requires_recovery'] is False
    monkeypatch.setattr(delay_model,'predict_delay',lambda _:1.0)
    r=planner.post('/api/recovery/run',json={'disruption_id':1})
    assert r.status_code==200,r.text
    plan=r.json()['plans'][0]
    assert plan['completed_orders']==1 and plan['material_used']==6
    assert planner.get('/api/disruptions/1/impact').json()['shortage']==3
    assert planner.get('/api/recovery/plans').json()[0]['id']==plan['id']

def test_manual_recovery_approval_and_dispatch(planner):
    endpoint='/api/recovery/custom'
    invalid={'disruption_id':1,'allocations':[{'production_order_id':1,'allocated_quantity':6}]}
    assert planner.post(endpoint,json=invalid).status_code==400
    valid={'disruption_id':1,'allocations':[{'production_order_id':1,'allocated_quantity':5},{'production_order_id':2,'allocated_quantity':1}]}
    r=planner.post(endpoint,json=valid)
    assert r.status_code==200,r.text
    plan=r.json()
    approval=planner.post('/api/recovery/approve',json={'plan_id':plan['id']})
    assert approval.status_code==200 and approval.json()['plan']['approved']
    before=planner.get('/api/logistics').json()
    assert {s['id']:s['status'] for s in before['shipments']}=={1:'READY',2:'HOLD'}
    dispatch=planner.post('/api/logistics/optimize',json={'shipment_ids':[1,2],'vehicle_ids':[1,2]})
    assert dispatch.status_code==200,dispatch.text
    d=dispatch.json()
    assert d['summary']['shipments_assigned']==1
    assert {a['id'] for a in d['assignments']}=={1}
    assert d['routes'][0]['vehicle_number']=='V-1'
    assert planner.get('/api/logistics').json()['latest_dispatch']['id']==d['id']
    assert planner.post('/api/logistics/vehicles/1/availability',json={'available':False}).status_code==200
    assert next(s for s in planner.get('/api/logistics').json()['shipments'] if s['id']==1)['status']=='READY'
