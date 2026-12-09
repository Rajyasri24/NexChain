import pytest
from app.services.optimization import optimize_recovery, allocate_shipments, optimize_route

def order(id, qty, priority='NORMAL', part='P', deadline='2030-01-01'):
    return dict(id=id,quantity_required=qty,priority=priority,part_code=part,deadline=deadline)

@pytest.mark.parametrize('stock,expected', [(0,[0,0,0]),(6,[5,1,0]),(20,[5,4,2])])
def test_priority_and_inventory(stock,expected):
    result=optimize_recovery([order(3,2,deadline='2030-02-01'),order(2,4),order(1,5,'CRITICAL')],{'P':stock})
    assert [a['allocated_quantity'] for a in result['allocations']]==expected
    assert result['material_used']==sum(expected)
    assert result['completed_orders']==sum(a['complete'] for a in result['allocations'])
    assert result['shortage_remaining']==11-sum(expected)

def test_part_specific_stock():
    r=optimize_recovery([order(1,5,part='P'),order(2,5,part='Q')],{'P':10,'Q':0})
    assert {a['id']:a['allocated_quantity'] for a in r['allocations']}=={1:5,2:0}

def test_empty_recovery():
    assert optimize_recovery([],0)['allocations']==[]

def test_vehicle_constraints_and_secondary_objective():
    ships=[{'id':1,'weight_kg':6},{'id':2,'weight_kg':4},{'id':3,'weight_kg':5}]
    vehicles=[{'id':1,'vehicle_number':'A','available':True,'capacity_kg':10},{'id':2,'vehicle_number':'B','available':False,'capacity_kg':100}]
    a=allocate_shipments(ships,vehicles)
    chosen=[s for s in a if s['assigned']]
    assert len(chosen)==2
    assert sum(s['weight_kg'] for s in chosen)==10
    assert {s['vehicle_number'] for s in chosen}=={'A'}
    assert len({s['id'] for s in a})==len(ships)

def test_no_vehicle():
    assert not allocate_shipments([{'id':1,'weight_kg':5}],[])[0]['assigned']

def test_route_stop_coverage_and_roundtrip_distance():
    stops=[{'id':1,'destination':'A','lat':12.98,'lon':77.62},{'id':2,'destination':'B','lat':13.01,'lon':77.64}]
    route=optimize_route(stops)
    assert sorted(s['id'] for s in route['ordered_stops'])==[1,2]
    assert set(route['sequence'])=={'A','B'}
    assert route['total_distance_km']>0
    assert optimize_route([])['total_distance_km']==0
