"""اختبار واجهة المحرر بالمتصفح (Playwright). شغّل السيرفر ثم: python3 test_ui.py"""
import json, sys
from playwright.sync_api import sync_playwright
URL = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:5000/'
ok = []
def chk(name, cond, info=''):
    ok.append(bool(cond)); print('PASS' if cond else 'FAIL', name, info)
CIRCUIT = """()=>{ components=[
  {id:1,type:'V',part:'AC',x:100,y:200,rot:0,dc:0,amp:5,freq:1000,wave:'sine'},
  {id:2,type:'R',part:'R1',x:260,y:140,rot:0,val:'1k'},
  {id:3,type:'C',part:'C1',x:400,y:200,rot:90,val:'100n'},
  {id:4,type:'GND',part:'GND',x:100,y:320,rot:0}];
  const W=(a,i,b,j)=>({from:{compId:a,pinIdx:i},to:{compId:b,pinIdx:j}});
  wires=[W(1,0,2,0),W(2,1,3,0),W(1,1,4,0),W(3,1,4,0)]; probes=[]; nextId=5; tStopVal=0.01; fitCircuit(); runSim(true); }"""
with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(viewport={'width': 1366, 'height': 860}, accept_downloads=True); pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)[:150])); pg.on('dialog', lambda d: d.accept())
    pg.goto(URL); pg.wait_for_timeout(1800); pg.evaluate(CIRCUIT); pg.wait_for_timeout(2000)
    n = lambda: pg.evaluate("[components.length, wires.length]")
    # --- حفظ ثم فتح
    with pg.expect_download() as dl: pg.keyboard.press('Control+s')
    path = dl.value.path(); saved = json.load(open(path)); chk('Ctrl+S downloads a project file', saved.get('format') == 'prosim-project' and len(saved['components']) == 4, f"{len(saved['components'])} comps")
    pg.evaluate("clearAll()"); chk('board cleared', n() == [0, 0])
    pg.evaluate("(t)=>loadProjectText(t,'x.json')", open(path, encoding='utf-8').read()); pg.wait_for_timeout(1500); chk('open restores circuit', n() == [4, 4], n())
    chk('open re-simulates', pg.evaluate("!!simData"))
    pg.evaluate("loadProjectText('{bad json','bad.json')"); chk('bad file rejected, circuit intact', n() == [4, 4])
    # --- تحديد متعدد + حذف + undo/redo
    pg.keyboard.press('Control+a'); chk('Ctrl+A selects all', len(pg.evaluate("ProEditor.sel()")) == 4)
    pg.keyboard.press('Control+c'); pg.keyboard.press('Control+v'); chk('copy/paste duplicates components+wires', n() == [8, 8], n())
    pg.keyboard.press('Control+z'); chk('undo paste', n() == [4, 4], n()); pg.keyboard.press('Control+y'); chk('redo paste', n() == [8, 8], n())
    pg.keyboard.press('Control+a'); pg.keyboard.press('Delete'); chk('Delete removes selection (+ attached wires)', n() == [0, 0], n())
    pg.keyboard.press('Control+z'); chk('undo delete restores all', n() == [8, 8], n())
    pg.keyboard.press('Control+z'); chk('undo paste again -> original 4', n() == [4, 4], n())
    # --- حذف سلك
    pg.evaluate("deselectAll()"); w = pg.evaluate("(()=>{const s=wires[0]; const c1=components.find(c=>c.id===s.from.compId), c2=components.find(c=>c.id===s.to.compId); const a=getPins(c1)[s.from.pinIdx], b=getPins(c2)[s.to.pinIdx]; const mid={x:(a.x+b.x)/2,y:a.y}; return {sx:mid.x*view.scale+view.x, sy:mid.y*view.scale+view.y}})()")
    box = pg.locator('#board').bounding_box(); pg.mouse.click(box['x'] + w['sx'], box['y'] + w['sy']); pg.wait_for_timeout(200)
    pg.keyboard.press('Delete'); chk('click wire + Delete removes only that wire', n() == [4, 3], n())
    pg.keyboard.press('Control+z'); chk('undo wire delete', n() == [4, 4], n())
    # --- تدوير / zoom بالعجلة
    pg.evaluate("selectComponent(components[1])"); r0 = pg.evaluate("components[1].rot"); pg.keyboard.press('r'); chk('R rotates', pg.evaluate("components[1].rot") == (r0 + 90) % 360)
    s0 = pg.evaluate("view.scale"); pg.mouse.move(box['x'] + 600, box['y'] + 300); pg.mouse.wheel(0, -300); pg.wait_for_timeout(200); chk('wheel zooms in', pg.evaluate("view.scale") > s0)
    # --- حركة قطعة ثم تراجع
    x0 = pg.evaluate("components[1].x"); pg.evaluate("history.length=0"); sc = pg.evaluate("(()=>{const c=components[1]; return {sx:c.x*view.scale+view.x, sy:c.y*view.scale+view.y}})()")
    pg.mouse.move(box['x'] + sc['sx'], box['y'] + sc['sy']); pg.mouse.down(); pg.mouse.move(box['x'] + sc['sx'] + 100, box['y'] + sc['sy'] + 20, steps=6); pg.mouse.up()
    x1 = pg.evaluate("components[1].x"); chk('drag moves component', x1 != x0, f'{x0}->{x1}'); pg.keyboard.press('Control+z'); chk('undo move restores position', pg.evaluate("components[1].x") == x0)
    # --- تصدير SPICE و PNG
    with pg.expect_download() as d2: pg.keyboard.press('Control+e')
    cir = open(d2.value.path(), encoding='utf-8').read(); chk('SPICE export is a valid netlist', '.end' in cir and 'R2 ' in cir and 'C3 ' in cir and 'SIN(' in cir, cir.splitlines()[3][:40])
    with pg.expect_download() as d3: pg.keyboard.press('Control+p')
    chk('PNG export', d3.value.suggested_filename.endswith('.png'))
    # --- قائمة الملف + مساعدة + تشغيل بالمسطرة
    pg.click('#fileMenuBtn'); chk('file menu opens', pg.evaluate("document.getElementById('fileMenu').style.display")=='block'); pg.keyboard.press('Escape'); pg.mouse.click(10, 500)
    pg.keyboard.press('?'); chk('help overlay', pg.evaluate("!!document.getElementById('helpModal')")); pg.keyboard.press('Escape')
    pg.evaluate("simData=null"); pg.keyboard.press(' '); pg.wait_for_timeout(2500); chk('Space runs simulation', pg.evaluate("!!simData"))
    # --- حفظ تلقائي واستعادة
    pg.wait_for_timeout(2500); chk('autosave written', pg.evaluate("!!localStorage.getItem('prosim_autosave_v2')"))
    pg2 = ctx.new_page(); pg2.on('dialog', lambda d: d.accept()); pg2.goto(URL); pg2.wait_for_timeout(2600)
    chk('restore banner appears in a new session', pg2.evaluate("!!document.getElementById('rsYes')"))
    pg2.click('#rsYes'); pg2.wait_for_timeout(1200); chk('restore brings circuit back', pg2.evaluate("components.length")==4)
    # --- سيرفر واقع: رسالة واضحة
    pg.route('**/simulate', lambda r: r.abort()); pg.evaluate("runSim()"); pg.wait_for_timeout(800)
    chk('server-down shows clear message', 'تعذّر الاتصال' in pg.evaluate("document.getElementById('statusPill').innerText"))
    chk('no page errors', not errs, errs[:2]); b.close()
print(f'{sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)
