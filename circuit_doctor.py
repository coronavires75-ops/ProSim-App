"""مُشخّص الأعطال الذكي (ERC) وحاسبة الحماية التلقائية وفاتورة القطع (BOM):
- يكتشف: غياب GND، الأطراف العائمة، قصر المصادر والقطع، المصادر المتوازية المتعارضة.
- يحمي الليدات والترانزستورات: يكتشف أي LED موصّل مباشرة بدون مقاومة حماية أو بتيار حارق (>30mA)،
  ويحسب المقاومة القياسية (E24) المطلوبة بالأوم والوات تلقائياً.
- يكتشف الإجهاد الحراري (مقاومات تتجاوز 0.25W أو 1W) ويقترح تصنيف القدرة المناسب.
- يولّد فاتورة القطع (BOM) بترقيم قياسي (R1, C1, D1, Q1, U1...) جاهزة للتصدير كـ CSV."""
import csv
import io
import math
from collections import defaultdict
from models import spice_num

# سلسلة المقاومات القياسية E24 لاقتراح أقرب قيمة تجارية متوفرة في السوق
_E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0,
        3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]

_REF_PREFIX = {
    'R': 'R', 'POT': 'RV', 'POT3': 'RV', 'LDR': 'LDR', 'NTC': 'TH', 'FUSE': 'F',
    'C': 'C', 'CELEC': 'C', 'L': 'L', 'TRF': 'T', 'TRF_CT': 'T',
    'D': 'D', 'Z': 'DZ', 'LED': 'LED', 'BRIDGE': 'BR', 'DIAC': 'D',
    'Q': 'Q', 'M': 'M', 'SCR': 'SCR', 'TRIAC': 'TR', 'UJT': 'Q',
    'V': 'V', 'VCC': 'VCC', 'I': 'I', 'GND': 'GND',
    'SW': 'SW', 'SW_SPDT': 'SW', 'PUSH_BTN': 'BTN', 'RELAY': 'K', 'RELAY_SPDT': 'K',
    'OP': 'U', 'COMPARATOR': 'U', 'NE555': 'U', 'NE555_8': 'U', 'REG': 'U',
    'OPTO': 'U', 'OPTOTRIAC': 'U', 'MCU': 'U', 'PID': 'U',
    'AND': 'U', 'OR': 'U', 'NAND': 'U', 'NOR': 'U', 'XOR': 'U', 'XNOR': 'U', 'NOT': 'U', 'BUF': 'U',
    'SCHMITT': 'U', 'DFF': 'U', 'JKFF': 'U', 'COUNTER4': 'U',
    'MOTOR': 'M', 'LM35': 'S', 'HCSR04': 'S', 'LCD16': 'LCD', 'BCD7': 'DISP',
    'AMMETER': 'AM', 'VMETER': 'VM', 'WATTMETER': 'WM', 'OSC': 'OSC', 'LOGIC_TOGGLE': 'IN',
    'GATE_FIRING': 'DRV', 'VCVS': 'E', 'VCCS': 'G', 'LAMP': 'L', 'BUZZER': 'BZ', 'CRYSTAL': 'Y', 'LOGIC_PROBE': 'PR', 'MUX2': 'U', 'FULL_ADDER': 'U', 'DAC4': 'U'
}

_PIN_NAMES = {
    'R': ['1', '2'], 'C': ['1', '2'], 'CELEC': ['+', '-'], 'L': ['1', '2'],
    'D': ['A', 'K'], 'LED': ['A', 'K'], 'Z': ['A', 'K'], 'V': ['+', '-'], 'VCC': ['+'],
    'Q': ['B', 'C', 'E'], 'M': ['G', 'D', 'S'], 'SCR': ['G', 'K', 'A'], 'TRIAC': ['G', 'MT1', 'MT2'],
    'OP': ['+', '-', 'OUT'], 'COMPARATOR': ['+', '-', 'OUT'], 'REG': ['IN', 'GND/ADJ', 'OUT'],
    'POT3': ['1', '2', 'Wiper'], 'TRF': ['P1', 'P2', 'S1', 'S2'], 'TRF_CT': ['P1', 'P2', 'S1', 'CT', 'S2'], 'BRIDGE': ['AC1', 'AC2', 'DC+', 'DC-'],
    'NE555_8': ['GND', 'TRIG', 'OUT', 'RST', 'CTRL', 'THR', 'DIS', 'VCC'],
}


def _val_num(raw, default=0.0):
    if raw is None or raw == '' or isinstance(raw, bool):
        return default
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip()
    if not s:
        return default
    try:
        from app import parse_eng_val
        return parse_eng_val(s)
    except Exception:
        try:
            return spice_num(s)
        except Exception:
            return default


def nearest_e24(ohms):
    """يرجع أقرب قيمة مقاومة تجارية قياسية (E24) أكبر من أو تساوي القيمة المطلوبة لحماية آمنة."""
    if ohms <= 0 or not math.isfinite(ohms):
        return 220.0
    exp = math.floor(math.log10(ohms))
    base = ohms / (10 ** exp)
    for v in _E24:
        if v >= base - 1e-9:
            return round(v * (10 ** exp), 4)
    return round(1.0 * (10 ** (exp + 1)), 4)


def fmt_ohms(ohms):
    if ohms >= 1e6:
        return f"{ohms / 1e6:g}MΩ"
    if ohms >= 1e3:
        return f"{ohms / 1e3:g}kΩ"
    return f"{ohms:g}Ω"


def recommend_wattage(power_w):
    if power_w <= 0.125:
        return '1/4W (0.25W)'
    if power_w <= 0.25:
        return '1/2W (0.5W)'
    if power_w <= 0.6:
        return '1W'
    if power_w <= 1.2:
        return '2W'
    if power_w <= 3.0:
        return '5W سيراميك'
    return f'{math.ceil(power_w * 2)}W قدرة عالية'


def assign_designators(comps):
    """يولّد تسميات قياسية مثل Proteus (R1, R2, C1, D1, Q1, U1...) لكل قطعة."""
    counters = defaultdict(int)
    refs = {}
    for c in comps:
        cid = c.get('id')
        ctype = str(c.get('type', 'X')).upper()
        prefix = _REF_PREFIX.get(ctype, 'U')
        counters[prefix] += 1
        refs[cid] = f"{prefix}{counters[prefix]}"
    return refs


def _source_voltage(c):
    t = c.get('type')
    if t == 'VCC':
        return abs(_val_num(c.get('val'), 5.0))
    if t == 'V':
        dc = _val_num(c.get('dc'), 0.0)
        amp = _val_num(c.get('amp'), 0.0)
        return max(abs(dc) + abs(amp), abs(_val_num(c.get('val'), 0.0)))
    return 0.0


def _led_vf(c):
    if c.get('vf') not in (None, ''):
        return _val_num(c.get('vf'), 1.85)
    p = str(c.get('part', '')).upper()
    if 'BLUE' in p:
        return 3.1
    if 'WHITE' in p:
        return 3.2
    if 'GREEN' in p:
        return 2.15
    if 'YELLOW' in p or 'ORANGE' in p:
        return 2.0
    if 'IR' in p:
        return 1.35
    return 1.85


def generate_bom(data, sim_result=None):
    """يولّد جدول BOM التفصيلي والمجمّع + CSV جاهز للتحميل."""
    raw_comps = [c for c in data.get('components', []) if c.get('type') not in ('GND', 'PROBE')]
    refs = assign_designators(raw_comps)
    powers_map = {}
    if isinstance(sim_result, dict):
        for k, v in (sim_result.get('powers') or {}).items():
            try:
                powers_map[int(k)] = float(v)
            except Exception:
                pass

    items = []
    grouped = defaultdict(lambda: {'refs': [], 'type': '', 'part': '', 'val': '', 'qty': 0, 'max_power_w': 0.0})
    total_power = 0.0

    for c in raw_comps:
        cid = c.get('id')
        ctype = str(c.get('type', ''))
        part = str(c.get('part', ctype))
        if ctype == 'V':
            f = _val_num(c.get('freq'), 0.0)
            val_str = f"{_val_num(c.get('amp'))}V {f:g}Hz {c.get('wave', 'sine')}" if f > 0 else f"{_val_num(c.get('dc'))}V DC"
        elif ctype == 'VCC':
            val_str = f"+{_val_num(c.get('val'), 5.0):g}V"
        else:
            v = c.get('val')
            val_str = '' if v in (None, '', 0, '0') else str(v)

        p_w = max(0.0, powers_map.get(cid, 0.0))
        total_power += p_w
        ref = refs.get(cid, f"#{cid}")
        rating = recommend_wattage(p_w) if ctype in ('R', 'POT', 'POT3', 'Z') else 'قياسي'

        items.append({
            'id': cid,
            'ref': ref,
            'type': ctype,
            'part': part,
            'value': val_str or '—',
            'power_w': round(p_w, 4),
            'rating': rating,
        })

        gk = (ctype, part, val_str or '—')
        g = grouped[gk]
        g['refs'].append(ref)
        g['type'] = ctype
        g['part'] = part
        g['val'] = val_str or '—'
        g['qty'] += 1
        g['max_power_w'] = max(g['max_power_w'], p_w)

    summary = []
    for g in grouped.values():
        summary.append({
            'qty': g['qty'],
            'refs': ', '.join(g['refs']),
            'type': g['type'],
            'part': g['part'],
            'value': g['val'],
            'max_power_w': round(g['max_power_w'], 4),
            'rating': recommend_wattage(g['max_power_w']) if g['type'] in ('R', 'POT', 'POT3', 'Z') else 'قياسي'
        })

    # بناء CSV مع BOM لفتحه بالعربي في Excel بدون مشاكل ترميز
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(['Qty', 'Designators', 'Type', 'Part', 'Value', 'Max Power (W)', 'Suggested Rating'])
    for row in summary:
        writer.writerow([row['qty'], row['refs'], row['type'], row['part'], row['value'], row['max_power_w'], row['rating']])
    csv_text = '\ufeff' + buf.getvalue()

    return {
        'items': items,
        'summary': summary,
        'total_parts': len(items),
        'total_power_w': round(total_power, 4),
        'csv': csv_text,
        'designators': refs
    }


def diagnose_circuit(data, sim_result=None):
    """يفحص الدائرة كهربياً وحرارياً ويقترح الإصلاحات مع القيم المحسوبة."""
    comps = data.get('components', [])
    issues = []
    fault_ids = set()

    def add(level, code, title, msg, comp_id=None, fix=None):
        entry = {'level': level, 'code': code, 'title': title, 'msg': msg, 'comp_id': comp_id, 'fix': fix}
        issues.append(entry)
        if comp_id is not None and level in ('error', 'warn'):
            fault_ids.add(comp_id)

    if not comps:
        return {
            'score': 100,
            'health': 'empty',
            'issues': [{'level': 'info', 'code': 'EMPTY', 'title': 'البوردة فارغة', 'msg': 'أضف عناصر من المكتبة أو اختر دائرة جاهزة للبدء.', 'comp_id': None, 'fix': None}],
            'fault_ids': [],
            'bom': generate_bom(data, sim_result)
        }

    refs = assign_designators(comps)
    real_comps = [c for c in comps if c.get('type') != 'GND']

    # 1. فحص وجود مرجع أرضي (عقدة 0 في pins أو عنصر GND)
    has_gnd_node = any(0 in (c.get('pins') or []) for c in real_comps) or any(c.get('type') == 'GND' for c in comps)
    if not has_gnd_node:
        add('error', 'NO_GND', 'لا يوجد مرجع أرضي (GND)',
            'الدائرة لا تحتوي على أرضي (GND) موصّل — أي محاكي SPICE يحتاج عقدة مرجعية 0V لحل المعادلات.',
            fix='أضف عنصر GND من الشريط السفلي ووصّله بالقطب السالب للمصدر.')

    # خريطة العقد -> الأطراف المتصلة بها
    node_degree = defaultdict(list)
    for c in real_comps:
        cid = c.get('id')
        for pi, nd in enumerate(c.get('pins') or []):
            node_degree[int(nd)].append((cid, pi, c))

    # 2. فحص الأطراف العائمة (عقدة درجتها 1 وليست 0)
    meter_types = {'VMETER', 'PROBE', 'OSC', 'LCD16', 'LOGIC_PROBE'}
    for c in real_comps:
        cid = c.get('id')
        ctype = c.get('type')
        ref = refs.get(cid, f"#{cid}")
        pins = [int(x) for x in (c.get('pins') or [])]
        pnames = _PIN_NAMES.get(ctype, [str(i + 1) for i in range(len(pins))])
        if ctype in meter_types:
            continue
        strict_3pin = ctype in ('Q', 'M', 'SCR', 'TRIAC', 'OP', 'COMPARATOR', 'REG', 'TRF', 'TRF_CT', 'BRIDGE', 'NE555_8')
        for pi, nd in enumerate(pins):
            if nd != 0 and len(node_degree[nd]) < 2:
                pname = pnames[pi] if pi < len(pnames) else f"Pin {pi}"
                lvl = 'error' if strict_3pin else 'warn'
                add(lvl, 'FLOATING_PIN', f'طرف عائم في {ref}',
                    f'الطرف ({pname}) في العنصر {ref} ({c.get("part", ctype)}) غير موصّل بأي عنصر آخر.',
                    comp_id=cid,
                    fix=f'استخدم أداة توصيل السلك (W) لتوصيل الطرف {pname} في {ref} بمسار الدائرة أو بالأرضي.')

    # 3. فحص القصر (طرفا العنصر على نفس العقدة) وتعارض المصادر المتوازية
    v_pairs = []
    for c in real_comps:
        cid = c.get('id')
        ctype = c.get('type')
        ref = refs.get(cid, f"#{cid}")
        pins = [int(x) for x in (c.get('pins') or [])]
        if len(pins) >= 2 and pins[0] == pins[1]:
            if ctype == 'V':
                add('error', 'SHORT_SOURCE', f'قصر مباشر على المصدر {ref}',
                    f'الطرف الموجب والسالب للمصدر {ref} موصّلان على نفس العقدة (Short Circuit)!',
                    comp_id=cid,
                    fix=f'احذف السلك الذي يربط طرفي {ref} مباشرة وضع حملاً أو مقاومة على التوالي.')
            elif ctype in ('R', 'C', 'CELEC', 'L', 'D', 'LED', 'Z'):
                add('warn', 'SHORTED_PART', f'عنصر مقصور {ref}',
                    f'طرفا {ref} ({c.get("part", ctype)}) على نفس العقدة — العنصر ملغي ولا يمر به تيار.',
                    comp_id=cid,
                    fix=f'افصل السلك الزائد حول {ref} ليمر التيار عبره.')
        if ctype == 'V' and len(pins) >= 2 and pins[0] != pins[1]:
            v_pairs.append((frozenset((pins[0], pins[1])), c))
        elif ctype == 'VCC' and len(pins) >= 1 and pins[0] != 0:
            v_pairs.append((frozenset((pins[0], 0)), c))

    for i in range(len(v_pairs)):
        for j in range(i + 1, len(v_pairs)):
            if v_pairs[i][0] == v_pairs[j][0]:
                c1, c2 = v_pairs[i][1], v_pairs[j][1]
                v1, v2 = _source_voltage(c1), _source_voltage(c2)
                if abs(v1 - v2) > 1e-3:
                    r1, r2 = refs.get(c1['id']), refs.get(c2['id'])
                    add('error', 'PARALLEL_VSOURCE', f'تعارض مصدرين متوازيين ({r1} و {r2})',
                        f'المصدران {r1} ({v1:g}V) و {r2} ({v2:g}V) موصّلان على التوازي بجهدين مختلفين — يسبب قصر تيار لا نهائي.',
                        comp_id=c2['id'],
                        fix='افصل أحد المصدرين أو ضع مقاومة تسلسلية بينهما.')

    # 4. فحص القيم غير الصالحة
    for c in real_comps:
        cid = c.get('id')
        ctype = c.get('type')
        ref = refs.get(cid, f"#{cid}")
        if ctype in ('R', 'C', 'CELEC', 'L'):
            v = _val_num(c.get('val'), -1.0)
            if v <= 0:
                add('error', 'INVALID_VALUE', f'قيمة غير صالحة في {ref}',
                    f'قيمة {ref} ({c.get("val")!r}) يجب أن تكون رقماً موجباً أكبر من الصفر.',
                    comp_id=cid,
                    fix=f'اضغط على {ref} واكتب قيمة صحيحة مثل 1k أو 100n.')

    # 5. فحص حماية الـ LED التلقائي (طوبولوجي + من نتائج المحاكاة)
    # نجمع مصادر الجهد المربوطة مباشرة بعقد
    source_nodes = {}
    for c in real_comps:
        pins = [int(x) for x in (c.get('pins') or [])]
        if c.get('type') == 'VCC' and len(pins) >= 1:
            source_nodes[pins[0]] = max(source_nodes.get(pins[0], 0.0), _source_voltage(c))
        elif c.get('type') == 'V' and len(pins) >= 2:
            if pins[1] == 0:
                source_nodes[pins[0]] = max(source_nodes.get(pins[0], 0.0), _source_voltage(c))
            elif pins[0] == 0:
                source_nodes[pins[1]] = max(source_nodes.get(pins[1], 0.0), _source_voltage(c))

    leds_map = {}
    if isinstance(sim_result, dict):
        for k, v in (sim_result.get('leds') or {}).items():
            try:
                leds_map[int(k)] = float(v)
            except Exception:
                pass

    for c in real_comps:
        if c.get('type') != 'LED':
            continue
        cid = c.get('id')
        ref = refs.get(cid, f"#{cid}")
        pins = [int(x) for x in (c.get('pins') or [])]
        if len(pins) < 2:
            continue
        vf = _led_vf(c)
        i_led = leds_map.get(cid, 0.0)
        direct_vs = source_nodes.get(pins[0], 0.0) if pins[1] == 0 else 0.0

        if direct_vs > vf + 0.3:
            r_exact = (direct_vs - vf) / 0.015
            r_std = nearest_e24(r_exact)
            p_res = (0.015 ** 2) * r_std
            add('error', 'LED_NO_RESISTOR', f'🔥 خطر احتراق {ref} (بدون مقاومة حماية)',
                f'الليد {ref} (Vf≈{vf:.2f}V) موصّل مباشرة على مصدر {direct_vs:g}V بدون مقاومة تحديد تيار — سيحترق فوراً في الواقع!',
                comp_id=cid,
                fix=f'أضف مقاومة على التوالي مع {ref} بقيمة قياسية {fmt_ohms(r_std)} ({recommend_wattage(p_res)}) لضبط التيار عند ~15mA (المحسوبة {r_exact:.0f}Ω).')
        elif i_led > 0.030:
            v_est = max(vf + 1.0, max(source_nodes.values(), default=5.0))
            r_std = nearest_e24((v_est - vf) / 0.015)
            add('error', 'LED_OVERCURRENT', f'🔥 تيار حارق في {ref} ({i_led*1000:.1f} mA)',
                f'يمر في الليد {ref} تيار قدره {i_led*1000:.1f}mA وهو أعلى من الحد الآمن لليد العادي (20-25mA).',
                comp_id=cid,
                fix=f'ارفع قيمة مقاومة الحماية المتصلة مع {ref} إلى {fmt_ohms(r_std)} على الأقل.')

    # 6. فحص الإجهاد الحراري للمقاومات من نتائج المحاكاة
    powers_map = {}
    if isinstance(sim_result, dict):
        for k, v in (sim_result.get('powers') or {}).items():
            try:
                powers_map[int(k)] = float(v)
            except Exception:
                pass
    for c in real_comps:
        if c.get('type') not in ('R', 'POT', 'POT3'):
            continue
        cid = c.get('id')
        ref = refs.get(cid, f"#{cid}")
        p_w = powers_map.get(cid, 0.0)
        import re as _re_p
        _pm = _re_p.search(r'(\d+(?:\.\d+)?)\s*W\b', str(c.get('part', '')), _re_p.I)
        _rated = float(_pm.group(1)) if _pm else 0.25
        if p_w >= max(1.0, _rated * 0.9):
            add('error', 'THERMAL_OVERLOAD', f'🔥 احتراق حراري محتمل في {ref} ({p_w:.2f}W)',
                f'المقاومة {ref} ({c.get("val", "")}) تبدد قدرة عالية ({p_w:.2f}W) ستحرق أي مقاومة كربونية عادية (1/4W).',
                comp_id=cid,
                fix=f'استبدلها بمقاومة قدرة {recommend_wattage(p_w)} أو ارفع قيمة المقاومة لتقليل التيار.')
        elif p_w >= max(0.25, _rated * 0.8):
            add('warn', 'THERMAL_WARN', f'سخونة ملحوظة في {ref} ({p_w:.2f}W)',
                f'القدرة المبددة على {ref} ({p_w:.2f}W) تتجاوز تحمل المقاومة القياسية 1/4W.',
                comp_id=cid,
                fix=f'استخدم مقاومة بقدرة {recommend_wattage(p_w)}.')

    # 7. فحص قاعدة BJT بدون مقاومة قاعدة على مصدر مباشر
    for c in real_comps:
        if c.get('type') == 'Q':
            cid = c.get('id')
            ref = refs.get(cid, f"#{cid}")
            pins = [int(x) for x in (c.get('pins') or [])]
            if len(pins) >= 3 and pins[0] in source_nodes and pins[2] == 0 and source_nodes[pins[0]] > 1.2:
                vs = source_nodes[pins[0]]
                r_b = nearest_e24((vs - 0.7) / 0.005)
                add('warn', 'BJT_BASE_NO_R', f'قاعدة الترانزستور {ref} متصلة بمصدر مباشر ({vs:g}V)',
                    f'توصيل قاعدة {ref} مباشرة بمصدر {vs:g}V والباعث بالأرضي قد يحرق وصلة B-E.',
                    comp_id=cid,
                    fix=f'أضف مقاومة قاعدة توالي بقيمة {fmt_ohms(r_b)} (لتيار قاعدة ~5mA).')

    # 8. تضمين تحذيرات المحاكاة إن وجدت
    if isinstance(sim_result, dict):
        acc = sim_result.get('accuracy') or {}
        if acc.get('converged') is False:
            add('error', 'SIM_NONCONV', 'تعذّر تقارب المحاكاة',
                'محرك المحاكاة لم يتقارب تماماً — راجع الأخطاء أعلاه (خاصة القصر أو الأطراف العائمة).',
                fix='تأكد من وجود GND وعدم وجود حلقات مصادر جهد أو أطراف مفتوحة.')

    # حساب درجة صحة الدائرة (0..100)
    n_err = sum(1 for x in issues if x['level'] == 'error')
    n_warn = sum(1 for x in issues if x['level'] == 'warn')
    score = max(0, 100 - n_err * 25 - n_warn * 8)
    order = {'error': 0, 'warn': 1, 'info': 2}
    issues.sort(key=lambda x: order.get(x['level'], 3))

    bom = generate_bom(data, sim_result=sim_result)
    return {
        'score': score,
        'health': 'error' if n_err else ('warn' if n_warn else 'healthy'),
        'counts': {'errors': n_err, 'warnings': n_warn, 'total': len(issues)},
        'issues': issues,
        'fault_ids': sorted(fault_ids),
        'bom': bom['items'],
        'bom_summary': bom['summary'],
        'bom_csv': bom['csv'],
        'total_parts': bom['total_parts'],
        'total_power_w': bom['total_power_w'],
        'designators': bom['designators']
    }
