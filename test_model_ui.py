from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={'width':1366,'height':860}); errs=[]
    pg.on('pageerror', lambda e: errs.append(str(e)[:150]))
    pg.goto('http://127.0.0.1:5000/'); pg.wait_for_timeout(1500)
    pg.evaluate("""()=>{ components=[{id:1,type:'VCC',part:'V',x:100,y:200,rot:0,val:5},{id:2,type:'R',part:'R1',x:260,y:130,rot:90,val:'1k'},{id:3,type:'D',part:'MYDIODE',x:260,y:260,rot:90},{id:4,type:'GND',part:'GND',x:180,y:340,rot:0}];
      const W=(a,i,b,j)=>({from:{compId:a,pinIdx:i},to:{compId:b,pinIdx:j}}); wires=[W(1,0,2,0),W(2,1,3,0),W(3,1,4,0),W(1,0,1,0)]; probes=[{compId:3,pinIdx:0,label:'Vd',color:'#facc15'}]; nextId=5; tStopVal=0.005; fitCircuit(); runSim(true); }""")
    pg.wait_for_timeout(2500)
    d=lambda: pg.evaluate("(()=>{const n=buildNetlist(); return nodeVoltagesLast[n.getNode(3,0)]})()")
    print('generic model Vd =', round(d(),4), '| badge:', pg.evaluate("document.getElementById('accBadge').textContent"))
    pg.evaluate("selectComponent(components.find(c=>c.id===3))"); pg.wait_for_timeout(300)
    print('panel note:', pg.evaluate("document.getElementById('mdlNote').innerText"))
    pg.fill('#mdlTxt', '.MODEL DX D(IS=1e-12 N=1.2 RS=0.1 CJO=5p)')
    pg.click('#propBody button:has-text("تطبيق")'); pg.wait_for_timeout(3500)
    print('model on comp:', pg.evaluate("components.find(c=>c.id===3).model"))
    print('after .MODEL   Vd =', round(d(),4), '(exact 0.6886) | badge:', pg.evaluate("document.getElementById('accBadge').textContent"))
    print('panel note:', pg.evaluate("document.getElementById('mdlNote').innerText"))
    pg.screenshot(path='/tmp/model_ui.png'); print('errors',errs); b.close()
