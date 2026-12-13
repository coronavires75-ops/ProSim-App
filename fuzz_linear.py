"""Fuzz: دوائر خطية عشوائية (R,L,C + مصدر جيبي) — نقارن مطال/طور الحالة المستقرة من المحاكاة الزمنية بحل phasors مستقل.
المرجع: تحليل MNA مركّب مكتوب هنا (لا يستخدم solver.py). شغّل السيرفر ثم: python3 fuzz_linear.py [عدد الدوائر] [seed]"""
import sys, math, random, requests
import numpy as np
URL = 'http://127.0.0.1:5000/simulate'
N = int(sys.argv[1]) if len(sys.argv) > 1 else 30; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 7
rng = random.Random(SEED)

def phasor_solve(n, elems, f):
    w = 2 * math.pi * f; dim = n + 1; A = np.zeros((dim, dim), complex); b = np.zeros(dim, complex)
    def stamp(a, c, y):
        if a: A[a - 1, a - 1] += y
        if c: A[c - 1, c - 1] += y
        if a and c: A[a - 1, c - 1] -= y; A[c - 1, a - 1] -= y
    for e in elems:
        t, p0, p1, v = e
        if t == 'R': stamp(p0, p1, 1 / v)
        elif t == 'C': stamp(p0, p1, 1j * w * v)
        elif t == 'L': stamp(p0, p1, 1 / (1j * w * v))
        elif t == 'V':                       # مصدر بين p0 و 0، السعة v
            A[p0 - 1, n] += 1; A[n, p0 - 1] += 1; b[n] = v
    for k in range(n): A[k, k] += 1e-12
    return np.linalg.solve(A, b)[:n]

def rand_circuit():
    n = rng.randint(3, 6); elems = [('V', 1, 0, rng.uniform(1, 10))]
    tree = [(k, rng.randint(0, k - 1) if k > 1 else 0) for k in range(2, n + 1)]
    pairs = [(1, 2)] + [(a, b) for a, b in tree]                    # شجرة تربط كل العقد بالمصدر
    for _ in range(rng.randint(1, n)): a, b = rng.sample(range(0, n + 1), 2); pairs.append((a, b))
    pairs += [(rng.randint(2, n), 0)]                                  # مسار للأرض
    for a, b in pairs:
        if a == b: continue
        t = rng.choice('RRRCL')
        v = {'R': 10 ** rng.uniform(1, 4), 'C': 10 ** rng.uniform(-8, -6), 'L': 10 ** rng.uniform(-3, -1.5)}[t]
        elems.append((t, a, b, v))
    # كل عقدة لها مسار مقاومي للأرض كي يتلاشى الـ transient بسرعة ولا تبقى عقدة عائمة
    for k in range(1, n + 1): elems.append(('R', k, 0, 10 ** rng.uniform(3, 5)))
    return n, elems

def to_req(n, elems, f, t_stop):
    comps = []
    for i, (t, a, b, v) in enumerate(elems, 1):
        if t == 'V': comps.append(dict(id=i, type='V', part='AC', pins=[a, 0], dc=0, amp=v, freq=f, wave='sine'))
        else: comps.append(dict(id=i, type={'R': 'R', 'C': 'C', 'L': 'L'}[t], part=t, pins=[a, b], val=repr(v)))
    return dict(num_nodes=n, t_stop=t_stop, components=comps, verify=False)

bad = 0; worst = 0.0
for k in range(N):
    n, elems = rand_circuit(); f = 10 ** rng.uniform(2.3, 3.7)
    t_stop = 0.12                                                      # تلاشي transient: المقاومات ≤100k مع C ≤1µF => τ ≲ 0.1s لكن مع الـ R للأرض ≤ 100kΩ×1µF
    r = requests.post(URL, json=to_req(n, elems, f, t_stop)).json()
    if r.get('status') != 'success': print('ERR', k, r.get('message')); bad += 1; continue
    ref = phasor_solve(n, elems, f); t = np.array(r['times']); T = 1 / f; m = t >= t[-1] - 3 * T
    node = rng.randint(1, n); y = np.array(r['voltages'][node - 1])[m]; tt = t[m]
    # مقارنة مطال وطور المركبة الأساسية بالـ DFT على 3 دورات كاملة
    c = np.sum(y * np.exp(-2j * math.pi * f * tt)) * 2 / len(tt); amp, ph = abs(c), np.angle(c)
    ra, rp = abs(ref[node - 1]), np.angle(ref[node - 1] * (-1j))      # sin → cos مرجعي
    err_a = abs(amp - ra) / max(ra, 1e-6); err_p = abs(((ph - rp + math.pi) % (2 * math.pi)) - math.pi) if ra > 1e-3 else 0.0
    worst = max(worst, err_a)
    ok = (err_a < 0.03 or ra < 1e-3) and err_p < 0.05
    if not ok: bad += 1
    print(('PASS' if ok else 'FAIL'), f'#{k:02d} n={n} f={f:7.1f}Hz node{node}: amp sim={amp:.4f} ref={ra:.4f} (err {err_a*100:.2f}%) phase err={err_p:.3f} rad  steps={r["num_steps"]}')
print(f'{N-bad}/{N} matched the independent phasor solution (worst amplitude error {worst*100:.2f}%)')
sys.exit(0 if bad == 0 else 1)
