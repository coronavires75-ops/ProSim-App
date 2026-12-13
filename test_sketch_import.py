"""اختبارات ميزة تحويل الرسمة: التحقق الكهربي + صحة الدوائر المستوردة رقميًا + المسار الكامل بدون إنترنت (mock).
شغّل السيرفر ثم: python3 test_sketch_import.py"""
import io, json, math, os, sys, tempfile
import numpy as np, requests
from sketch_import import sanitize, TERMINALS
URL = 'http://127.0.0.1:5000'
res = []
def chk(name, cond, info=''):
    res.append(bool(cond)); print('PASS' if cond else 'FAIL', name, info)

def to_netlist(circ):
    """يحاكي buildNetlist في الواجهة: يوحّد الأطراف عبر الأسلاك، وكل GND = عقدة 0"""
    par = {}
    def f(a):
        par.setdefault(a, a)
        while par[a] != a: par[a] = par[par[a]]; a = par[a]
        return a
    npin = lambda c: len(TERMINALS[c['type']])
    for c in circ['components']:
        for i in range(npin(c)): f((c['id'], i))
    for w in circ['wires']: par[f((w['from']['compId'], w['from']['pinIdx']))] = f((w['to']['compId'], w['to']['pinIdx']))
    gr = {f((c['id'], 0)) for c in circ['components'] if c['type'] == 'GND'}
    for g in gr: par[g] = next(iter(gr))
    gnd = f(next(iter(gr))) if gr else None
    ids = {}; nxt = 1; comps = []
    for c in circ['components']:
        if c['type'] == 'GND': continue
        pins = []
        for i in range(npin(c)):
            r = f((c['id'], i))
            if r == gnd: pins.append(0)
            else:
                if r not in ids: ids[r] = nxt; nxt += 1
                pins.append(ids[r])
        d = {k: v for k, v in c.items() if k not in ('x', 'y', 'rot', 'name')}; d['pins'] = pins; comps.append(d)
    return {'num_nodes': nxt - 1, 'components': comps}, ids, f

def run(circ, t=0.02, **kw):
    net, ids, f = to_netlist(circ); net['t_stop'] = t; net.update(kw)
    r = requests.post(URL + '/simulate', json=net).json()
    return r, net

def vnode(r, net, name_to_pin, circ):
    pass

# ---------- 1) RC: القيم الصحيحة تظهر في الخرج ----------
rc = {"components": [
    {"id": 1, "type": "V", "name": "V1", "dc": 0, "amp": 5, "freq": 1000, "wave": "sine", "nets": {"+": "IN", "-": "0"}},
    {"id": 2, "type": "R", "name": "R1", "val": "1k", "nets": {"1": "IN", "2": "OUT"}},
    {"id": 3, "type": "C", "name": "C1", "val": "100n", "nets": {"1": "OUT", "2": "0"}}]}
s = sanitize(rc); chk('RC imports without errors', s['success'] and not s['blocking'], s['issues'])
r, net = run(s); out = [c for c in net['components'] if c['type'] == 'C'][0]['pins'][0]
y = np.array(r['voltages'][out - 1]); chk('RC lowpass amplitude (=4.234 V)', abs(np.abs(y[len(y)//2:]).max() - 4.234) < 0.05, round(float(np.abs(y[len(y)//2:]).max()), 3))
# ---------- 2) أطراف SCR مطابقة للمحرك + alpha لا يُفرض افتراضيًا + الجهد من val ----------
scr = {"components": [
    {"id": 1, "type": "V", "name": "V1", "val": "50", "amp": 50, "freq": 50, "wave": "sine", "nets": {"+": "AC", "-": "0"}},
    {"id": 2, "type": "SCR", "name": "Q1", "part": "BT151", "alpha": 90, "nets": {"G": "0", "K": "OUT", "A": "AC"}},
    {"id": 3, "type": "R", "name": "RL", "val": "20", "nets": {"1": "OUT", "2": "0"}}]}
s = sanitize(scr); sc = [c for c in s['components'] if c['type'] == 'SCR'][0]
chk('SCR keeps type SCR (not converted to TRIAC)', sc['type'] == 'SCR'); chk('SCR alpha taken only from the drawing', sc.get('alpha') == 90)
chk('thyristor terminals follow solver order G,K,A', TERMINALS['SCR'] == ['G', 'K', 'A'] and TERMINALS['TRIAC'] == ['G', 'MT1', 'MT2'])
r, net = run(s, t=0.12); out = [c for c in net['components'] if c['type'] == 'R'][0]['pins'][0]; y = np.array(r['voltages'][out - 1]); t = np.array(r['times'])
th = 50 / (2 * math.pi) * (1 + math.cos(math.pi / 2)) - 0.85 * (math.pi / 2) / (2 * math.pi)
chk('imported SCR half-wave Vavg @90° (theory 7.745 V)', abs(float(y[t >= 0.04].mean()) - th) / th < 0.03, round(float(y[t >= 0.04].mean()), 3))
nov = {"components": [{"id": 1, "type": "SCR", "nets": {"G": "0", "K": "B", "A": "A"}}, {"id": 2, "type": "V", "dc": 10, "nets": {"+": "A", "-": "0"}}, {"id": 3, "type": "R", "val": "10", "nets": {"1": "B", "2": "0"}}]}
chk('SCR without alpha gets NO default alpha', 'alpha' not in [c for c in sanitize(nov)['components'] if c['type'] == 'SCR'][0])
# ---------- 3) MOSFET قناة N تبقى N (كانت تتحوّل لـ P) ----------
mos = {"components": [
    {"id": 1, "type": "V", "dc": 12, "nets": {"+": "VDD", "-": "0"}}, {"id": 2, "type": "V", "dc": 3.5, "nets": {"+": "VG", "-": "0"}},
    {"id": 3, "type": "R", "val": "1k", "nets": {"1": "VDD", "2": "D"}},
    {"id": 4, "type": "M", "name": "M1", "pol": "N", "vth": 2.5, "kp": 0.02, "nets": {"G": "VG", "D": "D", "S": "0"}}]}
s = sanitize(mos); m = [c for c in s['components'] if c['type'] == 'M'][0]; chk("MOSFET pol is 'N' (engine convention)", m['pol'] == 'N', m['pol'])
mos['components'][3].update({'vth': 2.5, 'kp': 0.02}); s = sanitize(mos); [c.update(vth=2.5, kp=0.02) for c in s['components'] if c['type'] == 'M']
r, net = run(s, t=0.002); dpin = [c for c in net['components'] if c['type'] == 'M'][0]['pins'][1]
chk('imported NMOS conducts (drain pulled below Vdd)', r['voltages'][dpin - 1][-1] < 6.0, round(r['voltages'][dpin - 1][-1], 3))
pm = {"components": [{"id": 1, "type": "M", "type_note": "", "pol": "P", "nets": {"G": "a", "D": "b", "S": "c"}}]}; chk("P-channel stays 'P'", [c for c in sanitize(pm)['components'] if c['type'] == 'M'][0]['pol'] == 'P')
# ---------- 4) مضخم BJT: الكسب مقابل gm·Rc ----------
bjt = {"components": [
    {"id": 1, "type": "V", "dc": 12, "nets": {"+": "VCC", "-": "0"}},
    {"id": 2, "type": "R", "val": "47k", "nets": {"1": "VCC", "2": "B"}}, {"id": 3, "type": "R", "val": "10k", "nets": {"1": "B", "2": "0"}},
    {"id": 4, "type": "R", "val": "2.2k", "nets": {"1": "VCC", "2": "C"}}, {"id": 5, "type": "R", "val": "470", "nets": {"1": "E", "2": "0"}},
    {"id": 6, "type": "CELEC", "val": "100u", "nets": {"+": "E", "-": "0"}},
    {"id": 7, "type": "Q", "part": "2N2222", "pol": "NPN", "nets": {"B": "B", "C": "C", "E": "E"}},
    {"id": 8, "type": "V", "dc": 0, "amp": 0.005, "freq": 1000, "wave": "sine", "nets": {"+": "SIG", "-": "0"}}, {"id": 9, "type": "C", "val": "10u", "nets": {"1": "SIG", "2": "B"}}]}
s = sanitize(bjt); chk('BJT amp imports clean', s['success'] and not s['blocking'], s['issues'])
r, net = run(s, t=0.03); cpin = [c for c in net['components'] if c['type'] == 'R' and c['val'] == '2.2k'][0]['pins'][1]; y = np.array(r['voltages'][cpin - 1][len(r['times']) // 2:])
Ic = (12 - y.mean()) / 2200; gm = Ic / 0.02585; ro = 74.03 / Ic; Av = gm * (2200 * ro / (2200 + ro)); got = (y.max() - y.min()) / 2 / 0.005
chk('imported BJT amplifier gain ≈ gm·(Rc∥ro)', abs(got - Av) / Av < 0.10, f'{got:.0f} vs {Av:.0f}')
# ---------- 5) فحوصات ERC ----------
def lv(raw, sub): return any(sub in i['msg'] and i['level'] == 'error' for i in sanitize(raw)['issues'])
chk('ERC: missing GND is an error', lv({"components": [{"id": 1, "type": "V", "dc": 5, "nets": {"+": "A", "-": "B"}}, {"id": 2, "type": "R", "val": "1k", "nets": {"1": "A", "2": "B"}}]}, 'GND'))
chk('ERC: unreadable resistor value is an error', lv({"components": [{"id": 1, "type": "V", "dc": 5, "nets": {"+": "A", "-": "0"}}, {"id": 2, "type": "R", "val": None, "nets": {"1": "A", "2": "0"}}]}, 'المقاومة'))
chk('ERC: unsupported type is reported (not silently dropped)', lv({"components": [{"id": 1, "type": "V", "dc": 5, "nets": {"+": "A", "-": "0"}}, {"id": 2, "type": "UJT", "nets": {}}]}, 'غير مدعوم'))
chk('ERC: shorted voltage source', lv({"components": [{"id": 1, "type": "V", "dc": 5, "nets": {"+": "A", "-": "A"}}, {"id": 2, "type": "R", "val": "1k", "nets": {"1": "A", "2": "0"}}]}, 'قصر'))
chk('ERC: parallel sources with different values', lv({"components": [{"id": 1, "type": "V", "dc": 5, "nets": {"+": "A", "-": "0"}}, {"id": 2, "type": "V", "dc": 12, "nets": {"+": "A", "-": "0"}}, {"id": 3, "type": "R", "val": "1k", "nets": {"1": "A", "2": "0"}}]}, 'متوازيان'))
chk('ERC: floating transistor pin is an error', lv({"components": [{"id": 1, "type": "V", "dc": 5, "nets": {"+": "A", "-": "0"}}, {"id": 2, "type": "Q", "pol": "NPN", "nets": {"B": "A", "C": "A"}}]}, 'عائم'))
chk('ERC: wrong terminal name is an error', lv({"components": [{"id": 1, "type": "V", "dc": 5, "nets": {"+": "A", "-": "0"}}, {"id": 2, "type": "D", "nets": {"X": "A", "K": "0"}}]}, 'غير موجود'))
chk('ERC: V source with unreadable voltage', lv({"components": [{"id": 1, "type": "V", "nets": {"+": "A", "-": "0"}}, {"id": 2, "type": "R", "val": "1k", "nets": {"1": "A", "2": "0"}}]}, 'غير مقروء'))
# legacy wires format: out-of-range pin is NOT silently clamped
leg = {"components": [{"id": 1, "type": "V", "dc": 5}, {"id": 2, "type": "R", "val": "1k"}, {"id": 3, "type": "GND"}], "wires": [{"from": {"compId": 1, "pin": 0}, "to": {"compId": 2, "pin": 5}}]}
chk('legacy wires: out-of-range pin reported, not clamped', any('غير موجود' in i['msg'] for i in sanitize(leg)['issues']))
# ---------- 6) المسار الكامل عبر الـ endpoint (mock بدل النموذج) ----------
import app as A
with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as fh: json.dump(rc, fh); mock = fh.name
os.environ['PROSIM_SKETCH_MOCK'] = mock; cl = A.app.test_client()
resp = cl.post('/api/scan-sketch', data={'image': (io.BytesIO(b'\x89PNG fake'), 'a.png', 'image/png')}, content_type='multipart/form-data'); j = resp.get_json()
chk('endpoint (mock) returns a valid circuit', resp.status_code == 200 and j['success'] and j['stats']['components'] == 3, j.get('stats'))
del os.environ['PROSIM_SKETCH_MOCK']
r2 = cl.post('/api/scan-sketch', data={'image': (io.BytesIO(b'x'), 'a.png', 'image/png')}, content_type='multipart/form-data'); j2 = r2.get_json()
os.environ.pop('GEMINI_API_KEY', None); os.environ.pop('GEMINI_API_KEYS', None)
chk('no API key -> explicit error, NO fabricated circuit', (not j2['success']) and j2.get('code') in ('NO_API_KEY', 'NETWORK', 'BAD_KEY') and 'components' not in j2, j2.get('error'))
r3 = cl.post('/api/scan-sketch', data={'image': (io.BytesIO(b'x'), 'a.gif', 'image/gif')}, content_type='multipart/form-data'); chk('bad image type rejected', r3.get_json().get('code') == 'BAD_IMAGE')
r4 = cl.post('/api/scan-sketch', data={}, content_type='multipart/form-data'); chk('missing image -> 400', r4.status_code == 400)
print(f'{sum(res)}/{len(res)} passed'); sys.exit(0 if all(res) else 1)
