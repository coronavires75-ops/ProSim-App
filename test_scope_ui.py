import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={'width':1366,'height':860}); errs=[]
    pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
    pg.on('console', lambda m: errs.append('C:'+m.text[:160]) if m.type=='error' else None)
    pg.goto('http://127.0.0.1:5000/'); pg.wait_for_timeout(1500)
    idx=pg.evaluate("()=>Array.from(document.querySelector('#demoSelect').options).findIndex(o=>o.text.trim().startsWith('03.'))")
    pg.select_option('#demoSelect', index=idx); pg.wait_for_timeout(2500)
    pg.evaluate("openScope()"); pg.wait_for_timeout(3000)
    for m in ['xy','logic','fft','bode','motor','time']:
        pg.click(f'#proScope [data-mode="{m}"]'); pg.wait_for_timeout(2200)
        r=pg.evaluate("({mode:ProScope.S.mode, foot:document.getElementById('psFoot').textContent.slice(0,90)})")
        print(m, r)
        if m in ('fft','bode','xy'): pg.screenshot(path=f'/tmp/m_{m}.png')
    # interactions
    pg.click('#proScope [data-act="cur"]'); pg.wait_for_timeout(200)
    pg.select_option('#psMath','A-B'); pg.wait_for_timeout(300)
    # drag volts/div knob of A upward
    k=pg.locator('#proScope [data-knob="vd:0"]'); bb=k.bounding_box()
    pg.mouse.move(bb['x']+23,bb['y']+23); pg.mouse.down(); pg.mouse.move(bb['x']+23,bb['y']-40,steps=5); pg.mouse.up()
    pg.wait_for_timeout(300)
    print('vdiv A after drag:', pg.evaluate("ProScope.S.ch[0].vdiv"))
    pg.click('#proScope [data-act="auto"]'); pg.wait_for_timeout(2500)
    # live tune alpha
    pg.evaluate("document.getElementById('psLs').value=120; document.getElementById('psLs').dispatchEvent(new Event('input'))"); pg.wait_for_timeout(2500)
    print('live:', pg.evaluate("document.getElementById('psLv').textContent"), 'alpha now', pg.evaluate("components.filter(c=>c.alpha!==undefined).map(c=>c.alpha)"))
    pg.screenshot(path='/tmp/m_final.png'); print('errors:',errs); b.close()
