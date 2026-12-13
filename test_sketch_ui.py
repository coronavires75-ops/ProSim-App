"""اختبار واجهة الرسمة بالمتصفح: تطابق الأطراف مع getPins + الرحلة الكاملة بردّ جاهز (بدون إنترنت)."""
import json, sys, math
import numpy as np
from playwright.sync_api import sync_playwright
from sketch_import import sanitize, TERMINALS
URL = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:5000/'
ok = []
def chk(n, c, i=''): ok.append(bool(c)); print('PASS' if c else 'FAIL', n, i)
RC = {"title": "RC lowpass", "components": [
    {"id": 1, "type": "V", "name": "V1", "dc": 0, "amp": 5, "freq": 1000, "wave": "sine", "nets": {"+": "IN", "-": "0"}},
    {"id": 2, "type": "R", "name": "R1", "val": "1k", "nets": {"1": "IN", "2": "OUT"}},
    {"id": 3, "type": "C", "name": "C1", "val": "100n", "nets": {"1": "OUT", "2": "0"}}],
    "analysis": {"topology": "مرشح RC تمرير منخفض", "concerns": []}}
BAD = {"title": "ناقصة", "components": [{"id": 1, "type": "V", "dc": 5, "nets": {"+": "A", "-": "0"}}, {"id": 2, "type": "R", "val": None, "nets": {"1": "A", "2": "B"}}]}
PNG = bytes.fromhex('89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082')
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={'width': 1366, 'height': 860}); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)[:150])); pg.on('dialog', lambda d: d.accept())
    pg.goto(URL); pg.wait_for_timeout(1800)
    # 1) كل نوع: عدد الأطراف في getPins = عدد الأطراف في TERMINALS
    counts = pg.evaluate("(types)=>types.map(t=>{ const c={id:1,type:t,x:100,y:100,rot:0,part:'X'}; try{ return [t,getPins(c).length]}catch(e){return [t,-1]} })", list(TERMINALS))
    bad = [(t, n, len(TERMINALS[t])) for t, n in counts if n != len(TERMINALS[t])]
    chk('every TERMINALS entry matches getPins pin count', not bad, bad)
    # 2) الرحلة الكاملة: رد جاهز من السيرفر (route) -> تقرير -> تحميل -> محاكاة
    pg.route('**/api/scan-sketch', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({**sanitize(RC), 'source': 'mock'})))
    pg.evaluate("openSketchImport()"); pg.wait_for_timeout(300); chk('sketch dialog opens', pg.evaluate("!!document.getElementById('sketchModal') && document.getElementById('sketchModal').style.display==='flex'"))
    with pg.expect_file_chooser() as fc: pg.click('#sketchModal button:has-text("اختر")')
    fc.value.set_files({'name': 'a.png', 'mimeType': 'image/png', 'buffer': PNG}); pg.wait_for_timeout(1200)
    txt = pg.inner_text('#sketchModal'); chk('report shows stats and original image', 'قطع: 3' in txt and pg.evaluate("!!document.querySelector('#sketchModal img')"), txt[:80].replace('\n', ' '))
    pg.click('#sketchModal button:has-text("تحميل على اللوحة")'); pg.wait_for_timeout(3000)
    chk('circuit loaded on board (3 parts + grounds)', pg.evaluate("components.filter(c=>c.type!=='GND').length")==3 and pg.evaluate("components.some(c=>c.type==='GND')"))
    chk('imported circuit simulated', pg.evaluate("!!simData"))
    amp = pg.evaluate("(()=>{const n=simData.net; const c=components.find(c=>c.type==='C'); const k=n.getNode(c.id,0); const v=simData.data.voltages[k-1]; const h=v.slice(v.length>>1); return Math.max(...h.map(Math.abs))})()")
    chk('imported RC output amplitude = 4.234 V (theory)', abs(amp - 4.234) < 0.06, round(amp, 3))
    chk('accuracy badge present', pg.evaluate("!!document.getElementById('accBadge') && document.getElementById('accBadge').textContent.length>0"), pg.evaluate("document.getElementById('accBadge').textContent"))
    # 3) أخطاء كهربية: التقرير يمنع التشغيل التلقائي
    pg.evaluate("clearAll()"); pg.evaluate("simData=null")
    pg.unroute('**/api/scan-sketch'); pg.route('**/api/scan-sketch', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(sanitize(BAD))))
    pg.evaluate("openSketchImport()");
    with pg.expect_file_chooser() as fc2: pg.click('#sketchModal button:has-text("اختر")')
    fc2.value.set_files({'name': 'b.png', 'mimeType': 'image/png', 'buffer': PNG}); pg.wait_for_timeout(1000)
    t2 = pg.inner_text('#sketchModal'); chk('errors are listed in red report', 'غير مقروءة' in t2 and 'أخطاء: 1' in t2 or 'أخطاء: 2' in t2, t2[:60].replace('\n', ' '))
    chk('blocking circuit offers manual-fix load (no auto run)', 'بدون تشغيل' in t2)
    pg.click('#sketchModal button:has-text("بدون تشغيل")'); pg.wait_for_timeout(1500)
    chk('blocking circuit loaded but NOT simulated', pg.evaluate("components.length>0") and not pg.evaluate("!!simData"))
    # 4) خطأ API: رسالة صريحة، لا دائرة
    pg.unroute('**/api/scan-sketch'); pg.route('**/api/scan-sketch', lambda r: r.fulfill(status=422, content_type='application/json', body=json.dumps({'success': False, 'error': 'لا يوجد مفتاح Gemini API.', 'code': 'NO_API_KEY'})))
    pg.evaluate("clearAll()"); pg.evaluate("openSketchImport()")
    with pg.expect_file_chooser() as fc3: pg.click('#sketchModal button:has-text("اختر")')
    fc3.value.set_files({'name': 'c.png', 'mimeType': 'image/png', 'buffer': PNG}); pg.wait_for_timeout(900)
    t3 = pg.inner_text('#sketchModal'); chk('API error shown clearly with key field, no circuit created', 'تعذّرت قراءة' in t3 and pg.evaluate("!!document.getElementById('sketchKey')") and pg.evaluate("components.length")==0)
    chk('no page errors', not errs, errs[:2]); b.close()
print(f'{sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)
