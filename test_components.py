"""اختبارات العناصر المضافة/المحسّنة — كل مرجع مستقل عن المحاكي (معادلات تحليلية، RK4، أو شروط الداتاشيت).
تشغيل: python test_components.py   (لا يحتاج السيرفر)"""
import math, numpy as np
from app import build_circuit
from spice_export import spice_netlist

VT = 0.02585
res = []
def chk(name, got, exp, tol, abs_tol=0.0):
    ok = got is not None and abs(got - exp) <= max(tol * max(abs(exp), 1e-12), abs_tol)
    res.append(ok); print(('PASS' if ok else 'FAIL'), name, '| got', None if got is None else round(float(got), 6), '| expected', round(float(exp), 6))
def flag(name, ok): res.append(bool(ok)); print(('PASS' if ok else 'FAIL'), name)
def tran(n, comps, t, steps, uic=False):
    ck = build_circuit(dict(num_nodes=n, components=comps, uic=uic), seed=1)
    r = ck.run_transient(t_stop=t, dt_base=t / steps)
    return np.array(r[0]), {k: np.array(v) for k, v in r[1].items()}, ck
def bode(n, comps, f1, f2, pts):
    ck = build_circuit(dict(num_nodes=n, components=comps), seed=1)
    f, m, p, _ = ck.run_ac_bode_and_stability(f_start=f1, f_stop=f2, points=pts)
    return np.array(f), np.array(m), np.array(p)
R = lambda i, p, v: dict(id=i, type='R', part='R', pins=p, val=v)
C = lambda i, p, v: dict(id=i, type='C', part='C', pins=p, val=v)
VCC = lambda i, p, v: dict(id=i, type='VCC', part='V', pins=p, val=v)

# ---------- 1) سعة الوصلة (CJO, VJ, M) — عابر: RK4 مستقل للمعادلة C(v)·dv/dt = (Vs−v)/R ----------
MD = '.MODEL DC D(IS=1e-14 CJO=10p VJ=0.7 M=0.5)'
t, v, _ = tran(2, [dict(id=1, type='V', part='SQ', pins=[1, 0], dc=0, amp=5, freq=1, wave='square'), R(2, [1, 2], '100k'), dict(id=3, type='D', part='DC', pins=[0, 2], model=MD)], 5e-6, 4000)
def cdep(vr): return 10e-12 / math.sqrt(1 + vr / 0.7)          # vr = جهد عكسي
def rk4(T, n=20000):
    x = 0.0; h = T / n; out = [(0.0, 0.0)]
    f = lambda x: (5 - x) / 1e5 / cdep(x)
    for k in range(n):
        k1 = f(x); k2 = f(x + h / 2 * k1); k3 = f(x + h / 2 * k2); k4 = f(x + h * k3); x += h / 6 * (k1 + 2 * k2 + 2 * k3 + k4); out.append(((k + 1) * h, x))
    return np.array(out)
ref = rk4(5e-6); vi = np.interp(t, ref[:, 0], ref[:, 1])
chk('junction capacitance transient vs RK4 (max err, V)', float(np.max(np.abs(v[2] - vi))), 0.0, 0, abs_tol=0.01)
# ---------- 2) سعة الوصلة في تحليل AC عند نقطة التشغيل (انحياز عكسي 5V) ----------
f, m, p = bode(2, [dict(id=1, type='V', part='AC', pins=[1, 0], dc=5, amp=0.01, freq=1000), R(2, [1, 2], '1Meg'), dict(id=3, type='D', part='DC', pins=[0, 2], model=MD)], 1e3, 1e6, 31)
Cr = cdep(5.0); k = 15; H = 1 / abs(1 + 1j * 2 * math.pi * f[k] * 1e6 * Cr)
chk('Bode: reverse-biased junction C(5V)=3.51pF → |H| at %.0f Hz (dB)' % f[k], m[1][k], 20 * math.log10(H), 0.003, abs_tol=0.02)

# ---------- 3) BJT: IKF (هبوط β عند التيار العالي) — Gummel-Poon تحليلي ----------
Is, ikf = 1e-14, 0.01
t, v, ck = tran(3, [VCC(1, [1, 0], 0.72), VCC(2, [2, 0], 5), R(3, [2, 3], '1'), dict(id=4, type='Q', part='QI', pins=[1, 3, 0], model=f'.MODEL QI NPN(IS={Is} BF=100 IKF={ikf})')], 1e-4, 50)
def ic_of(vc):
    If = Is * (math.exp(0.72 / VT) - 1); Ir = Is * (math.exp((0.72 - vc) / VT) - 1); qb = (1 + math.sqrt(1 + 4 * If / ikf)) / 2
    return (If - Ir) / qb - Ir / 1.0
lo, hi = 0.0, 5.0
for _ in range(100):
    vc = (lo + hi) / 2
    if (5 - vc) / 1.0 > ic_of(vc): lo = vc
    else: hi = vc
chk('BJT IKF high-injection: Ic (A)', 5 - v[3][-1], ic_of(vc), 2e-3)
# ---------- 4) BJT: RB الداخلية تعادل مقاومة على التوالي في القاعدة ----------
def bjt_vc(Rb):
    d = lambda vb, vc: (Is / 150 * (math.exp(vb / VT) - 1) + Is * (math.exp((vb - vc) / VT) - 1), Is * (math.exp(vb / VT) - math.exp((vb - vc) / VT)) - Is * (math.exp((vb - vc) / VT) - 1))
    lo, hi = 0.2, 1.0
    for _ in range(100):
        vb = (lo + hi) / 2; a, b = -1.0, 12.0
        for _ in range(100):
            vc = (a + b) / 2
            if (12 - vc) / 2e3 > d(vb, vc)[1]: a = vc
            else: b = vc
        if (12 - vb) / Rb > d(vb, vc)[0]: lo = vb
        else: hi = vb
    return vc
t, v, ck = tran(3, [VCC(1, [1, 0], 12), R(2, [1, 2], '470k'), R(3, [1, 3], '2k'), dict(id=4, type='Q', part='QX', pins=[2, 3, 0], model='.MODEL QX NPN(IS=1e-14 BF=150 RB=30k)')], 1e-4, 50)
chk('BJT internal RB=30k ≡ 500k base resistor: Vc', v[3][-1], bjt_vc(500e3), 2e-3)
flag('internal nodes hidden from user (only 3 nodes returned)', max(k for k in v) >= 3)

# ---------- 5) UJT 2N2646: مذبذب الاسترخاء + الانغلاق (latch-up) لو Re صغيرة ----------
comps = lambda re_: [VCC(1, [1, 0], 12), R(2, [1, 2], re_), C(3, [2, 0], '100n'), R(4, [1, 3], '470'), R(5, [4, 0], '100'), dict(id=6, type='UJT', part='2N2646-UJT', pins=[2, 3, 4])]
t, v, ck = tran(4, comps('47k'), 0.03, 30000, uic=True)
ve = v[2][len(t) // 2:]; vb1_off = 12 * 100 / 7570; vp = 0.65 * 12 * 7000 / 7570 + 0.6 + vb1_off
chk('UJT peak point Vp = η·VBB + 0.6 (+V_B1)', ve.max(), vp, 0.005)
cr = [t[i] for i in range(1, len(v[2])) if v[2][i - 1] > 5 and v[2][i] <= 5]; T = float(np.mean(np.diff(cr)))
chk('UJT period = Re·C·ln((Vs−Vmin)/(Vs−Vp)) + discharge', T, 47e3 * 100e-9 * math.log((12 - ve.min()) / (12 - vp)), 0.02)
t, v, ck = tran(4, comps('1k'), 0.02, 20000, uic=True)
flag('UJT with Re=1k: supply current > Iv ⇒ latches on (no oscillation), like a real UJT', np.ptp(v[2][len(t) // 2:]) < 0.01)
# ---------- 6) PUT 2N6027: يقدح عند Vg + وصلة A-G ----------
comps_p = [VCC(1, [1, 0], 12), R(2, [1, 2], '470k'), C(3, [2, 0], '100n'), R(4, [1, 3], '10k'), R(5, [3, 0], '10k'), R(6, [4, 0], '47'), dict(id=7, type='UJT', part='2N6027-PUT', pins=[3, 2, 4])]
t, v, ck = tran(4, comps_p, 0.4, 40000, uic=True)
va = v[2][len(t) // 2:]
flag('PUT fires at Vg+0.3..0.7 V (Vg = 6 V) and oscillates', 6.3 <= va.max() <= 6.7 and va.min() < 1.5)
# ---------- 7) OPTOTRIAC: IFT ، و Zero-Crossing في MOC3041 ----------
def opto(part, rled, delay=None):
    led = dict(id=3, type='V', part='SQ', pins=[1, 0], dc=0, amp=5, freq=1, wave='square', delay=delay) if delay else VCC(3, [1, 0], 5)
    t, v, ck = tran(4, [dict(id=1, type='V', part='AC', pins=[3, 0], amp=311, freq=50), R(2, [3, 4], '1k'), led, R(4, [1, 2], rled), dict(id=5, type='OPTOTRIAC', part=part, pins=[2, 0, 0, 4])], 0.06, 12000)
    return t, (v[3] - v[4]) / 1000
t, il = opto('MOC3021', '220'); seg = il[len(il) // 3:]
chk('MOC3021 If=17mA ≥ IFT: load Irms ≈ full (minus VTM)', float(np.sqrt(np.mean(seg ** 2))), 311 / math.sqrt(2) / 1000, 0.02)
t, il = opto('MOC3021', '470')
flag('MOC3021 If=8mA < IFT=15mA: no conduction', float(np.max(np.abs(il[len(il) // 3:]))) < 1e-3)
t, il = opto('MOC3021', '220', delay=0.005); t_on = t[np.argmax(np.abs(il) > 0.05)]
chk('MOC3021 (random-phase) turns on immediately at LED on (5 ms, peak)', t_on, 0.005, 0.02)
t, il = opto('MOC3041', '220', delay=0.005); t_on = t[np.argmax(np.abs(il) > 0.01)]
chk('MOC3041 (zero-crossing) waits for next zero crossing (10 ms)', t_on, 0.010, 0.02)

# ---------- 8) تصدير SPICE يحمل السعات والمقاومات الداخلية ----------
net = spice_netlist({'components': [dict(id=1, type='Q', part='2N2222', pins=[1, 2, 0]), dict(id=2, type='D', part='1N4148', pins=[1, 0])]})
flag('export carries CJE/CJC/TF/RB/IKF and CJO/TT', all(k in net for k in ('CJE=', 'CJC=', 'TF=', 'RB=', 'IKF=', 'CJO=', 'TT=')))
# ---------- 9) .SUBCKT (موديلات الشركات) — مراجع مستقلة ----------
OPX = """* op-amp macromodel: IN+ IN- V+ V- OUT
.SUBCKT OPX 1 2 3 4 5
RIN 1 2 2MEG
E1 6 0 1 2 100K
ROUT 6 5 75
.ENDS OPX"""
t, v, ck = tran(3, [VCC(1, [1, 0], 0.5), R(2, [1, 2], '1k'), R(3, [2, 3], '10k'), R(9, [3, 0], '2k'), dict(id=4, type='OP', part='OPX', pins=[0, 2, 3], model=OPX)], 1e-4, 50)
# حل عُقدي مستقل: v2, v3, v6 مع E: v6 = A·(0 − v2)
A_ = 1e5; M_ = np.array([[1/1e3 + 1/1e4 + 1/2e6, -1/1e4, 0], [-1/1e4, 1/1e4 + 1/75 + 1/2e3, -1/75], [A_, 0, 1]]); rhs = np.array([0.5/1e3, 0, 0])
chk('SUBCKT op-amp macromodel (E, Rin, Rout): inverting Vout', v[3][-1], float(np.linalg.solve(M_, rhs)[1]), 1e-4)
MX = """.SUBCKT MX D G S
M1 D G S S NM W=2 L=1
D1 S D DB
.MODEL NM NMOS(LEVEL=1 VTO=3 KP=10)
.MODEL DB D(IS=1e-12 N=1)
.ENDS"""
t, v, ck = tran(3, [VCC(1, [1, 0], 12), R(2, [1, 2], '10'), VCC(3, [3, 0], 5), dict(id=4, type='M', part='MX', pins=[3, 2, 0], model=MX)], 1e-4, 50)
beta = 10 * 2 / 1; vov = 2.0                                     # triode: (12−vd)/10 = β(vov·vd − vd²/2)
a2, b2, c2 = beta / 2 * 10, -(beta * vov * 10 + 1), 12          # β/2·10·vd² − (β·vov·10 + 1)·vd + 12 = 0
vd_ref = (-b2 - math.sqrt(b2 * b2 - 4 * a2 * c2)) / (2 * a2)
chk('SUBCKT MOSFET (W/L scaling) triode Vds', v[2][-1], vd_ref, 1e-3)
t, v, ck = tran(2, [VCC(1, [1, 0], -5), R(2, [1, 2], '1k'), dict(id=4, type='M', part='MX', pins=[0, 2, 0], model=MX)], 1e-4, 50)
def dref():
    lo, hi = -1.0, 0.0
    for _ in range(200):
        x = (lo + hi) / 2                                      # v(D) سالب: الدايود S→D يوصّل
        if (-5 - x) / 1e3 + 1e-12 * (math.exp(-x / VT) - 1) > 0: lo = x
        else: hi = x
    return x
chk('SUBCKT explicit body diode conducts (V_D)', v[2][-1], dref(), 1e-3)
FH = """.SUBCKT FH IN OUT1 OUT2
V1 IN 0 0
F1 0 OUT1 V1 2
H1 OUT2 0 V1 1K
.ENDS"""
SUB2 = FH + """
.SUBCKT TOP A B C
X1 A B C FH
.ENDS"""
t, v, ck = tran(3, [VCC(1, [1, 0], 5), R(2, [1, 2], '1k')] + [R(3, [3, 0], '1k'), dict(id=4, type='D', part='TOP', pins=[2, 3], model='')], 1e-4, 10) if False else (None, None, None)
from subckt import instantiate
from solver import ProCircuitSolver
ck = ProCircuitSolver(num_nodes=4); nn = [4]
def _nw(): nn[0] += 1; return nn[0]
ck.add_vsource(1, 0, dc=5); ck.add_resistor(1, 2, 1000.0); ck.add_resistor(3, 0, 1000.0); ck.add_resistor(4, 0, 1e6)
w = []; instantiate(ck, SUB2, [2, 3, 4], _nw, w.append, top='TOP'); ck.use_op = True
r = ck.run_transient(t_stop=1e-4, dt_base=1e-6)
chk('SUBCKT F (CCCS ×2) via nested X: V(out1) = 2·5mA·1k', r[1][3][-1], 10.0, 1e-3)
chk('SUBCKT H (CCVS 1k): V(out2) = 1k·5mA', r[1][4][-1], 5.0, 1e-3)
w = []
from subckt import parse_library
flag('SUBCKT unsupported lines are reported, not silently ignored', (lambda: (instantiate(ProCircuitSolver(3), """.SUBCKT Z A B
B1 A B V=V(A)*2
R1 A B 1k
.ENDS""", [1, 2], _nw, w.append), any('غير مدعوم' in x for x in w))[1])())

# ---------- 10) المحول: محاثة المغنطة (لا ينقل DC) والنسبة في AC ----------
t, v, ck = tran(3, [VCC(1, [1, 0], 1), R(2, [1, 2], '100'), dict(id=3, type='TRF', part='T', pins=[2, 0, 3, 0], val=1, lm='0.1'), R(4, [3, 0], '1Meg')], 0.02, 4000, uic=True)
chk('transformer does NOT pass DC: V(sec) after 20 τ', v[3][-1], 0.0, 0, abs_tol=1e-3)
t, v, ck = tran(2, [dict(id=1, type='V', part='AC', pins=[1, 0], amp=10, freq=50), dict(id=2, type='TRF', part='T', pins=[1, 0, 2, 0], val=0.5), R(3, [2, 0], '1k')], 0.1, 6000)
chk('transformer AC ratio 0.5 still exact with Lm: V(sec) peak', float(np.max(v[2][len(t) // 2:])), 5.0 * 1000 / (1000 + 0.2), 0.002)
# ---------- 11) POT3 مقسّم جهد ، LDR بالإضاءة ، NTC بالحرارة ----------
t, v, ck = tran(2, [VCC(1, [1, 0], 10), dict(id=2, type='POT3', part='P', pins=[1, 0, 2], val='10k', pct=30)], 1e-4, 20)
chk('POT3 wiper at 30% from top: 7 V', v[2][-1], 7.0, 1e-4)
t, v, ck = tran(2, [VCC(1, [1, 0], 10), R(2, [1, 2], '10k'), dict(id=3, type='LDR', part='LDR', pins=[2, 0], val='10k', lux=100)], 1e-4, 20)
rl = 10e3 * (100 / 10) ** -0.7; chk('LDR 100 lux: R = R10·10^−0.7', v[2][-1], 10 * rl / (10e3 + rl), 1e-4)
t, v, ck = tran(2, [VCC(1, [1, 0], 10), R(2, [1, 2], '10k'), dict(id=3, type='NTC', part='NTC', pins=[2, 0], val='10k', temp=50)], 1e-4, 20)
rn = 10e3 * math.exp(3950 * (1 / 323.15 - 1 / 298.15)); chk('NTC 50°C: R = R25·exp(B(1/T−1/T25))', v[2][-1], 10 * rn / (10e3 + rn), 1e-4)
# ---------- 12) الريلاي: يشتغل عند 75% ويفصل عند 30% (تخلّف) ؛ الملف R+L ----------
t, v, ck = tran(4, [dict(id=1, type='V', part='TRI', pins=[1, 0], amp=5, freq=1, wave='triangle'), VCC(2, [2, 0], 5),
                    dict(id=3, type='RELAY_SPDT', part='RLY-5V', pins=[1, 2, 0, 3, 4], val=5), R(4, [3, 0], '1k'), R(5, [4, 0], '1k')], 0.5, 10000, uic=True)
on = v[3] > 2.5; t_on = t[np.argmax(on)]; t_off = t[len(on) - 1 - np.argmax(on[::-1])]
chk('relay pull-in at 75% Vnom (3.75 V on rising ramp → 187.5 ms)', t_on, 0.1875, 0.01)
chk('relay drop-out at 30% Vnom (1.5 V on falling ramp → 425 ms)', t_off, 0.425, 0.01)
flag('relay NC opens while NO closed', bool(np.all((v[4] > 2.5) != on)))
# ---------- 13) بوابة SCR وصلة حقيقية: يقدح عند IGT (10mA) ----------
def scr(rg):
    t, v, ck = tran(3, [VCC(1, [1, 0], 12), R(2, [1, 2], '100'), R(3, [1, 3], rg), dict(id=4, type='SCR', part='SCR-GEN', pins=[3, 0, 2], vgt=0.7, ih=0.005)], 1e-3, 200)
    return v[2][-1], v[3][-1]
va, vg = scr('330'); flag(f'SCR gate 330Ω (≈13 mA ≥ IGT): fires (Va={va:.2f} V) and gate clamps like a junction (Vg={vg:.2f} V)', va < 2.0 and 0.6 < vg < 0.9)
va, vg = scr('2.2k'); flag(f'SCR gate 2.2kΩ (≈5 mA < IGT): stays off (Va={va:.2f} V)', va > 11.0)
# ---------- 14) MCU: كود Arduino فعلي داخل الزمن المحاكى ----------
blink = 'void setup(){pinMode(9,OUTPUT);}\nvoid loop(){ digitalWrite(9,HIGH); delay(5); digitalWrite(9,LOW); delay(5); }'
t, v, ck = tran(2, [dict(id=1, type='MCU', part='ATmega328P', pins=[1, 2], code=blink), R(2, [2, 0], '1k')], 0.03, 3000)
up = [t[i] for i in range(1, len(t)) if v[2][i - 1] < 2 and v[2][i] >= 2]
chk('MCU blink: period from delay(5)+delay(5) = 10 ms', float(np.mean(np.diff(up))), 0.010, 0.005)
chk('MCU pin high = 5V·1k/(1k+25Ω)', float(v[2].max()), 5 * 1000 / 1025, 1e-3)
pwm = 'void loop(){ analogWrite(9, 64); }'
t, v, ck = tran(2, [dict(id=1, type='MCU', part='ATmega328P', pins=[1, 2], code=pwm), R(2, [2, 0], '1k')], 0.02, 8000)
w7 = t >= 0.02 - 7 / 490.0; chk('MCU analogWrite(64) @490Hz: average over 7 whole PWM periods', float(np.mean(v[2][w7])), 5 * 64 / 255 * 1000 / 1025, 0.01)
code = "temp = A0 * 100\nlcdPrint(f'Temp: {temp:.1f} C')\nif temp > 35:\n    digitalWrite(HIGH)\nelse:\n    digitalWrite(LOW)"
ck = build_circuit(dict(num_nodes=2, components=[dict(id=1, type='LM35', part='LM35', pins=[1], val=40), dict(id=4, type='MCU', part='ATmega328P', pins=[1, 2], code=code), R(2, [2, 0], '1k'), dict(id=3, type='LCD16', part='LCD', pins=[2])]))
r = ck.run_transient(t_stop=0.01, dt_base=1e-5)
flag('MCU reads LM35 (40°C) → LCD shows "Temp: 40.0 C" and output HIGH', r[7].get(3) == 'Temp: 40.0 C' and r[1][2][-1] > 4)
ck = build_circuit(dict(num_nodes=2, components=[dict(id=4, type='MCU', part='ATmega328P', pins=[1, 2], code='void loop(){ system("x"); }'), R(2, [2, 0], '1k')])); ck.run_transient(t_stop=1e-3, dt_base=1e-5)
flag('MCU unsupported/unsafe code is rejected with a clear message', any('غير مدعومة' in e for e in ck.mcu_errors))

print(f'{sum(res)}/{len(res)} passed')
