"""تحويل نتيجة قراءة الرسمة (من نموذج رؤية) إلى دائرة ProSim صالحة + فحوصات كهربية (ERC).
المبدأ: لا نثق بنتيجة النموذج. نُحوّلها إلى (عقد) ثم نتحقق ونولّد الأسلاك والمواضع بأنفسنا، ونُرجع قائمة مشاكل صريحة."""
import re
from collections import defaultdict, deque
from models import spice_num

# أسماء الأطراف لكل نوع — الترتيب مطابق تمامًا لـ getPins في الواجهة ولمحرك الحل
TERMINALS = {
    'R': ['1', '2'], 'C': ['1', '2'], 'CELEC': ['+', '-'], 'L': ['1', '2'], 'FUSE': ['1', '2'], 'POT': ['1', '2'], 'LDR': ['1', '2'], 'NTC': ['1', '2'],
    'SW': ['1', '2'], 'PUSH_BTN': ['1', '2'], 'V': ['+', '-'], 'VCC': ['+'], 'I': ['from', 'to'], 'GND': ['GND'],
    'D': ['A', 'K'], 'LED': ['A', 'K'], 'Z': ['A', 'K'], 'DIAC': ['1', '2'],
    'Q': ['B', 'C', 'E'], 'M': ['G', 'D', 'S'], 'OP': ['+', '-', 'OUT'], 'COMPARATOR': ['+', '-', 'OUT'],
    'SCR': ['G', 'K', 'A'], 'TRIAC': ['G', 'MT1', 'MT2'],
    'TRF': ['P1', 'P2', 'S1', 'S2'], 'BRIDGE': ['AC1', 'AC2', 'DC+', 'DC-'],
    'NE555_8': ['GND', 'TRIG', 'OUT', 'RESET', 'CTRL', 'THR', 'DIS', 'VCC'],
    'AND': ['A', 'B', 'Y'], 'OR': ['A', 'B', 'Y'], 'NAND': ['A', 'B', 'Y'], 'NOR': ['A', 'B', 'Y'], 'XOR': ['A', 'B', 'Y'], 'XNOR': ['A', 'B', 'Y'],
    'NOT': ['A', 'Y'], 'BUF': ['A', 'Y'], 'SCHMITT': ['IN', 'OUT'],
    'DFF': ['D', 'CLK', 'RST', 'Q', 'QN'], 'JKFF': ['J', 'CLK', 'K', 'Q', 'QN'], 'COUNTER4': ['CLK', 'RST', 'Q0', 'Q1', 'Q2', 'Q3'],
    'AMMETER': ['1', '2'], 'VMETER': ['+', '-'], 'WATTMETER': ['V+', 'V-', 'I+', 'I-'],
    'RELAY': ['COIL+', 'COIL-', 'C1', 'C2'],
}
_ALIAS_TERM = {'ANODE': 'A', 'CATHODE': 'K', 'BASE': 'B', 'COLLECTOR': 'C', 'EMITTER': 'E', 'GATE': 'G', 'DRAIN': 'D', 'SOURCE': 'S', 'IN+': '+', 'IN-': '-', 'NON-INVERTING': '+', 'INVERTING': '-',
               'POS': '+', 'NEG': '-', 'PLUS': '+', 'MINUS': '-', 'OUTPUT': 'OUT', 'IN': 'IN', 'ANODE(MT2)': 'MT2', 'CATHODE(MT1)': 'MT1', 'A/MT2': 'MT2', 'K/MT1': 'MT1', 'P': 'P1', 'S': 'S1'}
_TYPE_ALIAS = {'RESISTOR': 'R', 'LOAD': 'R', 'CAPACITOR': 'C', 'INDUCTOR': 'L', 'DIODE': 'D', 'GROUND': 'GND', 'VAC': 'V', 'V_AC': 'V', 'AC': 'V', 'VSOURCE': 'V', 'BATTERY': 'V', 'DC': 'V',
               'SWITCH': 'SW', 'POTENTIOMETER': 'POT', 'BJT': 'Q', 'NPN': 'Q', 'PNP': 'Q', 'MOSFET': 'M', 'NMOS': 'M', 'PMOS': 'M', 'OPAMP': 'OP', 'OP-AMP': 'OP', 'THYRISTOR': 'SCR', 'ZENER': 'Z',
               '555': 'NE555_8', 'NE555': 'NE555_8', 'TRANSFORMER': 'TRF', 'ELECTROLYTIC': 'CELEC', 'CURRENT_SOURCE': 'I', 'ISOURCE': 'I'}
_NEEDS_VALUE = {'R': 'المقاومة', 'C': 'السعة', 'CELEC': 'السعة', 'L': 'المحاثة'}
_PASSTHROUGH = ('vf', 'Is', 'n', 'rs', 'bv', 'bf', 'br', 'vaf', 'nf', 'vth', 'kp', 'lambda', 'ratio', 'ctr', 'rz', 'vsat', 'gain')   # باراميترات نموذج تُحفظ إن قُرئت
DEFAULT_PART = {'R': 'R', 'C': 'C', 'L': 'L', 'CELEC': 'CELEC', 'D': '1N4148', 'LED': 'LED-RED', 'Z': '1N4733', 'Q': '2N2222', 'M': '2N7000', 'OP': 'LM741', 'COMPARATOR': 'LM393',
                'SCR': 'BT151', 'TRIAC': 'BT136', 'NE555_8': 'NE555', 'TRF': 'TRF', 'SW': 'SW', 'POT': 'POT', 'V': 'V', 'VCC': 'VCC', 'I': 'I', 'GND': 'GND'}
_GROUND_NAMES = {'0', 'GND', 'GROUND', 'VSS', 'AGND', 'DGND', 'EARTH'}

def canon_type(t):
    s = str(t or '').strip().upper().replace(' ', '_')
    return _TYPE_ALIAS.get(s, s)

def canon_terminal(ctype, name):
    names = TERMINALS.get(ctype, [])
    s = str(name).strip()
    if s in names: return names.index(s)
    u = s.upper(); u = _ALIAS_TERM.get(u, u)
    for i, n in enumerate(names):
        if n.upper() == u: return i
    if re.fullmatch(r'\d+', s):                 # رقم: 0-based عند التوافق مع شكل wires القديم، ولا نخمّن هنا
        return int(s) if 0 <= int(s) < len(names) else None
    return None

def _num(v):
    try:
        if v is None or v == '' or isinstance(v, bool): return None
        return float(v) if not isinstance(v, str) else spice_num(v)
    except Exception:
        return None

def sanitize(raw):
    """raw: dict من نموذج الرؤية (إما components[*].nets أو الشكل القديم wires). يرجع دائرة نظيفة + issues"""
    issues = []
    def add(level, msg, cid=None): issues.append({'level': level, 'msg': msg, 'id': cid})
    if not isinstance(raw, dict) or not isinstance(raw.get('components'), list) or not raw['components']:
        return {'success': False, 'error': 'لم تُقرأ أي قطعة من الصورة', 'issues': [{'level': 'error', 'msg': 'لم تُقرأ أي قطعة من الصورة', 'id': None}], 'blocking': True}
    comps, seen = [], set()
    old_to_new = {}
    for idx, c in enumerate(raw['components']):
        if not isinstance(c, dict): continue
        ctype = canon_type(c.get('type'))
        name = str(c.get('name') or c.get('label') or f'{ctype}{idx + 1}')
        if ctype not in TERMINALS:
            add('error', f"القطعة '{name}' من نوع غير مدعوم ({c.get('type')}) — تم استبعادها، والنتيجة لا تتضمنها.", None); continue
        cid = c.get('id')
        if not isinstance(cid, int) or isinstance(cid, bool) or cid in seen:
            if isinstance(cid, int) and cid in seen: add('warn', f"معرّف مكرر {cid} — أُعيد ترقيم القطعة '{name}'.", None)
            cid = max(seen | {0}) + 1
        seen.add(cid); old_to_new[str(c.get('id'))] = cid
        comp = {'id': cid, 'type': ctype, 'part': str(c.get('part') or DEFAULT_PART.get(ctype, ctype)), 'name': name, 'rot': 0}
        conf = _num(c.get('confidence'))
        if conf is not None and conf < 0.7: add('warn', f"ثقة القراءة منخفضة للقطعة {name} ({conf:.0%}) — راجعها.", cid)
        if c.get('note'): add('info', f"{name}: {c['note']}", cid)
        # القيم
        val = c.get('val', c.get('value'))
        if ctype in _NEEDS_VALUE:
            v = _num(val)
            if v is None or v <= 0: add('error', f"قيمة {_NEEDS_VALUE[ctype]} للقطعة {name} غير مقروءة/غير صالحة ({val!r}).", cid); v = None
            comp['val'] = str(val).strip() if v is not None else ''
        elif ctype == 'V':
            dc, amp, fr = _num(c.get('dc')), _num(c.get('amp')), _num(c.get('freq'))
            if dc is None and not amp and _num(val) is not None: dc = _num(val)          # القيمة جاءت في val
            if (dc is None) and not amp: add('error', f"جهد المصدر {name} غير مقروء.", cid)
            comp.update(dc=dc or 0.0, amp=amp or 0.0, freq=fr or 0.0, wave=str(c.get('wave') or 'sine').lower())
            if amp and not fr: add('error', f"المصدر المتردد {name} بلا تردد.", cid)
        elif ctype in ('VCC', 'I', 'Z', 'POT', 'FUSE', 'LDR', 'NTC'):
            v = _num(val)
            if v is None or (ctype in ('VCC', 'Z') and v <= 0): add('error', f"قيمة {name} غير مقروءة ({val!r}).", cid)
            comp['val'] = str(val).strip() if v is not None else ''
            if ctype == 'POT': comp['pct'] = _num(c.get('pct')) if _num(c.get('pct')) is not None else 50
        elif ctype in ('Q',):
            pol = str(c.get('pol') or c.get('polarity') or '').upper()
            comp['pol'] = 'PNP' if 'PNP' in pol or 'PNP' in str(c.get('part', '')).upper() or 'PNP' in str(c.get('type', '')).upper() else 'NPN'
            if not c.get('part'): add('warn', f"{name}: لم يُقرأ رقم الترانزستور — استُخدم {DEFAULT_PART['Q']} كنموذج عام.", cid)
        elif ctype == 'M':
            pol = str(c.get('pol') or c.get('polarity') or c.get('channel') or '').upper()
            comp['pol'] = 'P' if (pol.startswith('P') or 'PMOS' in str(c.get('type', '')).upper() or 'P-CH' in str(c.get('part', '')).upper()) else 'N'   # ‹N›/‹P› كما يتوقع المحرك
            if not c.get('part'): add('warn', f"{name}: لم يُقرأ رقم الـ MOSFET — استُخدم نموذج عام.", cid)
        elif ctype in ('D', 'LED', 'Z') and not c.get('part') and ctype == 'D': add('warn', f"{name}: لم يُقرأ نوع الدايود — استُخدم نموذج عام.", cid)
        elif ctype in ('SCR', 'TRIAC'):
            a = _num(c.get('alpha'))
            if a is not None: comp['alpha'] = a                      # لا قيمة افتراضية: إن لم تُذكر زاوية فالقدح من البوابة
        elif ctype in ('SW', 'PUSH_BTN'):
            comp['closed'] = bool(c.get('closed', True))
        for k in _PASSTHROUGH:                                      # لا نفقد أي قيمة قُرئت من الصورة
            if c.get(k) not in (None, ''):
                nv = _num(c.get(k))
                if nv is None: add('warn', f"{name}: قيمة '{k}' غير مفهومة ({c.get(k)!r}) — تم تجاهلها.", cid)
                else: comp[k] = nv
        if isinstance(c.get('model'), str) and c['model'].strip() and ctype in ('D', 'LED', 'Z', 'Q', 'M'): comp['model'] = c['model'].strip()   # .MODEL ملصوق
        if 'val' not in comp and _num(val) is not None and ctype not in ('V', 'GND'): comp['val'] = str(val).strip()
        comps.append(comp)
    by_id = {c['id']: c for c in comps}
    # ---- تجميع العقد: من nets (المفضّل) أو من wires (الشكل القديم) ----
    parent = {}
    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a: parent[a] = parent[parent[a]]; a = parent[a]
        return a
    def union(a, b): parent[find(a)] = find(b)
    net_name = {}
    any_nets = any(isinstance(c, dict) and isinstance(c.get('nets'), dict) for c in raw['components'])
    if any_nets:
        for c in raw['components']:
            if not isinstance(c, dict) or not isinstance(c.get('nets'), dict): continue
            cid = old_to_new.get(str(c.get('id')))
            comp = by_id.get(cid)
            if comp is None: continue
            for term, net in c['nets'].items():
                pi = canon_terminal(comp['type'], term)
                if pi is None or pi >= len(TERMINALS[comp['type']]):
                    add('error', f"الطرف '{term}' غير موجود في {comp['name']} ({comp['type']}: {', '.join(TERMINALS[comp['type']])}).", cid); continue
                nn = 'GND' if str(net).strip().upper() in _GROUND_NAMES else str(net).strip()
                if not nn: add('error', f"طرف {term} في {comp['name']} بلا عقدة.", cid); continue
                key = (cid, pi); find(key); net_name[('net', nn)] = nn
                union(key, ('net', nn))
    else:
        for w in raw.get('wires') or []:
            ends = []
            for e in (w.get('from'), w.get('to')) if isinstance(w, dict) else ():
                if not isinstance(e, dict): ends.append(None); continue
                cid = old_to_new.get(str(e.get('compId'))); pin = e.get('pinIdx', e.get('pin'))
                comp = by_id.get(cid)
                if comp is None or not isinstance(pin, int) or not (0 <= pin < len(TERMINALS[comp['type']])):
                    add('error', f"سلك يشير لطرف غير موجود (قطعة {e.get('compId')}، طرف {pin}) — لم يُوصَّل.", None); ends.append(None); continue
                ends.append((cid, pin))
            if len(ends) == 2 and ends[0] and ends[1]: union(ends[0], ends[1])
    # ---- الأرضي: كل رموز GND (والعقدة المسمّاة 0/GND) عقدة واحدة، ثم يُعاد رسم رمز GND مستقل لكل طرف أرضي ----
    gnd_comps = [c for c in comps if c['type'] == 'GND']
    gnd_keys = [(c['id'], 0) for c in gnd_comps]
    for k in gnd_keys: find(k)
    anchor = gnd_keys[0] if gnd_keys else (('net', 'GND') if ('net', 'GND') in parent else None)
    if anchor is not None:
        for k in gnd_keys: union(k, anchor)
        if ('net', 'GND') in parent: union(('net', 'GND'), anchor)
    gnd_root = find(anchor) if anchor is not None else None
    real = [c for c in comps if c['type'] != 'GND']
    by_id = {c['id']: c for c in comps}
    if not real: add('error', 'لا توجد قطع قابلة للمحاكاة بعد الاستبعاد.')
    if gnd_root is None: add('error', 'لا يوجد GND في الدائرة — لا يمكن المحاكاة بدون مرجع.')
    pin_root = {}
    for c in real:
        for pi in range(len(TERMINALS[c['type']])):
            if (c['id'], pi) in parent: pin_root[(c['id'], pi)] = find((c['id'], pi))
    count = defaultdict(int)
    for r in pin_root.values(): count[r] += 1
    for c in real:
        strict = c['type'] in ('Q', 'M', 'SCR', 'TRIAC', 'OP', 'COMPARATOR', 'NE555_8', 'TRF', 'BRIDGE')
        for pi, tn in enumerate(TERMINALS[c['type']]):
            r = pin_root.get((c['id'], pi))
            if r is None: add('error' if strict else 'warn', f"الطرف {tn} في {c['name']} غير موصول (عائم).", c['id'])
            elif count[r] < 2 and r != gnd_root: add('warn', f"الطرف {tn} في {c['name']} على عقدة بطرف واحد فقط (غالبًا سلك ناقص).", c['id'])
    for c in real:
        if len(TERMINALS[c['type']]) >= 2 and pin_root.get((c['id'], 0)) is not None and pin_root.get((c['id'], 0)) == pin_root.get((c['id'], 1)):
            if c['type'] == 'V': add('error', f"طرفا المصدر {c['name']} على نفس العقدة (قصر).", c['id'])
            elif c['type'] in ('R', 'C', 'L', 'D', 'LED', 'Z'): add('warn', f"طرفا {c['name']} على نفس العقدة (القطعة مقصورة ولا تؤثر).", c['id'])
    vs = [(frozenset((pin_root.get((c['id'], 0)), pin_root.get((c['id'], 1)))), c) for c in real if c['type'] == 'V']
    for a in range(len(vs)):
        for b in range(a + 1, len(vs)):
            if vs[a][0] == vs[b][0] and len(vs[a][0]) == 2 and (vs[a][1].get('dc'), vs[a][1].get('amp')) != (vs[b][1].get('dc'), vs[b][1].get('amp')):
                add('error', f"المصدران {vs[a][1]['name']} و{vs[b][1]['name']} متوازيان بقيمتين مختلفتين (قصر).")
    # ---- أسلاك العقد غير الأرضية: سلسلة داخل كل عقدة ----
    groups = defaultdict(list)
    for key, r in pin_root.items():
        if r != gnd_root: groups[r].append(key)
    wires = []
    for r, pins in groups.items():
        pins = sorted(pins)
        for a, b in zip(pins, pins[1:]): wires.append({'from': {'compId': a[0], 'pinIdx': a[1]}, 'to': {'compId': b[0], 'pinIdx': b[1]}})
    # ---- مواضع تلقائية: طبقات BFS من المصادر ----
    adj = defaultdict(set)
    for w in wires: adj[w['from']['compId']].add(w['to']['compId']); adj[w['to']['compId']].add(w['from']['compId'])
    starts = [c['id'] for c in real if c['type'] in ('V', 'VCC', 'I')] or [c['id'] for c in real[:1]]
    depth = {i: 0 for i in starts}; dq = deque(starts)
    while dq:
        u = dq.popleft()
        for v in adj[u]:
            if v not in depth: depth[v] = depth[u] + 1; dq.append(v)
    for c in real: depth.setdefault(c['id'], max(depth.values(), default=0) + 1)
    rows = defaultdict(int)
    for c in sorted(real, key=lambda c: (depth[c['id']], c['id'])):
        d = depth[c['id']]
        c['x'] = 120 + d * 180
        c['y'] = 140 + rows[d] * 160
        rows[d] += 1
        if c['type'] in ('C', 'CELEC', 'R', 'D', 'LED', 'Z') and pin_root.get((c['id'], 1)) == gnd_root and pin_root.get((c['id'], 0)) != gnd_root:
            c['rot'] = 90
    # ---- رموز GND: واحد لكل طرف أرضي بمحاذاة نظيفة على شبكة 20px ----
    out_comps = list(real); nid = max([c['id'] for c in comps] + [0]) + 1
    for key, r in sorted(pin_root.items()):
        if r != gnd_root: continue
        c = by_id[key[0]]
        gx = int(round((c['x'] + (0 if c.get('rot') == 90 else (40 if key[1] == 1 else (-40 if key[1] == 0 else 20)))) / 20)) * 20
        gy = int(round((c['y'] + 100) / 20)) * 20
        out_comps.append({'id': nid, 'type': 'GND', 'part': 'GND', 'name': 'GND', 'rot': 0, 'x': gx, 'y': gy})
        wires.append({'from': {'compId': key[0], 'pinIdx': key[1]}, 'to': {'compId': nid, 'pinIdx': 0}}); nid += 1
    n_err = sum(1 for i in issues if i['level'] == 'error')
    return {'success': True, 'components': out_comps, 'wires': wires, 'issues': issues, 'blocking': n_err > 0,
            'stats': {'components': len(real), 'wires': len(wires), 'nets': len(groups) + (1 if gnd_root is not None else 0), 'errors': n_err, 'warnings': sum(1 for i in issues if i['level'] == 'warn')},
            'title': str(raw.get('title') or 'دائرة من رسمة'), 'analysis': raw.get('analysis') if isinstance(raw.get('analysis'), dict) else {}}
