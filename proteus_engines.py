"""محركات المعالجة والتحليل الشاملة لمحاكي ProSim (عائلة Proteus VSM / PROSPICE):
1. PROSPICE BDF2 (اللاخطي والتبديل الحاد)
2. PROSPICE Trapezoidal (الخطي عالي الدقة بدون تخميد)
3. ngspice SPICE3F5 / XSPICE (المحرك الأصلي الخارجي)
4. DC Transfer & I-V Sweep Engine (.DC)
5. AC Small-Signal, Bode & Stability Margins Engine (.AC / PM / GM)
6. Parametric Sweep Engine (.STEP — عائلة المنحنيات)
7. Monte Carlo Statistical Tolerance Engine (.MC — التفاوت العشوائي والغلاف)
8. Fourier Harmonics, THD & Power Quality Engine (.FOUR)
9. VSM Multi-Architecture MCU Engine (AVR / PIC / 8051 / ARM STM32 / ESP32 / RP2040 / MSP430 / Z80 / 8086)
"""
import copy
import math
import random
import numpy as np

from app import build_circuit, parse_eng_val, PART_MODELS
import ngspice_bridge
import mcu as _mcu_mod

PROCESSING_ENGINES = [
    {
        'id': 'prosim_bdf2',
        'name': 'PROSPICE BDF2 (Nonlinear & Power)',
        'ar': 'محرك PROSPICE BDF2 (الدوائر اللاخطية وإلكترونيات القوى)',
        'category': 'transient',
        'builtin': True,
        'desc': 'تكامل BDF2 مع Newton-Raphson وتحديد قفزة الوصلات pnjlim وتنصيف الخطوة التلقائي.'
    },
    {
        'id': 'prosim_trap',
        'name': 'PROSPICE Trapezoidal (High-Q Linear)',
        'ar': 'محرك PROSPICE Trapezoidal (الدوائر الخطية والرنين بدون تخميد)',
        'category': 'transient',
        'builtin': True,
        'desc': 'تكامل شبه منحرف من الدرجة الثانية حافظ للطاقة لدوائر RLC والمرشحات والصوتيات.'
    },
    {
        'id': 'ngspice',
        'name': 'ngspice SPICE3F5 / XSPICE',
        'ar': 'محرك ngspice الحقيقي (عائلة SPICE3 المطابقة لـ Proteus)',
        'category': 'transient',
        'builtin': False,
        'desc': 'يشغّل ملفات Netlist على محرك ngspice الأصلي مباشرة عند تثبيته.'
    },
    {
        'id': 'dc_sweep',
        'name': 'DC Transfer & I-V Sweep (.DC)',
        'ar': 'محرك المسح المستمر ومنحنيات I-V (.DC Sweep)',
        'category': 'analysis',
        'builtin': True,
        'desc': 'يمسح جهد أو تيار أي مصدر لرسم منحنيات الخصائص (الدايود، الزينر، الترانزستور، المكبرات).'
    },
    {
        'id': 'ac_bode',
        'name': 'AC Small-Signal & Stability (.AC / Bode)',
        'ar': 'محرك الاستجابة الترددية وهامش الاستقرار (Bode / PM / GM)',
        'category': 'analysis',
        'builtin': True,
        'desc': 'يحسب نقطة التشغيل DC ثم يبني نموذج الإشارة الصغيرة لاستخراج الكسب والطور وهامش الطور.'
    },
    {
        'id': 'param_sweep',
        'name': 'Parametric Sweep (.STEP)',
        'ar': 'محرك مسح قيم العناصر (.STEP — عائلة المنحنيات)',
        'category': 'analysis',
        'builtin': True,
        'desc': 'يغيّر قيمة أي عنصر (R / C / L / α / POT% / Temp / Lux) ويرسم عائلة منحنيات متراكبة.'
    },
    {
        'id': 'monte_carlo',
        'name': 'Monte Carlo Tolerance (.MC)',
        'ar': 'محرك مونت كارلو لتحليل التفاوت العشوائي (.MC)',
        'category': 'analysis',
        'builtin': True,
        'desc': 'ينفّذ محاكاة إحصائية متكررة بتفاوت ±5%/±10% لحساب أسوأ حالة والغلاف الأعلى والأدنى.'
    },
    {
        'id': 'fourier_pq',
        'name': 'Fourier / THD & Power Quality (.FOUR)',
        'ar': 'محرك فورييه والتوافقيات وجودة القدرة (THD / Ripple / CF)',
        'category': 'analysis',
        'builtin': True,
        'desc': 'يحلل التوافقيات العشر الأولى ونسبة التشوه الكلي THD ومعامل التموج Ripple ومعامل القمة.'
    },
    {
        'id': 'vsm_mcu',
        'name': 'VSM Multi-Architecture MCU Core',
        'ar': 'محرك المعالجات الدقيقة VSM (AVR / PIC / 8051 / ARM / ESP32 / Z80)',
        'category': 'mcu',
        'builtin': True,
        'desc': 'محاكاة زمنية متزامنة لأكواد Arduino C++ و PIC mikroC و 8051 C51 و STM32 HAL و MicroPython ولغة التجميع ASM.'
    }
]


def get_all_engines_status():
    ng = ngspice_bridge.ngspice_status()
    engines = []
    for e in PROCESSING_ENGINES:
        item = dict(e)
        item['available'] = True if e['builtin'] else bool(ng['available'])
        if e['id'] == 'ngspice':
            item['version'] = ng.get('version')
            item['install_hint'] = ng.get('install_hint')
        engines.append(item)
    return {
        'engines': engines,
        'mcu_cores': getattr(_mcu_mod, 'MCU_CORES', []),
        'ngspice': ng
    }


def _find_comp(comps, comp_id=None, types=None):
    if comp_id is not None:
        for c in comps:
            if str(c.get('id')) == str(comp_id):
                return c
    if types:
        for c in comps:
            if c.get('type') in types:
                return c
    return comps[0] if comps else None


def run_dc_sweep(data, source_id=None, v_start=0.0, v_stop=12.0, points=41, out_node=None):
    """محرك المسح المستمر (.DC): يمسح جهد/تيار مصدر من v_start إلى v_stop ويحسب جهود كل العقد وتيار المصدر."""
    comps = data.get('components', [])
    num_nodes = max(1, int(data.get('num_nodes', 1)))
    src = _find_comp(comps, comp_id=source_id, types=('V', 'VCC', 'I'))
    if not src:
        raise ValueError('لا يوجد مصدر جهد أو تيار في الدائرة لإجراء المسح المستمر (.DC).')

    points = max(5, min(121, int(points)))
    v_start = float(parse_eng_val(v_start))
    v_stop = float(parse_eng_val(v_stop))
    sweep_vals = np.linspace(v_start, v_stop, points).tolist()

    node_curves = {k: [] for k in range(1, num_nodes + 1)}
    src_currents = []
    target_id = src.get('id')
    target_type = src.get('type')

    for sv in sweep_vals:
        d_copy = copy.deepcopy(data)
        d_copy['uic'] = False
        for c in d_copy['components']:
            if str(c.get('id')) == str(target_id):
                if target_type == 'V':
                    c['dc'] = sv
                    c['amp'] = 0.0
                    c['freq'] = 0.0
                else:
                    c['val'] = sv
                break

        ckt = build_circuit(d_copy, seed=1)
        ckt.use_op = True
        ckt._op_only = True
        ckt.solve_transient(t_stop=1e-4, num_steps=4)
        x_op = getattr(ckt, '_op_x', None)
        b_idx = getattr(ckt, '_branch_idx', {})

        if x_op is None:
            ckt.use_op = False
            ckt._op_only = False
            r = ckt.solve_transient(t_stop=1e-4, num_steps=10)
            for k in range(1, num_nodes + 1):
                node_curves[k].append(round(float(r[1][k][-1]), 6))
            src_currents.append(0.0)
        else:
            for k in range(1, num_nodes + 1):
                v_k = float(x_op[k - 1]) if k - 1 < len(x_op) else 0.0
                node_curves[k].append(round(v_k, 6))
            i_src = 0.0
            for idx_el, el in enumerate(ckt.elements):
                if el.get('type') in ('V', 'VCC') and idx_el in b_idx:
                    if str(el.get('id')) == str(target_id) or (el.get('pins') == [int(p) for p in src.get('pins', [])]):
                        i_src = -float(x_op[b_idx[idx_el]])
                        break
            if target_type == 'I':
                i_src = float(sv)
            src_currents.append(round(i_src, 8))

    pick_node = int(out_node) if (out_node is not None and 1 <= int(out_node) <= num_nodes) else num_nodes
    return {
        'status': 'success',
        'engine': 'dc_sweep',
        'source_id': target_id,
        'source_part': src.get('part', target_type),
        'source_type': target_type,
        'unit': 'A' if target_type == 'I' else 'V',
        'out_node': pick_node,
        'sweep': [round(x, 6) for x in sweep_vals],
        'voltages': [node_curves[k] for k in range(1, num_nodes + 1)],
        'source_current_a': src_currents,
        'source_current_ma': [round(i * 1e3, 4) for i in src_currents],
    }


def _apply_param(comp, param, val):
    if param in ('val', 'dc', 'amp', 'freq', 'alpha', 'pct', 'lux', 'temp', 'load', 'kp', 'ki', 'kd', 'vth', 'bf'):
        comp[param] = float(val)
    else:
        comp['val'] = float(val)


def run_param_sweep(data, comp_id=None, param='val', start=None, stop=None, steps=5, out_node=None):
    """محرك مسح قيم العناصر (.STEP): يرسم عائلة منحنيات عبر تغيير قيمة عنصر محدد في خطوات متساوية."""
    comps = data.get('components', [])
    num_nodes = max(1, int(data.get('num_nodes', 1)))
    target = _find_comp(comps, comp_id=comp_id, types=('R', 'C', 'CELEC', 'L', 'POT', 'POT3', 'SCR', 'TRIAC', 'GATE_FIRING', 'V', 'VCC'))
    if not target:
        raise ValueError('لا يوجد عنصر قابل للمسح في الدائرة.')

    steps = max(2, min(9, int(steps)))
    cur_raw = target.get(param, target.get('val', 1000.0))
    cur_val = parse_eng_val(cur_raw) if cur_raw not in (None, '') else 1000.0
    if cur_val == 0 and param in ('val', 'amp', 'dc'):
        cur_val = 1000.0 if target.get('type') == 'R' else 5.0

    v_start = float(parse_eng_val(start)) if start not in (None, '') else max(1e-12, cur_val * 0.25)
    v_stop = float(parse_eng_val(stop)) if stop not in (None, '') else (cur_val * 2.5 if cur_val > 0 else 10.0)
    vals = np.linspace(v_start, v_stop, steps).tolist()

    t_stop = max(parse_eng_val(data.get('t_stop', 0.02)), 1e-5)
    max_freq = max([parse_eng_val(c.get('freq', 0)) for c in comps if c.get('type') == 'V'] + [0.0])
    n_steps = min(2000, max(500, int(t_stop * max_freq * 40)))
    dt = t_stop / n_steps
    pick_node = int(out_node) if (out_node is not None and 1 <= int(out_node) <= num_nodes) else num_nodes

    curves = []
    times_out = []
    for sv in vals:
        d_copy = copy.deepcopy(data)
        for c in d_copy['components']:
            if str(c.get('id')) == str(target.get('id')):
                _apply_param(c, param, sv)
                break
        ckt = build_circuit(d_copy, seed=1)
        r = ckt.run_transient(t_stop=t_stop, dt_base=dt)
        t_arr = np.asarray(r[0], dtype=float)
        y_arr = np.asarray(r[1][pick_node], dtype=float)
        stride = max(1, len(t_arr) // 400)
        if not times_out:
            times_out = t_arr[::stride].tolist()
        y_ds = y_arr[::stride]
        tail = y_arr[len(y_arr) // 2:]
        curves.append({
            'value': round(sv, 6),
            'label': f"{target.get('part', target.get('type'))}.{param}={sv:.4g}",
            'y': [round(float(x), 5) for x in y_ds],
            'vmax': round(float(np.max(tail)), 4),
            'vmin': round(float(np.min(tail)), 4),
            'vrms': round(float(np.sqrt(np.mean(tail ** 2))), 4),
            'vavg': round(float(np.mean(tail)), 4),
            'converged': bool(r[-1])
        })

    return {
        'status': 'success',
        'engine': 'param_sweep',
        'comp_id': target.get('id'),
        'comp_part': target.get('part', target.get('type')),
        'param': param,
        'out_node': pick_node,
        'times': [round(float(x), 7) for x in times_out],
        'curves': curves
    }


def run_monte_carlo(data, runs=10, tol_pct=5.0, out_node=None, seed=42):
    """محرك مونت كارلو (.MC): ينفذ عدة محاكيات بتفاوت عشوائي للمقاومات والمكثفات والملفات والزينر لاستخراج غلاف أسوأ حالة."""
    comps = data.get('components', [])
    if not comps:
        raise ValueError('الدائرة فارغة.')
    num_nodes = max(1, int(data.get('num_nodes', 1)))
    runs = max(3, min(25, int(runs)))
    tol = max(0.5, min(30.0, float(tol_pct))) / 100.0
    pick_node = int(out_node) if (out_node is not None and 1 <= int(out_node) <= num_nodes) else num_nodes

    t_stop = max(parse_eng_val(data.get('t_stop', 0.02)), 1e-5)
    max_freq = max([parse_eng_val(c.get('freq', 0)) for c in comps if c.get('type') == 'V'] + [0.0])
    n_steps = min(1600, max(400, int(t_stop * max_freq * 36)))
    dt = t_stop / n_steps

    rng = random.Random(int(seed))
    traces = []
    rms_vals = []
    times_ref = None

    for i_run in range(runs):
        d_copy = copy.deepcopy(data)
        d_copy['monte_carlo'] = False
        if i_run > 0:
            for c in d_copy['components']:
                if c.get('type') in ('R', 'C', 'CELEC', 'L', 'POT', 'POT3', 'Z'):
                    base_v = parse_eng_val(c.get('val', 0))
                    if base_v > 0:
                        c['val'] = base_v * rng.uniform(1.0 - tol, 1.0 + tol)
        ckt = build_circuit(d_copy, seed=i_run + 1)
        r = ckt.run_transient(t_stop=t_stop, dt_base=dt)
        t_arr = np.asarray(r[0], dtype=float)
        y_arr = np.asarray(r[1][pick_node], dtype=float)
        stride = max(1, len(t_arr) // 320)
        if times_ref is None:
            times_ref = t_arr[::stride]
        y_ds = y_arr[::stride][:len(times_ref)]
        traces.append(y_ds)
        tail = y_arr[len(y_arr) // 2:]
        rms_vals.append(float(np.sqrt(np.mean(tail ** 2))))

    mat = np.vstack(traces)
    nominal = mat[0]
    mean_env = np.mean(mat, axis=0)
    min_env = np.min(mat, axis=0)
    max_env = np.max(mat, axis=0)
    std_env = np.std(mat, axis=0)

    rms_arr = np.asarray(rms_vals)
    nom_rms = max(1e-6, abs(rms_vals[0]))
    spread_pct = float((np.max(rms_arr) - np.min(rms_arr)) / nom_rms * 100.0)

    return {
        'status': 'success',
        'engine': 'monte_carlo',
        'runs': runs,
        'tol_pct': round(tol * 100.0, 2),
        'out_node': pick_node,
        'times': [round(float(x), 7) for x in times_ref],
        'nominal': [round(float(x), 5) for x in nominal],
        'mean': [round(float(x), 5) for x in mean_env],
        'min_env': [round(float(x), 5) for x in min_env],
        'max_env': [round(float(x), 5) for x in max_env],
        'traces': [[round(float(x), 5) for x in row] for row in mat[:12]],
        'stats': {
            'nominal_rms': round(rms_vals[0], 4),
            'mean_rms': round(float(np.mean(rms_arr)), 4),
            'min_rms': round(float(np.min(rms_arr)), 4),
            'max_rms': round(float(np.max(rms_arr)), 4),
            'std_rms': round(float(np.std(rms_arr)), 5),
            'max_sigma_v': round(float(np.max(std_env)), 5),
            'spread_pct': round(spread_pct, 3)
        }
    }


def run_fourier_pq(data, out_node=None):
    """محرك فورييه وجودة القدرة (.FOUR): يحسب التوافقيات H1..H10، THD%، معامل التموج Ripple%، معامل القمة CF، وTrue RMS."""
    comps = data.get('components', [])
    num_nodes = max(1, int(data.get('num_nodes', 1)))
    pick_node = int(out_node) if (out_node is not None and 1 <= int(out_node) <= num_nodes) else num_nodes

    t_stop = max(parse_eng_val(data.get('t_stop', 0.04)), 1e-5)
    max_freq = max([parse_eng_val(c.get('freq', 0)) for c in comps if c.get('type') == 'V'] + [0.0])
    n_steps = min(8000, max(2048, int(t_stop * max_freq * 80)))
    dt = t_stop / n_steps

    ckt = build_circuit(data, seed=1)
    r = ckt.run_transient(t_stop=t_stop, dt_base=dt)
    t = np.asarray(r[0], dtype=float)
    y = np.asarray(r[1][pick_node], dtype=float)

    # نستخدم الحالة المستقرة (النصف الثاني) على عدد صحيح من الدورات مثل SPICE .FOUR لمنع تسرب الطيف
    i0 = len(y) // 3
    ts = t[i0:]
    ys = y[i0:]
    n = len(ys)
    dt_s = (ts[-1] - ts[0]) / max(1, n - 1)
    if max_freq > 0 and (ts[-1] - ts[0]) * max_freq >= 1.0:
        ncyc = max(1, int((ts[-1] - ts[0]) * max_freq))
        pts_c = int(round((ncyc / max_freq) / max(1e-15, dt_s)))
        if 8 <= pts_c < len(y):
            ts = t[-(pts_c + 1):-1]
            ys = y[-(pts_c + 1):-1]
            n = len(ys)
            dt_s = (ts[-1] - ts[0]) / max(1, n - 1)

    v_dc = float(np.mean(ys))
    v_rms = float(np.sqrt(np.mean(ys ** 2)))
    v_ac_rms = float(np.sqrt(max(0.0, v_rms ** 2 - v_dc ** 2)))
    v_max = float(np.max(ys))
    v_min = float(np.min(ys))
    v_pp = v_max - v_min
    v_peak = max(abs(v_max), abs(v_min))
    crest_factor = (v_peak / v_rms) if v_rms > 1e-9 else 0.0
    ripple_pct = (v_ac_rms / abs(v_dc) * 100.0) if abs(v_dc) > 1e-6 else None

    win = 0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(n) / max(1, n - 1))
    sw = float(np.sum(win))
    spec = np.fft.rfft((ys - v_dc) * win)
    freqs = np.fft.rfftfreq(n, d=dt_s)
    mags = 2.0 * np.abs(spec) / max(1e-12, sw)

    f0 = max_freq if max_freq > 0 else 0.0
    if len(mags) > 2:
        k_pk = int(np.argmax(mags[1:]) + 1)
        if f0 <= 0 or (mags[k_pk] > 1e-5 and abs(freqs[k_pk] - f0) > 2.0 * freqs[1]):
            f0 = float(freqs[k_pk]) if mags[k_pk] > 1e-6 else f0

    harmonics = []
    thd_pct = None
    if f0 > 0 and n > 8:
        f_nyq = 0.5 / dt_s
        use_rect = (max_freq > 0 and abs(f0 - max_freq) < 0.02 * max_freq)
        w_dft = np.ones(n, dtype=float) if use_rect else win
        sw_dft = float(np.sum(w_dft))

        def tone_amp_ph(freq_hz):
            ang = 2.0 * np.pi * freq_hz * ts
            re_v = float(np.sum(w_dft * (ys - v_dc) * np.cos(ang)))
            im_v = float(-np.sum(w_dft * (ys - v_dc) * np.sin(ang)))
            amp = 2.0 * math.hypot(re_v, im_v) / max(1e-12, sw_dft)
            ph = math.degrees(math.atan2(im_v, re_v))
            return amp, ph

        v1, p1 = tone_amp_ph(f0)
        s2 = 0.0
        for h in range(1, 11):
            fh = h * f0
            if fh >= f_nyq * 0.92:
                break
            vh, ph = tone_amp_ph(fh)
            if h >= 2:
                s2 += vh * vh
            rel_pct = (vh / v1 * 100.0) if v1 > 1e-9 else 0.0
            db = 20.0 * math.log10(max(1e-9, vh / max(v1, 1e-9)))
            harmonics.append({
                'order': h,
                'freq_hz': round(fh, 2),
                'amp_v': round(vh, 5),
                'rms_v': round(vh / math.sqrt(2.0), 5),
                'phase_deg': round(ph, 2),
                'rel_pct': round(rel_pct, 3),
                'db': round(db, 2)
            })
        if v1 > 1e-7:
            thd_pct = round(math.sqrt(s2) / v1 * 100.0, 3)

    total_power_w = round(sum(float(v) for v in (r[3] or {}).values()), 4)
    return {
        'status': 'success',
        'engine': 'fourier_pq',
        'out_node': pick_node,
        'fundamental_hz': round(f0, 3),
        'v_dc': round(v_dc, 4),
        'v_rms': round(v_rms, 4),
        'v_ac_rms': round(v_ac_rms, 4),
        'v_pp': round(v_pp, 4),
        'crest_factor': round(crest_factor, 3),
        'ripple_pct': None if ripple_pct is None else round(ripple_pct, 3),
        'thd_pct': thd_pct,
        'total_power_w': total_power_w,
        'harmonics': harmonics
    }


def run_stability_analysis(data, out_node=None, f_start=1.0, f_stop=1e6, points=160):
    """محرك الاستقرار والتردد (.AC Bode): يحسب الكسب والطور، عرض النطاق -3dB، هامش الطور PM، وهامش الكسب GM."""
    num_nodes = max(1, int(data.get('num_nodes', 1)))
    pick_node = int(out_node) if (out_node is not None and 1 <= int(out_node) <= num_nodes) else num_nodes

    ckt = build_circuit(data, seed=1)
    freqs, mags_all, phases_all, _ = ckt.run_ac_bode_and_stability(
        f_start=float(f_start), f_stop=float(f_stop), points=int(points)
    )
    f = np.asarray(freqs, dtype=float)
    m = np.asarray(mags_all[pick_node - 1], dtype=float)
    p = np.asarray(phases_all[pick_node - 1], dtype=float)

    ipk = int(np.argmax(m))
    peak_db = float(m[ipk])
    peak_hz = float(f[ipk])
    lvl_3db = peak_db - 3.0

    def log_interp(i, j, y_arr, target):
        denom = (y_arr[j] - y_arr[i]) or 1e-30
        frac = (target - y_arr[i]) / denom
        return float(10.0 ** (math.log10(f[i]) + frac * (math.log10(f[j]) - math.log10(f[i]))))

    fl_hz = fh_hz = None
    for i in range(ipk, 0, -1):
        if m[i - 1] < lvl_3db <= m[i]:
            fl_hz = log_interp(i - 1, i, m, lvl_3db)
            break
    for i in range(ipk, len(m) - 1):
        if m[i] >= lvl_3db > m[i + 1]:
            fh_hz = log_interp(i, i + 1, m, lvl_3db)
            break

    f_ugb = pm_deg = None
    for i in range(len(m) - 1):
        if (m[i] >= 0.0 > m[i + 1]) or (m[i] <= 0.0 < m[i + 1]):
            f_ugb = log_interp(i, i + 1, m, 0.0)
            frac = (0.0 - m[i]) / ((m[i + 1] - m[i]) or 1e-30)
            ph_at_0 = float(p[i] + frac * (p[i + 1] - p[i]))
            pm_deg = 180.0 + ((ph_at_0 + 180.0) % 360.0 - 180.0)
            break

    f_180 = gm_db = None
    for i in range(len(p) - 1):
        if (p[i] >= -180.0 > p[i + 1]) or (p[i] <= -180.0 < p[i + 1]):
            f_180 = log_interp(i, i + 1, p, -180.0)
            frac = (-180.0 - p[i]) / ((p[i + 1] - p[i]) or 1e-30)
            mag_at_180 = float(m[i] + frac * (m[i + 1] - m[i]))
            gm_db = -mag_at_180
            break

    if pm_deg is None:
        verdict = 'مستقر (لا يوجد عبور 0dB حرج)' if peak_db <= 0.1 else 'تحقق من التغذية العكسية'
    elif pm_deg >= 45.0:
        verdict = f'مستقر جداً ✅ (PM = {pm_deg:.1f}°)'
    elif pm_deg > 10.0:
        verdict = f'استقرار حدي ⚠ (PM = {pm_deg:.1f}° — يوجد رنين/Overshoot)'
    else:
        verdict = f'غير مستقر / متذبذب ❌ (PM = {pm_deg:.1f}°)'

    return {
        'status': 'success',
        'engine': 'ac_bode',
        'out_node': pick_node,
        'freqs': [round(float(x), 4) for x in f],
        'mags_db': [round(float(x), 3) for x in m],
        'phases_deg': [round(float(x), 2) for x in p],
        'metrics': {
            'peak_db': round(peak_db, 3),
            'peak_hz': round(peak_hz, 2),
            'fl_hz': None if fl_hz is None else round(fl_hz, 2),
            'fh_hz': None if fh_hz is None else round(fh_hz, 2),
            'f_ugb_hz': None if f_ugb is None else round(f_ugb, 2),
            'phase_margin_deg': None if pm_deg is None else round(pm_deg, 2),
            'gain_margin_db': None if gm_db is None else round(gm_db, 2),
            'verdict': verdict
        },
        'notes': getattr(ckt, 'ac_notes', [])
    }
