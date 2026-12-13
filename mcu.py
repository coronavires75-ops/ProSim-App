"""مفسّر صغير وآمن لكود الميكروكنترولر (مجموعة فرعية من Arduino C++ وصيغة Python المستخدمة في أمثلة البرنامج).
يعمل داخل الزمن المحاكى: delay() توقف البرنامج زمنًا محاكى فعليًا، وanalogWrite = PWM بتردد Arduino (490Hz).
لا يُنفَّذ أي كود Python عام: فقط تعبيرات حسابية/منطقية ودوال معروفة (قائمة بيضاء)."""
import ast, math, re

ALLOWED_FUNCS = {'analogRead', 'digitalRead', 'map', 'constrain', 'min', 'max', 'abs', 'round', 'int', 'float', 'sqrt', 'pow'}
OUT_CALLS = {'digitalWrite', 'analogWrite', 'delay', 'delayMicroseconds', 'lcdPrint', 'lcd.print', 'lcd.clear', 'lcd.setCursor', 'Serial.print', 'Serial.println', 'pinMode', 'Serial.begin', 'lcd.begin'}

CONSTS = {'OUTPUT': 1.0, 'INPUT': 0.0, 'INPUT_PULLUP': 2.0, 'LED_BUILTIN': 13.0, 'A1': 15.0, 'A2': 16.0, 'A3': 17.0, 'A4': 18.0, 'A5': 19.0, 'PI': math.pi}

class MCUError(Exception):
    pass

# ---------------- تحويل كود C إلى شجرة (قائمة عبارات) ----------------
def _c_tokens(src):
    src = re.sub(r'//[^\n]*', '', src); src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
    return src

def _ws(s, i):
    while i < len(s) and s[i] in ' \t\r\n': i += 1
    return i

def _c_one(s, i):
    """عبارة واحدة: كتلة {…} ، if/else ، while ، أو عبارة بسيطة تنتهي بـ ;  — يرجع (stmts, i)"""
    i = _ws(s, i)
    if i >= len(s): return [], i
    if s[i] == '{': return _c_parse_block(s, i + 1)
    m = re.match(r'(if|while)\s*\(', s[i:])
    if m:
        j = i + m.end(); depth = 1
        while depth and j < len(s):
            depth += {'(': 1, ')': -1}.get(s[j], 0); j += 1
        cond = _c_expr(s[i + m.end():j - 1]); body, j = _c_one(s, j)
        if m.group(1) == 'while': return [('while', cond, body)], j
        k = _ws(s, j); orelse = []
        if re.match(r'else\b', s[k:]): orelse, j = _c_one(s, k + 4)
        return [('if', cond, body, orelse)], j
    j = s.find(';', i); j = len(s) if j < 0 else j
    st = s[i:j].strip()
    return ([_c_simple(st)] if st else []), j + 1

def _c_parse_block(s, i):
    """يرجع (stmts, i) حتى '}' المطابق"""
    stmts = []
    while True:
        i = _ws(s, i)
        if i >= len(s): return stmts, i
        if s[i] == '}': return stmts, i + 1
        st, i = _c_one(s, i); stmts.extend(st)

def _c_expr(e):
    e = e.replace('&&', ' and ').replace('||', ' or ')
    e = re.sub(r'!(?!=)', ' not ', e).replace('true', 'True').replace('false', 'False')
    e = re.sub(r'\(\s*(int|float|long|double)\s*\)', '', e)
    return _py_expr(e)

def _c_simple(st):
    st = re.sub(r'^(const\s+)?(unsigned\s+)?(int|float|double|long|byte|bool|boolean|String|char)\s+', '', st.strip())
    m = re.match(r'^([A-Za-z_]\w*)\s*([+\-*/]?=)\s*(.+)$', st)
    if m and not st.startswith(('==',)) and m.group(2) != '==':
        op = m.group(2); rhs = _c_expr(m.group(3))
        if op != '=': rhs = ('bin', op[0], ('name', m.group(1)), rhs)
        return ('set', m.group(1), rhs)
    m = re.match(r'^([A-Za-z_][\w.]*)\s*\+\+$', st) or re.match(r'^\+\+([A-Za-z_]\w*)$', st)
    if m: return ('set', m.group(1), ('bin', '+', ('name', m.group(1)), ('num', 1.0)))
    m = re.match(r'^([A-Za-z_][\w.]*)\s*\((.*)\)$', st, re.S)
    if m: return _call(m.group(1), _split_args(m.group(2)), c_style=True)
    raise MCUError(f'عبارة غير مدعومة: {st[:50]}')

def _split_args(a):
    out, depth, cur = [], 0, ''
    for ch in a:
        if ch == ',' and depth == 0: out.append(cur); cur = ''; continue
        depth += {'(': 1, ')': -1}.get(ch, 0); cur += ch
    if cur.strip(): out.append(cur)
    return [x.strip() for x in out]

def _call(name, args, c_style):
    if name not in OUT_CALLS: raise MCUError(f'دالة غير مدعومة: {name}()')
    if name in ('lcd.print', 'lcdPrint', 'Serial.print', 'Serial.println'):
        a = args[0] if args else '""'
        if c_style and a.startswith('"'): return ('print', name, ('str', a.strip('"')))
        return ('print', name, _c_expr(a) if c_style else a)
    return ('call', name, [(_c_expr(x) if c_style else x) for x in args])

# ---------------- تعبيرات: AST من Python بقائمة بيضاء ----------------
def _py_expr(src):
    try:
        node = ast.parse(src.strip(), mode='eval').body
    except SyntaxError:
        raise MCUError(f'تعبير غير مفهوم: {src[:50]}')
    return _conv(node)

def _conv(n):
    if isinstance(n, ast.Constant):
        if isinstance(n.value, (int, float, bool)): return ('num', float(n.value))
        if isinstance(n.value, str): return ('str', n.value)
    if isinstance(n, ast.Name):
        if n.id in ('HIGH', 'LOW'): return ('num', 1.0 if n.id == 'HIGH' else 0.0)
        return ('name', n.id)
    if isinstance(n, ast.BinOp):
        ops = {ast.Add: '+', ast.Sub: '-', ast.Mult: '*', ast.Div: '/', ast.Mod: '%'}
        if type(n.op) in ops: return ('bin', ops[type(n.op)], _conv(n.left), _conv(n.right))
    if isinstance(n, ast.UnaryOp):
        if isinstance(n.op, ast.USub): return ('bin', '-', ('num', 0.0), _conv(n.operand))
        if isinstance(n.op, ast.Not): return ('not', _conv(n.operand))
        if isinstance(n.op, ast.UAdd): return _conv(n.operand)
    if isinstance(n, ast.Compare) and len(n.ops) == 1:
        ops = {ast.Gt: '>', ast.Lt: '<', ast.GtE: '>=', ast.LtE: '<=', ast.Eq: '==', ast.NotEq: '!='}
        return ('cmp', ops[type(n.ops[0])], _conv(n.left), _conv(n.comparators[0]))
    if isinstance(n, ast.BoolOp):
        return ('bool', 'and' if isinstance(n.op, ast.And) else 'or', [_conv(v) for v in n.values])
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ALLOWED_FUNCS:
        return ('fn', n.func.id, [_conv(a) for a in n.args])
    if isinstance(n, ast.JoinedStr):
        parts = []
        for v in n.values:
            if isinstance(v, ast.Constant): parts.append(('str', v.value))
            else: parts.append(('fmt', _conv(v.value), ''.join(c.value for c in v.format_spec.values) if v.format_spec else ''))
        return ('join', parts)
    raise MCUError(f'تعبير غير مدعوم: {ast.dump(n)[:60]}')

# ---------------- صيغة Python ----------------
def _py_block(body):
    out = []
    for st in body:
        if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
            out.append(('set', st.targets[0].id, _conv(st.value)))
        elif isinstance(st, ast.AugAssign) and isinstance(st.target, ast.Name):
            ops = {ast.Add: '+', ast.Sub: '-', ast.Mult: '*', ast.Div: '/'}
            out.append(('set', st.target.id, ('bin', ops[type(st.op)], ('name', st.target.id), _conv(st.value))))
        elif isinstance(st, ast.If):
            out.append(('if', _conv(st.test), _py_block(st.body), _py_block(st.orelse)))
        elif isinstance(st, ast.While):
            out.append(('while', _conv(st.test), _py_block(st.body)))
        elif isinstance(st, ast.Expr) and isinstance(st.value, ast.Call):
            f = st.value.func; name = f.id if isinstance(f, ast.Name) else (f'{f.value.id}.{f.attr}' if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else '?')
            args = [_conv(a) for a in st.value.args]
            if name in ('lcd.print', 'lcdPrint', 'Serial.print', 'Serial.println', 'print'):
                out.append(('print', 'lcdPrint' if name == 'print' else name, args[0] if args else ('str', '')))
            elif name in OUT_CALLS: out.append(('call', name, args))
            else: raise MCUError(f'دالة غير مدعومة: {name}()')
        elif isinstance(st, ast.Pass): pass
        else: raise MCUError(f'عبارة غير مدعومة: {ast.dump(st)[:60]}')
    return out

def compile_code(code):
    """يرجع (setup_stmts, loop_stmts, style)"""
    code = str(code or '')
    if re.search(r'\bvoid\s+loop\s*\(', code):
        src = _c_tokens(code); prog = {}
        for name in ('setup', 'loop'):
            m = re.search(r'\bvoid\s+' + name + r'\s*\(\s*\)\s*\{', src)
            prog[name] = _c_parse_block(src, m.end())[0] if m else []
        return prog['setup'], prog['loop'], 'c'
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise MCUError(f'خطأ في الكود (سطر {e.lineno}): {e.msg}')
    return [], _py_block(tree.body), 'py'

# ---------------- التنفيذ (مولّد يتوقف عند delay) ----------------
class MCU:
    def __init__(self, code, pwm_freq=490.0):
        self.setup, self.loop, self.style = compile_code(code)
        self.vars = {}; self.out = 0.0; self.pwm = None; self.pwm_freq = float(pwm_freq or 490.0)
        self.lcd = ''; self.logs = []; self.vin = 0.0; self.wake = 0.0; self.gen = None; self.started = False

    def _ev(self, e):
        k = e[0]
        if k == 'num': return e[1]
        if k == 'str': return e[1]
        if k == 'name':
            if e[1] == 'A0': return self.vin if self.style == 'py' else 0.0      # Python: A0 = فولت ؛ C: رقم الطرف (analogRead(A0))
            if e[1] in self.vars: return self.vars[e[1]]
            if e[1] in CONSTS: return CONSTS[e[1]]
            raise MCUError(f'متغير غير معرّف: {e[1]}')
        if k == 'bin':
            a, b = self._ev(e[2]), self._ev(e[3]); op = e[1]
            if op == '+': return a + b
            if op == '-': return a - b
            if op == '*': return a * b
            if op == '/': return a / b if b else 0.0
            if op == '%': return math.fmod(a, b) if b else 0.0
        if k == 'cmp':
            a, b = self._ev(e[2]), self._ev(e[3])
            return float({'>': a > b, '<': a < b, '>=': a >= b, '<=': a <= b, '==': a == b, '!=': a != b}[e[1]])
        if k == 'not': return float(not self._ev(e[1]))
        if k == 'bool':
            vals = e[2]
            if e[1] == 'and':
                return float(all(self._ev(v) for v in vals))
            return float(any(self._ev(v) for v in vals))
        if k == 'fn':
            f, a = e[1], [self._ev(x) for x in e[2]]
            if f == 'analogRead': return float(max(0, min(1023, int(self.vin / 5.0 * 1023.0 + 0.5))))
            if f == 'digitalRead': return 1.0 if self.vin > 2.5 else 0.0
            if f == 'map': x, a1, a2, b1, b2 = a; return b1 + (x - a1) * (b2 - b1) / ((a2 - a1) or 1)
            if f == 'constrain': return min(max(a[0], a[1]), a[2])
            return float({'min': min, 'max': max, 'abs': abs, 'round': round, 'int': int, 'float': float, 'sqrt': math.sqrt, 'pow': pow}[f](*a))
        if k == 'join':
            return ''.join((p[1] if p[0] == 'str' else format(self._ev(p[1]), p[2])) for p in e[1])
        raise MCUError('تعبير غير صالح')

    def _run(self, stmts, budget):
        for st in stmts:
            budget[0] -= 1
            if budget[0] < 0: return
            k = st[0]
            if k == 'set': self.vars[st[1]] = self._ev(st[2])
            elif k == 'if':
                yield from self._run(st[2] if self._ev(st[1]) else st[3], budget)
            elif k == 'while':
                while self._ev(st[1]) and budget[0] > 0:
                    yield from self._run(st[2], budget)
                    yield 0.0                                 # كل دورة while تأخذ خطوة محاكاة (تمنع التعليق)
            elif k == 'print':
                v = self._ev(st[2]) if isinstance(st[2], tuple) else st[2]
                txt = (f'{v:.2f}' if isinstance(v, float) else str(v))
                if st[1].startswith('Serial'): self.logs.append(txt); self.logs = self.logs[-50:]
                else: self.lcd = txt[:32]
            elif k == 'call':
                name, args = st[1], [self._ev(a) for a in st[2]]
                if name == 'digitalWrite': self.out = 5.0 if (args[-1] if args else 0) else 0.0; self.pwm = None
                elif name == 'analogWrite':
                    d = max(0.0, min(255.0, args[-1])) / 255.0
                    if d <= 0: self.out, self.pwm = 0.0, None
                    elif d >= 1: self.out, self.pwm = 5.0, None
                    else: self.pwm = d
                elif name == 'delay': yield max(0.0, args[0]) / 1000.0
                elif name == 'delayMicroseconds': yield max(0.0, args[0]) / 1e6
                elif name == 'lcd.clear': self.lcd = ''

    def step(self, t, vin):
        """يُستدعى مرة لكل خطوة محاكاة مقبولة"""
        self.vin = vin
        if not self.started:
            self.started = True; list(self._run(self.setup, [10000])); self.gen = None
        if t + 1e-15 < self.wake: return
        passes = 0
        while passes < 2:
            if self.gen is None: self.gen = self._run(self.loop, [20000]); passes += 1
            try:
                d = next(self.gen)
                self.wake = t + d
                if d > 0: return
                if passes >= 2: return
            except StopIteration:
                self.gen = None
                if passes >= 1: return                       # loop() بدون delay: دورة واحدة لكل خطوة محاكاة

    def level(self, t):
        if self.pwm is None: return self.out
        return 5.0 if (t * self.pwm_freq) % 1.0 < self.pwm else 0.0
