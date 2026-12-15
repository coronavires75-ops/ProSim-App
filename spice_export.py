"""تصدير الدائرة إلى SPICE netlist صالح بالكامل (ngspice / LTspice / PSpice) بنفس باراميترات النماذج المستخدمة في المحاكاة،
شاملاً المحركات الكهربائية (نموذج كهروميكانيكي كامل)، التاب ترانسفورمر، الـ SCR/TRIAC/DIAC، المنظمات، البوابات المنطقية، والمقارنات."""
import math
from models import resolve as resolve_model, VT, spice_num


def _num(v, d=0.0):
    """قيم الواجهة بنفس اصطلاح ProSim/Proteus (M = ميجا ، m = ملّي)"""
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


def _gate_expr(t, pins):
    # Smooth differentiable logic level (0..1) around 2.5V threshold
    hi = lambda n: f"(0.5+0.5*tanh((V({n})-2.5)*20))"
    lo = lambda n: f"(0.5-0.5*tanh((V({n})-2.5)*20))"
    if t == 'NOT':
        return f"5*{lo(pins[0])}"
    if t == 'BUF':
        return f"5*{hi(pins[0])}"
    if t == 'SCHMITT':
        return f"5*{lo(pins[0])}"
    a, b = hi(pins[0]), hi(pins[1])
    if t == 'AND': return f"5*({a}*{b})"
    if t == 'NAND': return f"5*(1-{a}*{b})"
    if t == 'OR': return f"5*(1-(1-{a})*(1-{b}))"
    if t == 'NOR': return f"5*((1-{a})*(1-{b}))"
    if t == 'XOR': return f"5*({a}*(1-{b})+(1-{a})*{b})"
    if t == 'XNOR': return f"5*(1-({a}*(1-{b})+(1-{a})*{b}))"
    return "0"


def spice_netlist(data, part_models=None, include_analysis=True, ac_source_id=None):
    part_models = part_models or {}
    comps = [c for c in data.get('components', []) if c.get('type') != 'GND']
    t_stop = _num(data.get('t_stop'), 0.01) or 0.01
    uic = bool(data.get('uic', False))
    sync_freq = max([_num(c.get('freq')) for c in comps if c.get('type') == 'V'] + [50.0]) or 50.0

    lines = ['* ProSim Proteus Pro export — Full SPICE3 / ngspice / LTspice netlist', '* node 0 = GND', '']
    models, notes = {}, []
    for c in comps:
        t = c.get('type')
        i = c.get('id')
        p = [int(x) for x in c.get('pins', [])]
        part = str(c.get('part', t))
        val = c.get('val')

        def need(n):
            return len(p) >= n

        # Passive / observer instruments (high-Z, zero circuit loading)
        if t in ('VMETER', 'PROBE', 'OSC', 'LOGIC_PROBE', 'BCD7', 'LCD16'):
            lines.append(f"* OBSERVER #{i} ({t} '{part}') on nodes {p}")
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

        elif t == 'WATTMETER' and need(4):
            lines += [
                f"Rwv{i} {p[0]} {p[1]} 10Meg   ; wattmeter voltage coil",
                f"Vwi{i} {p[2]} {p[3]} DC 0    ; wattmeter current coil"
            ]

        elif t in ('SW', 'PUSH_BTN') and need(2):
            closed = c.get('closed', True)
            lines.append(f"R{i} {p[0]} {p[1]} {'0.01' if closed else '1e9'}   ; {t} {'closed' if closed else 'open'}")

        elif t == 'SW_SPDT' and need(3):
            closed = c.get('closed', True)
            lines += [
                f"R{i}a {p[0]} {p[1]} {'0.01' if closed else '1e9'}",
                f"R{i}b {p[0]} {p[2]} {'1e9' if closed else '0.01'}"
            ]

        elif t == 'LOGIC_TOGGLE' and need(1):
            lines.append(f"V{i} {p[0]} 0 DC {'5' if c.get('closed', False) else '0'}   ; LOGICSTATE")

        elif t == 'LM35' and need(1):
            lines.append(f"V{i} {p[0]} 0 DC {_fmt(_num(val, 25.0) * 0.01)}   ; LM35 temp sensor")

        elif t == 'HCSR04' and need(1):
            v_h = min(5.0, (_num(val, 100.0) / 400.0) * 5.0)
            lines.append(f"V{i} {p[0]} 0 DC {_fmt(v_h)}   ; HC-SR04 distance sensor")

        elif t == 'BRIDGE' and need(4):
            nm = f"DBR_{i}"
            models[nm] = f".model {nm} D(IS=2.55e-9 N=1.75 RS=0.05)"
            ac1, ac2, dcp, dcm = p[0], p[1], p[2], p[3]
            lines += [
                f"D{i}a {ac1} {dcp} {nm}", f"D{i}b {ac2} {dcp} {nm}",
                f"D{i}c {dcm} {ac1} {nm}", f"D{i}d {dcm} {ac2} {nm}",
            ]

        elif t == 'D' and need(2):
            mp, _ = resolve_model(c, 'D', part, part_models.get(part))
            nm = f"D_{i}"
            models[nm] = _dmodel(nm, mp)
            lines.append(f"D{i} {p[0]} {p[1]} {nm}")

        elif t == 'LED' and need(2):
            import solver as S
            mp, _ = resolve_model(c, 'LED', part, part_models.get(part, 1.85))
            el = {'vf': mp.get('vf', 1.85)}
            el.update({k: mp[k] for k in ('Is', 'n', 'rs') if k in mp})
            Is, nvt, rs = S._led_params(el)
            nm = f"LED_{i}"
            models[nm] = f".model {nm} D(IS={Is:.6g} N={nvt / S.VT_THERMAL:.6g} RS={rs:.6g})"
            lines.append(f"D{i} {p[0]} {p[1]} {nm}")

        elif t == 'Z' and need(2):
            from models import zener_rz
            mp, _ = resolve_model(c, 'Z', part, part_models.get(part, _num(val, 5.1)))
            vz = float(mp.get('val', _num(val, 5.1)))
            rz = float(mp.get('rz', zener_rz(vz)))
            nm = f"DZ_{i}"
            models[nm] = f".model {nm} D(IS=1n N=1.7 RS=0.5 BV={vz:.6g} IBV=20m NBV={rz * 0.02 / VT:.4g})"
            lines.append(f"D{i} {p[0]} {p[1]} {nm}   ; zener: anode=pin0, cathode=pin1")

        elif t == 'Q' and need(3):
            mp, _ = resolve_model(c, 'Q', part, part_models.get(part))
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
            lines.append(f"Q{i} {p[1]} {p[0]} {p[2]} {nm}")

        elif t == 'M' and need(3):
            mp, _ = resolve_model(c, 'M', part, part_models.get(part))
            nm = f"M_{i}"
            kind = 'PMOS' if str(mp.get('pol', 'N')).upper().startswith('P') else 'NMOS'
            vto = (-1 if kind == 'PMOS' else 1) * float(mp.get('vth', 2.5))
            _ex = ''.join(
                f" {nm2}={mp[k]:.6g}"
                for k, nm2 in (('rd', 'RD'), ('rs', 'RS'), ('cgs', 'CGSO'), ('cgd', 'CGDO'), ('cbd', 'CBD'))
                if mp.get(k)
            )
            models[nm] = f".model {nm} {kind}(LEVEL=1 VTO={vto:.6g} KP={mp.get('kp', 2.0):.6g} LAMBDA={mp.get('lambda', 0.01):.6g}{_ex})"
            lines.append(f"M{i} {p[1]} {p[0]} {p[2]} {p[2]} {nm}")

        elif t == 'MOTOR' and need(2):
            # نموذج كهروميكانيكي فيزيائي كامل للمحرك في ngspice (مطابق لمعادلات solver.py):
            # Armature: V_sense -> R_a -> L_a -> B_emf (Ke*omega) | Mechanical: C_J(J), R_B(1/B), B_torque(max(0, Kt*|Ia| - T_load))
            from solver import ProSpiceBDF2Solver as _S
            mp_m = _S._motor_profile(c)
            ra, la, ke, kt = mp_m['ra'], mp_m['la'], mp_m['ke'], mp_m['kt']
            J, B = mp_m['J'], mp_m['B']
            t_load = _num(c.get('load'), 0.0)
            rb_mech = 1.0 / max(1e-6, B)
            if mp_m['kind'] in ('INDUCTION', 'SYNC'):
                lines += [
                    f"Rm{i} {p[0]} m{i}_1 {_fmt(ra)}",
                    f"Lm{i} m{i}_1 {p[1]} {_fmt(la)}   ; AC Motor '{part}'"
                ]
            else:
                lines += [
                    f"* Electro-mechanical DC Motor #{i} '{part}' (Ra={ra}, La={la}, Ke={ke}, Kt={kt}, J={J}, B={B}, Load={t_load}Nm)",
                    f"Vm{i} {p[0]} m{i}_a DC 0",
                    f"Rm{i} m{i}_a m{i}_b {_fmt(ra)}",
                    f"Lm{i} m{i}_b m{i}_c {_fmt(la)}",
                    f"Bemf{i} m{i}_c {p[1]} V={ke:.6g}*V(m{i}_w)",
                    f"Cj{i} m{i}_w 0 {_fmt(J)}",
                    f"Rb{i} m{i}_w 0 {rb_mech:.6g}",
                    f"Btq{i} 0 m{i}_w I=max(0, {kt:.6g}*abs(I(Vm{i})) - {t_load:.6g})"
                ]

        elif t in ('SCR', 'TRIAC') and need(3):
            # نموذج سلوكي متوافق مع ngspice للثايرستور والترياك (بوابة PN + توصيل متحكم فيه بزاوية alpha أو جهد البوابة)
            ng, nk, na = p[0], p[1], p[2]
            is_scr = (t == 'SCR') or ('SCR' in part.upper())
            vgt = _num(c.get('vgt'), 0.7 if is_scr else 0.8)
            vtm = _num(c.get('vtm'), 0.85)
            ron = max(0.05, _num(c.get('ron'), 0.15))
            nm_g = f"DG_{i}"
            models[nm_g] = f".model {nm_g} D(IS=1e-12 N=1.5 RS=2)"
            lines += [f"D{i}g {ng} {nk} {nm_g}", f"R{i}gk {ng} {nk} 1200"]
            alpha = c.get('alpha')
            if alpha not in (None, ''):
                al_deg = float(_num(alpha, 60.0))
                half_p = 0.5 / max(1.0, sync_freq)
                dly = (al_deg / 180.0) * half_p
                pw = max(1e-5, half_p - dly - 120e-6)
                lines.append(f"V{i}al scr{i}_tr 0 PULSE(0 1 {dly:.6g} 50u 50u {pw:.6g} {half_p:.6g})")
                trig_e = f"V(scr{i}_tr)"
            else:
                trig_e = f"(0.5+0.5*tanh((V({ng},{nk})-{vgt:.4g})*25))" if is_scr else f"(0.5+0.5*tanh((abs(V({ng},{nk}))-{vgt:.4g})*25))"
            if is_scr:
                lines.append(f"B{i}ak {na} {nk} I={trig_e}*max(0, V({na},{nk})-{vtm:.4g})/{ron:.4g} + 1e-8*V({na},{nk})")
            else:
                lines.append(f"B{i}mt {na} {nk} I={trig_e}*(max(0, V({na},{nk})-{vtm:.4g}) - max(0, -V({na},{nk})-{vtm:.4g}))/{ron:.4g} + 1e-8*V({na},{nk})")

        elif t == 'DIAC' and need(2):
            vbo = _num(val, 32.0)
            lines.append(f"B{i} {p[0]} {p[1]} I=(0.5+0.5*tanh((abs(V({p[0]},{p[1]}))-{vbo:.4g})*5))*V({p[0]},{p[1]})/10 + 1e-8*V({p[0]},{p[1]})")

        elif t == 'GATE_FIRING' and need(2):
            al_deg = _num(c.get('alpha'), 60.0)
            f_ac = _num(c.get('freq'), sync_freq) or sync_freq
            half_p = 0.5 / max(1.0, f_ac)
            dly = (al_deg / 180.0) * half_p
            pw = max(1e-6, half_p * 0.96 - dly)
            lines += [
                f"V{i} gf{i}_int {p[0]} PULSE(0 8 {dly:.6g} 1u 1u {pw:.6g} {half_p:.6g})",
                f"R{i} gf{i}_int {p[1]} 10"
            ]

        elif t == 'REG' and need(3):
            vout = _num(part_models.get(part, val), 5.0) or 5.0
            if vout >= 0:
                lines.append(f"B{i} {p[2]} {p[1]} V=min(max(0, V({p[0]},{p[1]})-1.5), {vout:.6g})")
            else:
                lines.append(f"B{i} {p[2]} {p[1]} V=max(min(0, V({p[0]},{p[1]})+1.5), {vout:.6g})")
            lines.append(f"R{i}in {p[0]} {p[1]} 1k")

        elif t == 'OP' and need(3):
            from solver import ProSpiceBDF2Solver as _S
            _el = {k: _num(c.get(k)) for k in ('gain', 'vsat', 'vpos', 'vneg') if c.get(k) not in (None, '')}
            A, hi, lo = _S._op_rails(None, _el)
            mid, half = (hi + lo) / 2, (hi - lo) / 2
            lines.append(f"B{i} {p[2]} 0 V={mid:.6g}+{half:.6g}*tanh(({A:.6g}*(V({p[0]})-V({p[1]}))-({mid:.6g}))/{half:.6g})")

        elif t == 'COMPARATOR' and need(3):
            vcc_c = _num(val, 5.0) or 5.0
            lines += [
                f"B{i} cmp{i}_o 0 V={vcc_c:.6g}*(0.5+0.5*tanh(5000*(V({p[0]})-V({p[1]}))))",
                f"R{i}o cmp{i}_o {p[2]} 50"
            ]

        elif t == 'OPTO' and need(4):
            ctr = _num(c.get('ctr'), 1.0) or 1.0
            nm = f"OPT_{i}"
            models[nm] = f".model {nm} D(IS=1e-18 N=2 RS=5)"
            lines += [
                f"V{i}led {p[0]} opt{i}_a DC 0",
                f"D{i} opt{i}_a {p[1]} {nm}",
                f"B{i} {p[2]} {p[3]} I={ctr:.6g}*max(0,I(V{i}led))*tanh(V({p[2]},{p[3]})/0.3) + 1e-9*V({p[2]},{p[3]})"
            ]

        elif t in ('RELAY', 'RELAY_SPDT') and need(4):
            v_nom = _num(val, 5.0) or 5.0
            ca, cb = (p[0], p[1]) if t == 'RELAY' else (p[0], p[2])
            lines.append(f"R{i}c {ca} {cb} {_fmt(max(10.0, v_nom * v_nom / 0.36))}")
            en = f"(0.5+0.5*tanh((abs(V({ca},{cb}))-{0.65*v_nom:.4g})*10))"
            if t == 'RELAY':
                lines.append(f"B{i}no {p[2]} {p[3]} I=({en}*20 + 1e-8)*V({p[2]},{p[3]})")
            else:
                lines += [
                    f"B{i}no {p[1]} {p[3]} I=({en}*20 + 1e-8)*V({p[1]},{p[3]})",
                    f"B{i}nc {p[1]} {p[4]} I=((1-{en})*20 + 1e-8)*V({p[1]},{p[4]})"
                ]

        elif t in ('AND', 'OR', 'NAND', 'NOR', 'XOR', 'XNOR', 'NOT', 'BUF', 'SCHMITT'):
            gout = p[1] if t in ('NOT', 'BUF', 'SCHMITT') else p[2]
            expr = _gate_expr(t, p)
            lines += [f"B{i} g{i}_o 0 V={expr}", f"R{i}o g{i}_o {gout} 50"]

        elif t == 'MUX2' and need(4):
            s_e = f"(0.5+0.5*tanh((V({p[2]})-2.5)*20))"
            d0 = f"(0.5+0.5*tanh((V({p[0]})-2.5)*20))"
            d1 = f"(0.5+0.5*tanh((V({p[1]})-2.5)*20))"
            lines += [f"B{i} mux{i}_o 0 V=5*((1-{s_e})*{d0}+{s_e}*{d1})", f"R{i}o mux{i}_o {p[3]} 50"]

        elif t == 'DAC4' and need(5):
            vref = _num(c.get('vref', val), 5.0) or 5.0
            bits = '+'.join(f"{1<<b}*(0.5+0.5*tanh((V({p[b]})-2.5)*20))" for b in range(4))
            lines += [f"B{i} dac{i}_o 0 V={vref/16.0:.6g}*({bits})", f"R{i}o dac{i}_o {p[4]} 100"]

        elif t == 'PID' and need(3):
            kp = _num(c.get('kp'), 2.0)
            lines.append(f"B{i} {p[2]} 0 V=15*tanh(({kp:.6g}*(V({p[0]})-V({p[1]})))/15)")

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

        elif t == 'TRF_CT' and need(5):
            n_t = _num(c.get('ratio', val), 0.0545) or 0.0545
            lp = max(0.01, _num(c.get('lm', 10.0), 10.0))
            ls = lp * n_t * n_t
            lines += [
                f"L{i}p {p[0]} {p[1]} {_fmt(lp)}",
                f"L{i}s1 t{i}_s1 {p[3]} {ls:.6g}",
                f"R{i}s1 t{i}_s1 {p[2]} 0.2",
                f"L{i}s2 {p[3]} t{i}_s2 {ls:.6g}",
                f"R{i}s2 t{i}_s2 {p[4]} 0.2",
                f"R{i}d1 {p[2]} {p[3]} 1k",
                f"R{i}d2 {p[4]} {p[3]} 1k",
                f"K{i} L{i}p L{i}s1 L{i}s2 0.9995   ; Center-Tap Transformer n={n_t}"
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
            notes.append(f"* NOT EXPORTED: #{i} {t} '{part}' (VSM stateful digital/MCU model — simulated by ProSim VSM engine)")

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
