import os,time
from pathlib import Path
from urllib.request import urlopen
import pytest
from playwright.sync_api import sync_playwright, expect

BASE=os.getenv('TEST_BASE_URL','http://frontend:5173')
REPORTS=Path('/reports')

@pytest.fixture(scope='session',autouse=True)
def wait_for_app():
    for _ in range(120):
        try:
            with urlopen(BASE+'/api/auth/me',timeout=2): pass
        except Exception as e:
            if getattr(e,'code',None)==401: return
        else: return
        time.sleep(2)
    pytest.fail('Test app did not become ready')

@pytest.fixture()
def page(request):
    with sync_playwright() as p:
        browser=p.chromium.launch(args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1440,'height':1000},accept_downloads=True)
        # Tile-server availability is independent of the application tests.
        page.route('**/tile.openstreetmap.org/**',lambda route:route.abort())
        yield page
        REPORTS.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(REPORTS/(request.node.name+'.png')),full_page=True)
        browser.close()

def login(page,admin=False):
    page.goto(BASE+'/login')
    page.get_by_label('Email',exact=True).fill('admin@nexchain.com' if admin else 'planner@nexchain.com')
    page.get_by_label('Password',exact=True).fill('Admin@123' if admin else 'Planner@123')
    page.get_by_role('button',name='Sign in').click()
    expect(page.get_by_role('heading',name='Supply chain control tower')).to_be_visible(timeout=45000)

def test_login_session_and_navigation(page):
    page.goto(BASE+'/dashboard')
    expect(page).to_have_url(BASE+'/login')
    page.get_by_label('Email',exact=True).fill('planner@nexchain.com')
    page.get_by_label('Password',exact=True).fill('WrongPass123')
    page.get_by_role('button',name='Sign in').click()
    expect(page.get_by_role('alert')).to_contain_text('Invalid email or password')
    login(page)
    page.reload()
    expect(page.get_by_role('heading',name='Supply chain control tower')).to_be_visible(timeout=45000)
    cookie=next(c for c in page.context.cookies() if c['name']=='nexchain_session')
    assert cookie['httpOnly']
    page.goto(BASE+'/admin')
    expect(page).to_have_url(BASE+'/dashboard')
    page.goto(BASE+'/operations')
    expect(page.get_by_role('heading',name='Delivery watchlist')).to_be_visible()
    page.get_by_label('Search delivery orders').fill('NO_MATCH_TEST')
    expect(page.get_by_text('No matching orders')).to_be_visible()
    page.get_by_label('Search delivery orders').clear()
    page.locator('.market-table-row').first.click()
    expect(page.get_by_role('dialog')).to_be_visible()
    page.get_by_role('button',name='Open recovery').click()
    expect(page.get_by_role('heading',name='Operational impact')).to_be_visible()
    page.goto(BASE+'/logistics')
    expect(page.get_by_role('heading',name='Vehicles for this run')).to_be_visible(timeout=30000)

def test_csv_preview_validation(page):
    login(page)
    page.goto(BASE+'/operations?view=data')
    expect(page.get_by_role('button',name='Upload and apply')).to_be_disabled()
    page.locator('input[type=file]').set_input_files({'name':'invalid.csv','mimeType':'text/csv','buffer':b'a,b\n1,2\n'})
    expect(page.get_by_text('Fix the CSV before upload')).to_be_visible()
    expect(page.get_by_role('button',name='Upload and apply')).to_be_disabled()
    page.get_by_role('button',name='Remove selected file').click()
    page.get_by_label('Dataset type').select_option('materials')
    page.locator('input[type=file]').set_input_files({'name':'browser-test.csv','mimeType':'text/csv','buffer':b'part_code,name,available_qty,incoming_qty,incoming_date\nBROWSER-PART,Test part,12,0,2030-01-01\n'})
    expect(page.get_by_text('Header check passed')).to_be_visible()
    expect(page.get_by_text('File preview',exact=False)).to_be_visible()
    page.get_by_role('button',name='Upload and apply').click()
    expect(page.get_by_text('Loaded 1 row(s) successfully')).to_be_visible(timeout=30000)

def test_admin_account_detail(page):
    login(page,True)
    page.goto(BASE+'/admin')
    expect(page.get_by_role('heading',name='User directory')).to_be_visible()
    page.get_by_label('Search users').fill('planner@nexchain.com')
    page.locator('.admin-directory-row').first.click()
    expect(page.get_by_role('dialog',name='Account details')).to_be_visible()
    expect(page.get_by_role('dialog')).to_contain_text('planner@nexchain.com')
    page.get_by_role('button',name='Close account details').click()
    expect(page.get_by_role('dialog')).to_have_count(0)

def test_mobile_login_and_layout(page):
    page.set_viewport_size({'width':390,'height':844})
    login(page)
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth+1')
    page.get_by_role('button',name='Open navigation').click()
    expect(page.get_by_role('navigation',name='Primary navigation')).to_be_visible()

def test_recovery_approval_and_dispatch(page):
    login(page)
    data=page.request.get(BASE+'/api/disruptions').json()
    selected=None
    for order in data:
        if order['predicted_delay_days']<=0.25: continue
        impact=page.request.get(BASE+f"/api/disruptions/{order['id']}/impact").json()
        if any(impact['inventory_by_part'].get(o['part_code'],0)>=o['quantity_required'] for o in impact['affected_orders']):
            selected=order['id'];break
    assert selected is not None, 'Seed data should contain an actionable, recoverable order'
    page.goto(BASE+f'/recovery?disruption={selected}')
    expect(page.get_by_role('heading',name='Operational impact')).to_be_visible()
    page.get_by_role('button',name='Prepare plan').click(timeout=30000)
    expect(page.get_by_role('button',name='Adjust',exact=True)).to_be_visible(timeout=45000)
    page.get_by_role('button',name='Adjust',exact=True).click()
    expect(page.get_by_role('dialog',name='Adjust recovery allocation')).to_be_visible()
    page.get_by_role('button',name='Save adjusted plan').click()
    expect(page.get_by_role('dialog',name='Adjust recovery allocation')).to_have_count(0,timeout=30000)
    page.get_by_role('button',name='Approve and release').click()
    expect(page.get_by_text('Recovery approved',exact=True)).to_be_visible(timeout=30000)
    page.get_by_role('button',name='Continue to Logistics').click()
    expect(page.get_by_role('heading',name='Vehicles for this run')).to_be_visible(timeout=30000)
    # Keep the smoke run bounded: select exactly one ready shipment and one available vehicle.
    page.get_by_role('button',name='Clear all',exact=True).click()
    page.locator('.shipment-select-row').first.click()
    for selected_vehicle in page.locator('.vehicle-select-button[aria-pressed=true]').all():
        selected_vehicle.click()
    page.locator('.vehicle-select-button:not([disabled])').first.click()
    page.get_by_role('button',name='Build dispatch plan').click(timeout=30000)
    expect(page.get_by_role('heading',name='Route plan')).to_be_visible(timeout=45000)
    result=page.request.get(BASE+'/api/logistics').json()['latest_dispatch']
    assert result['summary']['shipments_assigned']==1
    assert len(result['routes'])==1
    page.get_by_role('button',name='Open user menu').click()
    page.get_by_role('button',name='Sign out').click()
    expect(page).to_have_url(BASE+'/login')
