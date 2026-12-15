/* طبقة المحرر: حفظ/فتح المشاريع، حفظ تلقائي، اختصارات الكيبورد، تحديد متعدد، نسخ/لصق، Redo، حذف الأسلاك،
   zoom بالعجلة/اللمس، تصدير PNG و SPICE (.cir)، رسائل أخطاء واضحة. */
(function () {
  'use strict';
  const KEY = 'prosim_autosave_v2';
  const sel = new Set(); let selWire = -1, clip = null, box = null, group = null, dragSnap = null, armed = false, lastSaved = '', saveTm = null;
  const redoStack = []; const pointers = new Map(); let pinch = null;
  const snap = () => JSON.stringify({ components, wires, probes, nextId });
  const $ = id => document.getElementById(id);
  const ids = () => sel.size ? [...sel] : (selected ? [selected.id] : []);
  const clone = o => JSON.parse(JSON.stringify(o));
  const rerun = () => { if (typeof simData !== 'undefined' && simData && components.length) runSim(true); };

  /* ---------- Undo / Redo ---------- */
  const _saveUndo = window.saveUndo; window.saveUndo = function () { redoStack.length = 0; _saveUndo(); };
  const _undo = window.undo; window.undo = function () { if (!history.length) return; redoStack.push(snap()); _undo(); sel.clear(); selWire = -1; rerun(); };
  window.redo = function () {
    if (!redoStack.length) { setStatus('لا يوجد ما يمكن إعادته'); return; }
    history.push(snap()); if (history.length > 25) history.shift();
    const s = JSON.parse(redoStack.pop()); components = s.components; wires = s.wires; probes = s.probes; nextId = s.nextId;
    deselectAll(); sel.clear(); selWire = -1; draw(); rerun();
  };

  /* ---------- اختيار ---------- */
  const _sc = window.selectComponent; window.selectComponent = function (c) { if (!sel.has(c.id) || sel.size < 2) { sel.clear(); sel.add(c.id); } selWire = -1; _sc(c); };
  const _da = window.deselectAll; window.deselectAll = function () { sel.clear(); selWire = -1; _da(); };
  function segs(w) {
    if (typeof window.getWirePoints === 'function') return window.getWirePoints(w);
    const c1 = components.find(c => c.id === w.from.compId), c2 = components.find(c => c.id === w.to.compId); if (!c1 || !c2) return null;
    const p1 = getPins(c1)[w.from.pinIdx], p2 = getPins(c2)[w.to.pinIdx]; if (!p1 || !p2) return null; return [p1, { x: p2.x, y: p1.y }, p2];
  }
  function dseg(p, a, b) { const dx = b.x - a.x, dy = b.y - a.y, L = dx * dx + dy * dy; let t = L ? ((p.x - a.x) * dx + (p.y - a.y) * dy) / L : 0; t = Math.max(0, Math.min(1, t)); return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy)); }
  function hitWire(w) { const th = 7 / view.scale; for (let i = wires.length - 1; i >= 0; i--) { const s = segs(wires[i]); if (!s) continue; for (let j = 0; j < s.length - 1; j++) { if (dseg(w, s[j], s[j + 1]) < th) return i; } } return -1; }

  /* ---------- رسم التحديد ---------- */
  const _draw = window.draw;
  window.draw = function () {
    _draw();
    try {
      const _dprE = window.__dpr || 1; ctx.save(); ctx.setTransform(_dprE, 0, 0, _dprE, 0, 0); ctx.translate(view.x, view.y); ctx.scale(view.scale, view.scale); ctx.lineWidth = 1.6; ctx.setLineDash([6, 4]);
      if (sel.size > 1) { ctx.strokeStyle = '#38bdf8'; sel.forEach(id => { const c = components.find(x => x.id === id); if (c) ctx.strokeRect(c.x - 36, c.y - 34, 72, 68); }); }
      if (selWire >= 0 && wires[selWire]) { const s = segs(wires[selWire]); if (s) { ctx.setLineDash([]); ctx.strokeStyle = '#d946ef'; ctx.lineWidth = 4; ctx.beginPath(); s.forEach((pt, idx) => idx === 0 ? ctx.moveTo(pt.x, pt.y) : ctx.lineTo(pt.x, pt.y)); ctx.stroke(); } }
      if (box) { ctx.setLineDash([4, 3]); ctx.strokeStyle = '#38bdf8'; ctx.fillStyle = 'rgba(56,189,248,.12)'; const x = Math.min(box.x0, box.x1), y = Math.min(box.y0, box.y1), w = Math.abs(box.x1 - box.x0), h = Math.abs(box.y1 - box.y0); ctx.fillRect(x, y, w, h); ctx.strokeRect(x, y, w, h); }
      ctx.restore();
    } catch (e) { /* لا نكسر الرسم */ }
    scheduleSave();
  };

  /* ---------- الماوس/اللمس (capture قبل المعالجات الأصلية) ---------- */
  const W = e => { const r = canvas.getBoundingClientRect(); const sx = e.clientX - r.left, sy = e.clientY - r.top; return { sx, sy, w: screenToWorld(sx, sy) }; };
  canvas.addEventListener('pointerdown', e => {
    const P = W(e); pointers.set(e.pointerId, P);
    if (pointers.size === 2) { const [a, b] = [...pointers.values()]; pinch = { d0: Math.hypot(a.sx - b.sx, a.sy - b.sy) || 1, s0: view.scale, w0: screenToWorld((a.sx + b.sx) / 2, (a.sy + b.sy) / 2) }; dragging = null; panning = false; box = null; group = null; e.stopImmediatePropagation(); return; }
    if (tool !== 'select') return;
    const comp = findCompNear(P.w.x, P.w.y), multi = e.shiftKey || e.ctrlKey || e.metaKey;
    if (multi) {
      e.stopImmediatePropagation();
      if (comp) { if (sel.has(comp.id)) sel.delete(comp.id); else sel.add(comp.id); selWire = -1; }
      else { box = { x0: P.w.x, y0: P.w.y, x1: P.w.x, y1: P.w.y }; canvas.setPointerCapture(e.pointerId); }
      draw(); return;
    }
    if (comp && sel.size > 1 && sel.has(comp.id)) {
      e.stopImmediatePropagation(); dragSnap = snap(); group = { s: P.w, orig: new Map([...sel].map(id => { const c = components.find(x => x.id === id); return [id, { x: c.x, y: c.y }]; })), moved: false };
      canvas.setPointerCapture(e.pointerId); return;
    }
    if (!comp) { const wi = hitWire(P.w); if (wi >= 0) { e.stopImmediatePropagation(); _da(); sel.clear(); selWire = wi; setStatus('سلك محدد — اضغط Delete لحذفه'); draw(); return; } }
    else dragSnap = snap();     // سحب قطعة واحدة: لقطة للتراجع عند أول حركة
  }, true);
  canvas.addEventListener('pointermove', e => {
    const P = W(e); if (pointers.has(e.pointerId)) pointers.set(e.pointerId, P);
    if (pinch && pointers.size >= 2) { const [a, b] = [...pointers.values()]; const s = Math.max(0.2, Math.min(4, pinch.s0 * (Math.hypot(a.sx - b.sx, a.sy - b.sy) || 1) / pinch.d0)); const mx = (a.sx + b.sx) / 2, my = (a.sy + b.sy) / 2; view.scale = s; view.x = mx - pinch.w0.x * s; view.y = my - pinch.w0.y * s; draw(); e.stopImmediatePropagation(); return; }
    if (box) { box.x1 = P.w.x; box.y1 = P.w.y; draw(); e.stopImmediatePropagation(); return; }
    if (group) {
      const dx = Math.round((P.w.x - group.s.x) / 20) * 20, dy = Math.round((P.w.y - group.s.y) / 20) * 20;
      if (!group.moved && (dx || dy)) { history.push(dragSnap); if (history.length > 25) history.shift(); redoStack.length = 0; group.moved = true; }
      group.orig.forEach((o, id) => { const c = components.find(x => x.id === id); if (c) { c.x = o.x + dx; c.y = o.y + dy; } }); draw(); e.stopImmediatePropagation(); return;
    }
    if (dragging && dragSnap) { history.push(dragSnap); if (history.length > 25) history.shift(); redoStack.length = 0; dragSnap = null; }
  }, true);
  const up = e => {
    pointers.delete(e.pointerId); if (pointers.size < 2) pinch = null;
    if (box) { const x0 = Math.min(box.x0, box.x1), x1 = Math.max(box.x0, box.x1), y0 = Math.min(box.y0, box.y1), y1 = Math.max(box.y0, box.y1);
      components.forEach(c => { if (c.x >= x0 && c.x <= x1 && c.y >= y0 && c.y <= y1) sel.add(c.id); }); box = null; if (sel.size) setStatus(`تم تحديد ${sel.size} عنصر — Delete حذف • Ctrl+C نسخ • اسحب لتحريك المجموعة`); draw(); e.stopImmediatePropagation(); return; }
    if (group) { group = null; rerun(); e.stopImmediatePropagation(); return; }
    dragSnap = null;
  };
  canvas.addEventListener('pointerup', up, true); canvas.addEventListener('pointercancel', up, true);
  canvas.addEventListener('wheel', e => { e.preventDefault(); const P = W(e); const s = Math.max(0.2, Math.min(4, view.scale * Math.exp(-e.deltaY * 0.0015))); view.scale = s; view.x = P.sx - P.w.x * s; view.y = P.sy - P.w.y * s; draw(); }, { passive: false });

  /* ---------- عمليات التحرير ---------- */
  function del() {
    if (selWire >= 0) { saveUndo(); wires.splice(selWire, 1); selWire = -1; draw(); rerun(); setStatus('تم حذف السلك'); return; }
    const d = ids(); if (!d.length) return; saveUndo();
    components = components.filter(c => !d.includes(c.id)); wires = wires.filter(w => !d.includes(w.from.compId) && !d.includes(w.to.compId)); probes = probes.filter(p => !d.includes(p.compId));
    sel.clear(); _da(); draw(); rerun(); setStatus(`تم حذف ${d.length} عنصر`);
  }
  window.deleteSelected = del;
  window.rotateSelected = function () { const d = ids(); if (!d.length) return; saveUndo(); components.forEach(c => { if (d.includes(c.id)) c.rot = ((c.rot || 0) + 90) % 360; }); draw(); rerun(); };
  function copy() { const d = ids(); if (!d.length) return; clip = { cs: components.filter(c => d.includes(c.id)).map(clone), ws: wires.filter(w => d.includes(w.from.compId) && d.includes(w.to.compId)).map(clone) }; setStatus(`تم نسخ ${d.length} عنصر — Ctrl+V للصق`); }
  function paste(off) {
    if (!clip) return; saveUndo(); const map = {}; off = off || 40;
    const nc = clip.cs.map(c => { const n = clone(c); map[c.id] = nextId; n.id = nextId++; n.x += off; n.y += off; return n; });
    components.push(...nc); clip.ws.forEach(w => wires.push({ from: { compId: map[w.from.compId], pinIdx: w.from.pinIdx }, to: { compId: map[w.to.compId], pinIdx: w.to.pinIdx } }));
    clip.cs.forEach(c => { c.x += off; c.y += off; }); sel.clear(); nc.forEach(c => sel.add(c.id)); selected = nc[nc.length - 1]; selWire = -1; draw(); rerun();
  }
  function nudge(dx, dy) { const d = ids(); if (!d.length) return; saveUndo(); components.forEach(c => { if (d.includes(c.id)) { c.x += dx; c.y += dy; } }); draw(); }

  /* ---------- حفظ / فتح ---------- */
  function download(name, blob) { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500); }
  window.saveProject = function () {
    const d = { format: 'prosim-project', version: 2, savedAt: new Date().toISOString(), components, wires, probes, nextId, tStop: tStopVal, view, viewMode };
    download('prosim_circuit.json', new Blob([JSON.stringify(d, null, 1)], { type: 'application/json' })); lastSaved = snap(); setStatus('💾 تم حفظ الدائرة (prosim_circuit.json)');
  };
  window.loadProjectText = function (text, name, opts) {
    let d; try { d = JSON.parse(text); } catch (e) { setStatus('❌ الملف ليس JSON صالحاً', true); return false; }
    if (!d || !Array.isArray(d.components) || !Array.isArray(d.wires)) { setStatus('❌ الملف ليس مشروع ProSim صالح', true); return false; }
    const comps = d.components.filter(c => c && typeof c.id === 'number' && typeof c.type === 'string' && isFinite(c.x) && isFinite(c.y));
    const idset = new Set(comps.map(c => c.id)); const ws = d.wires.filter(w => w && w.from && w.to && idset.has(w.from.compId) && idset.has(w.to.compId));
    saveUndo(); components = comps; wires = ws; probes = (d.probes || []).filter(p => idset.has(p.compId)); nextId = Math.max(d.nextId || 1, ...comps.map(c => c.id + 1), 1);
    if (d.tStop > 0) tStopVal = d.tStop; simData = null; nodeVoltagesLast = {}; window.__dtHint = undefined; deselectAll(); fitCircuit();
    const dropped = (d.components.length - comps.length) + (d.wires.length - ws.length); lastSaved = snap();
    setStatus(`📂 تم فتح ${name || 'المشروع'}: ${comps.length} قطعة، ${ws.length} سلك` + (dropped ? ` (تم تجاهل ${dropped} عنصر تالف)` : ''), false);
    if (!(opts && opts.noRun) && comps.length && comps.some(c => c.type === 'GND')) runSim(true); return true;
  };
  window.openProject = function () { const i = document.createElement('input'); i.type = 'file'; i.accept = '.json,.prosim,application/json'; i.onchange = () => { const f = i.files[0]; if (f) f.text().then(t => loadProjectText(t, f.name)); }; i.click(); };
  window.newProject = function () { if (components.length && !confirm('مسح الدائرة الحالية وبدء مشروع جديد؟ (يمكنك التراجع بـ Ctrl+Z)')) return; clearAll(); };
  canvas.addEventListener('dragover', e => e.preventDefault());
  canvas.addEventListener('drop', e => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) f.text().then(t => loadProjectText(t, f.name)); });

  /* ---------- تصدير ---------- */
  window.exportPNG = function () {
    const o = document.createElement('canvas'); o.width = canvas.width; o.height = canvas.height; const g = o.getContext('2d');
    g.fillStyle = (window.ISIS_ON && viewMode === 'schematic') ? '#ffffe8' : '#060b16'; g.fillRect(0, 0, o.width, o.height); g.drawImage(canvas, 0, 0);
    o.toBlob(b => { download('prosim_schematic.png', b); setStatus('🖼 تم تصدير الصورة'); });
  };
  async function fetchSpice() {
    const net = buildNetlist(); const r = await fetch('/api/export_spice', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ components: net.components, t_stop: tStopVal }) });
    const d = await r.json(); if (d.status !== 'success') throw new Error(d.message || 'فشل'); return d.netlist;
  }
  window.exportSpice = async function () { try { const t = await fetchSpice(); download('prosim_circuit.cir', new Blob([t], { type: 'text/plain' })); setStatus('⬇ تم تصدير prosim_circuit.cir (ngspice / LTspice / PSpice)'); } catch (e) { setStatus('❌ ' + e.message, true); } };
  const _or = window.openReport; window.openReport = function () {
    _or(); const ta = document.querySelector('#reportBody textarea'); if (!ta) return; ta.value = 'جاري توليد SPICE…';
    fetchSpice().then(t => { ta.value = t; ta.rows = 12; if (!document.getElementById('dlCir')) { const b = document.createElement('button'); b.id = 'dlCir'; b.className = 'btn'; b.style.marginTop = '6px'; b.textContent = '⬇ تحميل .cir'; b.onclick = exportSpice; ta.parentNode.appendChild(b); } }).catch(e => { ta.value = '* ' + e.message; });
  };

  /* ---------- حفظ تلقائي + استعادة ---------- */
  function scheduleSave() { if (!armed || window.__ultraAnimFrame) return; clearTimeout(saveTm); saveTm = setTimeout(() => { try { const s = snap(); if (s !== localStorage.getItem(KEY + '_s')) { localStorage.setItem(KEY + '_s', s); localStorage.setItem(KEY, JSON.stringify({ t: Date.now(), tStop: tStopVal, s })); } } catch (e) { } }, 700); }
  window.addEventListener('load', () => setTimeout(() => {
    let a = null; try { a = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) { }
    let n = 0; try { n = a ? JSON.parse(a.s).components.length : 0; } catch (e) { }
    if (!a || !n || a.s === snap()) { armed = true; return; }
    const ago = Math.max(1, Math.round((Date.now() - a.t) / 60000)); const bar = document.createElement('div');
    bar.style.cssText = 'position:fixed;z-index:9500;top:56px;left:50%;transform:translateX(-50%);max-width:calc(100vw - 20px);width:max-content;background:#0f172a;color:#e2e8f0;border:1px solid #38bdf8;border-radius:10px;padding:8px 12px;font:13px system-ui;display:flex;flex-wrap:wrap;justify-content:center;gap:8px;align-items:center;direction:rtl;box-shadow:0 8px 24px #000a';
    bar.innerHTML = `<span>فيه دائرة محفوظة تلقائيًا (${n} قطعة — منذ ${ago} د)</span><button class="btn" id="rsYes">استعادة</button><button class="btn" id="rsNo">تجاهل</button>`; document.body.appendChild(bar);
    $('rsYes').onclick = () => { const s = JSON.parse(a.s); components = s.components; wires = s.wires; probes = s.probes; nextId = s.nextId; if (a.tStop > 0) tStopVal = a.tStop; simData = null; deselectAll(); fitCircuit(); runSim(true); bar.remove(); armed = true; lastSaved = snap(); };
    $('rsNo').onclick = () => { bar.remove(); armed = true; };
  }, 1500));
  window.addEventListener('beforeunload', e => { if (components.length && lastSaved !== snap() && armed) { e.preventDefault(); e.returnValue = ''; } });

  /* ---------- اختصارات الكيبورد + المساعدة ---------- */
  const HELP = [['Delete / Backspace', 'حذف المحدد (قطعة، مجموعة، أو سلك)'], ['R', 'تدوير'], ['Ctrl+Z / Ctrl+Y', 'تراجع / إعادة'], ['Ctrl+C / Ctrl+V / Ctrl+D', 'نسخ / لصق / تكرار'], ['Ctrl+A', 'تحديد الكل'], ['Shift+نقر', 'إضافة/إزالة من التحديد'], ['Shift+سحب', 'تحديد بمستطيل'],
    ['Ctrl+S / Ctrl+O', 'حفظ / فتح مشروع'], ['Ctrl+E', 'تصدير SPICE (.cir)'], ['Ctrl+P', 'تصدير صورة PNG'], ['Space / F5 / Ctrl+Enter', 'تشغيل المحاكاة'], ['W / P / S', 'سلك / مجس / تحديد'], ['Esc', 'إلغاء'],
    ['الأسهم', 'تحريك المحدد'], ['+ / − / F', 'تكبير / تصغير / ملاءمة'], ['عجلة الماوس / قرص اللمس', 'zoom'], ['نقر على سلك', 'تحديد السلك'], ['سحب ملف .json', 'فتح مشروع']];
  window.showHelp = function () {
    let m = $('helpModal'); if (m) { m.remove(); return; } m = document.createElement('div'); m.id = 'helpModal';
    m.style.cssText = 'position:fixed;inset:0;z-index:9600;background:#000a;display:flex;align-items:center;justify-content:center;direction:rtl';
    m.innerHTML = `<div style="background:#0f172a;border:1px solid #334155;border-radius:12px;padding:14px 18px;max-width:560px;max-height:85vh;overflow:auto;color:#e2e8f0;font:13px system-ui"><h3 style="margin:0 0 8px">⌨ اختصارات ProSim</h3><table style="width:100%;border-collapse:collapse">${HELP.map(([k, v]) => `<tr><td style="padding:3px 6px;direction:ltr;text-align:left;color:#38bdf8;font-family:monospace;white-space:nowrap">${k}</td><td style="padding:3px 6px">${v}</td></tr>`).join('')}</table><div style="text-align:center;margin-top:10px"><button class="btn" onclick="document.getElementById('helpModal').remove()">إغلاق</button></div></div>`;
    m.onclick = e => { if (e.target === m) m.remove(); }; document.body.appendChild(m);
  };
  document.addEventListener('keydown', e => {
    const t = e.target, tag = t && t.tagName; if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (t && t.isContentEditable)) return;
    const k = e.key, c = e.ctrlKey || e.metaKey, lk = k.length === 1 ? k.toLowerCase() : k; let h = true;
    if (c && lk === 'z' && !e.shiftKey) undo(); else if (c && (lk === 'y' || (lk === 'z' && e.shiftKey))) redo();
    else if (c && lk === 'c') copy(); else if (c && lk === 'v') paste(); else if (c && lk === 'd') { copy(); paste(); }
    else if (c && lk === 'a') { sel.clear(); components.forEach(x => sel.add(x.id)); selWire = -1; draw(); }
    else if (c && lk === 's') saveProject(); else if (c && lk === 'o') openProject(); else if (c && lk === 'e') exportSpice(); else if (c && lk === 'p') exportPNG();
    else if (c && k === 'Enter') runSim(); else if (k === 'F5' || (k === ' ' && !c)) runSim();
    else if (k === 'Delete' || k === 'Backspace') del(); else if (lk === 'r' && !c) rotateSelected();
    else if (k === 'Escape') { setTool('select'); wireStart = null; _da(); sel.clear(); selWire = -1; const hm = $('helpModal'); if (hm) hm.remove(); draw(); }
    else if (lk === 'w' && !c) setTool('wire'); else if (lk === 'p' && !c) setTool('probe'); else if (lk === 's' && !c) setTool('select');
    else if (k === '+' || k === '=') zoomBy(1.2); else if (k === '-') zoomBy(0.8); else if (lk === 'f' && !c) fitCircuit();
    else if (k === 'ArrowLeft') nudge(-20, 0); else if (k === 'ArrowRight') nudge(20, 0); else if (k === 'ArrowUp') nudge(0, -20); else if (k === 'ArrowDown') nudge(0, 20);
    else if (k === '?' || k === 'F1') showHelp(); else h = false;
    if (h) e.preventDefault();
  });

  /* ---------- أخطاء الاتصال بالسيرفر ---------- */
  const _run = window.runSim; window.runSim = async function () {
    try { return await _run.apply(this, arguments); }
    catch (e) { setStatus('⚠ تعذّر الاتصال بمحرك المحاكاة — تأكد أن السيرفر (app.py) شغّال ثم أعد المحاولة', true); console.error(e); }
  };

  /* ---------- أزرار: قائمة "ملف" + إعادة ---------- */
  function addUI() {
    const ref = $('isisBtn'); if (ref && !$('fileMenuBtn')) {
      const b = document.createElement('button'); b.className = 'btn'; b.id = 'fileMenuBtn'; b.textContent = '📁 ملف'; b.title = 'حفظ / فتح / تصدير';
      const menu = document.createElement('div'); menu.id = 'fileMenu'; menu.style.cssText = 'display:none;position:fixed;z-index:9400;top:50px;background:#0f172a;border:1px solid #334155;border-radius:10px;padding:4px;min-width:210px;box-shadow:0 10px 30px #000a;direction:rtl';
      const items = [['💾 حفظ المشروع (Ctrl+S)', 'saveProject()'], ['📂 فتح مشروع (Ctrl+O)', 'openProject()'], ['🆕 مشروع جديد', 'newProject()'], ['⬇ تصدير SPICE .cir (Ctrl+E)', 'exportSpice()'], ['🖼 تصدير صورة PNG (Ctrl+P)', 'exportPNG()'], ['📷 رسمة بخط اليد → دائرة', 'openSketchImport()'], ['⌨ الاختصارات (?)', 'showHelp()']];
      menu.innerHTML = items.map(([t, f]) => `<button class="btn" style="display:block;width:100%;text-align:right;margin:2px 0" onclick="${f};document.getElementById('fileMenu').style.display='none'">${t}</button>`).join('');
      document.body.appendChild(menu);
      b.onclick = ev => { ev.stopPropagation(); const r = b.getBoundingClientRect(); menu.style.left = Math.max(4, Math.min(innerWidth - 220, r.left)) + 'px'; menu.style.display = menu.style.display === 'none' ? 'block' : 'none'; };
      document.addEventListener('click', () => { menu.style.display = 'none'; });
      ref.parentNode.insertBefore(b, ref);
    }
    const ub = [...document.querySelectorAll('.bottom-bar .btn')].find(x => (x.getAttribute('onclick') || '').includes('undo()'));
    if (ub && !$('redoBtn')) { const r = document.createElement('button'); r.className = 'btn'; r.id = 'redoBtn'; r.textContent = '↪ إعادة'; r.onclick = () => redo(); ub.parentNode.insertBefore(r, ub.nextSibling); }
  }
  window.addEventListener('load', () => setTimeout(addUI, 120));
  window.ProEditor = { sel: () => [...sel], snap };
})();
