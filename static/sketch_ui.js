/* واجهة "رسمة بخط اليد → دائرة": رفع الصورة، عرض تقرير التحقق الكهربي بجانب الصورة، ثم التحميل على اللوحة بعد موافقة المستخدم. */
(function () {
  'use strict';
  const KEY = 'prosim_gemini_key';
  const $ = id => document.getElementById(id);
  const el = (tag, css, text) => { const e = document.createElement(tag); if (css) e.style.cssText = css; if (text != null) e.textContent = text; return e; };
  let lastResult = null, lastName = '', imgUrl = null;

  function modal() {
    let m = $('sketchModal'); if (m) return m;
    m = el('div', 'position:fixed;inset:0;z-index:9700;background:#000b;display:none;align-items:center;justify-content:center;direction:rtl;font:13px system-ui'); m.id = 'sketchModal';
    m.addEventListener('click', e => { if (e.target === m) m.style.display = 'none'; });
    document.body.appendChild(m); return m;
  }
  function card() { const m = modal(); m.innerHTML = ''; const c = el('div', 'background:#0f172a;color:#e2e8f0;border:1px solid #334155;border-radius:12px;padding:14px 16px;width:min(920px,94vw);max-height:90vh;overflow:auto'); m.appendChild(c); m.style.display = 'flex'; return c; }
  function head(c, title) { const h = el('div', 'display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;border-bottom:1px solid #1e293b;padding-bottom:6px'); h.appendChild(el('strong', 'color:#38bdf8;font-size:15px', title)); const x = el('button', 'background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer', '✕'); x.onclick = () => { modal().style.display = 'none'; }; h.appendChild(x); c.appendChild(h); }
  function keyRow(c) {
    const r = el('div', 'display:flex;gap:6px;align-items:center;margin:8px 0;flex-wrap:wrap'); r.appendChild(el('span', 'color:#94a3b8', 'مفتاح Gemini API (يُحفظ في هذا المتصفح فقط، ويُرسل مع الصورة لخدمة Google):'));
    const i = el('input', 'flex:1;min-width:200px;background:#1e293b;color:#e2e8f0;border:1px solid #3b4a66;border-radius:6px;padding:4px 8px;direction:ltr'); i.type = 'password'; i.id = 'sketchKey'; i.placeholder = 'AIza…'; i.value = localStorage.getItem(KEY) || '';
    const b = el('button', 'background:#243049;color:#e2e8f0;border:1px solid #3b4a66;border-radius:6px;padding:4px 10px;cursor:pointer', 'حفظ'); b.onclick = () => { localStorage.setItem(KEY, i.value.trim()); b.textContent = 'تم ✓'; setTimeout(() => b.textContent = 'حفظ', 1200); };
    r.append(i, b); c.appendChild(r);
  }
  function chooseFile() { const i = document.createElement('input'); i.type = 'file'; i.accept = 'image/jpeg,image/png,image/webp'; i.setAttribute('capture', 'environment'); i.onchange = () => { if (i.files && i.files[0]) analyze(i.files[0]); }; i.click(); }

  window.openSketchImport = function () {
    const c = card(); head(c, '📷 رسمة بخط اليد → دائرة');
    const p = el('div', 'line-height:1.8'); p.innerHTML = '';
    ['صوّر الرسمة على ورق أبيض بقلم غامق وإضاءة جيدة، وبشكل مواجه (من غير ميل).', 'اكتب قيم القطع بوضوح (1k, 100n…) وضع نقطة عند كل تقاطع أسلاك موصولة، وارسم رمز الأرضي.', 'القراءة بتتم بنموذج رؤية (Gemini) وتحتاج إنترنت. **لا تعتمد على النتيجة قبل مراجعة التقرير ومقارنته بصورتك.**'].forEach(t => { const d = el('div', null, '• ' + t.replace(/\*\*/g, '')); p.appendChild(d); });
    c.appendChild(p); keyRow(c);
    const go = el('button', 'margin-top:8px;background:linear-gradient(135deg,#2563eb,#4f46e5);color:#fff;border:none;border-radius:8px;padding:8px 16px;cursor:pointer;font-weight:700', '📂 اختر / صوّر الرسمة'); go.onclick = chooseFile; c.appendChild(go);
  };

  async function analyze(file) {
    if (imgUrl) URL.revokeObjectURL(imgUrl); imgUrl = URL.createObjectURL(file); lastName = file.name;
    const c = card(); head(c, '⏳ جاري قراءة الرسمة…'); c.appendChild(el('div', 'color:#94a3b8', 'قد يستغرق حتى دقيقة. لا تغلق الصفحة.'));
    const fd = new FormData(); fd.append('image', file); const headers = {}; const k = (localStorage.getItem(KEY) || '').trim(); if (k) headers['X-Api-Key'] = k;
    let data;
    try { const r = await fetch('/api/scan-sketch', { method: 'POST', body: fd, headers }); data = await r.json(); }
    catch (e) { data = { success: false, error: 'تعذّر الاتصال بالسيرفر المحلي — تأكد أن run_local.py شغّال.', code: 'NETWORK' }; }
    show(data);
  }

  function show(d) {
    const c = card();
    if (!d.success) {
      head(c, '❌ تعذّرت قراءة الرسمة'); c.appendChild(el('div', 'color:#fca5a5;margin:8px 0', d.error || 'خطأ غير معروف'));
      if (d.code === 'NO_API_KEY' || d.code === 'BAD_KEY' || d.code === 'QUOTA') keyRow(c);
      c.appendChild(el('div', 'color:#94a3b8', 'لن نُنشئ دائرة من بيانات غير موثوقة. يمكنك رسم الدائرة يدويًا من المكتبة.'));
      const again = el('button', 'margin-top:8px;background:#243049;color:#e2e8f0;border:1px solid #3b4a66;border-radius:6px;padding:6px 12px;cursor:pointer', 'إعادة المحاولة'); again.onclick = chooseFile; c.appendChild(again); return;
    }
    lastResult = d; const s = d.stats || {};
    head(c, (d.blocking ? '⚠ ' : '✓ ') + 'تقرير قراءة الرسمة: ' + (d.title || ''));
    const row = el('div', 'display:flex;gap:12px;flex-wrap:wrap'); c.appendChild(row);
    const left = el('div', 'flex:1;min-width:240px'); const right = el('div', 'flex:1.3;min-width:280px'); row.append(left, right);
    left.appendChild(el('div', 'color:#94a3b8;margin-bottom:4px', 'صورتك (قارنها بالقراءة):')); const img = document.createElement('img'); img.src = imgUrl; img.style.cssText = 'max-width:100%;max-height:300px;border-radius:8px;border:1px solid #334155;background:#fff'; left.appendChild(img);
    right.appendChild(el('div', 'margin-bottom:6px', `قطع: ${s.components} • أسلاك/وصلات: ${s.wires} • عقد: ${s.nets} • أخطاء: ${s.errors} • تحذيرات: ${s.warnings}` + (d.model ? ` • النموذج: ${d.model}` : '')));
    const list = el('div', 'max-height:230px;overflow:auto;border:1px solid #1e293b;border-radius:8px;padding:6px'); right.appendChild(list);
    const order = { error: 0, warn: 1, info: 2 }; const icon = { error: '❌', warn: '⚠', info: 'ℹ' }; const col = { error: '#fca5a5', warn: '#fcd34d', info: '#94a3b8' };
    (d.issues || []).slice().sort((a, b) => order[a.level] - order[b.level]).forEach(i => list.appendChild(el('div', `color:${col[i.level]};margin:2px 0`, `${icon[i.level]} ${i.msg}`)));
    if (!(d.issues || []).length) list.appendChild(el('div', 'color:#86efac', '✓ لا توجد مشاكل كهربية ظاهرة (هذا لا يضمن صحة القراءة — قارن بصورتك).'));
    const a = d.analysis || {}; if (a.topology) right.appendChild(el('div', 'margin-top:8px;color:#bae6fd', '🔎 ' + a.topology));
    (a.concerns || []).forEach(t => right.appendChild(el('div', 'color:#fcd34d', '• ' + t)));
    const bar = el('div', 'display:flex;gap:8px;margin-top:10px;flex-wrap:wrap'); c.appendChild(bar);
    const ok = el('button', `background:${d.blocking ? '#7c2d12' : 'linear-gradient(135deg,#16a34a,#15803d)'};color:#fff;border:none;border-radius:8px;padding:8px 16px;cursor:pointer;font-weight:700`, d.blocking ? 'تحميل للتصحيح اليدوي (بدون تشغيل)' : '✓ تحميل على اللوحة وتشغيل');
    ok.onclick = () => { loadToBoard(d); modal().style.display = 'none'; }; bar.appendChild(ok);
    const re = el('button', 'background:#243049;color:#e2e8f0;border:1px solid #3b4a66;border-radius:8px;padding:8px 14px;cursor:pointer', 'صورة أخرى'); re.onclick = chooseFile; bar.appendChild(re);
    keyRow(c);
  }

  function loadToBoard(d) {
    const proj = { format: 'prosim-project', version: 2, components: d.components, wires: d.wires, probes: [], nextId: Math.max(...d.components.map(c => c.id)) + 1, tStop: 0.02 };
    if (typeof loadProjectText === 'function') loadProjectText(JSON.stringify(proj), lastName || 'الرسمة', { noRun: !!d.blocking });
    if (d.blocking && typeof setStatus === 'function') setStatus('⚠ الدائرة فيها أخطاء كهربية — صحّحها يدويًا ثم شغّل المحاكاة', true);
  }
  window.__sketchShow = show;       // للاختبار
  window.addEventListener('load', () => setTimeout(() => {
    if ($('ai-sketch-fab')) return; const f = el('button', 'position:fixed;bottom:76px;left:14px;z-index:9000;background:linear-gradient(135deg,#2563eb,#4f46e5);color:#fff;border:none;border-radius:999px;padding:9px 14px;cursor:pointer;font:600 13px system-ui;box-shadow:0 6px 18px #0008', '📷 رسمة بخط اليد'); f.id = 'ai-sketch-fab'; f.onclick = openSketchImport; document.body.appendChild(f);
  }, 300));
})();
