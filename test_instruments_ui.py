from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={'width':1366,'height':860}); errs=[]
    pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
    pg.on('console', lambda m: errs.append('C:'+m.text[:160]) if m.type=='error' else None)
    pg.goto('http://127.0.0.1:5000/'); pg.wait_for_timeout(1500)
    pg.evaluate("""()=>{ components=[
      {id:1,type:'V',part:'AC',x:100,y:220,rot:0,dc:0,amp:5,freq:1000,wave:'sine'},
      {id:2,type:'R',part:'R1',x:260,y:160,rot:0,val:'1k'},
      {id:3,type:'C',part:'C1',x:400,y:220,rot:90,val:'100n'},
      {id:4,type:'GND',part:'GND',x:100,y:340,rot:0},
      {id:5,type:'VMETER',part:'VOLTMETER',x:540,y:220,rot:90},
      {id:6,type:'OSC',part:'OSCILLOSCOPE',x:300,y:300,rot:0}];
      const W=(a,i,b,j)=>({from:{compId:a,pinIdx:i},to:{compId:b,pinIdx:j}});
      wires=[W(1,0,2,0),W(2,1,3,0),W(1,1,4,0),W(3,1,4,0),W(3,0,5,0),W(5,1,4,0),W(1,0,6,0),W(3,0,6,1)];
      probes=[]; nextId=7; tStopVal=0.01; fitCircuit(); runSim(); }""")
    pg.wait_for_timeout(2500)
    print('meter:', pg.evaluate("meterText(components.find(c=>c.type==='VMETER'))"), '(theory ~2.99 V)')
    pg.dblclick('#board', position={'x':0,'y':0}) if False else None
    pg.evaluate("openScope()"); pg.wait_for_timeout(3000)
    print('scope srcs:', pg.evaluate("ProScope.S.ch.map(c=>c.src+'/'+c.coup).join(' ')"))
    pg.click('#psPlay'); pg.wait_for_timeout(1200)
    t1=pg.evaluate("window.__playT"); pg.wait_for_timeout(800); t2=pg.evaluate("window.__playT")
    print('playback advancing:', t1, '->', t2)
    pg.screenshot(path='/tmp/inst_play.png')
    pg.click('#psPause'); pg.wait_for_timeout(300); a=pg.evaluate("window.__playT"); pg.wait_for_timeout(500); print('paused steady:', a==pg.evaluate("window.__playT"))
    pg.click('#psStop'); pg.wait_for_timeout(300); print('stopped playT:', pg.evaluate("window.__playT"))
    print('errors:',errs); b.close()
