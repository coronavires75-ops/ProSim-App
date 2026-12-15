"""تصدير الدائرة إلى SPICE netlist صالح (ngspice / LTspice / PSpice) بنفس باراميترات النماذج المستخدمة في المحاكاة،
ليمكن تشغيله مباشرة عبر ngspice_bridge أو مقارنته مع أي محاكي SPICE معروف. العناصر التي لا مقابل مباشر لها تُكتب كتعليق واضح."""
import math
from models import resolve as resolve_model, VT, spice_num


def _num(v, d=0.0):
    """قيم الواجهة بنفس اصطلاح ProSim/Proteus (M = ميجا ، m = ملّي) — spice_num يعتبر M ملّي (اصطلاح SPICE) فكان 1M يُصدَّر 1mΩ"""
    try:
        if v is None or v == '':
            return d
        if not isinstance(v, str):
            return float(v)
        from app import parse_eng_val
        return parse_eng_val(v)
    except Exception:
        try:
            return spice_num(v)
        except Exception:
            return d


def _fmt(x):
    return repr(float(x)) if not float(x).is_integer() or abs(x) > 1e15 else str(int(x))


def _src(c, ac_drive=False):
    dc, amp, f = _num(c.get('dc')), _num(c.get('amp')), _num(c.get('freq'))
    wave = str(c.get('wave', 'sine')).lower()
    ph = _num(c.get('phase'))
    dly = _num(c.get('delay'))
    ac_tag = ' AC 1' if ac_drive else ''
    if f <= 0 or amp == 0:
        return f"DC {_fmt(dc if dc != 0 else _num(c.get('val')))}{ac_tag}"
    T = 1.0 / f
    if wave in ('square', 'pulse'):
        duty = _num(c.get('duty'), 0.5 if wave == 'square' else 0.25)
        if duty > 1:
            duty /= 100.0
        duty = duty if 0 < duty < 1 else (0.5 if wave == 'square' else 0.25)
        return f"PULSE({_fmt(dc)} {_fmt(dc + amp)} {_fmt(dly)} 1n 1n {_fmt(T * duty - 2e-9)} {_fmt(T)}){ac_tag}"
    if wave == 'triangle':
        return f"PWL(0 {_fmt(dc)} {_fmt(T / 4)} {_fmt(dc + amp)} {_fmt(3 * T / 4)} {_fmt(dc - amp)} {_fmt(T)} {_fmt(dc)}) r=0{ac_tag}"
    return f"SIN({_fmt(dc)} {_fmt(amp)} {_fmt(f)} {_fmt(dly)} 0 {_fmt(ph)}){ac_tag}"


def _dmodel(name, p):
    parts = [f"IS={p.get('Is', 2.55e-9):.6g}", f"N={p.get('n', 1.75):.6g}", f"RS={p.get('rs', 0.05):.6g}"]
    if p.get('bv'):
        parts += [f"BV={p['bv']:.6g}", "IBV=1m"]
    for k, nm in (('cjo', 'CJO'), ('vj', 'VJ'), ('mj', 'M'), ('tt', 'TT')):
        if p.get(k):
            parts.append(f"{nm}={p[k]:.6g}")
    return f".model {name} D({' '.join(parts)})"


def spice_netlist(data, part_models=None, include_analysis=True, ac_source_id=None):
    part_models = part_models or {}
    comps = [c for c in data.get('components', []) if c.get('type') != 'GND']
    t_stop = _num(data.get('t_stop'), 0.01) or 0.01
    uic = bool(data.get('uic', False))
    lines = ['* ProSim export — SPICE netlist (ngspice / LTspice / PSpice)', '* node 0 = GND', '']
    models, notes = {}, []
    for c in comps:
        t = c.get('type')
        i = c.get('id')
        p = [int(x) for x in c.get('pins', [])]
        part = str(c.get('part', t))
        val = c.get('val')

        def need(n):
            return len(p) >= n

        if t in ('VMETER', 'PROBE', 'OSC', 'LOGIC_PROBE'):
            lines.append(f"* METER #{i} ({t}) on nodes {p}")
            continue
        elif t in ('R', 'FUSE', 'LDR', 'NTC') and need(2):
            r_val = max(_num(val, 1000.0), 1e-6)
            if t == 'LDR' and c.get('lux') not in (None, ''):
                lux = max(0.01, _num(c['lux'], 10.0))
                r_val = min(_num(c.get('rdark', '1Meg'), 1e6), r_val * (lux / 10.0) ** (-_num(c.get('gamma', 0.7), 0.7)))
            elif t == 'NTC' and c.get('temp') not in (None, ''):
                T_k = _num(c['temp'], 25.0) + 273.15
                r_val = r_val * math.exp(_num(c.get('beta', 3950), 3950.0) * (1.0 / T_k - 1.0 / 298.15))
            lines.append(f"R{i} {p[0]} {p[1]} {_fmt(max(r_val, 1e-6))}")
        elif t == 'POT3' and need(3):
            pct = max(0.001, min(0.999, _num(c.get('pct'), 50.0) / 100.0))
            rt = _num(val, 10000.0)
            lines += [f"R{i}a {p[0]} {p[2]} {_fmt(max(rt * pct, 1e-3))}", f"R{i}b {p[2]} {p[1]} {_fmt(max(rt * (1 - pct), 1e-3))}"]
        elif t == 'POT' and need(2):
            pct = max(0.001, min(1.0, _num(c.get('pct'), 50.0) / 100.0))
            lines.append(f"R{i} {p[0]} {p[1]} {_fmt(max(_num(val, 10000.0) * pct, 1e-3))}")
        elif t in ('C', 'CELEC') and need(2):
            lines.append(f"C{i} {p[0]} {p[1]} {_fmt(_num(val, 1e-6))}")
        elif t == 'L' and need(2):
            lines.append(f"L{i} {p[0]} {p[1]} {_fmt(_num(val, 1e-3))}")
        elif t == 'V' and need(2):
            lines.append(f"V{i} {p[0]} {p[1]} {_src(c, ac_drive=(ac_source_id == i))}")
        elif t == 'VCC' and need(1):
            ac_tag = ' AC 1' if ac_source_id == i else ''
            lines.append(f"V{i} {p[0]} 0 DC {_fmt(_num(val, 5.0))}{ac_tag}")
        elif t == 'I' and need(2):
            lines.append(f"I{i} {p[0]} {p[1]} DC {_fmt(_num(val))}")
        elif t == 'AMMETER' and need(2):
            lines.append(f"Vam{i} {p[0]} {p[1]} DC 0   ; ammeter")
        elif t in ('SW', 'PUSH_BTN') and need(2):
            closed = c.get('closed', True)
            lines.append(f"R{i} {p[0]} {p[1]} {'0.01' if closed else '1e9'}   ; {t} {'closed' if closed else 'open'}")
        elif t == 'SW_SPDT' and need(3):
            closed = c.get('closed', True)
            lines += [
                f"R{i}a {p[0]} {p[1]} {'0.01' if closed else '1e9'}",
                f"R{i}b {p[0]} {p[2]} {'1e9' if closed else '0.01'}"
            ]
        elif t == 'BRIDGE' and need(4):
            nm = f"DBR_{i}"
            models[nm] = f".model {nm} D(IS=2.55e-9 N=1.75 RS=0.05)"
            ac1, ac2, dcp, dcm = p[0], p[1], p[2], p[3]
            lines += [
                f"D{i}a {ac1} {dcp} {nm}",
                f"D{i}b {ac2} {dcp} {nm}",
                f"D{i}c {dcm} {ac1} {nm}",
                f"D{i}d {dcm} {ac2} {nm}",
            ]
        elif t == 'D' and need(2):
            mp, note = resolve_model(c, 'D', part, part_models.get(part))
            nm = f"D_{i}"
            models[nm] = _dmodel(nm, mp)
            lines.append(f"D{i} {p[0]} {p[1]} {nm}")
        elif t == 'LED' and need(2):
            import solver as S
            mp, note = resolve_model(c, 'LED', part, part_models.get(part, 1.85))
            el = {'vf': mp.get('vf', 1.85)}
            el.update({k: mp[k] for k in ('Is', 'n', 'rs') if k in mp})
            Is, nvt, rs = S._led_params(el)
            nm = f"LED_{i}"
            models[nm] = f".model {nm} D(IS={Is:.6g} N={nvt / S.VT_THERMAL:.6g} RS={rs:.6g})"
            lines.append(f"D{i} {p[0]} {p[1]} {nm}")
        elif t == 'Z' and need(2):
            from models import zener_rz
            mp, note = resolve_model(c, 'Z', part, part_models.get(part, _num(val, 5.1)))
            vz = float(mp.get('val', _num(val, 5.1)))
            rz = float(mp.get('rz', zener_rz(vz)))
            nm = f"DZ_{i}"
            models[nm] = f".model {nm} D(IS=1n N=1.7 RS=0.5 BV={vz:.6g} IBV=20m NBV={rz * 0.02 / VT:.4g})"
            lines.append(f"D{i} {p[0]} {p[1]} {nm}   ; zener: anode=pin0, cathode=pin1 (نفس اتجاه المحاكي)")
        elif t == 'Q' and need(3):
            mp, note = resolve_model(c, 'Q', part, part_models.get(part))
            nm = f"Q_{i}"
            kind = 'PNP' if str(mp.get('pol', 'NPN')).upper().startswith('P') else 'NPN'
            _vaf = float(mp.get('vaf', 100))
            _vafs = f" VAF={_vaf:.6g}" if math.isfinite(_vaf) and _vaf > 0 else ''
            _ex = ''.join(
                f" {nm2}={mp[k]:.6g}"
                for k, nm2 in (('ikf', 'IKF'), ('rb', 'RB'), ('rc', 'RC'), ('re', 'RE'),
                               ('cje', 'CJE'), ('vje', 'VJE'), ('mje', 'MJE'),
                               ('cjc', 'CJC'), ('vjc', 'VJC'), ('mjc', 'MJC'), ('tf', 'TF'), ('tr', 'TR'))
                if mp.get(k)
            )
            models[nm] = f".model {nm} {kind}(IS={mp.get('Is', 1.4e-14):.6g} BF={mp.get('bf', 200):.6g} BR={mp.get('br', 4):.6g}{_vafs} NF={mp.get('nf', 1):.6g}{_ex})"
            lines.append(f"Q{i} {p[1]} {p[0]} {p[2]} {nm}")       # c b e  (pins: B,C,E)
        elif t == 'M' and need(3):
            mp, note = resolve_model(c, 'M', part, part_models.get(part))
            nm = f"M_{i}"
            kind = 'PMOS' if str(mp.get('pol', 'N')).upper().startswith('P') else 'NMOS'
            vto = (-1 if kind == 'PMOS' else 1) * float(mp.get('vth', 2.5))
            _ex = ''.join(
                f" {nm2}={mp[k]:.6g}"
                for k, nm2 in (('rd', 'RD'), ('rs', 'RS'), ('cgs', 'CGSO'), ('cgd', 'CGDO'), ('cbd', 'CBD'))
                if mp.get(k)
            )
            models[nm] = f".model {nm} {kind}(LEVEL=1 VTO={vto:.6g} KP={mp.get('kp', 2.0):.6g} LAMBDA={mp.get('lambda', 0.01):.6g}{_ex})"
            lines.append(f"M{i} {p[1]} {p[0]} {p[2]} {p[2]} {nm}")  # d g s b  (pins: G,D,S)
        elif t == 'OP' and need(3):
            from solver import ProSpiceBDF2Solver as _S
            _el = {k: _num(c.get(k)) for k in ('gain', 'vsat', 'vpos', 'vneg') if c.get(k) not in (None, '')}
            A, hi, lo = _S._op_rails(None, _el)
            mid, half = (hi + lo) / 2, (hi - lo) / 2
            lines.append(f"B{i} {p[2]} 0 V={mid:.6g}+{half:.6g}*tanh(({A:.6g}*(V({p[0]})-V({p[1]}))-({mid:.6g}))/{half:.6g})   ; op-amp: نفس نموذج المحاكي (كسب {A:g}، خرج {lo:g}..{hi:g}V)")
        elif t == 'VCVS' and need(4):
            g_v = _num(c.get('gain', val), 2.0)
            lines.append(f"E{i} {p[0]} {p[1]} {p[2]} {p[3]} {_fmt(g_v)}")
        elif t == 'VCCS' and need(4):
            g_m = _num(c.get('gain', val), 0.01)
            lines.append(f"G{i} {p[0]} {p[1]} {p[2]} {p[3]} {_fmt(g_m)}")
        elif t in ('LAMP', 'BUZZER') and need(2):
            lines.append(f"R{i} {p[0]} {p[1]} {_fmt(max(_num(val, 14.4 if t == 'LAMP' else 120.0), 1.0))}   ; {t}")
        elif t == 'CRYSTAL' and need(2):
            f0 = max(1e3, _num(val, 1e6))
            cm = _num(c.get('cm'), 20e-15) or 20e-15
            lm = 1.0 / (((2.0 * math.pi * f0) ** 2) * cm)
            rm = _num(c.get('rm'), 25.0) or 25.0
            c0 = _num(c.get('c0'), 5e-12) or 5e-12
            lines += [
                f"R{i}x {p[0]} xtal_{i}a {_fmt(rm)}",
                f"L{i}x xtal_{i}a xtal_{i}b {lm:.6g}",
                f"C{i}x xtal_{i}b {p[1]} {cm:.6g}",
                f"C{i}p {p[0]} {p[1]} {c0:.6g}   ; CRYSTAL {f0:g}Hz BVD"
            ]
        elif t == 'TRF' and need(4):
            n_t = _num(c.get('ratio', val), 0.055) or 0.055
            lp = max(0.01, _num(c.get('lm', 10.0), 10.0))
            ls = lp * n_t * n_t
            lines += [
                f"L{i}p {p[0]} {p[1]} {_fmt(lp)}",
                f"L{i}s {p[2]} {p[3]} {ls:.6g}",
                f"K{i} L{i}p L{i}s 0.9999",
                f"* TRF{i}: coupled inductors (Lp={lp:g}H, n={n_t})"
            ]
        else:
            notes.append(f"* NOT EXPORTED: #{i} {t} '{part}' (no direct SPICE equivalent in this export)")

    lines += [''] + list(models.values()) + [''] + notes
    if include_analysis:
        uic_str = ' uic' if uic else ''
        lines += [
            '',
            '.options reltol=1e-4 abstol=1e-12 vntol=1e-7',
            f".tran {t_stop / 2000:.6g} {t_stop:.6g}{uic_str}",
            '.end'
        ]
    return '\n'.join(lines)
