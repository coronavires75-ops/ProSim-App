from parts_db import CATALOG, MODELS_MAP, search_catalog, CATEGORIES_TREE, get_spice_model_params
from solver import ProSpiceBDF2Solver
from flask import Flask, render_template, request, jsonify, send_from_directory
from solver import ProCircuitSolver
import numpy as np
import math
import random
import re
import ngspice_bridge
import circuit_doctor

app = Flask(__name__)

@app.after_request
def add_no_cache_headers(response):
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response


def parse_eng_val(raw, allow_zero=True):
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip()
    if not s:
        if allow_zero:
            return 0.0
        raise ValueError("قيمة فارغة غير صالحة")
    multipliers = {
        'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'µ': 1e-6,
        'm': 1e-3, 'k': 1e3, 'K': 1e3, 'M': 1e6, 'G': 1e9
    }
    # Support European notation like 4k7 -> 4.7k, 2u2 -> 2.2u
    if s.lower().endswith('meg') and re.match(r'^[+-]?\d*\.?\d+$', s[:-3]):
        return float(s[:-3]) * 1e6
    euro = re.match(r'^([+-]?\d+)([pnuµmkKMG])(\d+)$', s)
    if euro:
        num = float(f"{euro.group(1)}.{euro.group(3)}")
        return num * multipliers[euro.group(2)]

    m = re.match(r'^([+-]?\d*\.?\d+(?:[eE][+-]?\d+)?)\s*([pnuµmkKMG]?)(?:[VvAaWwHhFfΩohmHz°%]*)$', s)
    if m and m.group(1) != '':
        return float(m.group(1)) * multipliers.get(m.group(2), 1.0)
    raise ValueError(f"قيمة هندسية غير مفهومة: '{raw}'")

def _duty(raw):
    """نسبة الـ duty: تقبل 0.3 أو 30 (نسبة مئوية)"""
    if raw in (None, ''): return None
    d = parse_eng_val(raw)
    if d > 1.0: d /= 100.0
    return d if 0.0 < d < 1.0 else None

import models as _models
import subckt as _subckt
from models import resolve as resolve_model, zener_rz

PART_MODELS = {
    # Standard & Fast & Schottky Diodes (Is, n, Rs, BV)
    '1N4001': (7.02e-9, 1.77, 0.04, 50.0),
    '1N4004': (7.02e-9, 1.77, 0.04, 400.0),
    '1N4007': (7.02e-9, 1.77, 0.04, 1000.0),
    '1N5408': (1.41e-8, 1.80, 0.02, 1000.0),
    '1N4148': (2.52e-9, 1.75, 0.50, 100.0),
    '1N914':  (2.52e-9, 1.75, 0.50, 100.0),
    '1N5819': (3.15e-5, 1.05, 0.03, 40.0),
    '1N5822': (6.20e-5, 1.06, 0.02, 40.0),
    'SS14':   (3.15e-5, 1.05, 0.03, 40.0),
    'UF4007': (4.10e-9, 1.65, 0.05, 1000.0),
    'FR107':  (4.50e-9, 1.68, 0.05, 1000.0),
    'BY255':  (1.20e-8, 1.78, 0.02, 1300.0),
    # LEDs (Forward voltage Vf)
    'LED-RED': 1.85, 'LED': 1.85, 'LED-GREEN': 2.15, 'LED-YELLOW': 2.05,
    'LED-BLUE': 3.10, 'LED-WHITE': 3.20,
    # Zeners
    '1N4728A': 3.3, '1N4732A': 4.7, '1N4733A': 5.1, '1N4735A': 6.2,
    '1N4739A': 9.1, '1N4742A': 12.0, '1N4744A': 15.0, '1N4749A': 24.0,
    # Regulators
    # JFETs & IGBTs
    '2N5457': (-1.5, 0.003, 'N'), 'J201': (-0.8, 0.001, 'N'), 'BF245A': (-1.8, 0.005, 'N'),
    '2N5460': (-2.0, 0.002, 'P'), 'J175': (-3.5, 0.004, 'P'),
    'IRG4PC50U': (4.5, 15.0, 'N'), 'FGA25N120': (5.0, 20.0, 'N'), 'IKW40N120': (5.2, 25.0, 'N'),
    # More Zeners & Shunt References
    '1N4729A': 3.6, '1N4730A': 3.9, '1N4731A': 4.3, '1N4734A': 5.6,
    '1N4736A': 6.8, '1N4737A': 7.5, '1N4738A': 8.2, '1N4740A': 10.0,
    '1N4741A': 11.0, '1N4743A': 13.0, '1N4745A': 16.0, '1N4746A': 18.0,
    '1N4747A': 20.0, '1N4748A': 22.0, '1N4750A': 27.0, '1N4751A': 30.0, 'TL431': 2.5,
    # More Regulators
    '7806': 6.0, '7808': 8.0, '7818': 18.0, '7824': 24.0,
    '7905': -5.0, '7912': -12.0, '7915': -15.0, 'AMS1117-3.3': 3.3, 'AMS1117-5.0': 5.0,
    '7805': 5.0, '7809': 9.0, '7812': 12.0, '7815': 15.0, 'LM317': 1.25, 'LM337': -1.25,
    # TRIACs & SCRs
    'BT134': (0.7, 0.004), 'BT136': (0.8, 0.005), 'BT137': (0.85, 0.006),
    'BT138': (0.9, 0.008), 'BT139': (1.0, 0.010), 'BTA16': (0.9, 0.008),
    'BTA24': (1.0, 0.012), 'BTA41': (1.1, 0.015), 'MAC97A6': (0.6, 0.002),
    'BT151': (0.7, 0.005), 'BT152': (0.8, 0.007), '2N5060': (0.6, 0.002),
    '2N5064': (0.6, 0.002), 'TYN612': (0.8, 0.008), 'MCR100-6': (0.6, 0.002),
    'C106D': (0.65, 0.003), '2N6509': (0.9, 0.010),
    # DIACs
    'DB3': 32.0, 'DB4': 40.0, 'DB6': 60.0, 'NTE6407': 32.0,
    # MOSFETs
    'IRFZ44N': (2.5, 2.0, 'N'), 'IRF540N': (3.0, 1.5, 'N'), 'IRF3205': (2.5, 3.0, 'N'),
    'IRF840': (3.0, 0.8, 'N'), '2N7000': (1.8, 0.2, 'N'), 'BS170': (1.8, 0.25, 'N'),
    'IRF9540N': (3.0, 1.2, 'P'), 'IRF4905': (2.8, 2.2, 'P'), 'BS250': (2.0, 0.2, 'P'),
    # BJTs
    '2N2222': (1.4e-14, 200.0, 'NPN'), 'BC547': (1.8e-14, 300.0, 'NPN'), 'BC337': (1.5e-14, 250.0, 'NPN'),
    '2N3904': (1.2e-14, 200.0, 'NPN'), 'BD139': (5.0e-14, 100.0, 'NPN'), 'TIP31C': (8.0e-14, 60.0, 'NPN'),
    'TIP120': (1.0e-13, 1000.0, 'NPN'), '2N3055': (2.0e-13, 50.0, 'NPN'), 'S8050': (1.5e-14, 220.0, 'NPN'),
    '2N2907': (1.4e-14, 200.0, 'PNP'), 'BC557': (1.8e-14, 300.0, 'PNP'), 'BC327': (1.5e-14, 250.0, 'PNP'),
    '2N3906': (1.2e-14, 200.0, 'PNP'), 'BD140': (5.0e-14, 100.0, 'PNP'), 'TIP32C': (8.0e-14, 60.0, 'PNP'),
    'TIP125': (1.0e-13, 1000.0, 'PNP'), 'S8550': (1.5e-14, 220.0, 'PNP')
}

PIN_NEED = {'POT3': 3, 'UJT': 3, 'OPTOTRIAC': 4, 'R': 2, 'LDR': 2, 'NTC': 2, 'FUSE': 2, 'I': 2, 'C': 2, 'CELEC': 2, 'L': 2, 'D': 2, 'LED': 2, 'Z': 2, 'DIAC': 2, 'SW': 2, 'PUSH_BTN': 2,
            'AMMETER': 2, 'POT': 2, 'MOTOR': 2, 'V': 2, 'GATE_FIRING': 2, 'VCC': 1, 'LOGIC_TOGGLE': 1, 'LM35': 1, 'HCSR04': 1, 'LCD16': 1,
            'Q': 3, 'M': 3, 'SCR': 3, 'TRIAC': 3, 'OP': 3, 'PID': 3, 'REG': 3, 'SW_SPDT': 3, 'COMPARATOR': 3, 'AND': 3, 'OR': 3, 'NAND': 3,
            'NOR': 3, 'XOR': 3, 'XNOR': 3, 'NOT': 2, 'BUF': 2, 'SCHMITT': 2, 'TRF': 4, 'BRIDGE': 4, 'WATTMETER': 4, 'NE555': 4, 'OPTO': 4,
            'RELAY': 4, 'BCD7': 4, 'VCVS': 4, 'VCCS': 4, 'MUX2': 4, 'LAMP': 2, 'BUZZER': 2, 'CRYSTAL': 2, 'LOGIC_PROBE': 1, 'FULL_ADDER': 5, 'DAC4': 5, 'TRF_CT': 5, 'RELAY_SPDT': 5, 'DFF': 5, 'JKFF': 5, 'COUNTER4': 6, 'NE555_8': 8}

def build_circuit(data, override_pid=None, seed=None):
    num_nodes = int(data['num_nodes'])
    monte_carlo = bool(data.get('monte_carlo', False))
    rng = random.Random(seed)   # نفس البذرة في كل إعادة حل لنفس الطلب => نفس قيم التفاوت (Monte Carlo) أثناء التحقق الذاتي
    ckt = ProCircuitSolver(num_nodes=num_nodes)
    ckt.model_notes = []
    ckt.use_op = not bool(data.get('uic', False))   # افتراضياً: نقطة التشغيل DC أولاً مثل SPICE/Proteus
    _nn = [num_nodes]
    def newnode():                                   # عقد داخلية (مقاومات طفيلية، دوائر فرعية) — لا تظهر للمستخدم
        _nn[0] += 1; return _nn[0]
    def internal(ext, r):
        if not r or r <= 0 or ext is None: return ext
        k = newnode(); ckt.add_resistor(ext, k, float(r)); return k
    def cj(a, b, cj0, vj, m, tt, Is, n):
        if (cj0 or 0) > 0 or (tt or 0) > 0:
            ckt.add_element({'type': 'CJ', 'pins': [a, b], 'cj0': float(cj0 or 0), 'vj': float(vj or 0.75), 'm': float(m or 0.33), 'tt': float(tt or 0), 'Is': float(Is or 1e-14), 'n': float(n or 1.0)})

    for comp in data['components']:
        ctype = comp['type']
        pins = [int(p) for p in comp.get('pins', [])]
        need = PIN_NEED.get(ctype, 0)
        if len(pins) < need:
            raise ValueError(f"القطعة #{comp.get('id')} ({ctype}) تحتاج {need} أطراف لكن وصل {len(pins)} فقط — راجع التوصيل")
        if any(p < 0 or p > num_nodes for p in pins):
            raise ValueError(f"القطعة #{comp.get('id')} متصلة بعقدة غير موجودة")
        val = parse_eng_val(comp.get('val', 0))
        part = comp.get('part', 'CUSTOM')
        fault = comp.get('fault', 'NONE')

        if fault == 'OPEN':
            ckt.add_resistor(pins[0], pins[1], 1e9, id_tag=comp['id'], part=part)
            continue
        elif fault == 'SHORT':
            ckt.add_resistor(pins[0], pins[1], 1e-4, id_tag=comp['id'], part=part)
            continue

        tol = rng.uniform(0.95, 1.05) if monte_carlo else 1.0

        if ctype in ('D', 'Z', 'Q', 'M', 'OP') and _subckt.has_subckt(comp.get('model')):
            # موديل الشركة كـ .SUBCKT: ترتيب الأطراف القياسي — MOSFET: D G S ، BJT: C B E ، دايود: A K ، Op-Amp: IN+ IN− V+ V− OUT
            _w = []
            ext = {'D': [pins[0], pins[1]], 'Z': [pins[0], pins[1]], 'Q': [pins[1], pins[0], pins[2]], 'M': [pins[1], pins[0], pins[2]]}.get(ctype)
            _subs, _ = _subckt.parse_library(comp['model']); _np = len(next(iter(_subs.values()))['pins']) if _subs else 0
            if ctype == 'OP':
                if _np == 5:
                    vp_, vn_ = newnode(), newnode()
                    ckt.add_element({'type': 'V', 'pins': [vp_, 0], 'dc': parse_eng_val(comp.get('vsup_p', 15)), 'amp': 0.0, 'freq': 0.0, 'internal': True})
                    ckt.add_element({'type': 'V', 'pins': [vn_, 0], 'dc': parse_eng_val(comp.get('vsup_n', -15)), 'amp': 0.0, 'freq': 0.0, 'internal': True})
                    ext = [pins[0], pins[1], vp_, vn_, pins[2]]; _w.append('تغذية المكبر الداخلية %g / %g V (خاصية vsup_p / vsup_n)' % (parse_eng_val(comp.get('vsup_p', 15)), parse_eng_val(comp.get('vsup_n', -15))))
                else:
                    ext = [pins[0], pins[1], pins[2]]
            try:
                nel = _subckt.instantiate(ckt, comp['model'], ext, newnode, _w.append)
                ckt.model_notes.append({'id': comp.get('id'), 'part': part, 'type': ctype, 'source': 'subckt', 'ignored': [],
                                        'warn': ('.SUBCKT: ' + ' • '.join(_w)) if any('غير' in x or 'تعذّر' in x or 'LEVEL' in x for x in _w) else None, 'notes': _w, 'elements': nel})
            except ValueError as e:
                raise ValueError(f"القطعة #{comp.get('id')}: {e}")
            continue

        if ctype in ['R', 'LDR', 'NTC']:
            if val < 0:
                raise ValueError(f"المقاومة #{comp['id']} لا يمكن أن تكون سالبة")
            r_ = max(val, 1e-4)
            if ctype == 'LDR' and comp.get('lux') not in (None, ''):
                # LDR (مثل GL5528): R = R(10 lux)·(lux/10)^−γ ، γ≈0.7 ، مقاومة الظلام 1MΩ
                lux = max(0.01, parse_eng_val(comp['lux'])); r_ = min(parse_eng_val(comp.get('rdark', '1Meg')), r_ * (lux / 10.0) ** (-parse_eng_val(comp.get('gamma', 0.7))))
            elif ctype == 'NTC' and comp.get('temp') not in (None, ''):
                # NTC: R = R25·exp(B·(1/T − 1/298.15)) ، B افتراضي 3950K
                T = parse_eng_val(comp['temp']) + 273.15; r_ = r_ * math.exp(parse_eng_val(comp.get('beta', 3950)) * (1.0 / T - 1.0 / 298.15))
            ckt.add_resistor(pins[0], pins[1], r_ * tol, id_tag=comp['id'], part=part)
        elif ctype == 'FUSE':
            ckt.add_resistor(pins[0], pins[1], max(val, 0.005), id_tag=comp['id'], part=part)
        elif ctype == 'I':
            # Current source modeled via Norton equivalent (100k parallel R)
            ckt.add_element({'type': 'I', 'pins': [pins[0], pins[1]], 'val': val, 'id': comp['id']})   # مصدر تيار حقيقي: التيار يمر من pin0 إلى pin1
        elif ctype == 'BRIDGE':
            ckt.add_bridge(pins[0], pins[1], pins[2], pins[3])
        elif ctype in ('RELAY_SPDT', 'RELAY'):
            # ملف حقيقي: مقاومة (V²/0.36W للريلاي الصغير) + محاثة (τ≈1.5ms) ؛ يشتغل عند 75% من تيار الملف الاسمي ويفصل عند 30% (تخلّف)
            # RELAY: ملف [0,1] وتلامس NO [2,3] ؛ RELAY_SPDT: ملف [0 فوق، 2 تحت] و COM [1] و NO [3] و NC [4]
            v_nom = val if val > 0 else 5.0; pu = str(part).upper()
            if 'SSR' in pu:
                rc, lc, ipull, idrop = 1000.0, 0.0, 3.0 / 1000.0, 1.0 / 1000.0
            else:
                pw = 2.0 if ('IND' in pu or 'CONTACT' in pu) else 0.36; rc = parse_eng_val(comp.get('rcoil', v_nom * v_nom / pw)); lc = parse_eng_val(comp.get('lcoil', rc * (0.01 if pw > 1 else 1.5e-3)))
                ipull, idrop = 0.75 * v_nom / rc, 0.30 * v_nom / rc
            ca, cb = (pins[0], pins[1]) if ctype == 'RELAY' else (pins[0], pins[2])
            mid = newnode() if lc > 0 else cb
            ckt.add_resistor(ca, mid, rc)
            if lc > 0: ckt.add_inductor(mid, cb, lc)
            contacts = [[pins[2], pins[3], False]] if ctype == 'RELAY' else [[pins[1], pins[3], False], [pins[1], pins[4], True]]
            ckt.add_element({'type': 'RELAY2', 'pins': [ca, mid], 'rc': rc, 'ipull': ipull, 'idrop': idrop, 'contacts': contacts, 'id': comp['id'], 'part': part})
        elif ctype == 'GATE_FIRING':
            ckt.add_gate_firing(pins[0], pins[1], alpha_deg=parse_eng_val(comp.get('alpha', 60)), freq=parse_eng_val(comp.get('freq', 50)))
        elif ctype == 'WATTMETER':
            ckt.add_element({'type': 'WATTMETER', 'pins': list(pins[:4]), 'id': comp['id']})
        elif ctype == 'VCC':
            ckt.add_vsource(pins[0], 0, dc=val if val != 0 else 5.0)
        elif ctype == 'SW_SPDT':
            pos = comp.get('closed', True)
            ckt.add_resistor(pins[0], pins[1], 0.01 if pos else 1e9)
            ckt.add_resistor(pins[0], pins[2], 1e9 if pos else 0.01)
        elif ctype == 'PUSH_BTN':
            ckt.add_resistor(pins[0], pins[1], 0.01 if comp.get('closed', False) else 1e9)
        elif ctype == 'AMMETER':
            ckt.add_ammeter(pins[0], pins[1], id_tag=comp['id'])
        elif ctype == 'POT3':
            # بوتنشيوميتر حقيقي بـ 3 أطراف: [طرف1، طرف2، المنزلق] — R(طرف1↔منزلق) = R·pct
            pct = max(0.001, min(0.999, parse_eng_val(comp.get('pct', 50)) / 100.0)); rt = max(val, 1.0) * tol
            ckt.add_resistor(pins[0], pins[2], rt * pct); ckt.add_resistor(pins[2], pins[1], rt * (1.0 - pct))
        elif ctype == 'POT':
            pct = max(0.001, min(1.0, parse_eng_val(comp.get('pct', 50)) / 100.0))
            ckt.add_resistor(pins[0], pins[1], max(val, 1e-3) * pct * tol, id_tag=comp['id'], part=part)
        elif ctype == 'SW':
            ckt.add_resistor(pins[0], pins[1], 0.01 if comp.get('closed', True) else 1e9)
        elif ctype == 'LOGIC_TOGGLE':
            ckt.add_vsource(pins[0], 0, dc=5.0 if comp.get('closed', False) else 0.0)
        elif ctype == 'LM35':
            ckt.add_vsource(pins[0], 0, dc=parse_eng_val(comp.get('val', 25)) * 0.01)
        elif ctype == 'HCSR04':
            ckt.add_vsource(pins[0], 0, dc=min(5.0, (parse_eng_val(comp.get('val', 100)) / 400.0) * 5.0))
        elif ctype == 'PID':
            kp = override_pid[0] if override_pid else parse_eng_val(comp.get('kp', 2.0))
            ki = override_pid[1] if override_pid else parse_eng_val(comp.get('ki', 10.0))
            kd = override_pid[2] if override_pid else parse_eng_val(comp.get('kd', 0.05))
            ckt.add_pid(pins[0], pins[1], pins[2], kp=kp, ki=ki, kd=kd)
        elif ctype == 'LCD16':
            ckt.add_lcd(pins[0], id_tag=comp['id'])
        elif ctype in ['C', 'CELEC']:
            ckt.add_capacitor(pins[0], pins[1], max(val, 1e-15) * tol)
        elif ctype == 'L':
            ckt.add_inductor(pins[0], pins[1], max(val, 1e-9) * tol)
        elif ctype == 'TRF':
            ckt.add_transformer(pins[0], pins[1], pins[2], pins[3], ratio=val if val > 0 else 0.1)
            lm_ = parse_eng_val(comp.get('lm', 10.0))       # محاثة المغنطة على الابتدائي: المحول لا ينقل DC (كان المحول المثالي بينقله)
            if lm_ > 0: ckt.add_inductor(pins[0], pins[1], lm_)
        elif ctype == 'TRF_CT':
            # تاب ترانسفورمر 5 أطراف (Center-Tap Transformer): pins = [P1, P2, S1, CT, S2]
            ratio_ct = val if val > 0 else 0.0545
            ckt.add_transformer(pins[0], pins[1], pins[2], pins[3], ratio=ratio_ct)
            ckt.add_transformer(pins[0], pins[1], pins[3], pins[4], ratio=ratio_ct)
            lm_ = parse_eng_val(comp.get('lm', 10.0))
            if lm_ > 0: ckt.add_inductor(pins[0], pins[1], lm_)
        elif ctype == 'D':
            mp, note = resolve_model(comp, 'D', part, PART_MODELS.get(part)); ckt.model_notes.append(note)
            ckt.add_element({'type': 'D', 'pins': [pins[0], pins[1]], 'part': part, 'id': comp['id'], **{k: mp[k] for k in ('Is', 'n', 'rs', 'bv') if k in mp}})
            cj(pins[0], pins[1], mp.get('cjo'), mp.get('vj', 1.0), mp.get('mj', 0.5), mp.get('tt'), mp.get('Is'), mp.get('n'))     # سعة الوصلة + زمن الاسترداد
        elif ctype == 'LED':
            mp, note = resolve_model(comp, 'LED', part, PART_MODELS.get(part, 1.85)); ckt.model_notes.append(note)
            ckt.add_element({'type': 'LED', 'pins': [pins[0], pins[1]], 'part': part, 'id': comp['id'], 'vf': mp.get('vf', 1.85), **{k: mp[k] for k in ('Is', 'n', 'rs') if k in mp}})
        elif ctype == 'Z':
            mp, note = resolve_model(comp, 'Z', part, PART_MODELS.get(part, val if val > 0 else 5.1)); ckt.model_notes.append(note)
            vz = float(mp.get('val', val if val > 0 else 5.1))
            ckt.add_element({'type': 'Z', 'pins': [pins[0], pins[1]], 'part': part, 'id': comp['id'], 'val': vz * tol, 'rz': mp.get('rz', zener_rz(vz))})
        elif ctype == 'REG':
            vout = PART_MODELS.get(part, val if val > 0 else 5.0)
            ckt.add_regulator(pins[0], pins[1], pins[2], vout=vout, part=part)
        elif ctype == 'NE555':
            ckt.add_ne555(pins[0], pins[1], pins[2], pins[3], vcc=val if val > 0 else 5.0)
        elif ctype == 'MOTOR':
            p_up = part.upper().replace('NEMA', 'STEPPER').replace('28BYJ', 'STEPPER').replace('PMSM', 'BLDC').replace('PUMP', 'DC')
            mtype = 'STEPPER' if 'STEPPER' in p_up else (
                    'SERVO' if ('SERVO' in p_up or 'SG90' in p_up or 'MG996' in p_up) else (
                    'BLDC' if ('BLDC' in p_up or 'BRUSHLESS' in p_up) else (
                    'SYNCHRONOUS' if 'SYNC' in p_up else (
                    'INDUCTION' if any(k in p_up for k in ('INDUCTION', 'AC-1PH', 'CAPACITOR-START', 'FAN-220', 'COMPRESSOR')) else (
                    'UNIVERSAL' if 'UNIVERSAL' in p_up else (
                    'SERIES' if 'SERIES' in p_up else (
                    'SHUNT' if ('SHUNT' in p_up or 'COMPOUND' in p_up) else (
                    'DC-775' if ('775' in p_up or 'RS550' in p_up) else (
                    'N20' if any(k in p_up for k in ('N20', 'VIBR', 'LINEAR')) else 'DC')))))))))
            load_t = parse_eng_val(comp.get('load', 0.0))
            ckt.add_motor(pins[0], pins[1], motor_type=mtype, load_torque=load_t, id_tag=comp['id'], part=part)
        elif ctype == 'BCD7':
            ckt.add_element({'type': 'BCD7', 'pins': list(pins[:4]), 'id': comp['id']})
        elif ctype == 'V':
            ckt.add_vsource(
                pins[0], pins[1],
                dc=parse_eng_val(comp.get('dc', 0)), amp=parse_eng_val(comp.get('amp', 0)),
                freq=parse_eng_val(comp.get('freq', 0)), wave=comp.get('wave', 'sine'),
                phase=parse_eng_val(comp.get('phase', 0)),
                delay=parse_eng_val(comp.get('delay', 0)), duty=_duty(comp.get('duty'))
            )
        elif ctype == 'OP':
            _op = {'type': 'OP', 'pins': list(pins[:3]), 'part': part, 'id': comp['id']}
            for _k in ('gain', 'vsat', 'vpos', 'vneg'):              # خصائص المكبر من الواجهة (كانت تُتجاهل: التشبّع ثابت ±13.5V)
                if comp.get(_k) not in (None, ''): _op[_k] = parse_eng_val(comp[_k])
            ckt.add_element(_op)
        elif ctype == 'M':
            mp, note = resolve_model(comp, 'M', part, PART_MODELS.get(part)); ckt.model_notes.append(note)
            if note['source'] == 'generic' and val > 0 and 'vth' not in comp: mp['vth'] = val
            g_, d_, s_ = pins[0], internal(pins[1], mp.get('rd')), internal(pins[2], mp.get('rs'))
            ckt.add_element({'type': 'M', 'pins': [g_, d_, s_], 'part': part, 'id': comp['id'], **{k: mp[k] for k in ('vth', 'kp', 'lambda', 'pol') if k in mp}})
            if mp.get('cgs'): ckt.add_capacitor(g_, s_, float(mp['cgs']))
            if mp.get('cgd'): ckt.add_capacitor(g_, d_, float(mp['cgd']))
            _np = str(mp.get('pol', 'N')).upper().startswith('N')
            cj(s_ if _np else d_, d_ if _np else s_, mp.get('cbd'), mp.get('pb', 0.8), mp.get('mj', 0.5), 0, 1e-14, 1.0)
        elif ctype == 'Q':
            mp, note = resolve_model(comp, 'Q', part, PART_MODELS.get(part)); ckt.model_notes.append(note)
            if note['source'] == 'generic' and val > 0 and 'bf' not in comp: mp['bf'] = val
            b_, c_, e_ = internal(pins[0], mp.get('rb')), internal(pins[1], mp.get('rc')), internal(pins[2], mp.get('re'))
            ckt.add_element({'type': 'Q', 'pins': [b_, c_, e_], 'part': part, 'id': comp['id'], **{k: mp[k] for k in ('Is', 'bf', 'br', 'vaf', 'nf', 'ikf', 'pol') if k in mp}})
            _npn = str(mp.get('pol', 'NPN')).upper() != 'PNP'
            cj(b_ if _npn else e_, e_ if _npn else b_, mp.get('cje'), mp.get('vje', 0.75), mp.get('mje', 0.33), mp.get('tf'), mp.get('Is'), mp.get('nf'))
            cj(b_ if _npn else c_, c_ if _npn else b_, mp.get('cjc'), mp.get('vjc', 0.75), mp.get('mjc', 0.33), mp.get('tr'), mp.get('Is'), 1.0)
        elif ctype == 'SCR':
            vgt, ih = PART_MODELS.get(part, (parse_eng_val(comp.get('vgt', 0.7)), parse_eng_val(comp.get('ih', 0.005))))
            _el = {'type': 'SCR', 'pins': list(pins[:3]), 'vgt': vgt, 'ih': ih, 'part': part, 'id': comp['id']}
            if comp.get('alpha') not in (None, ''): _el['alpha'] = parse_eng_val(comp.get('alpha'))     # زاوية الإشعال (وحدة قدح) — المتحكم الوحيد في القدح
            ckt.add_element(_el)
        elif ctype == 'TRIAC':
            vgt, ih = PART_MODELS.get(part, (parse_eng_val(comp.get('vgt', 0.8)), parse_eng_val(comp.get('ih', 0.005))))
            _el = {'type': 'TRIAC', 'pins': list(pins[:3]), 'vgt': vgt, 'ih': ih, 'part': part, 'id': comp['id']}
            if comp.get('alpha') not in (None, ''): _el['alpha'] = parse_eng_val(comp.get('alpha'))
            ckt.add_element(_el)
        elif ctype == 'DIAC':
            vbo = PART_MODELS.get(part, val if val > 0 else 32.0)
            ckt.add_diac(pins[0], pins[1], vbo=vbo, part=part)
        elif ctype in ('COMPARATOR', 'SCHMITT', 'DFF', 'JKFF', 'COUNTER4', 'OPTO'):
            ckt.add_element({'type': ctype, 'pins': list(pins), 'part': part, 'id': comp['id'], 'vcc': val if (val > 0 and ctype in ('COMPARATOR', 'SCHMITT')) else 5.0, 'ctr': parse_eng_val(comp.get('ctr', 1.0)) or 1.0})
        elif ctype == 'NE555_8':
            ckt.add_element({'type': 'NE555_8', 'pins': list(pins), 'part': part})
        elif ctype in ['AND', 'OR', 'NOT', 'NAND', 'NOR', 'XOR', 'XNOR', 'BUF']:
            ckt.add_element({'type': ctype, 'pins': list(pins)})
        elif ctype == 'MCU':
            ckt.add_mcu(pins[0], pins[1], code=comp.get('code', ''), pwm_freq=val if val > 0 else 490.0, threshold=parse_eng_val(comp.get('th', 2.5)), part=part)
        elif ctype == 'UJT':
            # أطراف الواجهة: [E (يسار), B2 (فوق), B1 (تحت)] — PUT: [G (يسار), A (فوق), K (تحت)]
            pu = str(part).upper()
            if 'PUT' in pu or '6027' in pu or '6028' in pu:
                ckt.add_element({'type': 'PUT', 'pins': [pins[1], pins[2], pins[0]], 'part': part, 'id': comp['id'], 'iv': 25e-6 if '6028' in pu else 70e-6, 'ip': 0.15e-6 if '6028' in pu else 2e-6})
            else:
                ckt.add_element({'type': 'UJT2', 'pins': [pins[0], pins[2], pins[1]], 'part': part, 'id': comp['id'],
                                 'eta': parse_eng_val(comp.get('eta', 0.65)) or 0.65, 'rbb': parse_eng_val(comp.get('rbb', 7000)) or 7000.0, 'iv': parse_eng_val(comp.get('iv', 6e-3)) or 6e-3})
        elif ctype == 'OPTOTRIAC':
            pu = str(part).upper(); m_ = re.search(r'MOC30(\d)(\d)', pu)
            ift = {1: 15e-3, 2: 10e-3, 3: 5e-3}.get(int(m_.group(2)) if m_ else 1, 15e-3)
            ckt.add_element({'type': 'OPTOTRIAC', 'pins': list(pins[:4]), 'part': part, 'id': comp['id'], 'ift': ift, 'ih': 1e-4,
                             'zc': bool(m_ and m_.group(1) in ('4', '6', '8'))})
        elif ctype == 'VCVS':
            ckt.add_element({'type': 'VCVS', 'pins': list(pins[:4]), 'gain': parse_eng_val(comp.get('gain', val if val != 0 else 2.0)), 'id': comp['id']})
        elif ctype == 'VCCS':
            ckt.add_element({'type': 'VCCS', 'pins': list(pins[:4]), 'gain': parse_eng_val(comp.get('gain', val if val != 0 else 0.01)), 'id': comp['id']})
        elif ctype == 'LAMP':
            r_l = val if val > 0 else 14.4
            ckt.add_element({'type': 'LAMP', 'pins': [pins[0], pins[1]], 'val': r_l, 'vnom': parse_eng_val(comp.get('vnom', 12.0)) or 12.0, 'id': comp['id'], 'part': part})
        elif ctype == 'BUZZER':
            ckt.add_element({'type': 'BUZZER', 'pins': [pins[0], pins[1]], 'val': val if val > 0 else 120.0, 'id': comp['id'], 'part': part})
        elif ctype == 'CRYSTAL':
            f0 = max(1e3, val if val > 0 else 1e6)
            cm = parse_eng_val(comp.get('cm', 20e-15)) or 20e-15
            lm = 1.0 / (((2.0 * math.pi * f0) ** 2) * cm)
            rm = parse_eng_val(comp.get('rm', 25.0)) or 25.0
            c0 = parse_eng_val(comp.get('c0', 5e-12)) or 5e-12
            n_a, n_b = newnode(), newnode()
            ckt.add_resistor(pins[0], n_a, rm)
            ckt.add_inductor(n_a, n_b, lm)
            ckt.add_capacitor(n_b, pins[1], cm)
            ckt.add_capacitor(pins[0], pins[1], c0)
        elif ctype in ('MUX2', 'FULL_ADDER', 'DAC4'):
            ckt.add_element({'type': ctype, 'pins': list(pins), 'val': val if val > 0 else 5.0, 'vref': parse_eng_val(comp.get('vref', val if val > 0 else 5.0)) or 5.0, 'id': comp['id'], 'part': part})
        elif ctype in ('GND', 'VMETER', 'PROBE', 'OSC', 'LOGIC_PROBE'):
            pass   # أجهزة قياس فقط: تقرأ جهد العقد ولا تؤثر على الدائرة
        else:
            ckt.model_notes.append({'id': comp.get('id'), 'part': part, 'type': ctype, 'source': 'unsupported', 'ignored': [],
                                    'warn': f"القطعة '{part}' (النوع {ctype}) غير مدعومة في المحاكاة — يتم تجاهلها، فالنتيجة لا تتضمنها."})
    return ckt

@app.route('/api/export_spice', methods=['POST'])
def export_spice():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('components'), list):
        return jsonify({'status': 'error', 'message': 'طلب غير صالح'}), 400
    try:
        from spice_export import spice_netlist
        return jsonify({'status': 'success', 'netlist': spice_netlist(data, PART_MODELS)})
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'فشل التصدير: {e}'}), 400

@app.route('/api/parts', methods=['GET'])
def api_parts():
    try:
        q = request.args.get('q', '')
        cat = request.args.get('cat', 'الكل')
        subcat = request.args.get('subcat', 'الكل')
        try: offset = max(0, int(request.args.get('offset', 0)))
        except ValueError: offset = 0
        res = search_catalog(query=q, category=cat, subcategory=subcat, limit=100, offset=offset)
        return jsonify({
            'status': 'ok',
            'total': len(CATALOG),
            'matched': res['total_matched'],
            'tree': CATEGORIES_TREE,
            'items': res['items']
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e), 'total': 0, 'matched': 0, 'tree': {}, 'items': []}), 200

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/manifest.webmanifest')
def manifest():
    return send_from_directory(app.root_path, 'manifest.webmanifest', mimetype='application/manifest+json')

@app.route('/service-worker.js')
def service_worker():
    response = send_from_directory(app.root_path, 'service-worker.js', mimetype='application/javascript')
    response.headers['Service-Worker-Allowed'] = '/'
    response.headers['Cache-Control'] = 'no-cache'
    return response

@app.route('/simulate', methods=['POST'])
def simulate():
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get('components'), list):
            return jsonify({'status': 'error', 'message': 'طلب غير صالح: لازم JSON فيه components'}), 400
        mode = data.get('mode', 'transient')
        engine_req = str(data.get('engine', 'auto')).strip().lower()
        engine_fallback_reason = None
        seed = random.randrange(1 << 30)

        # تسريع فائق تلقائي: عند تثبيت ngspice (مثل Termux ngspice-47 KLU C++) تشغّل الدوائر الثقيلة/الطويلة مباشرة بـ ngspice (<0.2 ثانية بدل عشرات الثواني) مع رجوع فوري لـ ProSim عند أي تعثر
        _t_stop_peek = parse_eng_val(data.get('t_stop', 0.04)) if mode == 'transient' else 0.0
        _comps_list = data.get('components', [])
        _has_prosim_only = any(c.get('type') in ('MCU', 'NE555', 'NE555_8', 'DFF', 'JKFF', 'COUNTER4', 'UJT', 'OPTOTRIAC', 'BCD7', 'LCD16', 'WATTMETER', 'SCR', 'TRIAC', 'DIAC', 'GATE_FIRING', 'MOTOR', 'TRF_CT', 'RELAY', 'RELAY_SPDT', 'OPTO', 'PID') for c in _comps_list)
        _auto_use_ng = (
            engine_req == 'auto'
            and mode == 'transient'
            and not _has_prosim_only
            and (len(_comps_list) >= 8 or _t_stop_peek >= 0.25)
            and ngspice_bridge.is_available()
        )
        if mode in ('transient', 'bode') and (engine_req == 'ngspice' or _auto_use_ng):
            if ngspice_bridge.is_available():
                ng_res = ngspice_bridge.run_ngspice(data, part_models=PART_MODELS)
                if ng_res.get('status') == 'success' and ng_res.get('converged'):
                    try:
                        _doc_ng = circuit_doctor.diagnose_circuit(data, sim_result=ng_res)
                        ng_res['doctor'] = {
                            'score': _doc_ng.get('score', 100), 'health': _doc_ng.get('health', 'healthy'),
                            'errors': _doc_ng.get('counts', {}).get('errors', 0),
                            'warnings': _doc_ng.get('counts', {}).get('warnings', 0),
                            'fault_ids': _doc_ng.get('fault_ids', []),
                            'total_power_w': _doc_ng.get('total_power_w', 0.0)
                        }
                    except Exception:
                        pass
                    return jsonify(ng_res)
                if engine_req == 'ngspice':
                    engine_fallback_reason = ng_res.get('message') or 'تعذر تشغيل ngspice — تم الرجوع لمحرك ProSim الداخلي.'
            else:
                engine_fallback_reason = 'محرك ngspice غير مثبّت (في Termux: pkg install ngspice) — تم التشغيل بمحرك ProSim الداخلي.'

        if mode == 'bode':
            ckt = build_circuit(data, seed=seed)
            freqs, mags, phases, poles = ckt.run_ac_bode_and_stability(f_start=1.0, f_stop=1000000.0, points=160)
            _nn0 = int(data['num_nodes']); _bnotes = list(getattr(ckt, 'ac_notes', []))
            if engine_fallback_reason: _bnotes.insert(0, 'ℹ ' + engine_fallback_reason)
            return jsonify({'status': 'success', 'mode': 'bode', 'engine': 'prosim', 'engine_fallback_reason': engine_fallback_reason, 'ngspice_available': ngspice_bridge.is_available(), 'freqs': freqs, 'mags': mags[:_nn0], 'phases': phases[:_nn0], 'poles': poles, 'notes': _bnotes})
        elif mode == 'autotune':
            # Real ITAE optimization on the user's actual circuit!
            pid_comp = next((c for c in data.get('components', []) if c['type'] == 'PID'), None)
            if not pid_comp:
                return jsonify({'status': 'error', 'message': 'لا يوجد بلوك PID في الدائرة لضبطه'}), 400
            set_node = pid_comp['pins'][0]
            fb_node = pid_comp['pins'][1]
            t_stop = max(parse_eng_val(data.get('t_stop', 0.1)), 1e-4)
            best_itae = float('inf')
            best_gains = (2.0, 10.0, 0.05)
            candidates = [
                (1.5, 8.0, 0.02), (2.5, 15.0, 0.05), (3.8, 22.0, 0.07),
                (5.0, 35.0, 0.10), (7.5, 50.0, 0.15), (1.0, 5.0, 0.01)
            ]
            for gains in candidates:
                ckt_test = build_circuit(data, override_pid=gains, seed=seed)
                times, volts, *_ = ckt_test.run_transient(t_stop=t_stop, dt_base=t_stop / 250.0)
                if len(times) > 5 and set_node > 0 and fb_node > 0:
                    t_arr = np.array(times)
                    err = np.abs(np.array(volts[set_node]) - np.array(volts[fb_node]))   # volts قاموس مفاتيحه أرقام العقد نفسها
                    itae = float(np.trapezoid(t_arr * err, t_arr))
                    if itae < best_itae:
                        best_itae = itae
                        best_gains = gains
            return jsonify({'status': 'success', 'mode': 'autotune', 'kp': best_gains[0], 'ki': best_gains[1], 'kd': best_gains[2], 'itae': round(best_itae, 6)})
        else:
            ckt = build_circuit(data, seed=seed)
            if engine_req == 'prosim_trap':
                ckt._force_tr = True
            t_stop = max(parse_eng_val(data.get('t_stop', 0.04)), 1e-5)
            # Determine adaptive dt based on highest source frequency to prevent PWM/AC aliasing
            max_freq = max([parse_eng_val(c.get('freq', 0)) for c in data.get('components', []) if c['type'] == 'V'] + [0.0])
            # خطوات ذكية متكيفة: 80 نقطة/دورة للدوائر القصيرة (≤12 دورة)، و40 نقطة/دورة للمحاكاة الطويلة (مثل دوران المحركات) لسرعة 3× مع دقة كاملة
            _cycles = t_stop * max_freq
            if _cycles > 12.0:
                min_steps = max(1200, int(_cycles * 40))
            else:
                min_steps = max(1600, int(_cycles * 80))
            hint = data.get('dt_hint')
            if hint:
                try: min_steps = max(min_steps, int(t_stop / float(hint)))
                except Exception: pass
            if any(c.get('type') == 'NE555_8' for c in data.get('components', [])):
                min_steps = max(min_steps, 8000)     # توقيت الـ 555 يتحسب بدقة الخطوة الزمنية
            _LIN_TYPES = {'R', 'C', 'CELEC', 'L', 'V', 'VCC', 'I', 'POT', 'LDR', 'NTC', 'FUSE', 'AMMETER', 'WATTMETER', 'TRF', 'TRF_CT', 'OP', 'GND', 'VMETER', 'OSC', 'SW', 'PUSH_BTN', 'VCVS', 'VCCS', 'CRYSTAL', 'BUZZER', 'LOGIC_PROBE'}
            _all_linear = all(c.get('type') in _LIN_TYPES for c in data.get('components', []))
            min_steps = min(min_steps, 24000 if _all_linear else 8000)       # الدوائر الخطية سريعة: سقف أعلى للعينات
            dt = t_stop / min_steps

            import time as _time
            _t0 = _time.time()
            (times, node_voltages, led_states, power_stats, ammeter_stats,
             motor_stats, bcd_stats, lcd_stats, mcu_logs, bus_frames,
             fft_freqs, fft_mags, explanations, converged) = ckt.run_transient(t_stop=t_stop, dt_base=dt)
            diag = dict(getattr(ckt, 'diag', {}))
            warnings = []
            step_err = None; stat_err = None; phase_sens = False; partial = False; orig_converged = bool(converged)
            elapsed = _time.time() - _t0
            ppc = (len(times) - 1) / (t_stop * max_freq) if max_freq > 0 else None       # نقاط لكل دورة للمصدر الأسرع
            if ppc is not None and ppc < 20:
                warnings.append('عينات قليلة: %.0f نقطة لكل دورة عند %.4g Hz — الدقة محدودة. قلّل زمن المحاكاة أو استخدم دائرة أبطأ.' % (ppc, max_freq))
            def _acceptable(rr, ck):
                d = getattr(ck, 'diag', {}) or {}
                return bool(rr[-1]) or (bool(d.get('finite')) and d.get('nonconv_steps', 0) <= 0.30 * max(1, d.get('steps', 1)))
            _small_nc = bool(diag.get('finite')) and diag.get('nonconv_steps', 0) <= 0.30 * max(1, diag.get('steps', 1))
            # تحقق ذاتي: أعد الحل بخطوة نصف الحجم وقارن (لو الزمن مسموح) — الفرق الكبير = النتيجة حساسة للخطوة الزمنية
            if data.get('verify', True) and ((converged and elapsed < 0.6) or ((not converged) and _small_nc and elapsed < 6.0)) and min_steps * 2 <= 16000:
                ckt2 = build_circuit(data, seed=seed)
                if engine_req == 'prosim_trap': ckt2._force_tr = True
                r2 = ckt2.run_transient(t_stop=t_stop, dt_base=dt / 2.0)
                if _acceptable(r2, ckt2) and len(r2[0]) == 2 * (len(times) - 1) + 1:
                    nv2 = r2[1]; scale = 1e-3; err = 0.0; serr = 0.0
                    for k in node_voltages:
                        if k <= 0 or k not in nv2: continue
                        a1 = np.array(node_voltages[k]); a2 = np.array(nv2[k])[::2]
                        scale = max(scale, float(np.max(np.abs(a2))))
                        err = max(err, float(np.sqrt(np.mean((a1 - a2) ** 2))))
                        h1, h2 = a1[len(a1) // 2:], a2[len(a2) // 2:]            # إحصاءات النصف الثاني (لا تتأثر بطور/توقيت الموجة)
                        serr = max(serr, abs(float(np.sqrt(np.mean(h1 ** 2))) - float(np.sqrt(np.mean(h2 ** 2)))), abs(float(np.mean(h1)) - float(np.mean(h2))), abs(float(np.ptp(h1)) - float(np.ptp(h2))) / 2.0)
                    step_err = err / scale * 100.0; stat_err = serr / scale * 100.0
                    phase_sens = step_err > 1.0 and stat_err <= 4.0
                    (times, node_voltages, led_states, power_stats, ammeter_stats, motor_stats, bcd_stats, lcd_stats,
                     mcu_logs, bus_frames, fft_freqs, fft_mags, explanations, converged) = r2
                    diag = dict(getattr(ckt2, 'diag', {}))
                    cur_steps, cur_dt = 2 * min_steps, dt / 2.0
                    while step_err > 1.0 and not phase_sens and cur_steps * 2 <= 32000 and (_time.time() - _t0) < 8.0:
                        ck3 = build_circuit(data, seed=seed)
                        if engine_req == 'prosim_trap': ck3._force_tr = True
                        r3 = ck3.run_transient(t_stop=t_stop, dt_base=cur_dt / 2.0)
                        if not (_acceptable(r3, ck3) and len(r3[0]) == 2 * (len(times) - 1) + 1): break
                        a_prev = {k: np.array(node_voltages[k]) for k in node_voltages if k > 0}; err = 0.0; scale = 1e-3
                        for k, a1 in a_prev.items():
                            a2 = np.array(r3[1][k])[::2]; scale = max(scale, float(np.max(np.abs(a2)))); err = max(err, float(np.sqrt(np.mean((a1 - a2) ** 2))))
                        step_err = err / scale * 100.0; cur_steps *= 2; cur_dt /= 2.0
                        (times, node_voltages, led_states, power_stats, ammeter_stats, motor_stats, bcd_stats, lcd_stats,
                         mcu_logs, bus_frames, fft_freqs, fft_mags, explanations, converged) = r3
                        diag = dict(getattr(ck3, 'diag', {}))
                    if step_err > 1.0 and not phase_sens:
                        warnings.append('النتيجة حساسة للخطوة الزمنية (فرق %.2f%% بين خطوتين حتى %d نقطة) — الدائرة فيها أحداث تبديل حادة؛ قد لا تتقارب القيم الدقيقة.' % (step_err, cur_steps))
            if (not orig_converged) and step_err is not None and (step_err <= 1.5 or phase_sens) and diag.get('finite') and diag.get('peak_i', 0) < 1e3:
                partial = True; converged = True       # Newton تعثّر في لحظات تبديل قليلة لكن الحل ثابت عند تنقيح الخطوة
                explanations = ['≈ تقارب جزئي: Newton تعثّر في %d خطوة (لحظات تبديل) لكن التحقق بخطوة أدق ثابت (%s) — النتيجة مقبولة.' % (diag.get('nonconv_steps', 0), ('إحصاءات RMS/القمم/المتوسط فرقها %.2f%% — التوقيت الدقيق يتغيّر مع الخطوة' % stat_err) if phase_sens else ('فرق RMS = %.2f%%' % step_err))]
            if not converged:
                warnings.append(explanations[0] if explanations else 'الحل لم يتقارب')
            _notes = list(getattr(ckt, 'model_notes', []))
            for _n in _notes:
                if _n.get('source') == 'unsupported' or (_n.get('warn') and _n.get('source') == 'user-model-error'):
                    warnings.append(_n['warn'])
            warnings += list(dict.fromkeys(getattr(ckt, 'mcu_errors', [])))
            for _n in _notes:
                if _n.get('warn') and _n.get('source') not in ('unsupported', 'generic'):
                    warnings.append(_n['warn'])        # .MODEL فيه خطأ/لا يناسب القطعة
            _generic = sorted({str(_n['part']) for _n in _notes if _n.get('source') == 'generic'})
            if engine_fallback_reason:
                warnings.append(engine_fallback_reason)
                explanations = list(explanations) + ['ℹ ' + engine_fallback_reason]
            accuracy = {'converged': bool(converged), 'engine': 'prosim', 'generic_models': _generic, 'unsupported': [n['part'] for n in _notes if n.get('source') == 'unsupported'], 'verified': step_err is not None, 'step_error_pct': None if step_err is None else round(step_err, 4),
                        'nonconv_steps': diag.get('nonconv_steps', 0), 'soft_nonconv': bool(diag.get('soft_nonconv')), 'partial': partial, 'points_per_cycle': None if ppc is None else round(ppc, 1), 'stat_error_pct': None if stat_err is None else round(stat_err, 4), 'phase_sensitive': bool(phase_sens), 'integrator': diag.get('integrator'), 'warnings': warnings,
                        'model_notes': [n for n in getattr(ckt, 'model_notes', [])]}

            _volts_out = [node_voltages[k] for k in sorted(k for k in node_voltages if 0 < k <= int(data['num_nodes']))]
            # 1) فحص الأعطال الذكي (ERC) وحساب القدرة يعملان تلقائياً مع كل محاكاة بدون ضغط أي زر
            _doctor_auto = None
            try:
                _dr = circuit_doctor.diagnose_circuit(data, sim_result={'leds': led_states, 'powers': power_stats, 'accuracy': accuracy})
                _doctor_auto = {
                    'score': _dr.get('score', 100), 'health': _dr.get('health', 'healthy'),
                    'errors': _dr.get('counts', {}).get('errors', 0),
                    'warnings': _dr.get('counts', {}).get('warnings', 0),
                    'fault_ids': _dr.get('fault_ids', []),
                    'total_power_w': _dr.get('total_power_w', 0.0)
                }
            except Exception:
                pass

            # 2) تحقق تلقائي بمحرّك ngspice SPICE3 في وضع auto عند توفره وتوافق الدائرة (مهلة سريعة 4 ثوانٍ)
            _spice_verify = None
            _ng_avail = ngspice_bridge.is_available()
            if _ng_avail and engine_req == 'auto' and data.get('auto_spice', True) and len(data.get('components', [])) <= 25 and (_time.time() - _t0) < 1.5:
                try:
                    _ok_sp, _, _ = ngspice_bridge.check_spice_compatibility(data, part_models=PART_MODELS)
                    if _ok_sp:
                        _ng_chk = ngspice_bridge.run_ngspice(data, part_models=PART_MODELS, timeout=4)
                        if _ng_chk.get('status') == 'success' and _ng_chk.get('voltages'):
                            _cmp = ngspice_bridge.compare_waveforms(times, _volts_out, _ng_chk['times'], _ng_chk['voltages'])
                            _spice_verify = {
                                'verified': True,
                                'version': ngspice_bridge.ngspice_status().get('version'),
                                'match_pct': _cmp['match_pct'],
                                'worst_rms_err_pct': _cmp['worst_rms_err_pct'],
                                'verdict': _cmp['verdict']
                            }
                except Exception:
                    pass

            _active_eng = 'prosim_trap' if (engine_req == 'prosim_trap' or diag.get('integrator') == 'trapezoidal') else 'prosim_bdf2'
            return jsonify({
                'status': 'success', 'mode': mode, 'engine': _active_eng, 'engine_mode': engine_req,
                'engine_fallback_reason': engine_fallback_reason,
                'ngspice_available': _ng_avail, 'spice_verify': _spice_verify, 'doctor': _doctor_auto,
                'converged': converged,
                'times': times, 'voltages': _volts_out, 'num_steps': len(times) - 1,
                'leds': led_states, 'powers': power_stats, 'ammeters': ammeter_stats,
                'motors': motor_stats, 'bcds': bcd_stats, 'lcds': lcd_stats,
                'mcu_logs': mcu_logs, 'bus_frames': bus_frames,
                'fft_freqs': fft_freqs, 'fft_mags': fft_mags, 'explanations': explanations, 'accuracy': accuracy, 'wattmeters': diag.get('meters', {}), 'ammeters_ac': diag.get('ammeter_ac', {})
            })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400


@app.route('/api/scan-sketch', methods=['POST'])
def scan_sketch():
    from flask import request, jsonify
    from sketch_ai import analyze_sketch_hybrid
    if 'image' not in request.files:
        return jsonify({'success': False, 'error': 'لم يتم العثور على صورة', 'code': 'BAD_IMAGE'}), 400
    f = request.files['image']
    api_key = (request.headers.get('X-Api-Key') or request.form.get('api_key') or '').strip() or None
    result = analyze_sketch_hybrid(f.read(), mime_type=f.mimetype or 'image/jpeg', api_key=api_key)
    return jsonify(result), (200 if result.get('success') else 422)

@app.route('/api/engine_status', methods=['GET'])
def api_engine_status():
    refresh = request.args.get('refresh', '0') == '1'
    st = ngspice_bridge.ngspice_status(force_refresh=refresh)
    return jsonify({
        'status': 'ok',
        'default_engine': 'auto',
        'engines': ['prosim', 'ngspice'],
        'ngspice': st
    })


@app.route('/api/compare_ngspice', methods=['POST'])
def api_compare_ngspice():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('components'), list):
        return jsonify({'status': 'error', 'message': 'طلب غير صالح: لازم JSON فيه components'}), 400
    try:
        st = ngspice_bridge.ngspice_status()
        compatible, unsupported, net_body = ngspice_bridge.check_spice_compatibility(data, part_models=PART_MODELS)
        from spice_export import spice_netlist
        full_cir = spice_netlist(data, PART_MODELS)
        if not st['available']:
            return jsonify({
                'status': 'unavailable',
                'message': 'محرك ngspice غير مثبّت على هذا الجهاز. ثبّته لتفعيل المقارنة الحية مع SPICE3.',
                'install_hint': st['install_hint'],
                'netlist': full_cir
            })
        if not compatible:
            return jsonify({
                'status': 'unsupported',
                'message': 'هذه الدائرة تحتوي على عناصر متقدمة خاصة بـ ProSim لا مقابل مباشر لها في التصدير الأساسي لـ ngspice.',
                'unsupported': unsupported,
                'netlist': full_cir
            })

        # تشغيل ProSim أولاً
        t_stop = max(parse_eng_val(data.get('t_stop', 0.04)), 1e-5)
        max_freq = max([parse_eng_val(c.get('freq', 0)) for c in data.get('components', []) if c['type'] == 'V'] + [0.0])
        steps = min(8000, max(2400, int(t_stop * max_freq * 80)))
        ckt = build_circuit(data, seed=1)
        r_pro = ckt.run_transient(t_stop=t_stop, dt_base=t_stop / steps)
        num_nodes = int(data.get('num_nodes', 1))
        pro_v = [r_pro[1][k] for k in sorted(k for k in r_pro[1] if 0 < k <= num_nodes)]

        # تشغيل ngspice
        ng_res = ngspice_bridge.run_ngspice(data, part_models=PART_MODELS)
        if ng_res.get('status') != 'success':
            return jsonify({'status': 'error', 'message': ng_res.get('message', 'فشل ngspice'), 'netlist': full_cir}), 400

        cmp_report = ngspice_bridge.compare_waveforms(r_pro[0], pro_v, ng_res['times'], ng_res['voltages'])
        return jsonify({
            'status': 'success',
            'ngspice_version': st['version'],
            'comparison': cmp_report,
            'netlist': full_cir
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'خطأ أثناء المقارنة: {e}'}), 400


@app.route('/api/diagnose', methods=['POST'])
def api_diagnose():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('components'), list):
        return jsonify({'status': 'error', 'message': 'طلب غير صالح: لازم JSON فيه components'}), 400
    try:
        report = circuit_doctor.diagnose_circuit(data, sim_result=data.get('sim_result'))
        fmt = (request.args.get('format') or data.get('format') or 'json').lower()
        if fmt == 'csv':
            from flask import Response
            return Response(
                report['bom_csv'],
                mimetype='text/csv; charset=utf-8',
                headers={'Content-Disposition': 'attachment; filename="prosim_bom.csv"'}
            )
        return jsonify({'status': 'success', **report})
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'فشل فحص الدائرة: {e}'}), 400

@app.route('/api/engines', methods=['GET'])
def api_engines():
    import proteus_engines
    return jsonify({'status': 'ok', **proteus_engines.get_all_engines_status()})


@app.route('/api/analysis/dc_sweep', methods=['POST'])
def api_dc_sweep():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('components'), list):
        return jsonify({'status': 'error', 'message': 'طلب غير صالح: لازم JSON فيه components'}), 400
    try:
        import proteus_engines
        return jsonify(proteus_engines.run_dc_sweep(
            data,
            source_id=data.get('source_id'),
            v_start=data.get('v_start', 0.0),
            v_stop=data.get('v_stop', 12.0),
            points=data.get('points', 41),
            out_node=data.get('out_node')
        ))
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'فشل المسح المستمر (.DC): {e}'}), 400


@app.route('/api/analysis/param_sweep', methods=['POST'])
def api_param_sweep():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('components'), list):
        return jsonify({'status': 'error', 'message': 'طلب غير صالح: لازم JSON فيه components'}), 400
    try:
        import proteus_engines
        return jsonify(proteus_engines.run_param_sweep(
            data,
            comp_id=data.get('comp_id'),
            param=data.get('param', 'val'),
            start=data.get('start'),
            stop=data.get('stop'),
            steps=data.get('steps', 5),
            out_node=data.get('out_node')
        ))
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'فشل مسح القيم (.STEP): {e}'}), 400


@app.route('/api/analysis/monte_carlo', methods=['POST'])
def api_monte_carlo():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('components'), list):
        return jsonify({'status': 'error', 'message': 'طلب غير صالح: لازم JSON فيه components'}), 400
    try:
        import proteus_engines
        return jsonify(proteus_engines.run_monte_carlo(
            data,
            runs=data.get('runs', 10),
            tol_pct=data.get('tol_pct', 5.0),
            out_node=data.get('out_node'),
            seed=data.get('seed', 42)
        ))
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'فشل تحليل مونت كارلو (.MC): {e}'}), 400


@app.route('/api/analysis/fourier', methods=['POST'])
def api_fourier():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('components'), list):
        return jsonify({'status': 'error', 'message': 'طلب غير صالح: لازم JSON فيه components'}), 400
    try:
        import proteus_engines
        return jsonify(proteus_engines.run_fourier_pq(data, out_node=data.get('out_node')))
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'فشل تحليل فورييه (.FOUR): {e}'}), 400


@app.route('/api/analysis/stability', methods=['POST'])
def api_stability():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('components'), list):
        return jsonify({'status': 'error', 'message': 'طلب غير صالح: لازم JSON فيه components'}), 400
    try:
        import proteus_engines
        return jsonify(proteus_engines.run_stability_analysis(
            data,
            out_node=data.get('out_node'),
            f_start=data.get('f_start', 1.0),
            f_stop=data.get('f_stop', 1e6),
            points=data.get('points', 160)
        ))
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'فشل تحليل الاستقرار (.AC): {e}'}), 400

if __name__ == '__main__':
    print("\n🚀 ProSim Singularity v12.0 SPICE-Accurate Server is running on 127.0.0.1:5000!\n")
    app.run(host='127.0.0.1', port=5000, debug=False)
