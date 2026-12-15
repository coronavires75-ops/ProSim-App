"""قراءة رسمة بخط اليد بنموذج رؤية (Gemini) ثم تحويلها لدائرة ProSim بعد تحقق كهربي صارم (sketch_import.sanitize).
لا يوجد أي "تخمين" محلي: لو لم تتوفر قراءة موثوقة نرجع خطأ صريحاً بدل اختراع قطع."""
import os, json, base64, re, time, urllib.request, urllib.error
from sketch_import import sanitize, TERMINALS

MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_MIME = {'image/jpeg', 'image/jpg', 'image/png', 'image/webp'}
DEFAULT_MODELS = ['gemini-2.5-pro', 'gemini-2.5-flash', 'gemini-3.8-flash', 'gemini-3.5-flash-lite']   # تفضيل نماذج الرؤية الأقوى أولاً لتقليل أخطاء الأسلاك — يمكن تغييرها بالمتغير GEMINI_MODEL

class SketchError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg); self.code = code; self.msg = msg

def _load_env():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
    if os.path.exists(path):
        for line in open(path, encoding='utf-8', errors='ignore'):
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1); os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

_TERM_HELP = '\n'.join(f"  {t}: {', '.join(names)}" for t, names in TERMINALS.items() if t != 'GND')
PROMPT = f"""You are an expert electronics engineer reading a HAND-DRAWN circuit schematic photo. Output ONE JSON object and nothing else.

GOAL: a faithful netlist. NEVER invent components, values or connections. If something is unreadable or ambiguous, set its value to null and lower its confidence, and explain in "note".

OUTPUT FORMAT:
{{"title": "short name",
  "components": [
    {{"id": 1, "type": "R", "name": "R1", "val": "1k", "nets": {{"1": "N1", "2": "N2"}}, "confidence": 0.95, "note": ""}}
  ],
  "analysis": {{"topology": "one sentence in Arabic describing what the circuit does", "concerns": ["anything suspicious, in Arabic"]}}}}

RULES:
1. Every component lists "nets": a map from TERMINAL NAME to a net name. Terminals that are electrically connected (wire or junction dot) share the same net name. Use the net name "0" for ground. Do NOT output wires or coordinates.
2. "id" are unique integers. "name" is the label written on the drawing (R1, Q2, ...) or a sensible one.
3. "type" must be one of the keys below, with EXACTLY these terminal names (order matters; they match the simulator):
{_TERM_HELP}
4. Values ("val") as written with unit suffix: "4.7k", "100n", "10u", "1meg". Capacitor/resistor/inductor values are REQUIRED; use null if unreadable.
5. Voltage sources: type "V" with "dc" (volts), and for AC also "amp" (PEAK volts), "freq" (Hz), "wave" ("sine"|"square"|"triangle"|"pulse"). A battery/DC source: dc=value, amp=0, freq=0. Terminal "+" is the plus/long-plate side.
6. Current source "I": current flows through the source from terminal "from" to terminal "to" (arrow head side = "to").
7. Diodes: A=anode (triangle base side), K=cathode (bar side). LED/zener same; zener "val" = breakdown volts.
8. BJT: set "part" if a number is written (2N2222...), and put "pol": "NPN" or "PNP" (arrow pointing OUT of the emitter = NPN, INTO the emitter = PNP). MOSFET: "pol": "N" or "P", "part" if written.
9. SCR terminals: G, K, A. TRIAC: G, MT1, MT2. Include "alpha" (firing angle in degrees) ONLY if written on the drawing.
10. Do not output a GND component; just use net "0". Do not output the battery as two parts.
11. If two crossing wires have a junction dot they are connected; without a dot they are NOT connected.
12. "confidence" (0..1) per component; be honest. Prefer null/low confidence over guessing.
13. COMPLETENESS CHECK BEFORE OUTPUT: Verify EVERY terminal of every 2-pin part (R, C, L, D, V) and 3-pin part (SCR, TRIAC, Q, M, OP) is present in "nets" and shares its net with at least one other terminal (or "0"). Never short both terminals of V to the same net, and double-check SCR (G, K, A) and BJT (B, C, E) pin assignments."""

def _http_json(url, headers, payload, timeout):
    req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers=dict(headers, **{'Content-Type': 'application/json'}), method='POST')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))

def _extract_json(text):
    t = text.strip()
    t = re.sub(r'^```(?:json)?\s*|\s*```$', '', t, flags=re.I)
    try:
        return json.loads(t)
    except Exception:
        m = re.search(r'\{.*\}', t, flags=re.S)
        if not m: raise SketchError('BAD_RESPONSE', 'رد النموذج ليس JSON مفهوماً — أعد المحاولة بصورة أوضح.')
        try:
            return json.loads(m.group(0))
        except Exception:
            raise SketchError('BAD_RESPONSE', 'تعذّر فهم رد النموذج — أعد المحاولة.')

def recognize_gemini(img_bytes, mime, api_key=None, deadline_s=90):
    """يرجع dict خام من النموذج (قبل التحقق). يرفع SketchError برسالة عربية واضحة."""
    _load_env()
    keys = [k.strip() for k in re.split(r'[,\n;]', api_key or os.environ.get('GEMINI_API_KEYS') or os.environ.get('GEMINI_API_KEY') or '') if k.strip()]
    if not keys:
        raise SketchError('NO_API_KEY', 'لا يوجد مفتاح Gemini API. أدخله في نافذة "رسمة بخط اليد" (يُحفظ في هذا المتصفح فقط) أو ضعه في متغير البيئة GEMINI_API_KEY.')
    models = [m.strip() for m in (os.environ.get('GEMINI_MODEL') or '').split(',') if m.strip()] + DEFAULT_MODELS
    models = list(dict.fromkeys(models))
    payload = {'contents': [{'parts': [{'text': PROMPT}, {'inline_data': {'mime_type': mime, 'data': base64.b64encode(img_bytes).decode('ascii')}}]}],
               'generationConfig': {'responseMimeType': 'application/json', 'temperature': 0.1}}
    t0 = time.time(); last = None; bad_key = 0
    for key in keys:
        for model in models:
            if time.time() - t0 > deadline_s: raise SketchError('TIMEOUT', 'انتهت مهلة قراءة الصورة — جرّب صورة أصغر أو أعد المحاولة.')
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
            try:
                data = _http_json(url, {'x-goog-api-key': key}, payload, timeout=60)      # المفتاح في الـ header لا في الرابط
                parts = data['candidates'][0]['content']['parts']
                parsed = _extract_json(''.join(p.get('text', '') for p in parts))
                if isinstance(parsed, dict):
                    parsed['_used_model'] = model
                return parsed
            except urllib.error.HTTPError as e:
                if e.code in (400, 401, 403): bad_key += 1; last = SketchError('BAD_KEY', 'المفتاح غير صالح أو غير مفعّل لهذه الخدمة.'); break      # جرّب المفتاح التالي
                if e.code == 429: last = SketchError('QUOTA', 'تجاوزت حصة الاستخدام لمفتاح Gemini — انتظر قليلاً أو استخدم مفتاحاً آخر.'); continue
                if e.code in (404, 503, 500): last = SketchError('MODEL', f'النموذج {model} غير متاح حالياً.'); continue
                last = SketchError('HTTP', f'خطأ من الخدمة (HTTP {e.code}).'); continue
            except (urllib.error.URLError, TimeoutError, OSError):
                last = SketchError('NETWORK', 'تعذّر الاتصال بالإنترنت — هذه الميزة تحتاج اتصالاً.'); continue
            except (KeyError, IndexError, TypeError):
                last = SketchError('BAD_RESPONSE', 'رد غير متوقع من النموذج (ربما حُجبت الصورة) — جرّب صورة أخرى.'); continue
    raise last or SketchError('UNKNOWN', 'فشل غير معروف في قراءة الصورة.')

def analyze_sketch_hybrid(img_bytes, mime_type='image/jpeg', api_key=None):
    """الواجهة المستخدمة من app.py: ترجع دائماً dict فيه success. لا fallback وهمي."""
    try:
        mime = (mime_type or 'image/jpeg').lower()
        if mime not in ALLOWED_MIME: raise SketchError('BAD_IMAGE', 'صيغة الصورة غير مدعومة (استخدم JPG أو PNG أو WEBP).')
        if not img_bytes: raise SketchError('BAD_IMAGE', 'الصورة فارغة.')
        if len(img_bytes) > MAX_IMAGE_BYTES: raise SketchError('BAD_IMAGE', 'الصورة أكبر من 8MB — صغّرها.')
        mock = os.environ.get('PROSIM_SKETCH_MOCK')                    # للاختبار فقط: ملف JSON بدل استدعاء النموذج
        raw = json.load(open(mock, encoding='utf-8')) if mock else recognize_gemini(img_bytes, 'image/jpeg' if mime == 'image/jpg' else mime, api_key)
        result = sanitize(raw)
        result['source'] = 'mock' if mock else 'gemini'
        result['model'] = 'mock' if mock else (raw.get('_used_model') if isinstance(raw, dict) else None)
        return result
    except SketchError as e:
        return {'success': False, 'error': e.msg, 'code': e.code}
    except Exception as e:                                             # أي خطأ برمجي: رسالة صريحة لا بيانات مخترعة
        return {'success': False, 'error': f'خطأ داخلي أثناء المعالجة: {type(e).__name__}', 'code': 'INTERNAL'}
