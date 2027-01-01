"""Cold-route JS payload measurement. Run against built Vite preview, no live APIs.

Set AXORA_PERF_BASELINE=1 to measure the pre-optimization build without new budgets.
Reports locally requested JS bytes and reproducible gzip estimates, not network
latency, LCP, or real-user performance scores.
"""
import gzip,json,os
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect

BASE=os.getenv('AXORA_WEB_URL','http://127.0.0.1:4173')
DIST=Path(os.getenv('AXORA_DIST','dist'))
BASELINE=os.getenv('AXORA_PERF_BASELINE')=='1'
scenarios=[
    ('landing','/',lambda p:expect(p.get_by_role('heading',name='Make the unimagined.')).to_be_visible()),
    ('workspace_idle','/app',lambda p:expect(p.get_by_role('button',name='Load demo data')).to_be_visible()),
    ('workspace_loaded','/app',lambda p:(p.get_by_role('button',name='Load demo data').click(),expect(p.get_by_text('Sample paid credits')).to_be_visible())),
    ('image_studio','/studio/image',lambda p:expect(p.get_by_label('Prompt',exact=True)).to_be_visible()),
    ('billing','/billing',lambda p:expect(p.get_by_role('heading',name='Demo Starter',exact=True)).to_be_visible()),
    ('admin','/admin',lambda p:expect(p.get_by_text('Fixture jobs',exact=True)).to_be_visible()),
]
results={}
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
    for name,route,ready in scenarios:
        context=browser.new_context(viewport={'width':1440,'height':900},service_workers='block')
        page=context.new_page()
        paths=set(); errors=[]; external=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        def response(r):
            path=urlparse(r.url).path
            if r.url.startswith(BASE+'/') and path.startswith('/assets/') and path.endswith('.js'):
                assert r.ok,r.url
                paths.add(path.lstrip('/'))
        page.on('response',response)
        page.on('request',lambda r:external.append(r.url) if not r.url.startswith(BASE+'/') or '/api/v1' in r.url or '/internal/v1' in r.url else None)
        page.goto(BASE+route)
        ready(page)
        page.wait_for_load_state('networkidle')
        assert not errors,errors
        assert not external,external
        data=[(path,(DIST/path).read_bytes()) for path in sorted(paths)]
        result={'js_bytes':sum(len(b) for _,b in data),'gzip_bytes':sum(len(gzip.compress(b,mtime=0)) for _,b in data),'chunks':[Path(path).name for path,_ in data]}
        results[name]=result
        print(name,json.dumps(result),flush=True)
        context.close()
    browser.close()
if not BASELINE:
    # Guardrails: public/idle workspace must never load a validator or fixture module.
    for name in ('landing','workspace_idle'):
        assert not any('validators-' in c or 'workspace-session' in c or 'AdminPage' in c or c.startswith('client-') for c in results[name]['chunks']),results[name]
        assert results[name]['js_bytes']<320000,results[name]
    for name in ('workspace_loaded','image_studio','billing'):
        assert not any('validators-admin-' in c for c in results[name]['chunks']),results[name]
        assert results[name]['js_bytes']<800000,results[name]
    for name in ('workspace_loaded','image_studio'):
        assert not any('validators-billing-' in c for c in results[name]['chunks']),results[name]
    assert results['admin']['js_bytes']<800000,results['admin']
    assert max(f.stat().st_size for f in (DIST/'assets').glob('*.js'))<500000,'Oversized emitted JS chunk'
    print('PASS cold-route JS budgets, no admin-only validators in customer flows, no eager validators on public/idle workspace.')
out=os.getenv('AXORA_PERF_REPORT')
if out:
    Path(out).write_text(json.dumps(results,indent=2))
