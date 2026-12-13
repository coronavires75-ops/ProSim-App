"""اختبارات الإصلاحات (ديسمبر 2026) — كل مرجع محسوب مستقلًا (تحليلي أو حل KCL منفصل) وليس من المحاكي نفسه.
تشغيل: python test_fixes.py   (لا يحتاج السيرفر)"""
import math, cmath, numpy as np
from app import build_circuit, parse_eng_val
from spice_export import spice_netlist

VT = 0.02585
res = []
def chk(name, got, exp, tol, abs_tol=0.0):
    ok = got is not None and abs(got - exp) <= max(tol * max(abs(exp), 1e-12), abs_tol)
    res.append(ok); print(('PASS' if ok else 'FAIL'), name, '| got', None if got is None else round(float(got), 6), '| expected', round(float(exp), 6))
def tran(n, comps, t, steps, uic=True):
    ck = build_circuit(dict(num_nodes=n, components=comps, uic=uic), seed=1)
    r = ck.run_transient(t_stop=t, dt_base=t / steps)
    return np.array(r[0]), {k: np.array(v) for k, v in r[1].items()}, r, ck
def bode(n, comps, f1=1, f2=1e6, pts=61):
    ck = build_circuit(dict(num_nodes=n, components=comps), seed=1)
    f, m, p, _ = ck.run_ac_bode_and_stability(f_start=f1, f_stop=f2, points=pts)
    return np.array(f), np.array(m), np.array(p)
R = lambda i, p, v: dict(id=i, type='R', part='R', pins=p, val=v)
C = lambda i, p, v: dict(id=i, type='C', part='C', pins=p, val=v)
VCC = lambda i, p, v: dict(id=i, type='VCC', part='V', pins=p, val=v)

# 1) موجة مربعة على RC: الحافة تقع بين نقاط الشبكة (breakpoints) — مقابل الحل التحليلي
T = 0.005; t, v, *_ = tran(2, [dict(id=1, type='V', part='SQ', pins=[1, 0], dc=0, amp=5, freq=1000, wave='square'), R(2, [1, 2], '1k'), C(3, [2, 0], '1u')], T, 1237)
def rc_sq(tt, tau=1e-3, A=5.0, half=5e-4):
    out = np.zeros_like(tt); vc = 0.0; t0 = 0.0; k = 0
    for i, x in enumerate(tt):
        while x > (k + 1) * half:
            lvl = A if k % 2 == 0 else 0.0; vc = lvl + (vc - lvl) * math.exp(-((k + 1) * half - t0) / tau); t0 = (k + 1) * half; k += 1
        lvl = A if k % 2 == 0 else 0.0; out[i] = lvl + (vc - lvl) * math.exp(-(x - t0) / tau)
    return out
chk('square→RC max error vs analytic (V)', float(np.max(np.abs(v[2] - rc_sq(t)))), 0.0, 0, abs_tol=2e-4)
chk('UIC: capacitor voltage at t=0 is the initial condition', float(v[2][0]), 0.0, 0, abs_tol=1e-6)

# 2) Op-amp: خصائص التشبّع من الواجهة (أحادي التغذية 0..3.5V)
t, v, *_ = tran(3, [VCC(1, [1, 0], 2), dict(id=4, type='OP', part='LM358', pins=[1, 2, 3], vpos=3.5, vneg=0), R(2, [3, 2], '10k'), R(3, [2, 0], '1k')], 1e-3, 400)
chk('op-amp single-supply saturates at +3.5V', v[3][-1], 3.5, 0.005)
t, v, *_ = tran(3, [VCC(1, [1, 0], -2), dict(id=4, type='OP', part='LM358', pins=[1, 2, 3], vpos=3.5, vneg=0), R(2, [3, 2], '10k'), R(3, [2, 0], '1k')], 1e-3, 400)
chk('op-amp single-supply cannot go below 0V', v[3][-1], 0.0, 0, abs_tol=2e-3)
t, v, *_ = tran(3, [VCC(1, [1, 0], 0.2), dict(id=4, type='OP', part='LM358', pins=[1, 2, 3], vpos=3.5, vneg=0), R(2, [3, 2], '10k'), R(3, [2, 0], '1k')], 1e-3, 400)
chk('op-amp single-supply linear region gain 11', v[3][-1], 2.2, 0.002)

# 3) BJT بنموذج .MODEL ملصوق: قيم SPICE الافتراضية (BR=1, VAF=∞) + Early بصيغة Gummel-Poon — مقابل حل KCL مستقل
def bjt_ref(Is, bf, br, vaf, Vcc, Rb, Rc):
    def dev(vb, vc):
        vbc = vb - vc; eF = math.exp(vb / VT); eR = math.exp(vbc / VT); q = 1 - vbc / vaf if vaf else 1.0
        return Is / bf * (eF - 1) + Is / br * (eR - 1), Is * (eF - eR) * q - Is / br * (eR - 1)
    lo, hi = 0.2, 1.0
    for _ in range(100):
        vb = (lo + hi) / 2; a, b = -1.0, Vcc
        for _ in range(100):
            vc = (a + b) / 2; ib, ic = dev(vb, vc)
            if (Vcc - vc) / Rc > ic: a = vc
            else: b = vc
        ib, ic = dev(vb, vc)
        if (Vcc - vb) / Rb > ib: lo = vb
        else: hi = vb
    return vb, vc
for name, mdl, vaf in (('no VAF (∞)', '.MODEL QX NPN(IS=1e-14 BF=150)', 0), ('VAF=40', '.MODEL QX NPN(IS=1e-14 BF=150 VAF=40)', 40.0)):
    t, v, *_ = tran(3, [VCC(1, [1, 0], 12), R(2, [1, 2], '470k'), R(3, [1, 3], '2k'), dict(id=4, type='Q', part='QX', pins=[2, 3, 0], pol='NPN', model=mdl)], 1e-4, 50)
    vb, vc = bjt_ref(1e-14, 150, 1.0, vaf, 12, 470e3, 2e3)
    chk(f'BJT .MODEL {name}: Vc vs independent Gummel-Poon', v[3][-1], vc, 1e-3)

# 4) MOSFET: دايود الجسم يوصّل عكسياً (مثل SPICE لما bulk=source)
t, v, *_ = tran(2, [VCC(1, [1, 0], 5), R(2, [1, 2], '1k'), dict(id=3, type='M', part='IRF540N', pins=[0, 0, 2], pol='N')], 1e-4, 50)
chk('NMOS body diode conducts (S→D) ≈ 0.6–0.75V', v[2][-1], 0.68, 0.12)

# 5) تحليل AC إشارة صغيرة حول نقطة التشغيل — مكبر CE مقابل حل مستقل
comps = [VCC(1, [1, 0], 12), dict(id=2, type='V', part='AC', pins=[5, 0], dc=0, amp=0.01, freq=1000), C(3, [5, 2], '10u'), R(4, [1, 2], '1Meg'), R(5, [1, 3], '2k'), dict(id=6, type='Q', part='QX', pins=[2, 3, 0], pol='NPN', model='.MODEL QX NPN(IS=14.34f BF=255.9 BR=6.092 VAF=74.03)')]
f, m, p = bode(5, comps, 1000, 1000.0001, 1)
Is, bf, br, vaf = 14.34e-15, 255.9, 6.092, 74.03
def dev(vb, vc):
    vbc = vb - vc; eF = math.exp(vb / VT); eR = math.exp(vbc / VT); return Is / bf * (eF - 1) + Is / br * (eR - 1), Is * (eF - eR) * (1 - vbc / vaf) - Is / br * (eR - 1)
vb, vc = bjt_ref(Is, bf, br, vaf, 12, 1e6, 2e3); h = 1e-7
gpi = (dev(vb + h, vc)[0] - dev(vb - h, vc)[0]) / 2 / h; gbc = (dev(vb, vc + h)[0] - dev(vb, vc - h)[0]) / 2 / h
gm = (dev(vb + h, vc)[1] - dev(vb - h, vc)[1]) / 2 / h; go = (dev(vb, vc + h)[1] - dev(vb, vc - h)[1]) / 2 / h
Yc = 1j * 2 * math.pi * 1000 * 10e-6; x = np.linalg.solve(np.array([[Yc + 1e-6 + gpi, gbc], [gm, 1 / 2e3 + go]], dtype=complex), np.array([Yc, 0]))
chk('Bode CE amplifier gain @1kHz (dB)', m[2][0], 20 * math.log10(abs(x[1])), 0.002)
chk('Bode CE amplifier phase @1kHz (deg, mod 360)', (p[2][0] + 360) % 360, (math.degrees(cmath.phase(x[1])) + 360) % 360, 0.005)
f, m, p = bode(2, [dict(id=1, type='V', part='AC', pins=[1, 0], amp=1, freq=1000), dict(id=2, type='TRF', part='T', pins=[1, 0, 2, 0], val=0.5), R(3, [2, 0], '1k')])
chk('Bode transformer 1:0.5 → −6.02 dB', m[1][30], 20 * math.log10(0.5), 0.01)
f, m, p = bode(2, [dict(id=1, type='V', part='AC', pins=[1, 0], amp=1, freq=1000), R(2, [1, 2], '1k'), C(3, [2, 0], '100n')])
k = int(np.argmin(abs(f - 1591.55))); H = 1 / (1 + 1j * 2 * math.pi * f[k] * 1e-4)
chk('Bode RC low-pass |H| at ~fc', m[1][k], 20 * math.log10(abs(H)), 0.002); chk('Bode RC low-pass phase at ~fc', p[1][k], math.degrees(cmath.phase(H)), 0.003)
# مكبر عاكس op-amp: كسب −10 (20dB) والطور ±180 متصل (unwrap)
f, m, p = bode(3, [dict(id=1, type='V', part='AC', pins=[1, 0], amp=1, freq=1000), R(2, [1, 2], '1k'), R(3, [2, 3], '10k'), dict(id=4, type='OP', part='OP', pins=[0, 2, 3])])
chk('Bode inverting op-amp gain (dB)', m[2][30], 20 * math.log10(10 / (1 + 11 / 1e5)), 0.001)

# 6) أميتر: DC بإشارته ، AC = True RMS
t, v, r, ck = tran(2, [VCC(1, [1, 0], 5), dict(id=2, type='AMMETER', part='A', pins=[2, 1]), R(3, [2, 0], '1k')], 1e-4, 50)
chk('ammeter reversed DC reads −5 mA', r[4][2], -0.005, 0.001)
t, v, r, ck = tran(2, [dict(id=1, type='V', part='AC', pins=[1, 0], amp=10, freq=50), dict(id=2, type='AMMETER', part='A', pins=[1, 2]), R(3, [2, 0], '100')], 0.1, 4000)
chk('ammeter AC 10Vpk/100Ω reads RMS 70.71 mA', r[4][2], 0.1 / math.sqrt(2), 0.002)

# 7) تصدير SPICE: 1M = ميجا ، اتجاه الزينر مطابق للمحاكي ، VAF=∞ لا يُكتب "inf"
net = spice_netlist({'components': [R(1, [1, 0], '1M'), dict(id=2, type='Z', part='Z', pins=[0, 1], val=5.1), dict(id=3, type='Q', part='QX', pins=[1, 2, 0], model='.MODEL QX NPN(IS=1e-14)')]})
chk('export: 1M → 1e6 Ω', float([l for l in net.splitlines() if l.startswith('R1 ')][0].split()[3]), 1e6, 1e-9)
res.append('D2 0 1 ' in net and 'inf' not in net.lower()); print('PASS' if res[-1] else 'FAIL', 'export: zener anode=pin0 & no "inf"')
for s_, e_ in (('4k7', 4700), ('2u2', 2.2e-6), ('1Meg', 1e6), ('1M', 1e6), ('10m', 0.01), ('100nF', 1e-7)):
    chk(f'parse {s_}', parse_eng_val(s_), e_, 1e-9)
print(f'{sum(res)}/{len(res)} passed')
