"""Isolated Chromium interaction tests for v1.0. No live network, accounts or payments."""
import sys,os,re,base64
from pathlib import Path
from decimal import Decimal
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_templates import fixture_env,fixtures
from booking_rules import SLOTS

def page_html(name='book',revision='r0',orders=1):
    f=fixtures();f.update(version='1.0.0',portal_revision=revision)
    f['waste_types']+=[dict(code='organic',name='Wet organic waste',description='Kitchen waste',rate_per_kg=Decimal('15'),handling_note='Keep sealed'),dict(code='ewaste',name='E-waste',description='Small electronics',rate_per_kg=Decimal('90'),handling_note='No hazardous batteries'),dict(code='bulky',name='Bulky waste',description='Household items',rate_per_kg=Decimal('150'),handling_note='Staff review')]
    f['bookings']=f['bookings']*orders
    e=fixture_env();html=e.get_template(name+'.html').render(**f)
    css=''.join((ROOT/'static/css'/name).read_text() for name in ['main.css','accessibility.css','refinement.css']);logo=base64.b64encode((ROOT/'static/icons/brand-logo.webp').read_bytes()).decode();css=css.replace('../icons/brand-logo.webp','data:image/webp;base64,'+logo)
    html=re.sub(r'<link[^>]*>','',html);html=re.sub(r'<script[^>]*src="[^"]+"[^>]*></script>','',html)
    js='\n'.join((ROOT/'static/js'/name).read_text() for name in ['main.js','portal.js'])
    return html.replace('</head>','<style>'+css+'</style><script>'+js+'</script></head>')

with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').is_file() else None),headless=True,args=['--no-sandbox']);ctx=browser.new_context(service_workers='block',reduced_motion='reduce');page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_viewport_size({'width':375,'height':900});page.route('**/*',lambda route:route.abort());page.set_content(page_html(),wait_until='load')
    assert page.locator('#wizard-label').inner_text()=='Step 1 of 3';assert page.locator('#wizard-next').is_disabled();assert not page.locator('[data-step="2"]').is_visible()
    page.locator('label.waste-choice').nth(0).click();page.locator('label.waste-choice').nth(1).click();page.locator('[data-size-kg="10"]').click();assert page.locator('#quote-total').inner_text()=='₹225.00';assert page.locator('#quote-categories').inner_text()=='2';assert page.locator('#quantity-value').input_value()=='10'
    page.locator('#wizard-next').click();assert page.locator('#wizard-label').inner_text()=='Step 2 of 3';page.locator('[name="gate_access"]').fill('Gate A');page.locator('#wizard-next').click();assert page.locator('#wizard-label').inner_text()=='Step 3 of 3';assert page.locator('#submit-booking').is_visible();page.locator('#recurrence').select_option('weekly');page.locator('#occurrences').fill('3');assert page.locator('#quote-series').inner_text()=='₹675.00';page.locator('#wizard-back').click();assert page.locator('[name="gate_access"]').input_value()=='Gate A';page.locator('#wizard-back').click();assert page.locator('input[name="waste_types"]:checked').count()==2
    page.locator('label.waste-choice').nth(2).click();assert page.locator('#wizard-next').is_disabled();page.locator('#service-type').select_option('special');assert not page.locator('#wizard-next').is_disabled()
    page.evaluate("window.dispatchEvent(new Event('appinstalled'))");assert all(page.locator('[data-install]').nth(i).is_hidden() for i in range(page.locator('[data-install]').count()));page.evaluate("window.dispatchEvent(new Event('beforeinstallprompt',{cancelable:true}))");assert any(page.locator('[data-install]').nth(i).is_visible() for i in range(page.locator('[data-install]').count()))
    assert not errors,errors
    print('PASS: mobile multi-category selection, preset pricing, special-service validation, 3-step navigation, recurring estimate, retained input, install event visibility.')
    page.close();page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.set_viewport_size({'width':1280,'height':900})
    import json
    def mock_page(name,path,orders=1):
        html=page_html(name,'r0',orders).replace('data-live-path=""','data-live-path="'+path+'"')
        replacement=page_html(name,'r1',orders+1)
        fake="<script>window.mockRevision='r0';window.mockNext="+json.dumps(replacement).replace('</','<\\/')+";window.fetch=async function(url){if(String(url).includes('portal-revision'))return {ok:true,redirected:false,json:async()=>({revision:window.mockRevision})};return {ok:true,redirected:false,text:async()=>window.mockNext};};</script>"
        return html.replace('<head>','<head>'+fake,1)
    page.set_content(mock_page('customer_dashboard','/dashboard'),wait_until='load');page.wait_for_timeout(250);page.evaluate("window.mockRevision='r1'");page.wait_for_function("document.querySelector('.stats strong').textContent.trim()==='2'",timeout=6000);assert not errors,errors
    page.close();page=ctx.new_page();page.set_content(mock_page('customer_orders','/account/orders'),wait_until='load');page.locator('input[name="q"]').fill('unsaved test');page.evaluate("window.mockRevision='r1'");page.wait_for_function("document.querySelector('.live-indicator').textContent.includes('Updates available')",timeout=6000);assert page.locator('input[name="q"]').input_value()=='unsaved test';assert page.locator('.booking-card').count()==1
    print('PASS: isolated mocked one-second revision polling refreshes dashboard and protects unsaved filter input.')
    browser.close()
