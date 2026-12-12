"""Optional Playwright/Chromium fixture smoke tests; no network or actual accounts.
Run: python scripts/browser_smoke.py (install playwright and a Chromium browser first).
"""
import os, sys
from pathlib import Path
from datetime import date
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_templates import fixture_env,fixtures
from sustainability_rules import impact_summary
from booking_rules import SLOTS
PAGES={'/':'index','/login':'auth','/dashboard':'customer_dashboard','/book':'book','/impact':'impact','/sustainability':'sustainability','/privacy_requests':'privacy_requests','/privacy':'legal','/terms':'legal','/reliability':'reliability','/orders':'customer_orders','/admin':'admin','/worker':'worker','/finance':'finance','/ops':'admin_operations','/support_admin':'support_admin'}

def fixture_html(path):
    f=fixtures();f.update(version='1.0.0',mode='login',summary=impact_summary(10,[]),rows=[],partners=[],materials=[],factors=[],jobs=[],start=date(2026,12,1),end=date(2026,12,12),destinations=['recycled','landfill'],diverted=['recycled'],requests=[],errors=[],migrations=[],page='terms' if path=='/terms' else 'privacy')
    f.update(today=date(2027,1,20),shift=None,history=[],attendance_days=0,metrics=dict(completed=0,failed=0,weight=0,declined=0,today_pickups=1,pending=1,underway=0,completed_value=0),totals={k:0 for k in ('online','cash','test','refund','test_refund','unremitted','due','reported','store')},tab='overview',tabs={k:k.title() for k in ['overview','bookings','fleet','workers','areas','slots','pricing','cancellations','refunds','roles','audit','reports','customers']},fleet_counts=[],worker_count=0,refund_count=0)
    if path in ('/','/login','/terms','/privacy'): f['current_user']=None
    elif path in ('/sustainability','/reliability','/admin','/finance','/ops','/support_admin'):
        from admin_rules import PERMISSIONS
        f['current_user'].update(role='admin',admin_role='owner');f['rights']=PERMISSIONS['owner']
    elif path=='/worker':
        f['current_user'].update(role='worker');f['bookings']=[]
    env=fixture_env();env.globals['url_for']=lambda name,**kw: '/static/'+kw['filename'] if name=='static' else {'index':'/','customer_impact':'/impact','privacy_policy':'/privacy'}.get(name,'/'+name)
    html=env.get_template(PAGES[path]+'.html').render(**f)
    # Inline local assets for isolated layout tests in restricted environments.
    import re,base64
    css=(ROOT/'static/css/main.css').read_text()+(ROOT/'static/css/accessibility.css').read_text()+(ROOT/'static/css/refinement.css').read_text()
    logo=base64.b64encode((ROOT/'static/icons/brand-logo.webp').read_bytes()).decode()
    css=css.replace('../icons/brand-logo.webp','data:image/webp;base64,'+logo)
    html=re.sub(r'<link[^>]*>', '',html)
    html=re.sub(r'<script[^>]*src="[^"]+"[^>]*></script>','',html)
    js=(ROOT/'static/js/main.js').read_text()+'\n'+(ROOT/'static/js/portal.js').read_text()
    return html.replace('</head>','<style>'+css+'</style><script>'+js+'</script></head>')

with sync_playwright() as p:
    exe=os.getenv('CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').is_file() else None)
    browser=p.chromium.launch(executable_path=exe,headless=True,args=['--no-sandbox']);ctx=browser.new_context(service_workers='block',reduced_motion='reduce');page=ctx.new_page();page.route('**/*',lambda route:route.abort());errors=[];page.on('pageerror',lambda e:errors.append(str(e)));count=0
    for width in (320,375,768,1024,1440):
        page.set_viewport_size({'width':width,'height':900})
        for path in PAGES:
            page.close();page=ctx.new_page();page.route('**/*',lambda route:route.abort());page.on('pageerror',lambda e:errors.append(str(e)));page.set_viewport_size({'width':width,'height':900})
            page.set_content(fixture_html(path),wait_until='load');page.wait_for_timeout(30)
            overflow=page.evaluate('document.documentElement.scrollWidth-innerWidth');assert overflow<=1,(path,width,overflow,page.evaluate("[...document.querySelectorAll('body *')].map(e=>[e.tagName,e.className,e.getBoundingClientRect().right,e.scrollWidth]).filter(x=>x[2]>innerWidth+1).slice(0,12)"))
            assert page.locator('main').count()==1; assert page.locator('h1').count()==1
            count+=1
        keypage=ctx.new_page();keypage.route('**/*',lambda route:route.abort());keypage.set_viewport_size({'width':width,'height':900});keypage.set_content(fixture_html('/'),wait_until='load');keypage.keyboard.press('Tab');assert keypage.locator('.skip-link').evaluate('(e)=>e===document.activeElement');keypage.keyboard.press('Enter');assert keypage.locator('#main').get_attribute('tabindex')=='-1';keypage.close()
    browser.close();assert not errors,errors
    print(f'PASS: {count} Chromium fixture page/viewport checks and 5 keyboard skip-link focus checks. No uncaught JavaScript errors.')
