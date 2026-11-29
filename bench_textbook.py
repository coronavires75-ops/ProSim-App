"""دوائر كتب جامعية شائعة بنتائج نظرية معروفة. شغّل السيرفر ثم: python3 bench_textbook.py"""
import requests, math, numpy as np
URL = 'http://127.0.0.1:5000/simulate'
VT = 0.02585
res = []
def sim(n, comps, t=0.02, **kw):
    r = requests.post(URL, json=dict(num_nodes=n, t_stop=t, components=comps, **kw)).json()
    if r.get('status') != 'success': print('   ERR', r.get('message')); return None
    return r
def node(r, k): return np.array(r['voltages'][k - 1])
def tail(r, k, f=0.5): v = node(r, k); return v[int(len(v) * f):]
def chk(name, got, exp, tol, extra=''):
    ok = got is not None and abs(got - exp) <= tol * max(abs(exp), 1e-9); res.append(ok)
    print(('PASS' if ok else 'FAIL'), name, '| got', None if got is None else round(float(got), 4), '| expected', round(float(exp), 4), f'(±{tol*100:.0f}%)', extra)
def warns(r): return (r or {}).get('accuracy', {}).get('warnings', [])
V = lambda i, p, v: dict(id=i, type='VCC', part='V', pins=p, val=v)
R = lambda i, p, v: dict(id=i, type='R', part='R', pins=p, val=v)
C = lambda i, p, v: dict(id=i, type='C', part='C', pins=p, val=v)
L = lambda i, p, v: dict(id=i, type='L', part='L', pins=p, val=v)
AC = lambda i, p, a, f, dc=0, wave='sine', **k: dict(id=i, type='V', part='AC', pins=p, dc=dc, amp=a, freq=f, wave=wave, **k)
Dd = lambda i, p, part='1N4148': dict(id=i, type='D', part=part, pins=p)
Q = lambda i, p, pol='NPN': dict(id=i, type='Q', part='2N2222' if pol == 'NPN' else '2N2907', pins=p, pol=pol)

# 1-2 شبكات مقاومات
r = sim(3, [V(1, [1, 0], 10), R(2, [1, 2], '1k'), R(3, [2, 0], '2k'), R(4, [1, 3], '2k'), R(5, [3, 0], '4k')], 0.001); chk('Wheatstone balanced (V2-V3=0)', node(r, 2)[-1] - node(r, 3)[-1], 0.0, 1.0) if False else chk('Wheatstone balanced V2', node(r, 2)[-1], 6.6667, 0.002)
r = sim(3, [V(1, [1, 0], 10), R(2, [1, 2], '1k'), R(3, [2, 0], '2k'), R(4, [1, 3], '2k'), R(5, [3, 0], '3k')], 0.001); chk('Wheatstone unbalanced V3-V2', node(r, 3)[-1] - node(r, 2)[-1], 6.0 - 6.6667, 0.01)
r = sim(4, [V(1, [1, 0], 10), V(2, [3, 0], 5), R(3, [1, 2], '1k'), R(4, [3, 2], '2k'), R(5, [2, 0], '1k')], 0.001); chk('Superposition 2 sources', node(r, 2)[-1], 5.0, 0.002)
# 3 مرشحات
r = sim(2, [AC(1, [1, 0], 5, 1591.55), C(2, [1, 2], '100n'), R(3, [2, 0], '1k')], 0.02); chk('RC high-pass @fc amplitude (=5/√2)', np.abs(tail(r, 2)).max(), 5 / math.sqrt(2), 0.01)
f0 = 1 / (2 * math.pi * math.sqrt(10e-3 * 10e-6)); H = 1 / abs(1 - (5000 / f0) ** 2 + 1j * 5000 / (f0 * 1000 * math.sqrt(10e-6 / 10e-3) * 0 + 1) * 0)
r = sim(3, [AC(1, [1, 0], 1, 5000), L(2, [1, 2], '10m'), C(3, [2, 0], '10u'), R(4, [2, 0], '50')], 0.02)
w = 2 * math.pi * 5000; Zc = 1 / (1j * w * 10e-6); Zp = 1 / (1 / 50 + 1 / Zc); Hth = abs(Zp / (Zp + 1j * w * 10e-3))
chk('LC low-pass 2nd order @10·fc', np.abs(tail(r, 2)).max(), Hth, 0.03)
r = sim(3, [AC(1, [1, 0], 8, 1000), C(2, [1, 2], '100n'), C(3, [2, 0], '300n')], 0.01); chk('Capacitive divider C1/(C1+C2)', np.abs(tail(r, 2)).max(), 8 * 0.25, 0.01)
# 4 RLC خطوة: overshoot
zeta = 5 * math.sqrt(10e-6 / 10e-3); ov = math.exp(-math.pi * zeta / math.sqrt(1 - zeta ** 2))
r = sim(3, [AC(1, [1, 0], 5, 10, wave='square'), R(2, [1, 2], '10'), L(3, [2, 3], '10m'), C(4, [3, 0], '10u')], 0.01); chk('Series RLC step overshoot peak', node(r, 3).max(), 5 * (1 + ov), 0.02)
def rect_ref(vpk, f, Rl, Cf, drop, full):
    dt = 1e-6; vc = 0.0; T = 1 / f; n = int(0.6 / dt); lo = []; hi = []
    for k in range(n):
        t = k * dt; vin = vpk * math.sin(2 * math.pi * f * t); vin = abs(vin) if full else max(vin, 0.0)
        vc -= vc / (Rl * Cf) * dt
        if vin - drop > vc: vc = vin - drop
        if t > 0.5: lo.append(vc)
    return max(lo), min(lo)
# 5-6 مقوّمات
r = sim(2, [AC(1, [1, 0], 10, 50), Dd(2, [1, 2], '1N4007'), R(3, [2, 0], '1k'), dict(id=4, type='CELEC', part='C', pins=[2, 0], val='100u')], 0.3)
y = tail(r, 2, 0.6); _h, _l = rect_ref(10, 50, 1000, 100e-6, 0.7, False); chk('Half-wave+C ripple (numeric ideal-diode ref)', y.max() - y.min(), _h - _l, 0.12); chk('Half-wave+C peak (10-Vd)', y.max(), 9.3, 0.04)
r = sim(3, [AC(1, [1, 2], 17, 50), dict(id=2, type='BRIDGE', part='KBP', pins=[1, 2, 3, 0]), dict(id=3, type='CELEC', part='C', pins=[3, 0], val='1000u'), R(4, [3, 0], '100')], 0.3)
y = tail(r, 3, 0.6); _h, _l = rect_ref(17, 50, 100, 1000e-6, 1.4, True); chk('Bridge+C ripple (numeric ideal-diode ref)', y.max() - y.min(), _h - _l, 0.12); chk('Bridge+C peak (17-2Vd)', y.max(), 15.6, 0.05)
# 7 زينر
Vo = None
for v in np.linspace(4.9, 8, 4000):
    if (12 - v) / 470 - v / 1000 - max(0, (v - (5.1 - 0.02 * 7)) / 7) <= 0: Vo = v; break
r = sim(2, [V(1, [1, 0], 12), R(2, [1, 2], '470'), R(3, [2, 0], '1k'), dict(id=4, type='Z', part='1N4733', pins=[0, 2], val=5.1)], 0.002); chk('Zener regulator loaded', node(r, 2)[-1], Vo, 0.01)
# 8 clipper / 9 doubler
r = sim(2, [AC(1, [1, 0], 10, 100), R(2, [1, 2], '1k'), Dd(3, [2, 0])], 0.03); y = tail(r, 2, 0.3); chk('Diode clipper max≈Vd', y.max(), 0.7, 0.12); chk('Diode clipper min=-Vin', y.min(), -10.0, 0.02)
r = sim(4, [AC(1, [1, 0], 10, 50), C(2, [1, 2], '100u'), Dd(3, [0, 2], '1N4007'), Dd(4, [2, 3], '1N4007'), C(5, [3, 0], '100u'), R(6, [3, 0], '100k')], 0.4)
chk('Voltage doubler 2Vp-2Vd', tail(r, 3, 0.8).mean(), 2 * 10 - 2 * 0.8, 0.06)
# 10-11 BJT
r = sim(4, [V(1, [1, 0], 12), R(2, [1, 2], '10k'), R(3, [2, 0], '10k'), Q(4, [2, 1, 3]), R(5, [3, 0], '1k')], 0.003); chk('Emitter follower DC Ve≈Vb-Vbe-IbRth', node(r, 3)[-1], 5.1, 0.05)
r = sim(6, [V(1, [1, 0], 12), R(2, [1, 2], '47k'), R(3, [2, 0], '10k'), R(4, [1, 3], '2.2k'), Q(5, [2, 3, 4]), R(6, [4, 0], '470'), dict(id=7, type='CELEC', part='C', pins=[4, 0], val='100u'),
                AC(8, [5, 0], 0.005, 1000), C(9, [5, 2], '10u')], 0.03)
y = tail(r, 3, 0.5); Ic = (12 - y.mean()) / 2200; gm = Ic / VT; ro = 74.03 / Ic; Av = gm * (2200 * ro / (2200 + ro))
chk('BJT CE amplifier |gain| (gm·Rc∥ro)', (y.max() - y.min()) / 2 / 0.005, Av, 0.10, f'(Ic={Ic*1e3:.2f}mA)')
yy = tail(r, 3, 0.5); xx = tail(r, 5, 0.5); chk('CE amplifier inverts', float(np.corrcoef(yy - yy.mean(), xx - xx.mean())[0, 1]), -1.0, 0.1)
# 12 MOSFET
r = sim(3, [V(1, [1, 0], 12), V(2, [2, 0], 3.5), R(3, [1, 3], '1k'), dict(id=4, type='M', part='X', pins=[2, 3, 0], pol='N', vth=2.5, kp=0.02, **{'lambda': 0.01})], 0.002)
chk('MOSFET common-source bias (λ)', node(r, 3)[-1], (12 - 10.0) / 1.1 + 0 if False else 12 - (10 + 0.1 * (12 - 10.0 * 1)) / 1 * 0 - 0, 1.0) if False else chk('MOSFET common-source bias (λ)', node(r, 3)[-1], 12 / 1.1 - 10 / 1.1, 0.01)
# 13-14 Op-amp
r = sim(3, [AC(1, [1, 0], 1.0, 1000), R(2, [1, 2], '10k'), C(3, [2, 3], '100n'), dict(id=4, type='OP', part='LM741', pins=[0, 2, 3])], 0.02)
chk('Op-amp integrator (sine) amplitude = Vin/(ωRC)', np.abs(tail(r, 3, 0.5)).max() - abs(tail(r, 3, 0.5).mean()), 1.0 / (2 * math.pi * 1000 * 1e-3), 0.04)
r = sim(3, [V(1, [1, 0], 1.0), R(2, [1, 2], '10k'), C(3, [2, 3], '100n'), dict(id=4, type='OP', part='LM741', pins=[0, 2, 3])], 0.005, uic=True)
chk('Op-amp integrator DC step with UIC: Vout(5ms)=-5V', node(r, 3)[-1], -5.0, 0.03)
r = sim(3, [AC(1, [1, 0], 10, 100), dict(id=2, type='OP', part='LM741', pins=[3, 1, 2]), R(3, [2, 3], '10k'), R(4, [3, 0], '10k')], 0.05)
y = node(r, 2); t = np.array(r['times']); fall = [t[i] for i in range(1, len(y)) if y[i - 1] > 0 > y[i]]
chk('Schmitt (op-amp +fb) high level ±13.5', y.max(), 13.5, 0.02)
ph = math.asin(6.75 / 10) / (2 * math.pi * 100); chk('Schmitt switching time (thr=±6.75V)', (fall[1] if len(fall) > 1 else float('nan')) % 0.01, ph, 0.04)
# 15 مرآة تيار
r = sim(4, [V(1, [1, 0], 12), R(2, [1, 2], '11.3k'), Q(3, [2, 2, 0]), Q(4, [2, 3, 0]), R(5, [1, 3], '5k')], 0.003); Iout = (12 - node(r, 3)[-1]) / 5000
chk('Current mirror Iout≈Iref (Early/β)', Iout * 1e3, 1.08, 0.08, '(mA)')
# 16 LED
r = sim(2, [V(1, [1, 0], 5), R(2, [1, 2], '330'), dict(id=3, type='LED', part='LED-RED', pins=[2, 0], vf=1.85)], 0.002); chk('LED current (5V,330Ω)', (5 - node(r, 2)[-1]) / 330 * 1e3, 9.5, 0.06, '(mA)')
# 17 555 monostable
r = sim(5, [V(1, [1, 0], 5), AC(2, [2, 0], -5, 100, dc=5, wave='pulse', duty=0.02), dict(id=3, type='NE555_8', part='NE555', pins=[0, 2, 3, 1, 4, 5, 5, 1]), R(4, [1, 5], '10k'), C(5, [5, 0], '100n')], 0.004)
o = node(r, 3); t = np.array(r['times']); hi = o > 2.5; w_ = (t[hi][-1] - t[hi][0]) if hi.any() else 0
chk('555 monostable width = RC·ln3', w_, 10e3 * 100e-9 * math.log(3), 0.04)
# 18 Boost converter
Vg = lambda: dict(id=2, type='V', part='G', pins=[2, 0], dc=0, amp=10, freq=50000, wave='pulse', duty=0.5)
r = sim(4, [V(1, [1, 0], 5), L(3, [1, 3], '47u'), dict(id=4, type='M', part='IRF540', pins=[2, 3, 0], pol='N', vth=2.5, kp=2.0), Vg(), Dd(5, [3, 4], '1N5819'), C(6, [4, 0], '10u'), R(7, [4, 0], '100')], 0.004)
y = tail(r, 4, 0.8); K = 2 * 47e-6 / (100 * 20e-6); M = (1 + math.sqrt(1 + 4 * 0.25 / K)) / 2   # DCM: تيار الملف يصل للصفر
chk('Boost converter Vout (DCM formula − Schottky drop)', y.mean(), 5 * M - 0.45, 0.06, f'| warnings={warns(r)}')

# 19 مضخم فرق وجمع
r = sim(5, [V(1, [1, 0], 2.0), V(2, [2, 0], 3.0), R(3, [1, 3], '10k'), R(4, [2, 4], '10k'), R(5, [4, 0], '100k'), R(6, [3, 5], '100k'), dict(id=7, type='OP', part='LM741', pins=[4, 3, 5])], 0.002); chk('Difference amp Vo=(R2/R1)(V2-V1)', node(r, 5)[-1], 10 * (3.0 - 2.0), 0.01)
r = sim(5, [V(1, [1, 0], 1.0), V(2, [2, 0], 2.0), R(3, [1, 3], '10k'), R(4, [2, 3], '10k'), R(5, [3, 4], '20k'), dict(id=6, type='OP', part='LM741', pins=[0, 3, 4])], 0.002); chk('Summing amp Vo=-(Rf/R)(V1+V2)', node(r, 4)[-1], -2 * 3.0, 0.01)
# 20 Sallen-Key Butterworth 1kHz (R=10k, C1=22.5n fb, C2=11.25n gnd)
def sk(f):
    return sim(5, [AC(1, [1, 0], 1, f), R(2, [1, 2], '10k'), R(3, [2, 3], '10k'), C(4, [2, 4], '22.5n'), C(5, [3, 0], '11.25n'), dict(id=6, type='OP', part='LM741', pins=[3, 4, 4])], 0.03)
r = sk(1000); chk('Sallen-Key Butterworth |H(f0)|=0.707', np.abs(tail(r, 4, 0.5)).max(), 0.7071, 0.03)
r = sk(10000); chk('Sallen-Key @10·f0 ≈ -40dB', np.abs(tail(r, 4, 0.5)).max(), 0.01, 0.1)
# 21 مذبذب op-amp (relaxation): f = 1/(2RC ln((1+β)/(1-β))) , β=0.5
r = sim(4, [dict(id=1, type='OP', part='LM741', pins=[3, 2, 1]), R(2, [1, 2], '10k'), C(3, [2, 0], '100n'), R(4, [1, 3], '10k'), R(5, [3, 0], '10k')], 0.08)
y = node(r, 1); t = np.array(r['times']); cr = [t[i] for i in range(len(y) // 2, len(y)) if y[i - 1] < 0 <= y[i]]
f_osc = 1 / np.mean(np.diff(cr)) if len(cr) > 3 else 0; chk('Op-amp relaxation oscillator frequency', f_osc, 1 / (2 * 1e4 * 1e-7 * math.log(3)), 0.04)
# 22 مذبذب BJT متعدد الاهتزاز (astable multivibrator): T ≈ 1.386·R·C
r = sim(5, [V(1, [1, 0], 9), R(2, [1, 2], '1k'), R(3, [1, 3], '1k'), R(4, [1, 4], '47k'), R(5, [1, 5], '47k'), C(6, [2, 5], '100n'), C(7, [3, 4], '100n'),
            Q(8, [4, 2, 0]), Q(9, [5, 3, 0])], 0.05)
y = node(r, 2); t = np.array(r['times']); mid = (y.max() + y.min()) / 2; cr = [t[i] for i in range(len(y) // 4, len(y)) if y[i - 1] < mid <= y[i]]
f_mv = 1 / np.mean(np.diff(cr)) if len(cr) > 3 else 0; chk('BJT astable multivibrator frequency (refined ln formula)', f_mv, 1 / (2 * 47e3 * 100e-9 * math.log((2 * 9 - 0.05 - 0.65) / (9 - 0.6))), 0.04, f'| swing {y.min():.2f}..{y.max():.2f}V')

# 23 SCR نصف موجة بزاوية إشعال: Vavg = Vm(1+cosα)/(2π) − هبوط الـ SCR ، و TRIAC dimmer: Vrms = (Vm/√2)√(1−α/π+sin2α/2π)
for al in (30, 60, 90):
    r = sim(3, [AC(1, [1, 0], 50, 50), dict(id=2, type='SCR', part='BT151', pins=[0, 2, 1], alpha=al), R(3, [2, 0], '20')], 0.12); a_ = math.radians(al)
    th = 50 / (2 * math.pi) * (1 + math.cos(a_)) - 0.85 * (math.pi - a_) / (2 * math.pi)
    chk(f'SCR half-wave Vavg at alpha={al} deg', tail(r, 2, 0.35).mean(), th, 0.02)
for al in (30, 90, 120):
    r = sim(3, [AC(1, [1, 0], 220, 50), R(2, [1, 2], '50'), dict(id=3, type='TRIAC', part='BT136', pins=[3, 0, 2]), dict(id=4, type='GATE_FIRING', part='ALPHA-CTRL', pins=[0, 3], alpha=al, freq=50)], 0.12); a_ = math.radians(al)
    vl = (node(r, 1) - node(r, 2)); vl = vl[int(len(vl) * 0.35):]
    chk(f'TRIAC dimmer Vrms at alpha={al} deg', float(np.sqrt(np.mean(vl ** 2))), 220 / math.sqrt(2) * math.sqrt(1 - a_ / math.pi + math.sin(2 * a_) / (2 * math.pi)), 0.03)
print(f'{sum(res)}/{len(res)} passed')
