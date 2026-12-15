"""جسر محرك ngspice الحقيقي (SPICE3 / XSPICE — نفس عائلة محرك Proteus):
يكتشف وجود ngspice تلقائياً على Windows / Linux / Termux، يحوّل الدائرة عبر spice_export،
يشغّل المحاكاة الزمنية (Transient) أو الترددية (AC Bode)، ويوفر أداة مقارنة الدقة مع محرك ProSim الداخلي."""
import os
import re
import math
import time
import shutil
import tempfile
import subprocess
import numpy as np
from spice_export import spice_netlist, _num

_CACHED_BIN = None
_CACHED_VER = None


def find_ngspice(force_refresh=False):
    """يبحث عن الملف التنفيذي لـ ngspice في متغير البيئة و PATH والمسارات الشائعة (Windows / Termux / Linux / macOS)."""
    global _CACHED_BIN
    if _CACHED_BIN is not None and not force_refresh:
        return _CACHED_BIN if _CACHED_BIN != '' else None

    candidates = []
    env_bin = os.environ.get('NGSPICE_PATH', '').strip()
    if env_bin:
        candidates.append(env_bin)

    for name in ('ngspice', 'ngspice_con', 'ngspice_con.exe', 'ngspice.exe'):
        w = shutil.which(name)
        if w:
            candidates.append(w)

    common_paths = [
        '/data/data/com.termux/files/usr/bin/ngspice',
        '/usr/bin/ngspice',
        '/usr/local/bin/ngspice',
        '/opt/homebrew/bin/ngspice',
        r'C:\Spice64\bin\ngspice_con.exe',
        r'C:\Spice64\bin\ngspice.exe',
        r'C:\Program Files\Spice64\bin\ngspice_con.exe',
        r'C:\Program Files\ngspice\bin\ngspice_con.exe',
        os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bin', 'ngspice_con.exe'),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bin', 'ngspice'),
    ]
    candidates.extend(common_paths)

    for path in candidates:
        if path and os.path.isfile(path):
            _CACHED_BIN = path
            return path

    _CACHED_BIN = ''
    return None


def is_available():
    return find_ngspice() is not None


def ngspice_status(force_refresh=False):
    """يرجع حالة تثبيت ngspice وإصداره وإرشادات التثبيت السريع."""
    global _CACHED_VER
    bin_path = find_ngspice(force_refresh=force_refresh)
    ver = None
    if bin_path:
        if _CACHED_VER and not force_refresh:
            ver = _CACHED_VER
        else:
            try:
                p = subprocess.run([bin_path, '--version'], capture_output=True, text=True, timeout=5)
                out = (p.stdout or '') + '\n' + (p.stderr or '')
                m = re.search(r'ngspice[-\s]*(\d+(?:\.\d+)*)', out, re.I)
                ver = m.group(1) if m else (out.strip().splitlines()[0][:60] if out.strip() else 'detected')
                _CACHED_VER = ver
            except Exception:
                ver = 'available'
    return {
        'available': bool(bin_path),
        'path': bin_path,
        'version': ver,
        'install_hint': {
            'termux': 'pkg update && pkg install ngspice',
            'linux': 'sudo apt install ngspice',
            'macos': 'brew install ngspice',
            'windows': 'حمّل ngspice من sourceforge.net/projects/ngspice وضعه في C:\\Spice64\\bin أو أضفه إلى PATH'
        }
    }


def check_spice_compatibility(data, part_models=None):
    """يتحقق هل جميع قطع الدائرة قابلة للتشغيل المباشر على ngspice."""
    net = spice_netlist(data, part_models=part_models, include_analysis=False)
    unsupported = []
    for line in net.splitlines():
        if line.startswith('* NOT EXPORTED:'):
            unsupported.append(line.replace('* NOT EXPORTED:', '').strip())
    return (len(unsupported) == 0), unsupported, net


def _pick_ac_source_id(comps):
    """يختار المصدر المُحرِّك لتحليل AC Bode (نفس منطق solver.py)."""
    for c in comps:
        if c.get('type') == 'V' and (_num(c.get('freq')) > 0 or _num(c.get('amp')) > 0):
            return c.get('id')
    for c in comps:
        if c.get('type') in ('V', 'VCC'):
            return c.get('id')
    return None


def build_ngspice_deck(data, part_models=None, mode='transient', out_path='out.txt', points=2000):
    """يبني ملف .cir كامل مع أوامر .control لحفظ جهود العقد 1..num_nodes في ملف نصي."""
    num_nodes = max(1, int(data.get('num_nodes', 1)))
    comps = data.get('components', [])
    t_stop = max(_num(data.get('t_stop'), 0.04) or 0.04, 1e-6)
    uic_str = ' uic' if data.get('uic') else ''
    ac_id = _pick_ac_source_id(comps) if mode == 'bode' else None

    body = spice_netlist(data, part_models=part_models, include_analysis=False, ac_source_id=ac_id)
    safe_out = out_path.replace('\\', '/')

    if mode == 'bode':
        vecs = ' '.join(f'vr({k}) vi({k})' for k in range(1, num_nodes + 1))
        ctrl = [
            '',
            '.options reltol=1e-4 abstol=1e-12 vntol=1e-7',
            '.ac dec 26 1 1meg',
            '.control',
            'set wr_singlescale',
            'run',
            f'wrdata {safe_out} {vecs}',
            'quit',
            '.endc',
            '.end'
        ]
    else:
        max_freq = max([_num(c.get('freq')) for c in comps if c.get('type') == 'V'] + [0.0])
        steps = max(int(points), int(t_stop * max_freq * 80))
        steps = min(steps, 12000)
        dt = t_stop / max(200, steps)
        vecs = ' '.join(f'v({k})' for k in range(1, num_nodes + 1))
        ammeters = [c for c in comps if c.get('type') == 'AMMETER' and len(c.get('pins', [])) >= 2]
        if ammeters:
            vecs += ' ' + ' '.join(f'i(Vam{c["id"]})' for c in ammeters)
        from solver import ProSpiceBDF2Solver as _S_m
        dc_motors = [c for c in comps if c.get('type') == 'MOTOR' and len(c.get('pins', [])) >= 2 and _S_m._motor_profile(c)['kind'] not in ('INDUCTION', 'SYNC')]
        if dc_motors:
            vecs += ' ' + ' '.join(f'v(m{c["id"]}_w) i(Vm{c["id"]})' for c in dc_motors)
        ctrl = [
            '',
            '.options reltol=1e-4 abstol=1e-12 vntol=1e-7 method=gear',
            f'.tran {dt:.6g} {t_stop:.6g} 0 {dt:.6g}{uic_str}',
            '.control',
            'set wr_singlescale',
            'run',
            f'wrdata {safe_out} {vecs}',
            'quit',
            '.endc',
            '.end'
        ]
    return body + '\n' + '\n'.join(ctrl) + '\n'


def parse_wrdata_matrix(path, expected_vecs):
    """يقرأ مخرجات wrdata سواء بصيغة singlescale (عمود مقياس + V أعمدة) أو أزواج (2*V عمود)."""
    rows = []
    with open(path, encoding='utf-8', errors='ignore') as fh:
        for line in fh:
            s = line.strip()
            if not s or not re.match(r'^[-+]?\d', s):
                continue
            parts = s.split()
            try:
                rows.append([float(x) for x in parts])
            except ValueError:
                continue
    if not rows:
        raise RuntimeError('ملف نتائج ngspice فارغ — ربما فشلت المحاكاة في التقارب.')
    arr = np.array(rows, dtype=float)
    ncols = arr.shape[1]
    if ncols == expected_vecs + 1:
        scale = arr[:, 0]
        cols = [arr[:, 1 + k] for k in range(expected_vecs)]
        return scale, cols
    if ncols == expected_vecs * 2:
        scale = arr[:, 0]
        cols = [arr[:, 2 * k + 1] for k in range(expected_vecs)]
        return scale, cols
    # Fallback: take first column as scale and remaining available columns
    scale = arr[:, 0]
    cols = [arr[:, min(1 + k, ncols - 1)] for k in range(expected_vecs)]
    return scale, cols


def _postprocess_transient(data, times_raw, v_cols, i_cols):
    """يحوّل مصفوفات ngspice إلى نفس بنية JSON الخاصة بـ ProSim (مع resampling منتظم، LED، قدرة، أميتر، FFT)."""
    comps = data.get('components', [])
    num_nodes = max(1, int(data.get('num_nodes', 1)))
    t_stop = max(_num(data.get('t_stop'), 0.04) or 0.04, 1e-6)
    t_end = float(times_raw[-1])

    # إعادة تقطيع منتظم على شبكة 2001 نقطة للسرعة والتوافق مع الأوسيلوسكوب و FFT
    n_out = min(max(len(times_raw), 401), 2401)
    t_grid = np.linspace(float(times_raw[0]), t_end, n_out)
    v_grid = [np.interp(t_grid, times_raw, col) for col in v_cols[:num_nodes]]

    def node_arr(k):
        if k <= 0 or k > len(v_grid):
            return np.zeros(n_out)
        return v_grid[k - 1]

    # حساب قدرة المقاومات وتيار الليدات والأميترات
    powers = {}
    leds = {}
    ammeters = {}
    ammeters_ac = {}
    import solver as _S

    amm_comps = [c for c in comps if c.get('type') == 'AMMETER' and len(c.get('pins', [])) >= 2]
    for idx_a, c in enumerate(amm_comps):
        if idx_a < len(i_cols):
            ia = np.interp(t_grid, times_raw, i_cols[idx_a])
            tail = ia[int(len(ia) * 0.7):]
            if float(np.ptp(tail)) <= 1e-3 * float(np.max(np.abs(tail))) + 1e-12:
                ammeters[c['id']] = float(ia[-1])
                ammeters_ac[c['id']] = False
            else:
                ammeters[c['id']] = float(np.sqrt(np.mean(ia[len(ia) // 2:] ** 2)))
                ammeters_ac[c['id']] = True

    for c in comps:
        t = c.get('type')
        p = [int(x) for x in c.get('pins', [])]
        if t == 'R' and len(p) >= 2:
            r_val = max(1e-3, _num(c.get('val'), 1000.0))
            vd = node_arr(p[0]) - node_arr(p[1])
            powers[c['id']] = round(float(np.mean((vd ** 2) / r_val)), 4)
        elif t == 'LED' and len(p) >= 2:
            vd_last = float(node_arr(p[0])[-1] - node_arr(p[1])[-1])
            el = {'vf': _num(c.get('vf'), 1.85)}
            for k in ('Is', 'n', 'rs'):
                if c.get(k) not in (None, ''):
                    el[k] = _num(c[k])
            Is, nvt, rs = _S._led_params(el)
            leds[c['id']] = max(0.0, float(_S._diode_iv(vd_last, Is, nvt, rs)[0]))

    # FFT Spectrum
    fft_freqs, fft_mags = [], []
    if n_out > 4 and t_end > float(t_grid[0]):
        dt = (t_end - float(t_grid[0])) / (n_out - 1)
        freqs = np.fft.rfftfreq(n_out, d=dt)
        fft_freqs = freqs[:60].tolist()
        for arr in v_grid:
            sig = arr - np.mean(arr)
            mag = (2.0 / n_out) * np.abs(np.fft.rfft(sig))
            fft_mags.append(mag[:60].tolist())

    aborted = t_end < 0.98 * t_stop
    return {
        'times': t_grid.tolist(),
        'voltages': [arr.tolist() for arr in v_grid],
        'num_steps': n_out - 1,
        'leds': leds,
        'powers': powers,
        'ammeters': ammeters,
        'ammeters_ac': ammeters_ac,
        'fft_freqs': fft_freqs,
        'fft_mags': fft_mags,
        'aborted': aborted,
        't_end': t_end,
    }


def run_ngspice(data, part_models=None, timeout=25):
    """يشغّل محاكاة ngspice الفعلية ويرجع dict مطابق تماماً لبنية /simulate."""
    bin_path = find_ngspice()
    if not bin_path:
        return {'status': 'unavailable', 'message': 'محرك ngspice غير مثبّت على هذا الجهاز (في Termux: pkg install ngspice).'}

    compatible, unsupported, _ = check_spice_compatibility(data, part_models=part_models)
    if not compatible:
        return {
            'status': 'unsupported',
            'message': 'الدائرة تحتوي على عناصر غير مدعومة في التصدير المباشر لـ ngspice: ' + ' | '.join(unsupported[:4]),
            'unsupported': unsupported
        }

    mode = str(data.get('mode', 'transient')).lower()
    num_nodes = max(1, int(data.get('num_nodes', 1)))
    comps = data.get('components', [])
    ammeters = [c for c in comps if c.get('type') == 'AMMETER' and len(c.get('pins', [])) >= 2]

    t0 = time.time()
    tmp_dir = tempfile.mkdtemp(prefix='prosim_ng_')
    try:
        cir_path = os.path.join(tmp_dir, 'circuit.cir')
        out_path = os.path.join(tmp_dir, 'out.txt')
        deck = build_ngspice_deck(data, part_models=part_models, mode=mode, out_path=out_path)
        with open(cir_path, 'w', encoding='utf-8') as fh:
            fh.write(deck)

        proc = subprocess.run([bin_path, '-b', cir_path], capture_output=True, text=True, timeout=timeout, cwd=tmp_dir)
        elapsed = time.time() - t0
        if not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
            err_tail = ((proc.stderr or '') + '\n' + (proc.stdout or '')).strip().splitlines()[-6:]
            return {
                'status': 'error',
                'message': 'فشل ngspice في حل الدائرة: ' + (' | '.join(err_tail) if err_tail else 'لا توجد مخرجات'),
                'netlist': deck
            }

        if mode == 'bode':
            freqs, cols = parse_wrdata_matrix(out_path, expected_vecs=num_nodes * 2)
            mags, phases = [], []
            for k in range(num_nodes):
                vr = cols[2 * k]
                vi = cols[2 * k + 1]
                h = vr + 1j * vi
                mag_db = 20.0 * np.log10(np.maximum(1e-10, np.abs(h)))
                ph_deg = np.degrees(np.unwrap(np.angle(h)))
                mags.append(mag_db.tolist())
                phases.append(ph_deg.tolist())
            return {
                'status': 'success',
                'mode': 'bode',
                'engine': 'ngspice',
                'freqs': freqs.tolist(),
                'mags': mags,
                'phases': phases,
                'poles': [],
                'notes': [f'✅ تحليل AC Bode بواسطة ngspice SPICE3 ({elapsed:.2f}s)']
            }

        from solver import ProSpiceBDF2Solver as _S_m
        dc_motors = [c for c in comps if c.get('type') == 'MOTOR' and len(c.get('pins', [])) >= 2 and _S_m._motor_profile(c)['kind'] not in ('INDUCTION', 'SYNC')]
        expected_vecs = num_nodes + len(ammeters) + 2 * len(dc_motors)
        times_raw, cols = parse_wrdata_matrix(out_path, expected_vecs=expected_vecs)
        post = _postprocess_transient(data, times_raw, cols[:num_nodes], cols[num_nodes:num_nodes + len(ammeters)])
        motors_out = {}
        m_off = num_nodes + len(ammeters)
        for idx_m, mc in enumerate(dc_motors):
            if m_off + 2 * idx_m + 1 < len(cols):
                w_arr = np.maximum(0.0, cols[m_off + 2 * idx_m])
                i_arr = np.abs(cols[m_off + 2 * idx_m + 1])
                mp_m = _S_m._motor_profile(mc)
                rpm_arr = w_arr * 60.0 / (2.0 * math.pi)
                motors_out[mc['id']] = {
                    'omega': float(w_arr[-1]),
                    'angle': 0.0,
                    'rpm': float(rpm_arr[-1]),
                    'torque': float(mp_m['kt'] * i_arr[-1]),
                    'current': float(i_arr[-1]),
                    'kind': mp_m['kind'],
                    'history': {'t': times_raw.tolist()[::max(1, len(times_raw)//200)], 'rpm': rpm_arr.tolist()[::max(1, len(rpm_arr)//200)], 'torque': (mp_m['kt']*i_arr).tolist()[::max(1, len(i_arr)//200)], 'current': i_arr.tolist()[::max(1, len(i_arr)//200)]}
                }
        warnings = []
        if post['aborted']:
            warnings.append(f"توقف ngspice مبكراً عند {post['t_end']*1e3:.2f}ms قبل نهاية زمن المحاكاة.")

        accuracy = {
            'converged': not post['aborted'],
            'engine': 'ngspice',
            'integrator': 'ngspice-SPICE3-gear',
            'verified': not post['aborted'],
            'step_error_pct': 0.0,
            'generic_models': [],
            'unsupported': [],
            'warnings': warnings,
            'model_notes': []
        }
        return {
            'status': 'success',
            'mode': 'transient',
            'engine': 'ngspice',
            'converged': not post['aborted'],
            'times': post['times'],
            'voltages': post['voltages'],
            'num_steps': post['num_steps'],
            'leds': post['leds'],
            'powers': post['powers'],
            'ammeters': post['ammeters'],
            'ammeters_ac': post['ammeters_ac'],
            'motors': motors_out,
            'bcds': {},
            'lcds': {},
            'mcu_logs': [],
            'bus_frames': [],
            'wattmeters': {},
            'fft_freqs': post['fft_freqs'],
            'fft_mags': post['fft_mags'],
            'explanations': [f'✅ تم الحل بمحرك ngspice الحقيقي (SPICE3 / Gear) خلال {elapsed:.2f} ثانية.'],
            'accuracy': accuracy,
            'ngspice_available': True,
        }
    except subprocess.TimeoutExpired:
        return {'status': 'error', 'message': f'انتهت مهلة محرك ngspice ({timeout} ثانية) — الدائرة ثقيلة جداً.'}
    except Exception as e:
        return {'status': 'error', 'message': f'خطأ أثناء تشغيل ngspice: {e}'}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def compare_waveforms(t1, v1_list, t2, v2_list):
    """يقارن جهود العقد بين محركين (ProSim vs ngspice) ويرجع تقرير الفرق RMS و Peak لكل عقدة."""
    t1 = np.asarray(t1, dtype=float)
    t2 = np.asarray(t2, dtype=float)
    t_max = min(float(t1[-1]), float(t2[-1]))
    keep = t1 <= t_max
    t_ref = t1[keep]
    nodes_report = []
    worst_rms = 0.0
    worst_peak = 0.0

    n_nodes = min(len(v1_list), len(v2_list))
    for k in range(n_nodes):
        y1 = np.asarray(v1_list[k], dtype=float)[keep]
        y2 = np.interp(t_ref, t2, np.asarray(v2_list[k], dtype=float))
        scale = max(1e-3, float(np.max(np.abs(y2))), float(np.max(np.abs(y1))))
        # استبعاد عينات القفزات الحادة جداً (حواف 1ns في SPICE مقابل خطوة منفصلة)
        jump = np.zeros(len(y1), dtype=bool)
        if len(y1) > 2:
            dj = np.abs(np.diff(y1)) > 0.25 * scale
            jump[1:] |= dj
            jump[:-1] |= dj
        mask = ~jump if (~jump).sum() > 10 else np.ones(len(y1), dtype=bool)
        rms_err = float(np.sqrt(np.mean((y1[mask] - y2[mask]) ** 2))) / scale * 100.0
        peak_err = float(np.max(np.abs(y1[mask] - y2[mask]))) / scale * 100.0
        worst_rms = max(worst_rms, rms_err)
        worst_peak = max(worst_peak, peak_err)
        nodes_report.append({
            'node': k + 1,
            'rms_err_pct': round(rms_err, 4),
            'peak_err_pct': round(peak_err, 4),
            'prosim_max': round(float(np.max(y1)), 4),
            'ngspice_max': round(float(np.max(y2)), 4),
            'prosim_min': round(float(np.min(y1)), 4),
            'ngspice_min': round(float(np.min(y2)), 4),
            'status': 'PASS' if rms_err < 0.5 else ('GOOD' if rms_err < 2.0 else 'DIFF')
        })

    match_pct = max(0.0, min(100.0, 100.0 - worst_rms))
    verdict = 'EXACT' if worst_rms < 0.5 else ('GOOD' if worst_rms < 2.0 else 'DIFF')
    return {
        'verdict': verdict,
        'match_pct': round(match_pct, 3),
        'worst_rms_err_pct': round(worst_rms, 4),
        'worst_peak_err_pct': round(worst_peak, 4),
        'nodes': nodes_report
    }
