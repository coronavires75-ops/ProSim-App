"""دعم .SUBCKT (موديلات الشركات مثل IRF540 / LM741 / TL431): نقرأ الدائرة الفرعية ونفردها داخل الدائرة الأصلية
بعقد داخلية جديدة. العناصر المدعومة: R C L D Q M V I E G F H X (دوائر فرعية متداخلة) + .MODEL بداخلها.
أي سطر غير مدعوم (B, POLY, تعبيرات {}, T ...) لا يُتجاهل بصمت: يظهر في التحذيرات."""
import re
from models import spice_num, parse_model_text, from_model, SPICE_DEFAULT

def _lines(text):
    out = []
    for raw in str(text).splitlines():
        ln = raw.split(';')[0].rstrip()
        if not ln.strip() or ln.strip().startswith('*'): continue
        if ln.strip().startswith('+') and out: out[-1] += ' ' + ln.strip()[1:]
        else: out.append(ln.strip())
    return out

def parse_library(text):
    """يرجع (subckts{NAME: {'pins': [...], 'body': [lines]}}, models{NAME: (kind, params)})"""
    subs, models, cur = {}, {}, None
    for ln in _lines(text):
        low = ln.lower()
        if low.startswith('.subckt'):
            tok = ln.split(); name = tok[1].upper()
            pins = [t for t in tok[2:] if '=' not in t and t.lower() != 'params:']
            cur = {'pins': pins, 'body': []}; subs[name] = cur
        elif low.startswith('.ends'):
            cur = None
        elif low.startswith('.model'):
            try:
                nm, kind, params = parse_model_text(ln); models[nm.upper()] = (kind, params)
            except ValueError:
                pass
        elif cur is not None:
            cur['body'].append(ln)
    return subs, models

def has_subckt(text):
    return bool(re.search(r'^\s*\.subckt\b', str(text or ''), re.I | re.M))

def _val(tok):
    t = str(tok).strip()
    if t.upper().startswith('DC'): t = t[2:].strip() or '0'
    return spice_num(t)

def instantiate(ckt, text, ext_nodes, newnode, warn, top=None, depth=0):
    """يفرد الدائرة الفرعية `top` (أو أول واحدة) على العقد الخارجية ext_nodes. يرجع عدد العناصر المضافة."""
    subs, models = parse_library(text)
    if not subs: raise ValueError('لا يوجد .SUBCKT في النص')
    name = (top or next(iter(subs))).upper()
    if name not in subs: raise ValueError(f'الدائرة الفرعية {name} غير موجودة في النص')
    return _inst(ckt, subs, models, name, list(ext_nodes), newnode, warn, depth)

def _inst(ckt, subs, models, name, ext, newnode, warn, depth):
    if depth > 8: raise ValueError('تداخل دوائر فرعية عميق جداً')
    sc = subs[name]
    if len(ext) != len(sc['pins']):
        raise ValueError(f".SUBCKT {name} له {len(sc['pins'])} أطراف ({' '.join(sc['pins'])}) والقطعة لها {len(ext)}")
    nmap = {'0': 0, 'gnd': 0}
    for p, e in zip(sc['pins'], ext): nmap[p.lower()] = e
    def N(tok):
        k = tok.lower()
        if k not in nmap: nmap[k] = newnode()
        return nmap[k]
    vsrc = {}                     # اسم مصدر الجهد → فهرسه في عناصر الدائرة (لـ F و H)
    pending = []
    count = 0
    for ln in sc['body']:
        if '{' in ln or re.search(r'\bpoly\s*\(', ln, re.I):
            warn(f'سطر غير مدعوم في {name} (تعبير/POLY): {ln[:60]}'); continue
        tok = ln.split(); kind = tok[0][0].upper(); nm = tok[0].upper()
        try:
            if kind in 'RCL':
                v = _val(tok[3]); t = {'R': 'R', 'C': 'C', 'L': 'L'}[kind]
                if kind == 'R': ckt.add_resistor(N(tok[1]), N(tok[2]), max(v, 1e-6))
                elif kind == 'C': ckt.add_capacitor(N(tok[1]), N(tok[2]), max(v, 1e-18))
                else: ckt.add_inductor(N(tok[1]), N(tok[2]), max(v, 1e-12))
            elif kind == 'V' or kind == 'I':
                rest = ' '.join(tok[3:]); m = re.search(r'(?:^|\bdc\s+)([-+]?[\d.]+(?:e[-+]?\d+)?[a-zµ]*)', rest, re.I)
                v = spice_num(m.group(1)) if m else 0.0
                if re.search(r'\b(sin|pulse|pwl|exp|sffm)\s*\(', rest, re.I): warn(f'مصدر متغيّر داخل {name} يُحاكى بقيمته DC: {nm}')
                if kind == 'V':
                    vsrc[nm] = len(ckt.elements); ckt.add_element({'type': 'V', 'pins': [N(tok[1]), N(tok[2])], 'dc': v, 'amp': 0.0, 'freq': 0.0, 'wave': 'sine', 'internal': True})
                else:
                    ckt.add_element({'type': 'I', 'pins': [N(tok[1]), N(tok[2])], 'val': v})
            elif kind == 'E':
                if len(tok) >= 6: ckt.add_element({'type': 'VCVS', 'pins': [N(tok[1]), N(tok[2]), N(tok[3]), N(tok[4])], 'gain': _val(tok[5])})
                else: raise ValueError
            elif kind == 'G':
                ckt.add_element({'type': 'VCCS', 'pins': [N(tok[1]), N(tok[2]), N(tok[3]), N(tok[4])], 'gain': _val(tok[5])})
            elif kind in 'FH':
                pending.append((kind, N(tok[1]), N(tok[2]), tok[3].upper(), _val(tok[4])))
            elif kind == 'D':
                mk = tok[3].upper(); p = _model(models, mk, 'D', warn, name)
                ckt.add_element({'type': 'D', 'pins': [N(tok[1]), N(tok[2])], **{k: p[k] for k in ('Is', 'n', 'rs', 'bv') if k in p}})
                if p.get('cjo') or p.get('tt'):
                    ckt.add_element({'type': 'CJ', 'pins': [N(tok[1]), N(tok[2])], 'cj0': p.get('cjo', 0), 'vj': p.get('vj', 1.0), 'm': p.get('mj', 0.5), 'tt': p.get('tt', 0), 'Is': p.get('Is', 1e-14), 'n': p.get('n', 1.0)})
            elif kind == 'Q':
                nodes = [t for t in tok[1:] if '=' not in t]
                mk = nodes[3].upper() if len(nodes) >= 4 and nodes[3].upper() in models else nodes[-1].upper()
                c_, b_, e_ = N(nodes[0]), N(nodes[1]), N(nodes[2]); p = _model(models, mk, 'Q', warn, name)
                ckt.add_element({'type': 'Q', 'pins': [b_, c_, e_], **{k: p[k] for k in ('Is', 'bf', 'br', 'vaf', 'nf', 'ikf', 'pol') if k in p}})
                for (a, b, cj, vj, mj, tt) in ((b_, e_, 'cje', 'vje', 'mje', 'tf'), (b_, c_, 'cjc', 'vjc', 'mjc', 'tr')):
                    if p.get(cj) or p.get(tt):
                        aa, bb = (a, b) if p.get('pol', 'NPN') != 'PNP' else (b, a)
                        ckt.add_element({'type': 'CJ', 'pins': [aa, bb], 'cj0': p.get(cj, 0), 'vj': p.get(vj, 0.75), 'm': p.get(mj, 0.33), 'tt': p.get(tt, 0), 'Is': p.get('Is', 1e-16), 'n': 1.0})
            elif kind == 'M':
                nodes = [t for t in tok[1:] if '=' not in t]
                d_, g_, s_, b_ = (N(nodes[0]), N(nodes[1]), N(nodes[2]), N(nodes[3]))
                mk = nodes[4].upper(); p = _model(models, mk, 'M', warn, name)
                kv = {k.lower(): v for k, v in (t.split('=', 1) for t in tok[1:] if '=' in t)}
                if 'w' in kv and 'l' in kv and 'kp' in p:
                    try: p['kp'] = p['kp'] * spice_num(kv['w']) / spice_num(kv['l'])
                    except ValueError: pass
                if b_ != s_: warn(f'{nm} في {name}: الـ bulk مش متوصل بالـ source — يُحاكى كأنه متوصل')
                ckt.add_element({'type': 'M', 'pins': [g_, d_, s_], **{k: p[k] for k in ('vth', 'kp', 'lambda', 'pol') if k in p}, 'body': bool(p.get('_body', True))})
                if p.get('cgs'): ckt.add_capacitor(g_, s_, p['cgs'])
                if p.get('cgd'): ckt.add_capacitor(g_, d_, p['cgd'])
            elif kind == 'X':
                nodes = [t for t in tok[1:] if '=' not in t and t.lower() != 'params:']
                sub = nodes[-1].upper()
                if sub not in subs: warn(f'دائرة فرعية {sub} غير موجودة (مطلوبة من {nm})'); continue
                count += _inst(ckt, subs, models, sub, [N(t) for t in nodes[:-1]], newnode, warn, depth + 1)
            else:
                warn(f'عنصر غير مدعوم داخل {name}: {ln[:60]}'); continue
            count += 1
        except (ValueError, IndexError, KeyError):
            warn(f'تعذّر فهم السطر في {name}: {ln[:60]}')
    for kind, a, b, vname, gain in pending:
        if vname not in vsrc: warn(f'{kind}: مصدر التحكم {vname} غير موجود في {name}'); continue
        ckt.add_element({'type': 'CCCS' if kind == 'F' else 'CCVS', 'pins': [a, b], 'ctrl': vsrc[vname], 'gain': gain}); count += 1
    return count

def _model(models, mk, ctype, warn, where):
    kind_ok = {'D': ('D',), 'Q': ('NPN', 'PNP'), 'M': ('NMOS', 'PMOS')}[ctype]
    if mk not in models:
        warn(f'.MODEL {mk} غير موجود داخل النص ({where}) — استُخدمت قيم SPICE الافتراضية')
        return dict(SPICE_DEFAULT[ctype], pol='NPN' if ctype == 'Q' else 'N') if ctype != 'D' else dict(SPICE_DEFAULT['D'])
    kind, params = models[mk]
    if kind not in kind_ok:
        warn(f'.MODEL {mk} نوعه {kind} لا يناسب {ctype}'); kind = kind_ok[0]
    p, ign = from_model(kind, params)
    if ctype == 'M' and params.get('level', 1) not in (0, 1): warn(f'{mk}: LEVEL={int(params["level"])} يُحاكى كـ Level-1 (VTO/KP/LAMBDA)')
    out = dict(SPICE_DEFAULT[ctype]); out.update(p)
    if ctype == 'M': out['_body'] = False          # الـ subckt بيحط دايود الجسم بنفسه عادةً
    return out
