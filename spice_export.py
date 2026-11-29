"""تصدير الدائرة إلى SPICE netlist صالح (ngspice / LTspice / PSpice) بنفس باراميترات النماذج المستخدمة في المحاكاة،
ليمكن مقارنة النتائج مع أي محاكي SPICE معروف. العناصر التي لا مقابل مباشر لها تُكتب كتعليق واضح."""
import math
from models import resolve as resolve_model, VT, spice_num

def _num(v, d=0.0):
    try:
        if v is None or v == '': return d
        return spice_num(v) if isinstance(v, str) else float(v)
    except Exception:
        return d

def _fmt(x):
    return repr(float(x)) if not float(x).is_integer() or abs(x) > 1e15 else str(int(x))

def _src(c):
    dc, amp, f = _num(c.get('dc')), _num(c.get('amp')), _num(c.get('freq'))
    wave = str(c.get('wave', 'sine')).lower(); ph = _num(c.get('phase')); dly = _num(c.get('delay'))
    if f <= 0 or amp == 0:
        return f"DC {_fmt(dc if dc != 0 else _num(c.get('val')))}"
    T = 1.0 / f
    if wave in ('square', 'pulse'):
        duty = _num(c.get('duty'), 0.5 if wave == 'square' else 0.25)
        if duty > 1: duty /= 100.0
        duty = duty if 0 < duty < 1 else (0.5 if wave == 'square' else 0.25)
        return f"PULSE({_fmt(dc)} {_fmt(dc + amp)} {_fmt(dly)} 1n 1n {_fmt(T * duty - 2e-9)} {_fmt(T)})"
    if wave == 'triangle':
        return f"PWL(0 {_fmt(dc)} {_fmt(T / 4)} {_fmt(dc + amp)} {_fmt(3 * T / 4)} {_fmt(dc - amp)} {_fmt(T)} {_fmt(dc)}) r=0"
    return f"SIN({_fmt(dc)} {_fmt(amp)} {_fmt(f)} {_fmt(dly)} 0 {_fmt(ph)})"

def _dmodel(name, p):
    parts = [f"IS={p.get('Is', 2.55e-9):.6g}", f"N={p.get('n', 1.75):.6g}", f"RS={p.get('rs', 0.05):.6g}"]
    if p.get('bv'): parts += [f"BV={p['bv']:.6g}", "IBV=1m"]
    return f".model {name} D({' '.join(parts)})"

def spice_netlist(data, part_models=None):
    part_models = part_models or {}
    comps = [c for c in data.get('components', []) if c.get('type') != 'GND']
    t_stop = _num(data.get('t_stop'), 0.01) or 0.01
    lines = ['* ProSim export — SPICE netlist (ngspice / LTspice / PSpice)', '* node 0 = GND', '']
    models, notes = {}, []
    for c in comps:
        t = c.get('type'); i = c.get('id'); p = [int(x) for x in c.get('pins', [])]; part = str(c.get('part', t)); val = c.get('val')
        def need(n):
            return len(p) >= n
        if t in ('R', 'FUSE', 'LDR', 'NTC') and need(2):
            lines.append(f"R{i} {p[0]} {p[1]} {_fmt(max(_num(val, 1000.0), 1e-6))}")
        elif t == 'POT' and need(2):
            pct = _num(c.get('pct'), 50.0) / 100.0
            lines.append(f"R{i} {p[0]} {p[1]} {_fmt(max(_num(val, 10000.0) * pct, 1e-3))}")
        elif t in ('C', 'CELEC') and need(2): lines.append(f"C{i} {p[0]} {p[1]} {_fmt(_num(val, 1e-6))}")
        elif t == 'L' and need(2): lines.append(f"L{i} {p[0]} {p[1]} {_fmt(_num(val, 1e-3))}")
        elif t == 'V' and need(2): lines.append(f"V{i} {p[0]} {p[1]} {_src(c)}")
        elif t == 'VCC' and need(1): lines.append(f"V{i} {p[0]} 0 DC {_fmt(_num(val, 5.0))}")
        elif t == 'I' and need(2): lines.append(f"I{i} {p[0]} {p[1]} DC {_fmt(_num(val))}")
        elif t in ('SW', 'PUSH_BTN') and need(2):
            closed = c.get('closed', True)
            lines.append(f"R{i} {p[0]} {p[1]} {'0.01' if closed else '1e9'}   ; {t} {'closed' if closed else 'open'}")
        elif t == 'D' and need(2):
            mp, note = resolve_model(c, 'D', part, part_models.get(part)); nm = f"D_{i}"
            models[nm] = _dmodel(nm, mp); lines.append(f"D{i} {p[0]} {p[1]} {nm}")
        elif t == 'LED' and need(2):
            import solver as S
            mp, note = resolve_model(c, 'LED', part, part_models.get(part, 1.85)); el = {'vf': mp.get('vf', 1.85)}
            el.update({k: mp[k] for k in ('Is', 'n', 'rs') if k in mp})
            Is, nvt, rs = S._led_params(el); nm = f"LED_{i}"
            models[nm] = f".model {nm} D(IS={Is:.6g} N={nvt / S.VT_THERMAL:.6g} RS={rs:.6g})"; lines.append(f"D{i} {p[0]} {p[1]} {nm}")
        elif t == 'Z' and need(2):
            from models import zener_rz
            mp, note = resolve_model(c, 'Z', part, part_models.get(part, _num(val, 5.1))); vz = float(mp.get('val', _num(val, 5.1)))
            rz = float(mp.get('rz', zener_rz(vz))); nm = f"DZ_{i}"
            models[nm] = f".model {nm} D(IS=1n N=1.7 RS=0.5 BV={vz:.6g} IBV=20m NBV={rz * 0.02 / VT:.4g})"
            lines.append(f"D{i} {p[1]} {p[0]} {nm}   ; zener: cathode=pin0 (anode on pin1)")
        elif t == 'Q' and need(3):
            mp, note = resolve_model(c, 'Q', part, part_models.get(part)); nm = f"Q_{i}"
            kind = 'PNP' if str(mp.get('pol', 'NPN')).upper().startswith('P') else 'NPN'
            models[nm] = f".model {nm} {kind}(IS={mp.get('Is', 1.4e-14):.6g} BF={mp.get('bf', 200):.6g} BR={mp.get('br', 4):.6g} VAF={mp.get('vaf', 100):.6g} NF={mp.get('nf', 1):.6g})"
            lines.append(f"Q{i} {p[1]} {p[0]} {p[2]} {nm}")       # c b e  (pins: B,C,E)
        elif t == 'M' and need(3):
            mp, note = resolve_model(c, 'M', part, part_models.get(part)); nm = f"M_{i}"
            kind = 'PMOS' if str(mp.get('pol', 'N')).upper().startswith('P') else 'NMOS'
            vto = (-1 if kind == 'PMOS' else 1) * float(mp.get('vth', 2.5))
            models[nm] = f".model {nm} {kind}(LEVEL=1 VTO={vto:.6g} KP={mp.get('kp', 2.0):.6g} LAMBDA={mp.get('lambda', 0.01):.6g})"
            lines.append(f"M{i} {p[1]} {p[0]} {p[2]} {p[2]} {nm}")  # d g s b  (pins: G,D,S)
        elif t == 'OP' and need(3):
            lines.append(f"E{i} {p[2]} 0 {p[0]} {p[1]} 1e5   ; op-amp (rails ±13.5V ignored in this export)")
        elif t == 'TRF' and need(4):
            n_t = _num(c.get('ratio', val), 0.055) or 0.055; lp = 10.0; ls = lp * n_t * n_t
            lines += [f"L{i}p {p[0]} {p[1]} {_fmt(lp)}", f"L{i}s {p[2]} {p[3]} {ls:.6g}", f"K{i} L{i}p L{i}s 0.9999",
                      f"* TRF{i}: approximated by coupled inductors (Lp=10H, n={n_t}); ProSim solver uses an ideal transformer"]
        else:
            notes.append(f"* NOT EXPORTED: #{i} {t} '{part}' (no direct SPICE equivalent in this export)")
    lines += [''] + list(models.values()) + [''] + notes + ['',
              '.options reltol=1e-4 abstol=1e-12 vntol=1e-7',
              f".tran {t_stop / 2000:.6g} {t_stop:.6g}",
              '.end']
    return '\n'.join(lines)
