"""Media lifecycle browser preview. All grants and assets are synthetic."""
import os
from playwright.sync_api import sync_playwright,expect

base=os.getenv('AXORA_WEB_URL','http://127.0.0.1:4173')
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
    errors=[];calls=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:calls.append(r.url) if not r.url.startswith(base+'/') or '/api/v1' in r.url or '/internal/v1' in r.url else None)
    def csp(route):
        if route.request.resource_type=='document':
            result=route.fetch()
            route.fulfill(response=result,headers={**result.headers,'content-security-policy':"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'"})
        else:route.continue_()
    page.route(base+'/**',csp)
    page.goto(base+'/library')
    expect(page.get_by_role('heading',name='Demo storage')).to_be_visible()
    page.get_by_label('Or select metadata from a local file').set_input_files({'name':'invalid.pdf','mimeType':'application/pdf','buffer':b'fixture'})
    expect(page.get_by_role('alert').filter(has_text='Unsupported file metadata')).to_be_visible()
    expect(page.get_by_role('button',name='Start mock upload')).to_be_disabled()
    page.get_by_role('button',name='Use sample image').click()
    page.get_by_role('button',name='Start mock upload').click()
    expect(page.get_by_text('0 B used · 60,000 B reserved',exact=False)).to_be_visible()
    expect(page.get_by_role('progressbar',name='Mock transfer progress')).to_be_visible()
    expect(page.get_by_text('Temporary reference preview ready.')).to_be_visible(timeout=10000)
    expect(page.get_by_text('60,000 B used · 0 B reserved',exact=False)).to_be_visible()
    ref_link=page.get_by_role('link',name='Use uploaded reference preview')
    asset_id=ref_link.get_attribute('href').split('source=')[1]
    card=page.locator('article.media-card').filter(has_text=asset_id)
    expect(card).to_be_visible()
    expect(card.locator('.media-retention')).to_contain_text('remaining')
    with page.expect_download() as download:
        card.get_by_role('button',name='Download sample image').click()
    assert download.value.suggested_filename=='axora-illustrative-image.webp'
    expect(card.get_by_text('Illustration download requested.',exact=False)).to_be_visible()
    page.screenshot(path='/tmp/axora-media-desktop.png',full_page=True)
    ref_link.click()
    expect(page.get_by_label('Source image')).to_have_value(asset_id)
    page.get_by_label('Prompt',exact=True).fill('Demo reference composition')
    page.get_by_role('button',name='Get credit quote').click()
    page.get_by_role('button',name='Generate mock image').click()
    expect(page.get_by_text('Mock job is running.',exact=False)).to_be_visible()
    page.get_by_role('navigation').get_by_role('link',name='Media library',exact=True).click()
    page.get_by_label('Collection').select_option('ALL')
    card=page.locator('article.media-card').filter(has_text=asset_id)
    card.get_by_role('button',name='Delete media',exact=True).click()
    card.get_by_role('button',name='Confirm delete media').click()
    expect(page.get_by_role('alert').filter(has_text='protected by an active job')).to_be_visible()
    card.get_by_role('button',name='Keep media').click()
    page.wait_for_timeout(9000)
    page.get_by_role('button',name='Refresh',exact=True).click()
    expect(card.locator('.media-retention')).to_contain_text('remaining')
    card.get_by_role('button',name='Delete media',exact=True).click()
    card.get_by_role('button',name='Confirm delete media').click()
    expect(page.get_by_role('status').filter(has_text='Deletion requested')).to_be_visible()
    expect(page.get_by_role('status').filter(has_text='Demo cleanup complete')).to_be_visible(timeout=10000)
    expect(card).to_have_count(0)
    expect(page.get_by_text('60,000 B used · 0 B reserved',exact=False)).to_be_visible()
    page.get_by_role('button',name='Use sample video').click()
    page.get_by_label('Save to library after preview validation').check()
    page.get_by_role('button',name='Start mock upload').click()
    expect(page.get_by_text('Saved reference preview ready.')).to_be_visible(timeout=10000)
    video_id=page.get_by_role('link',name='Use uploaded reference preview').get_attribute('href').split('source=')[1]
    video_card=page.locator('article.media-card').filter(has_text=video_id)
    expect(video_card.locator('.media-retention')).to_contain_text('remaining')
    with page.expect_download() as download:
        video_card.get_by_role('button',name='Download sample storyboard').click()
    assert download.value.suggested_filename=='axora-illustrative-storyboard.webp'
    page.get_by_label('Or select metadata from a local file').set_input_files({'name':'large.webp','mimeType':'image/webp','buffer':b'x'*1000000})
    expect(page.get_by_role('alert').filter(has_text='Not enough demo storage')).to_be_visible()
    expect(page.get_by_role('button',name='Start mock upload')).to_be_disabled()
    for width in (390,320):
        page.set_viewport_size({'width':width,'height':900})
        for theme in ('Dark','Light'):
            page.get_by_role('button',name=theme,exact=True).click()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(width,theme)
    page.screenshot(path='/tmp/axora-media-mobile.png',full_page=True)
    page.set_viewport_size({'width':1440,'height':900})
    page.get_by_role('navigation').get_by_role('link',name='History',exact=True).click()
    expect(page.get_by_role('heading',name='COMPLETED',exact=True)).to_be_visible()
    assert not errors,errors
    assert not calls,calls
    assert page.evaluate("Object.keys(localStorage).every(k=>k.toLowerCase().includes('theme')) && sessionStorage.length===0 && document.cookie===''")
    print('PASS media: invalid metadata, grant reservation, synthetic progress/quarantine/activation, temporary reference, local sample downloads, source reuse, active job protection, asynchronous cleanup, saved video metadata, shared quota rejection, history, dark/light mobile reflow; no real transfer or sensitive persistence.')
    browser.close()
