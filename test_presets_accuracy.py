from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(); pg.goto('http://127.0.0.1:5000/'); pg.wait_for_timeout(1500)
    n=pg.eval_on_selector_all('#demoSelect option','e=>e.length'); warn=[]; errs=[]; tot=0
    pg.on('pageerror', lambda e: errs.append(str(e)[:120]))
    for i in range(1,n):
        pg.evaluate("simData=null"); pg.select_option('#demoSelect', index=i)
        for _ in range(100):
            pg.wait_for_timeout(250)
            if pg.evaluate("!!simData"): break
        a=pg.evaluate("simData&&simData.data.accuracy"); tot+=1
        nm=pg.evaluate("(i)=>document.querySelector('#demoSelect').options[i].text.trim().slice(0,40)",i)
        if not a: warn.append((i,nm,'no-data'))
        elif (not a['converged']) or a['warnings']: warn.append((i,nm,a['warnings'],a['step_error_pct']))
    print('checked',tot,'| with warnings:',len(warn))
    for w in warn: print(' ',w)
    print('page errors:',errs); b.close()
