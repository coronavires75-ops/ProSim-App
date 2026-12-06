import sys
import os, json, base64, urllib.request, urllib.error

PROMPT = """Analyze this hand-drawn electronic circuit sketch with extreme precision.
Return ONLY valid JSON (no markdown) matching ProSim schema:
{
  "title": "Circuit Name",
  "components": [
    {"id": 1, "type": "V", "part": "DC-5V", "name": "V1", "x": 160, "y": 240, "rot": 0, "dc": 5, "amp": 0, "freq": 0},
    {"id": 2, "type": "R", "part": "RES-1k", "name": "R1", "x": 320, "y": 180, "rot": 0, "val": "1k"},
    {"id": 3, "type": "GND", "part": "GND", "name": "GND1", "x": 160, "y": 360, "rot": 0}
  ],
  "wires": [
    {"from": {"compId": 1, "pin": 0}, "to": {"compId": 2, "pin": 0}},
    {"from": {"compId": 1, "pin": 1}, "to": {"compId": 3, "pin": 0}}
  ],
  "analysis": {
    "topology": "Circuit type in Arabic",
    "notes": "Calculated currents, voltages, frequency, and expected output in Arabic"
  }
}
Rules:
- Every component id MUST be a unique integer starting at 1.
- Always include at least one GND component connected to the negative/reference rail.
- Allowed types: V, I, R, C, CELEC, L, D, LED, Z, Q, M, SCR, TRIAC, OP, NE555_8, GND.
- Space components cleanly on a grid (x: 120..700, y: 120..460, step 80)."""

def _load_env():
    candidates = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"),
        os.path.join(getattr(sys, "_MEIPASS", ""), ".env"),
        os.path.abspath(".env"),
    ]
    env_path = next((c for c in candidates if c and os.path.exists(c)), "")
    if env_path:
        with open(env_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())

def _get_keys(api_key=None):
    _load_env()
    keys = []
    if api_key:
        keys.append(api_key.strip())
    env_keys = os.environ.get("GEMINI_API_KEYS", "") or os.environ.get("GEMINI_API_KEY", "")
    for k in env_keys.split(","):
        if k.strip() and k.strip() not in keys:
            keys.append(k.strip())
    return keys

def _analyze_online_gemini(img_bytes, mime_type="image/jpeg", api_key=None):
    keys = _get_keys(api_key)
    if not keys:
        raise RuntimeError("NO_API_KEY")

    primary_model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash").strip()
    models_to_try = [primary_model, "gemini-3.5-flash-lite", "gemini-3.8-flash"]

    payload = {
        "contents": [{
            "parts": [
                {"text": PROMPT},
                {"inline_data": {"mime_type": mime_type, "data": base64.b64encode(img_bytes).decode()}}
            ]
        }],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}
    }
    body = json.dumps(payload).encode("utf-8")
    last_err = None

    for model in models_to_try:
        for key in keys:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=12) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    result = json.loads(text)
                    result["success"] = True
                    result["mode"] = f"online_ai ({model})"
                    return result
            except urllib.error.HTTPError as e:
                last_err = e
                if e.code in (404, 503):
                    break
                continue
            except Exception as e:
                last_err = e
                continue

    raise RuntimeError(f"ALL_KEYS_FAILED: {last_err}")

def _analyze_offline_cv(img_bytes):
    components, wires, detected_count = [], [], 0
    try:
        import cv2, numpy as np
        arr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
        if img is not None:
            blur = cv2.GaussianBlur(img, (5, 5), 0)
            thresh = cv2.adaptiveThreshold(blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                           cv2.THRESH_BINARY_INV, 15, 4)
            contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            h, w = img.shape
            for cnt in contours:
                area = cv2.contourArea(cnt)
                if 400 < area < (h * w * 0.25):
                    x, y, bw, bh = cv2.boundingRect(cnt)
                    detected_count += 1
                    components.append({
                        "id": detected_count, "name": f"R{detected_count}", "type": "R", "part": "RES-1k",
                        "x": int((x / w) * 600) + 80, "y": int((y / h) * 400) + 60,
                        "rot": 90 if bh > bw else 0, "props": {"val": "1k"}
                    })
                    if detected_count >= 12:
                        break
    except Exception:
        pass

    return {
        "success": True, "mode": "offline_cv",
        "title": "Offline Detected Sketch (Review Needed)",
        "components": components, "wires": wires,
        "analysis": {
            "topology": f"تحليل أوفلاين محلي (تم رصد {detected_count} عنصر مبدئي)",
            "notes": "راجع القيم والتوصيلات يدوياً أو اتصل بالإنترنت للتحليل الكامل بالذكاء الاصطناعي."
        }
    }

def analyze_sketch_hybrid(img_bytes, mime_type="image/jpeg", api_key=None):
    try:
        return _analyze_online_gemini(img_bytes, mime_type=mime_type, api_key=api_key)
    except Exception:
        return _analyze_offline_cv(img_bytes)
