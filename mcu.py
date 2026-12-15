"""محرك المعالجات الدقيقة متعدد المعماريات (Proteus VSM Multi-Core MCU Engine):
يدعم التشغيل الزمني الحقيقي داخل المحاكاة لجميع عائلات معالجات Proteus الشهيرة:
• AVR / Arduino C++ (ATmega328P, ATmega2560, ATmega32A, ATtiny85)
• Microchip PIC — mikroC / XC8 (PIC16F877A, PIC16F84A, PIC18F4550, PIC12F675, dsPIC33)
• Intel 8051 / MCS-51 — Keil C51 (AT89C51, AT89S52)
• ARM Cortex-M / STM32 / LPC — STM32 HAL (STM32F103C8, STM32F407VG, LPC2138)
• ESP32 / ESP8266 / RP2040 Pico — Arduino C++ و MicroPython
• MSP430 / Z80 / 8086 / 68000 — سجلات C + مفسّر لغة التجميع (Assembly)
آمن بالكامل (قائمة بيضاء صارمة — يرفض أي دوال نظام غير مصرح بها مثل system/exec/eval)."""
import ast
import math
import re

MCU_CORES = [
    {
        'id': 'AVR', 'name': 'AVR / Arduino (ATmega328P / 2560 / ATtiny85)',
        'syntax': 'Arduino C++', 'vdd': 5.0,
        'template': 'void setup() {\n  pinMode(9, OUTPUT);\n}\nvoid loop() {\n  digitalWrite(9, HIGH);\n  delay(5);\n  digitalWrite(9, LOW);\n  delay(5);\n}'
    },
    {
        'id': 'PIC', 'name': 'Microchip PIC (PIC16F877A / 16F84A / 18F4550 / dsPIC)',
        'syntax': 'mikroC / XC8', 'vdd': 5.0,
        'template': 'void main() {\n  TRISB = 0;\n  while(1) {\n    PORTB = 1;\n    Delay_ms(5);\n    PORTB = 0;\n    Delay_ms(5);\n  }\n}'
    },
    {
        'id': '8051', 'name': 'Intel 8051 / MCS-51 (AT89C51 / AT89S52)',
        'syntax': 'Keil C51', 'vdd': 5.0,
        'template': 'void main() {\n  while(1) {\n    P1 = 0xFF;\n    delay_ms(5);\n    P1 = 0x00;\n    delay_ms(5);\n  }\n}'
    },
    {
        'id': 'ARM', 'name': 'ARM Cortex-M / STM32 / LPC (STM32F103 / F407 / LPC2138)',
        'syntax': 'STM32 HAL C', 'vdd': 3.3,
        'template': 'int main() {\n  while(1) {\n    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_SET);\n    HAL_Delay(5);\n    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_RESET);\n    HAL_Delay(5);\n  }\n}'
    },
    {
        'id': 'ESP_PY', 'name': 'ESP32 / ESP8266 / RP2040 Pico (MicroPython / Arduino)',
        'syntax': 'MicroPython / Python', 'vdd': 3.3,
        'template': "v = A0\nlcdPrint(f'ADC: {v:.2f}V')\nif v > 1.65:\n    digitalWrite(HIGH)\nelse:\n    digitalWrite(LOW)"
    },
    {
        'id': 'ASM', 'name': 'Classic Microprocessors (Z80 / 8086 / 68000 / MSP430 ASM)',
        'syntax': 'VSM Assembly', 'vdd': 5.0,
        'template': '; VSM Z80/8086 Square Wave Generator\nSTART:\n  MOV A, 1\n  OUT 1, A\n  DELAY 5\n  MOV A, 0\n  OUT 1, A\n  DELAY 5\n  JMP START'
    }
]

ALLOWED_FUNCS = {
    'analogRead', 'digitalRead', 'ADC_Read', 'HAL_ADC_GetValue',
    'map', 'constrain', 'min', 'max', 'abs', 'round', 'int', 'float', 'sqrt', 'pow',
    'sin', 'cos'
}

OUT_CALLS = {
    'digitalWrite', 'analogWrite', 'ledcWrite', 'dacWrite', 'tone', 'noTone', 'servo.write',
    'delay', 'delayMicroseconds', 'lcdPrint', 'lcd.print', 'lcd.clear', 'lcd.setCursor',
    'Serial.print', 'Serial.println', 'pinMode', 'Serial.begin', 'lcd.begin',
    'Delay_ms', 'Delay_us', 'delay_ms', 'delay_us', 'PWM1_Set_Duty', 'PWM1_Init', 'PWM1_Start',
    'Lcd_Out', 'Lcd_Cmd', 'Lcd_Init', 'UART1_Write_Text', 'UART1_Init',
    'HAL_GPIO_WritePin', 'HAL_GPIO_TogglePin', 'HAL_Delay', 'TIM_SetCompare', 'HAL_Init',
    '__delay_cycles',
    'sleep_ms', 'sleep_us', 'time.sleep_ms', 'utime.sleep_ms', 'time.sleep', 'utime.sleep'
}

_PORT_OUT_REGS = {
    'PORTA', 'PORTB', 'PORTC', 'PORTD', 'PORTE',
    'LATA', 'LATB', 'LATC', 'LATD',
    'P0', 'P1', 'P2', 'P3', 'P1OUT', 'P2OUT',
    'RB0', 'RB1', 'RC0', 'RD0', 'RA0', 'LED'
}
_PORT_CFG_REGS = {
    'TRISA', 'TRISB', 'TRISC', 'TRISD', 'TRISE',
    'ANSEL', 'ANSELH', 'ADCON0', 'ADCON1', 'P1DIR', 'P2DIR', 'WDTCTL', 'DDRB', 'DDRC', 'DDRD'
}

CONSTS = {
    'OUTPUT': 1.0, 'INPUT': 0.0, 'INPUT_PULLUP': 2.0, 'LED_BUILTIN': 13.0,
    'A1': 15.0, 'A2': 16.0, 'A3': 17.0, 'A4': 18.0, 'A5': 19.0, 'PI': math.pi,
    'GPIO_PIN_SET': 1.0, 'GPIO_PIN_RESET': 0.0, 'GPIOA': 1.0, 'GPIOB': 2.0, 'GPIOC': 3.0,
    'GPIO_PIN_0': 0.0, 'GPIO_PIN_1': 1.0, 'GPIO_PIN_5': 5.0, 'GPIO_PIN_13': 13.0,
    'TRUE': 1.0, 'FALSE': 0.0
}


class MCUError(Exception):
    pass


def detect_arch(part='', code=''):
    p = str(part or '').upper()
    c = str(code or '')
    if _looks_like_asm(c):
        return 'ASM'
    if any(k in p for k in ('PIC', 'DSPIC')) or re.search(r'\b(TRISB|PORTB|LATB|Delay_ms|ADC_Read)\b', c):
        return 'PIC'
    if any(k in p for k in ('8051', '89C51', '89S52', '8052')) or re.search(r'\b(sbit|P1\s*=|P2\s*=)\b', c):
        return '8051'
    if any(k in p for k in ('STM32', 'ARM', 'LPC', 'CORTEX')) or 'HAL_GPIO' in c or 'HAL_Delay' in c:
        return 'ARM'
    if any(k in p for k in ('Z80', '8086', '68000', 'MSP430')) or 'P1OUT' in c:
        return 'MSP430' if ('MSP430' in p or 'P1OUT' in c) else 'ASM'
    if any(k in p for k in ('ESP32', 'ESP8266', 'RP2040', 'PICO')):
        return 'ESP_PY'
    return 'AVR'


def arch_vdd(arch, part=''):
    p = str(part or '').upper()
    if arch in ('ARM', 'ESP_PY') or any(k in p for k in ('STM32', 'ESP32', 'ESP8266', 'RP2040', 'PICO', 'LPC', 'MSP430', 'DSPIC')):
        return 3.3
    return 5.0


# ---------------- كشف وتحليل لغة التجميع (VSM ASM: Z80 / 8086 / 8085 / PIC) ----------------
_ASM_OPS = {'MOV', 'MVI', 'LD', 'OUT', 'IN', 'ADD', 'SUB', 'INC', 'DEC', 'CMP', 'JMP', 'JP', 'JZ', 'JNZ', 'DELAY', 'NOP', 'HLT', 'BSF', 'BCF'}
_PY_BLOCK_WORDS = {'else', 'try', 'finally', 'except'}


def _looks_like_asm(code):
    """يتعرف على لغة التجميع بدقة (يتطلب تعليمتين ASM فعليتين على الأقل ويرفض كود Python/C)."""
    lines = [re.sub(r';.*|//.*', '', ln).strip() for ln in str(code or '').splitlines()]
    lines = [ln for ln in lines if ln]
    if not lines:
        return False
    op_hits = 0
    for ln in lines[:24]:
        # فصل الوسم (Label:) إن وُجد مع استبعاد كلمات Python مثل else: / try:
        m_lbl = re.match(r'^([A-Za-z_]\w*):\s*(.*)$', ln)
        if m_lbl:
            if m_lbl.group(1).lower() in _PY_BLOCK_WORDS:
                return False
            ln = m_lbl.group(2).strip()
            if not ln:
                continue
        if '=' in ln or '(' in ln or '{' in ln or '}' in ln:
            return False
        tok = ln.split()[0].upper()
        if tok in _ASM_OPS:
            op_hits += 1
        else:
            return False
    return op_hits >= 2


def _compile_asm(code):
    prog = []
    labels = {}
    for raw in str(code or '').splitlines():
        ln = re.sub(r';.*|//.*', '', raw).strip()
        if not ln:
            continue
        if ':' in ln:
            lbl, rest = ln.split(':', 1)
            labels[lbl.strip().upper()] = len(prog)
            ln = rest.strip()
            if not ln:
                continue
        parts = ln.split(None, 1)
        op = parts[0].upper()
        if op not in _ASM_OPS:
            raise MCUError(f'تعليمة ASM غير مدعومة: {op}')
        args = [a.strip() for a in parts[1].split(',')] if len(parts) > 1 else []
        prog.append((op, args))
    return prog, labels


# ---------------- تحويل كود C (Arduino / PIC / 8051 / STM32 / MSP430) إلى شجرة ----------------
def _c_tokens(src):
    src = re.sub(r'^\s*#.*$', '', src, flags=re.M)
    src = re.sub(r'//[^\n]*', '', src)
    src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
    src = re.sub(r'\bsbit\s+[A-Za-z_]\w*\s*=\s*[^;]+;', '', src)
    return src


def _ws(s, i):
    while i < len(s) and s[i] in ' \t\r\n':
        i += 1
    return i


def _c_one(s, i):
    i = _ws(s, i)
    if i >= len(s):
        return [], i
    if s[i] == '{':
        return _c_parse_block(s, i + 1)
    m = re.match(r'(if|while|for)\s*\(', s[i:])
    if m:
        kw = m.group(1)
        j = i + m.end()
        depth = 1
        while depth and j < len(s):
            depth += {'(': 1, ')': -1}.get(s[j], 0)
            j += 1
        hdr = s[i + m.end():j - 1]
        body, j = _c_one(s, j)
        if kw == 'while':
            return [('while', _c_expr(hdr), body)], j
        if kw == 'for':
            parts = hdr.split(';')
            if len(parts) != 3:
                raise MCUError(f'صيغة for غير صالحة: {hdr[:40]}')
            init_st = [_c_simple(parts[0].strip())] if parts[0].strip() else []
            cond_e = _c_expr(parts[1].strip()) if parts[1].strip() else ('num', 1.0)
            step_st = [_c_simple(parts[2].strip())] if parts[2].strip() else []
            return init_st + [('while', cond_e, body + step_st)], j
        k = _ws(s, j)
        orelse = []
        if re.match(r'else\b', s[k:]):
            orelse, j = _c_one(s, k + 4)
        return [('if', _c_expr(hdr), body, orelse)], j
    j = s.find(';', i)
    j = len(s) if j < 0 else j
    st = s[i:j].strip()
    return ([_c_simple(st)] if st else []), j + 1


def _c_parse_block(s, i):
    stmts = []
    while True:
        i = _ws(s, i)
        if i >= len(s):
            return stmts, i
        if s[i] == '}':
            return stmts, i + 1
        st, i = _c_one(s, i)
        stmts.extend(st)


def _c_expr(e):
    e = e.replace('&&', ' and ').replace('||', ' or ')
    e = re.sub(r'!(?!=)', ' not ', e).replace('true', 'True').replace('false', 'False')
    e = re.sub(r'\(\s*(?:unsigned\s+)?(int|float|long|double|uint8_t|uint16_t|uint32_t|int16_t|byte)\s*\)', '', e)
    return _py_expr(e)


def _c_simple(st):
    st = re.sub(r'^(const\s+)?(static\s+)?(volatile\s+)?(unsigned\s+)?(int|float|double|long|byte|bool|boolean|String|char|uint8_t|uint16_t|uint32_t|int16_t|int32_t|bit)\s+', '', st.strip())
    if st.startswith('return'):
        return ('nop',)
    m = re.match(r'^([A-Za-z_]\w*)\s*([+\-*/&|^]?=)\s*(.+)$', st)
    if m and not st.startswith(('==',)) and m.group(2) != '==':
        var = m.group(1)
        op = m.group(2)
        rhs = _c_expr(m.group(3))
        if op != '=':
            rhs = ('bin', op[0], ('name', var), rhs)
        return ('set', var, rhs)
    m = re.match(r'^([A-Za-z_][\w.]*)\s*\+\+$', st) or re.match(r'^\+\+([A-Za-z_]\w*)$', st)
    if m:
        return ('set', m.group(1), ('bin', '+', ('name', m.group(1)), ('num', 1.0)))
    m = re.match(r'^([A-Za-z_][\w.]*)\s*--$', st) or re.match(r'^--([A-Za-z_]\w*)$', st)
    if m:
        return ('set', m.group(1), ('bin', '-', ('name', m.group(1)), ('num', 1.0)))
    m = re.match(r'^([A-Za-z_][\w.]*)\s*\((.*)\)$', st, re.S)
    if m:
        return _call(m.group(1), _split_args(m.group(2)), c_style=True)
    raise MCUError(f'عبارة غير مدعومة: {st[:50]}')


def _split_args(a):
    out, depth, cur = [], 0, ''
    for ch in a:
        if ch == ',' and depth == 0:
            out.append(cur)
            cur = ''
            continue
        depth += {'(': 1, ')': -1}.get(ch, 0)
        cur += ch
    if cur.strip():
        out.append(cur)
    return [x.strip() for x in out]


def _call(name, args, c_style):
    if name not in OUT_CALLS:
        raise MCUError(f'دالة غير مدعومة: {name}()')
    if name in ('lcd.print', 'lcdPrint', 'Serial.print', 'Serial.println', 'UART1_Write_Text'):
        a = args[0] if args else '""'
        if c_style and a.startswith('"'):
            return ('print', name, ('str', a.strip('"')))
        return ('print', name, _c_expr(a) if c_style else a)
    if name == 'Lcd_Out':
        a = args[-1] if args else '""'
        if c_style and a.startswith('"'):
            return ('print', 'lcdPrint', ('str', a.strip('"')))
        return ('print', 'lcdPrint', _c_expr(a) if c_style else a)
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
        if isinstance(n.value, (int, float, bool)):
            return ('num', float(n.value))
        if isinstance(n.value, str):
            return ('str', n.value)
    if isinstance(n, ast.Name):
        if n.id in ('HIGH', 'LOW'):
            return ('num', 1.0 if n.id == 'HIGH' else 0.0)
        return ('name', n.id)
    if isinstance(n, ast.BinOp):
        ops = {
            ast.Add: '+', ast.Sub: '-', ast.Mult: '*', ast.Div: '/', ast.Mod: '%',
            ast.BitAnd: '&', ast.BitOr: '|', ast.BitXor: '^', ast.LShift: '<<', ast.RShift: '>>'
        }
        if type(n.op) in ops:
            return ('bin', ops[type(n.op)], _conv(n.left), _conv(n.right))
    if isinstance(n, ast.UnaryOp):
        if isinstance(n.op, ast.USub):
            return ('bin', '-', ('num', 0.0), _conv(n.operand))
        if isinstance(n.op, ast.Not):
            return ('not', _conv(n.operand))
        if isinstance(n.op, ast.Invert):
            return ('bitnot', _conv(n.operand))
        if isinstance(n.op, ast.UAdd):
            return _conv(n.operand)
    if isinstance(n, ast.Compare) and len(n.ops) == 1:
        ops = {ast.Gt: '>', ast.Lt: '<', ast.GtE: '>=', ast.LtE: '<=', ast.Eq: '==', ast.NotEq: '!='}
        return ('cmp', ops[type(n.ops[0])], _conv(n.left), _conv(n.comparators[0]))
    if isinstance(n, ast.BoolOp):
        return ('bool', 'and' if isinstance(n.op, ast.And) else 'or', [_conv(v) for v in n.values])
    if isinstance(n, ast.Call):
        if isinstance(n.func, ast.Name) and n.func.id in ALLOWED_FUNCS:
            return ('fn', n.func.id, [_conv(a) for a in n.args])
        if isinstance(n.func, ast.Attribute) and n.func.attr in ('read', 'read_u16'):
            return ('fn', 'analogRead', [])
    if isinstance(n, ast.JoinedStr):
        parts = []
        for v in n.values:
            if isinstance(v, ast.Constant):
                parts.append(('str', v.value))
            else:
                parts.append(('fmt', _conv(v.value), ''.join(c.value for c in v.format_spec.values) if v.format_spec else ''))
        return ('join', parts)
    raise MCUError(f'تعبير غير مدعوم: {ast.dump(n)[:60]}')


# ---------------- صيغة Python / MicroPython ----------------
def _py_block(body):
    out = []
    for st in body:
        if isinstance(st, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
            if isinstance(st.value, ast.Call) and isinstance(st.value.func, ast.Name) and st.value.func.id in ('Pin', 'ADC', 'PWM', 'DAC'):
                out.append(('set', st.targets[0].id, ('num', 0.0)))
                continue
            out.append(('set', st.targets[0].id, _conv(st.value)))
        elif isinstance(st, ast.AugAssign) and isinstance(st.target, ast.Name):
            ops = {ast.Add: '+', ast.Sub: '-', ast.Mult: '*', ast.Div: '/'}
            out.append(('set', st.target.id, ('bin', ops[type(st.op)], ('name', st.target.id), _conv(st.value))))
        elif isinstance(st, ast.If):
            out.append(('if', _conv(st.test), _py_block(st.body), _py_block(st.orelse)))
        elif isinstance(st, ast.While):
            out.append(('while', _conv(st.test), _py_block(st.body)))
        elif isinstance(st, ast.Expr) and isinstance(st.value, ast.Call):
            f = st.value.func
            name = f.id if isinstance(f, ast.Name) else (
                f'{f.value.id}.{f.attr}' if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else '?'
            )
            args = [_conv(a) for a in st.value.args]
            if isinstance(f, ast.Attribute) and f.attr in ('on', 'off', 'value', 'duty', 'duty_u16', 'write'):
                if f.attr == 'on':
                    out.append(('call', 'digitalWrite', [('num', 1.0)]))
                elif f.attr == 'off':
                    out.append(('call', 'digitalWrite', [('num', 0.0)]))
                elif f.attr == 'value':
                    out.append(('call', 'digitalWrite', [args[0] if args else ('num', 1.0)]))
                elif f.attr == 'duty':
                    out.append(('call', 'analogWrite', [args[0] if args else ('num', 128.0)]))
                elif f.attr == 'duty_u16':
                    out.append(('call', 'analogWrite', [('bin', '/', args[0] if args else ('num', 32768.0), ('num', 257.0))]))
                elif f.attr == 'write':
                    out.append(('call', 'dacWrite', [args[0] if args else ('num', 128.0)]))
                continue
            if name in ('lcd.print', 'lcdPrint', 'Serial.print', 'Serial.println', 'print'):
                out.append(('print', 'lcdPrint' if name == 'print' else name, args[0] if args else ('str', '')))
            elif name in OUT_CALLS:
                out.append(('call', name, args))
            else:
                raise MCUError(f'دالة غير مدعومة: {name}()')
        elif isinstance(st, ast.Pass):
            pass
        else:
            raise MCUError(f'عبارة غير مدعومة: {ast.dump(st)[:60]}')
    return out


def compile_code(code):
    """يرجع (setup_stmts, loop_stmts, style) — يدعم Arduino C++، PIC/8051/STM32 C، MicroPython، و VSM Assembly."""
    code = str(code or '')
    if _looks_like_asm(code):
        prog, labels = _compile_asm(code)
        return prog, labels, 'asm'
    if re.search(r'\bvoid\s+loop\s*\(', code):
        src = _c_tokens(code)
        prog = {}
        for name in ('setup', 'loop'):
            m = re.search(r'\bvoid\s+' + name + r'\s*\(\s*(?:void)?\s*\)\s*\{', src)
            prog[name] = _c_parse_block(src, m.end())[0] if m else []
        return prog['setup'], prog['loop'], 'c'
    m_main = re.search(r'\b(?:void|int)\s+main\s*\([^)]*\)\s*\{', _c_tokens(code))
    if m_main:
        src = _c_tokens(code)
        stmts = _c_parse_block(src, m_main.end())[0]
        if stmts and stmts[-1][0] == 'while':
            return stmts[:-1], stmts[-1][2], 'c'
        return [], stmts, 'c'
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise MCUError(f'خطأ في الكود (سطر {e.lineno}): {e.msg}')
    return [], _py_block(tree.body), 'py'


# ---------------- التنفيذ المتزامن مع الزمن المحاكى ----------------
class MCU:
    def __init__(self, code, pwm_freq=490.0, part=''):
        self.part = str(part or '')
        self.arch = detect_arch(part=self.part, code=code)
        self.vdd = arch_vdd(self.arch, self.part)
        self.setup, self.loop, self.style = compile_code(code)
        self.vars = {}
        self.out = 0.0
        self.pwm = None
        self.pwm_freq = float(pwm_freq or 490.0)
        self.lcd = ''
        self.logs = []
        self.vin = 0.0
        self.wake = 0.0
        self.gen = None
        self.started = False
        self._asm_regs = {'A': 0.0, 'B': 0.0, 'C': 0.0, 'D': 0.0, 'AX': 0.0, 'BX': 0.0, 'W': 0.0}
        self._asm_z = False

    def _ev(self, e):
        k = e[0]
        if k == 'num':
            return e[1]
        if k == 'str':
            return e[1]
        if k == 'name':
            if e[1] == 'A0':
                return self.vin if self.style == 'py' else 0.0
            if e[1] in self.vars:
                return self.vars[e[1]]
            if e[1] in CONSTS:
                return CONSTS[e[1]]
            if e[1] in _PORT_OUT_REGS or e[1] in _PORT_CFG_REGS:
                return 1.0 if self.out > 0.5 * self.vdd else 0.0
            raise MCUError(f'متغير غير معرّف: {e[1]}')
        if k == 'bin':
            a, b = self._ev(e[2]), self._ev(e[3])
            op = e[1]
            if op == '+': return a + b
            if op == '-': return a - b
            if op == '*': return a * b
            if op == '/': return a / b if b else 0.0
            if op == '%': return math.fmod(a, b) if b else 0.0
            if op == '&': return float(int(a) & int(b))
            if op == '|': return float(int(a) | int(b))
            if op == '^': return float(int(a) ^ int(b))
            if op == '<<': return float(int(a) << max(0, min(31, int(b))))
            if op == '>>': return float(int(a) >> max(0, min(31, int(b))))
        if k == 'cmp':
            a, b = self._ev(e[2]), self._ev(e[3])
            return float({'>': a > b, '<': a < b, '>=': a >= b, '<=': a <= b, '==': a == b, '!=': a != b}[e[1]])
        if k == 'not':
            return float(not self._ev(e[1]))
        if k == 'bitnot':
            return float((~int(self._ev(e[1]))) & 0xFF)
        if k == 'bool':
            vals = e[2]
            if e[1] == 'and':
                return float(all(self._ev(v) for v in vals))
            return float(any(self._ev(v) for v in vals))
        if k == 'fn':
            f, a = e[1], [self._ev(x) for x in e[2]]
            if f in ('analogRead', 'ADC_Read'):
                return float(max(0, min(1023, int(self.vin / max(0.1, self.vdd) * 1023.0 + 0.5))))
            if f == 'HAL_ADC_GetValue':
                return float(max(0, min(4095, int(self.vin / max(0.1, self.vdd) * 4095.0 + 0.5))))
            if f == 'digitalRead':
                return 1.0 if self.vin > 0.5 * self.vdd else 0.0
            if f == 'map':
                x, a1, a2, b1, b2 = a
                return b1 + (x - a1) * (b2 - b1) / ((a2 - a1) or 1)
            if f == 'constrain':
                return min(max(a[0], a[1]), a[2])
            if f == 'sin': return math.sin(a[0])
            if f == 'cos': return math.cos(a[0])
            return float({'min': min, 'max': max, 'abs': abs, 'round': round, 'int': int, 'float': float, 'sqrt': math.sqrt, 'pow': pow}[f](*a))
        if k == 'join':
            return ''.join((p[1] if p[0] == 'str' else format(self._ev(p[1]), p[2])) for p in e[1])
        raise MCUError('تعبير غير صالح')

    def _run_asm(self, budget):
        prog, labels = self.setup, self.loop
        pc = 0
        def get_val(tok):
            u = tok.upper()
            if u in self._asm_regs:
                return self._asm_regs[u]
            if u.startswith('0X'):
                return float(int(u, 16))
            if u.endswith('H') and all(ch in '0123456789ABCDEF' for ch in u[:-1]):
                return float(int(u[:-1], 16))
            return float(u)
        while 0 <= pc < len(prog) and budget[0] > 0:
            budget[0] -= 1
            op, args = prog[pc]
            pc += 1
            if op in ('MOV', 'MVI', 'LD') and len(args) >= 2:
                self._asm_regs[args[0].upper()] = get_val(args[1])
            elif op == 'OUT' and args:
                val = get_val(args[-1])
                self.out = self.vdd if int(val) != 0 else 0.0
                self.pwm = None
            elif op == 'IN' and args:
                self._asm_regs[args[0].upper()] = 1.0 if self.vin > 0.5 * self.vdd else 0.0
            elif op == 'ADD' and len(args) >= 2:
                r = args[0].upper()
                self._asm_regs[r] = self._asm_regs.get(r, 0.0) + get_val(args[1])
                self._asm_z = (self._asm_regs[r] == 0)
            elif op == 'SUB' and len(args) >= 2:
                r = args[0].upper()
                self._asm_regs[r] = self._asm_regs.get(r, 0.0) - get_val(args[1])
                self._asm_z = (self._asm_regs[r] == 0)
            elif op == 'INC' and args:
                r = args[0].upper(); self._asm_regs[r] = self._asm_regs.get(r, 0.0) + 1.0; self._asm_z = (self._asm_regs[r] == 0)
            elif op == 'DEC' and args:
                r = args[0].upper(); self._asm_regs[r] = self._asm_regs.get(r, 0.0) - 1.0; self._asm_z = (self._asm_regs[r] == 0)
            elif op == 'CMP' and len(args) >= 2:
                self._asm_z = (abs(get_val(args[0]) - get_val(args[1])) < 1e-9)
            elif op == 'BSF':
                self.out = self.vdd; self.pwm = None
            elif op == 'BCF':
                self.out = 0.0; self.pwm = None
            elif op in ('JMP', 'JP') and args:
                lbl = args[0].upper()
                if lbl in labels:
                    pc = labels[lbl]
                    yield 0.0
            elif op == 'JZ' and args and self._asm_z:
                lbl = args[0].upper()
                if lbl in labels:
                    pc = labels[lbl]
                    yield 0.0
            elif op == 'JNZ' and args and not self._asm_z:
                lbl = args[0].upper()
                if lbl in labels:
                    pc = labels[lbl]
                    yield 0.0
            elif op == 'DELAY' and args:
                yield max(0.0, get_val(args[0])) / 1000.0
            elif op == 'HLT':
                return

    def _run(self, stmts, budget):
        for st in stmts:
            budget[0] -= 1
            if budget[0] < 0:
                return
            k = st[0]
            if k == 'nop':
                continue
            if k == 'set':
                val = self._ev(st[2])
                self.vars[st[1]] = val
                if st[1] in _PORT_OUT_REGS:
                    self.out = self.vdd if int(val) != 0 else 0.0
                    self.pwm = None
            elif k == 'if':
                yield from self._run(st[2] if self._ev(st[1]) else st[3], budget)
            elif k == 'while':
                while self._ev(st[1]) and budget[0] > 0:
                    yield from self._run(st[2], budget)
                    yield 0.0
            elif k == 'print':
                v = self._ev(st[2]) if isinstance(st[2], tuple) else st[2]
                txt = (f'{v:.2f}' if isinstance(v, float) else str(v))
                if st[1].startswith(('Serial', 'UART')):
                    self.logs.append(txt)
                    self.logs = self.logs[-50:]
                else:
                    self.lcd = txt[:32]
            elif k == 'call':
                name, args = st[1], [self._ev(a) for a in st[2]]
                if name in ('digitalWrite', 'HAL_GPIO_WritePin'):
                    self.out = self.vdd if (args[-1] if args else 0) else 0.0
                    self.pwm = None
                elif name == 'HAL_GPIO_TogglePin':
                    self.out = 0.0 if self.out > 0.5 * self.vdd else self.vdd
                    self.pwm = None
                elif name in ('analogWrite', 'PWM1_Set_Duty', 'ledcWrite', 'TIM_SetCompare'):
                    d = max(0.0, min(255.0, args[-1] if args else 0.0)) / 255.0
                    if d <= 0:
                        self.out, self.pwm = 0.0, None
                    elif d >= 1:
                        self.out, self.pwm = self.vdd, None
                    else:
                        self.pwm = d
                elif name == 'dacWrite':
                    self.out = max(0.0, min(1.0, (args[-1] if args else 0.0) / 255.0)) * self.vdd
                    self.pwm = None
                elif name == 'tone' and len(args) >= 2:
                    self.pwm_freq = max(1.0, float(args[1]))
                    self.pwm = 0.5
                elif name == 'noTone':
                    self.pwm = None; self.out = 0.0
                elif name == 'servo.write' and args:
                    ang = max(0.0, min(180.0, float(args[0])))
                    self.out = (ang / 180.0) * self.vdd
                    self.pwm = None
                elif name in ('delay', 'Delay_ms', 'delay_ms', 'HAL_Delay', 'sleep_ms', 'time.sleep_ms', 'utime.sleep_ms'):
                    yield max(0.0, args[0] if args else 0.0) / 1000.0
                elif name in ('delayMicroseconds', 'Delay_us', 'delay_us', 'sleep_us'):
                    yield max(0.0, args[0] if args else 0.0) / 1e6
                elif name == '__delay_cycles':
                    yield max(0.0, args[0] if args else 0.0) / 1e6
                elif name in ('time.sleep', 'utime.sleep'):
                    yield max(0.0, args[0] if args else 0.0)
                elif name == 'lcd.clear':
                    self.lcd = ''

    def step(self, t, vin):
        """يُستدعى مرة لكل خطوة محاكاة مقبولة"""
        self.vin = vin
        if self.style == 'asm':
            if t + 1e-15 < self.wake:
                return
            if self.gen is None:
                self.gen = self._run_asm([20000])
            try:
                d = next(self.gen)
                self.wake = t + d
            except StopIteration:
                self.gen = None
            return

        if not self.started:
            self.started = True
            list(self._run(self.setup, [10000]))
            self.gen = None
        if t + 1e-15 < self.wake:
            return
        passes = 0
        while passes < 2:
            if self.gen is None:
                self.gen = self._run(self.loop, [20000])
                passes += 1
            try:
                d = next(self.gen)
                self.wake = t + d
                if d > 0:
                    return
                if passes >= 2:
                    return
            except StopIteration:
                self.gen = None
                if passes >= 1:
                    return

    def level(self, t):
        if self.pwm is None:
            return self.out
        return self.vdd if (t * self.pwm_freq) % 1.0 < self.pwm else 0.0
