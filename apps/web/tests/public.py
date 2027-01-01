"""Built public website preview with no network auth or purchase."""
import os
from playwright.sync_api import sync_playwright, expect

base=os.getenv('AXORA_WEB_URL','http://127.0.0.1:4173')
routes={'/':'Make the unimagined.','/features':'Creative tools','/pricing':'Plans & credits','/help':'Help','/legal':'Privacy & terms','/login':'Sign in','/signup':'Create account'}
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1440,'height':900})
    errors=[]; requests=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda request:requests.append(request.url) if not request.url.startswith(base+'/') or '/api/v1' in request.url or '/internal/v1' in request.url else None)
    def csp(route):
        if route.request.resource_type=='document':
            result=route.fetch()
            route.fulfill(response=result,headers={**result.headers,'content-security-policy':"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; form-action 'none'"})
        else:route.continue_()
    page.route(base+'/**',csp)
    for width in (1440,390,320):
        page.set_viewport_size({'width':width,'height':900})
        for theme in ('Dark','Light'):
            for path,title in routes.items():
                page.goto(base+path)
                expect(page.locator('main h1')).to_have_text(title)
                page.get_by_role('button',name=theme,exact=True).click()
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(width,theme,path)
                assert page.locator('meta[name=robots]').get_attribute('content')=='noindex,nofollow'
                assert page.locator('img').evaluate_all('(images)=>images.every(i=>!i.complete||i.naturalWidth>0)')
    page.set_viewport_size({'width':1440,'height':900})
    page.goto(base+'/')
    page.get_by_role('button',name='Dark',exact=True).click()
    expect(page.get_by_role('link',name='Start creating')).to_have_attribute('href','/app')
    page.get_by_role('link',name='Explore tools',exact=True).click()
    expect(page.locator('main h1')).to_have_text('Creative tools')
    expect(page.get_by_role('link',name='Explore Video Studio')).to_have_attribute('href','/studio/video')
    page.get_by_role('navigation',name='Public navigation').get_by_role('link',name='Pricing').click()
    expect(page.get_by_role('heading',name='Promotional access')).to_be_visible()
    expect(page.get_by_role('heading',name='Subscription',exact=True)).to_be_visible()
    expect(page.get_by_role('heading',name='Independent credits')).to_be_visible()
    assert not page.locator('main').get_by_text('₹',exact=False).count()
    page.screenshot(path='/tmp/axora-public-pricing.png',full_page=True)
    page.get_by_role('link',name='Open demo billing').click()
    expect(page.get_by_role('heading',name='Billing & credits')).to_be_visible()
    page.goto(base+'/help')
    page.get_by_label('Search help').fill('promotional purchased')
    page.get_by_label('Topic').select_option('Credits & billing')
    expect(page.get_by_role('status')).to_have_text('1 matching answer')
    page.get_by_text('Can I combine promotional and purchased credits?',exact=True).click()
    expect(page.get_by_text('No. Select promotional or paid funding',exact=False)).to_be_visible()
    page.get_by_label('Topic').select_option('Creative studio')
    expect(page.get_by_role('heading',name='No matching answers')).to_be_visible()
    page.get_by_role('button',name='Clear filters').click()
    expect(page.get_by_role('status')).to_have_text('10 matching answers')
    page.goto(base+'/signup')
    expect(page.get_by_label('Email')).to_have_value('demo@axora.invalid')
    assert page.get_by_label('Email').get_attribute('readonly') is not None
    assert page.get_by_label('Password').get_attribute('readonly') is not None
    expect(page.get_by_role('button',name='Review sample registration')).to_be_disabled()
    page.get_by_role('checkbox').check()
    page.get_by_role('button',name='Review sample registration').click()
    expect(page.get_by_role('status')).to_contain_text('No account created')
    expect(page).to_have_url(base+'/signup')
    page.get_by_role('main').get_by_role('link',name='Sign in',exact=True).click()
    expect(page.get_by_role('heading',name='Sign in',exact=True)).to_be_visible()
    page.get_by_role('button',name='Sign in to demo').click()
    expect(page).to_have_url(base+'/app')
    page.get_by_role('button',name='Load demo data').click()
    expect(page.get_by_role('status').filter(has_text='Loaded Demo workspace')).to_be_visible()
    page.get_by_role('button',name='Clear demo session').click()
    page.set_viewport_size({'width':320,'height':900})
    page.goto(base+'/signup')
    page.get_by_role('button',name='Light',exact=True).click()
    page.screenshot(path='/tmp/axora-public-signup-mobile.png',full_page=True)
    page.goto(base+'/not-a-route')
    expect(page.get_by_role('heading',name='Page not found')).to_be_visible()
    page.get_by_role('link',name='Back to home').click()
    expect(page.locator('main h1')).to_have_text('Make the unimagined.')
    assert page.evaluate("Object.keys(localStorage).every(k=>k.toLowerCase().includes('theme')) && sessionStorage.length===0 && document.cookie===''")
    assert not errors,errors
    assert not requests,requests
    print('PASS public: 7 routes × 3 widths × 2 themes, noindex, tool/pricing navigation, help search/filter, readonly demo auth, non-registering consent preview, shared demo sign-in and 404; no API/external calls or sensitive persistence.')
    browser.close()
