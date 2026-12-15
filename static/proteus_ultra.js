/* ============================================================================
   ProSim Proteus Ultra — طبقة واجهة وتفاعل Proteus ISIS الحيّة
   • شريط DEVICES جانبي (زر P السريع + قائمة القطع المستخدمة + وصول سريع للمحركات وأجهزة القياس)
   • تبديل المحرك (ProSim BDF2 ⇄ ngspice SPICE3) + نافذة مقارنة الدقة مع SPICE
   • مُشخّص الأعطال الذكي (ERC) مع تمييز القطع العاطلة على اللوحة + فاتورة القطع (BOM + CSV)
   • أنيميشن تدفق التيار + مربعات الحالة المنطقية (HIGH/LOW) + توهج LED وتحذير الاحتراق + دوران الموتور
   • مجس فوري بالمرور (V_now / V_DC / V_RMS / V_pp) + تسمية قياسية (R1, C1, Q1, U1) + شريط إحداثيات
   • سلايدر تعديل لحظي للقيم (R/C/L/SCR/TRIAC) داخل خصائص العنصر
   ============================================================================ */
(function () {
  'use strict';

  const $ = id => document.getElementById(id);
  const el = (tag, css, text) => {
    const e = document.createElement(tag);
    if (css) e.style.cssText = css;
    if (text != null) e.textContent = text;
    return e;
  };

  /* ---------------- الحالة العامة ---------------- */
  const _savedEng = localStorage.getItem('prosim_engine'); window.__prosimEngine = (!_savedEng || _savedEng === 'prosim') ? 'auto' : _savedEng;
  window.__prosimAnim = localStorage.getItem('prosim_anim') !== '0';
  window.__faultIds = new Set();
  window.__designators = {};
  let ngspiceInfo = { available: false, version: null, install_hint: {} };
  let animPhase = 0;
  let motorAngles = {};
  let lastFrameTs = 0;
  let rafId = 0;
  let hoverInfo = null;
  let lastCoord = { x: 0, y: 0 };
  let devicePalette = [];

  const REF_PREFIX = {
    R: 'R', POT: 'RV', POT3: 'RV', LDR: 'LDR', NTC: 'TH', FUSE: 'F',
    C: 'C', CELEC: 'C', L: 'L', TRF: 'T',
    D: 'D', Z: 'DZ', LED: 'LED', BRIDGE: 'BR', DIAC: 'D',
    Q: 'Q', M: 'M', SCR: 'SCR', TRIAC: 'TR', UJT: 'Q',
    V: 'V', VCC: 'VCC', I: 'I', GND: 'GND',
    SW: 'SW', SW_SPDT: 'SW', PUSH_BTN: 'BTN', RELAY: 'K', RELAY_SPDT: 'K',
    OP: 'U', COMPARATOR: 'U', NE555: 'U', NE555_8: 'U', REG: 'U',
    OPTO: 'U', OPTOTRIAC: 'U', MCU: 'U', PID: 'U',
    AND: 'U', OR: 'U', NAND: 'U', NOR: 'U', XOR: 'U', XNOR: 'U', NOT: 'U', BUF: 'U',
    SCHMITT: 'U', DFF: 'U', JKFF: 'U', COUNTER4: 'U',
    MOTOR: 'M', LM35: 'S', HCSR04: 'S', LCD16: 'LCD', BCD7: 'DISP',
    AMMETER: 'AM', VMETER: 'VM', WATTMETER: 'WM', OSC: 'OSC', LOGIC_TOGGLE: 'IN',
    GATE_FIRING: 'DRV'
  };

  function computeDesignators() {
    const cnt = {};
    const map = {};
    if (typeof components === 'undefined') return map;
    for (const c of components) {
      if (c.type === 'GND') continue;
      const p = REF_PREFIX[c.type] || 'U';
      cnt[p] = (cnt[p] || 0) + 1;
      map[c.id] = p + cnt[p];
    }
    window.__designators = map;
    return map;
  }

  /* ---------------- حقن اختيار المحرك في /simulate بشفافية تامة ---------------- */
  const _origFetch = window.fetch;
  window.fetch = function (input, init) {
    try {
      const url = typeof input === 'string' ? input : (input && input.url) || '';
      if (url.endsWith('/simulate') && init && typeof init.body === 'string' && init.body.startsWith('{')) {
        const obj = JSON.parse(init.body);
        if (!obj.engine) obj.engine = window.__prosimEngine || 'auto';
        init = Object.assign({}, init, { body: JSON.stringify(obj) });
      }
    } catch (_) { /* keep original request */ }
    return _origFetch.call(this, input, init);
  };

  /* ---------------- تنسيقات CSS للوحة Proteus Ultra ---------------- */
  function injectStyles() {
    if ($('proteusUltraStyle')) return;
    const st = document.createElement('style');
    st.id = 'proteusUltraStyle';
    st.textContent = `
      #isisDevicesPanel {
        position: fixed; top: 54px; right: 8px; bottom: 62px; width: 215px;
        background: rgba(15, 23, 42, 0.96); border: 1px solid #334155; border-radius: 12px;
        z-index: 30; display: flex; flex-direction: column; overflow: hidden;
        box-shadow: 0 12px 30px rgba(0,0,0,0.55); direction: rtl; font-size: 12px;
        transition: transform 0.18s ease, opacity 0.18s ease;
      }
      #isisDevicesPanel.collapsed { transform: translateX(240px); opacity: 0; pointer-events: none; }
      #isisDevicesPanel .dev-head {
        padding: 8px 10px; background: #0b1120; border-bottom: 1px solid #1e293b;
        display: flex; align-items: center; justify-content: space-between; gap: 6px;
      }
      #isisDevicesPanel .dev-head strong { color: #38bdf8; font-size: 12px; }
      #isisDevicesPanel .dev-pick-row { padding: 6px 8px; display: flex; gap: 5px; border-bottom: 1px solid #1e293b; }
      #isisDevicesPanel .dev-list { flex: 1; overflow-y: auto; padding: 6px; display: flex; flex-direction: column; gap: 4px; }
      #isisDevicesPanel .dev-sec { font-size: 10px; color: #94a3b8; font-weight: 700; margin: 6px 2px 2px; border-bottom: 1px solid #1e293b; padding-bottom: 2px; }
      #isisDevicesPanel .dev-row {
        display: flex; align-items: center; justify-content: space-between; gap: 4px;
        padding: 5px 7px; border-radius: 7px; background: #1e293b; color: #e2e8f0;
        border: 1px solid #334155; cursor: pointer; font-size: 11px; text-align: right;
      }
      #isisDevicesPanel .dev-row:hover { background: #0284c7; border-color: #38bdf8; color: #fff; }
      #isisDevicesPanel .dev-tag { font-size: 9px; font-family: monospace; color: #38bdf8; background: #0b1120; padding: 1px 4px; border-radius: 4px; }
      #isisDevicesPanel .dev-row:hover .dev-tag { color: #fff; background: rgba(0,0,0,0.25); }
      #ultraCoordBar {
        position: fixed; left: 10px; bottom: 60px; z-index: 15; pointer-events: none;
        background: rgba(15, 23, 42, 0.88); color: #94a3b8; border: 1px solid #1e293b;
        border-radius: 8px; padding: 3px 8px; font: 11px ui-monospace, monospace; direction: ltr;
      }
      #ultraHoverTip {
        position: fixed; z-index: 9300; pointer-events: none; display: none;
        background: rgba(6, 10, 20, 0.96); color: #f8fafc; border: 1px solid #38bdf8;
        border-radius: 8px; padding: 6px 9px; font: 11px ui-monospace, monospace;
        box-shadow: 0 8px 24px rgba(0,0,0,0.65); direction: ltr; white-space: nowrap;
      }
      .ultra-modal-bg {
        position: fixed; inset: 0; z-index: 9650; background: rgba(2, 6, 23, 0.88);
        display: none; align-items: center; justify-content: center; padding: 10px; direction: rtl;
      }
      .ultra-modal-card {
        background: #0f172a; color: #e2e8f0; border: 1px solid #334155; border-radius: 14px;
        width: min(860px, 96vw); max-height: 90vh; display: flex; flex-direction: column; overflow: hidden;
        box-shadow: 0 24px 60px rgba(0,0,0,0.75);
      }
      .ultra-modal-head {
        padding: 10px 14px; background: #0b1120; border-bottom: 1px solid #1e293b;
        display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;
      }
      .ultra-modal-body { padding: 12px 14px; overflow-y: auto; flex: 1; font-size: 13px; }
      .doc-card {
        border-radius: 10px; padding: 9px 11px; margin-bottom: 8px; border: 1px solid #334155;
        background: #111827;
      }
      .doc-card.error { border-right: 4px solid #ef4444; background: rgba(127, 29, 29, 0.18); }
      .doc-card.warn { border-right: 4px solid #f59e0b; background: rgba(120, 53, 15, 0.18); }
      .doc-card.info { border-right: 4px solid #38bdf8; }
      .ultra-tabs { display: flex; gap: 6px; margin-bottom: 10px; border-bottom: 1px solid #1e293b; padding-bottom: 8px; flex-wrap: wrap; }
      @media (max-width: 760px) {
        #isisDevicesPanel { width: 195px; top: 52px; bottom: 58px; }
        #ultraCoordBar { display: none; }
      }
    `;
    document.head.appendChild(st);
  }

  /* ---------------- قائمة DEVICES الجانبية (طراز Proteus ISIS) ---------------- */
  const QUICK_MOTORS = [
    { type: 'MOTOR', part: 'MOTOR-DC-12V', label: 'DC Motor 12V', load: 0 },
    { type: 'MOTOR', part: 'MOTOR-BLDC-24V', label: 'BLDC 24V', load: 0 },
    { type: 'MOTOR', part: 'MOTOR-STEPPER-BIPOLAR-NEMA17', label: 'Stepper NEMA17', load: 0 },
    { type: 'MOTOR', part: 'MOTOR-SERVO-SG90', label: 'Servo SG90', load: 0 },
    { type: 'MOTOR', part: 'MOTOR-INDUCTION-3PH-380V', label: '3-Ph Induction', load: 0 },
    { type: 'MOTOR', part: 'MOTOR-UNIVERSAL-220V', label: 'Universal 220V', load: 0 }
  ];
  const QUICK_INST = [
    { type: 'OSC', part: 'OSCILLOSCOPE', label: 'Oscilloscope 4Ch' },
    { type: 'VMETER', part: 'VOLTMETER', label: 'Voltmeter RMS' },
    { type: 'AMMETER', part: 'AMMETER', label: 'Ammeter RMS' },
    { type: 'WATTMETER', part: 'WATTMETER', label: 'Wattmeter P/PF' },
    { type: 'LOGIC_TOGGLE', part: 'LOGICSTATE', label: 'LOGICSTATE 0/1', closed: false },
    { type: 'LED', part: 'LED-RED', label: 'LED Red', vf: 1.85 }
  ];

  function recordDeviceInPalette(item) {
    if (!item || !item.type || item.type === 'GND') return;
    const key = (item.type + ':' + (item.part || item.type)).toUpperCase();
    const exists = devicePalette.findIndex(x => x._k === key);
    const entry = Object.assign({}, item, { _k: key });
    if (exists >= 0) devicePalette.splice(exists, 1);
    devicePalette.unshift(entry);
    if (devicePalette.length > 18) devicePalette.pop();
    renderDevicesPanel();
  }

  function renderDevicesPanel() {
    const list = $('isisDevList');
    if (!list) return;
    // نضيف القطع الموجودة حالياً على البوردة تلقائياً لقائمة DEVICES
    const seen = new Set(devicePalette.map(x => x._k));
    if (typeof components !== 'undefined') {
      for (const c of components) {
        if (c.type === 'GND') continue;
        const k = (c.type + ':' + (c.part || c.type)).toUpperCase();
        if (!seen.has(k)) {
          seen.add(k);
          devicePalette.push({
            _k: k, type: c.type, part: c.part || c.type,
            val: c.val, dc: c.dc, amp: c.amp, freq: c.freq, wave: c.wave,
            pol: c.pol, pct: c.pct, alpha: c.alpha, vf: c.vf, load: c.load
          });
        }
      }
    }

    let html = '';
    if (devicePalette.length) {
      html += '<div class="dev-sec">📌 DEVICES (القطع النشطة)</div>';
      devicePalette.forEach((it, idx) => {
        html += `<button class="dev-row" data-dev-idx="${idx}" title="اضغط لإضافة نسخة على اللوحة">
          <span>${String(it.part || it.type).slice(0, 18)}</span>
          <span class="dev-tag">${it.type}</span>
        </button>`;
      });
    }
    html += '<div class="dev-sec">⚙️ محركات Proteus</div>';
    QUICK_MOTORS.forEach((m, idx) => {
      html += `<button class="dev-row" data-qmotor="${idx}">
        <span>${m.label}</span><span class="dev-tag">MOTOR</span>
      </button>`;
    });
    html += '<div class="dev-sec">📟 أجهزة القياس والمنطق</div>';
    QUICK_INST.forEach((inst, idx) => {
      html += `<button class="dev-row" data-qinst="${idx}">
        <span>${inst.label}</span><span class="dev-tag">${inst.type}</span>
      </button>`;
    });
    list.innerHTML = html;
  }

  function buildDevicesPanel() {
    if ($('isisDevicesPanel')) return;
    const panel = document.createElement('div');
    panel.id = 'isisDevicesPanel';
    // مطوي تلقائياً على الشاشات الصغيرة، مفتوح على الديسكتوب
    if (window.innerWidth < 920) panel.classList.add('collapsed');
    panel.innerHTML = `
      <div class="dev-head">
        <strong>🧰 DEVICES (ISIS)</strong>
        <button class="btn" style="padding:2px 6px;font-size:11px" id="isisDevClose" title="إخفاء القائمة">✕</button>
      </div>
      <div class="dev-pick-row">
        <button class="btn btn-lib" style="flex:1;justify-content:center" id="isisPickBtn" title="فتح مكتبة Proteus (45,000+ قطعة)"><b>P</b> &nbsp;Pick Devices</button>
      </div>
      <div class="dev-list" id="isisDevList"></div>
    `;
    document.body.appendChild(panel);
    $('isisDevClose').onclick = () => panel.classList.add('collapsed');
    $('isisPickBtn').onclick = () => { if (typeof openLibrary === 'function') openLibrary(); };
    $('isisDevList').addEventListener('click', e => {
      const btn = e.target.closest('button');
      if (!btn || typeof addComponentFromLib !== 'function') return;
      if (btn.dataset.devIdx !== undefined) {
        const it = devicePalette[+btn.dataset.devIdx];
        if (it) addComponentFromLib(Object.assign({}, it));
      } else if (btn.dataset.qmotor !== undefined) {
        addComponentFromLib(Object.assign({}, QUICK_MOTORS[+btn.dataset.qmotor]));
      } else if (btn.dataset.qinst !== undefined) {
        addComponentFromLib(Object.assign({}, QUICK_INST[+btn.dataset.qinst]));
      }
      if (window.innerWidth < 820) panel.classList.add('collapsed');
    });
    renderDevicesPanel();
  }

  window.toggleDevicesPanel = function () {
    buildDevicesPanel();
    const p = $('isisDevicesPanel');
    p.classList.toggle('collapsed');
    if (!p.classList.contains('collapsed')) renderDevicesPanel();
  };

  /* ---------------- أزرار الشريط العلوي (المحرك + المقارنة + الفحص + الحي + DEVICES) ---------------- */
  function updateEngineButton() {
    const b = $('engineToggleBtn');
    if (!b) return;
    const eng = window.__prosimEngine || 'auto';
    if (eng === 'auto') {
      b.textContent = ngspiceInfo.available ? '🤖 تلقائي (SPICE3+)' : '🤖 تلقائي (الكل)';
      b.classList.add('active');
      b.title = 'الوضع الذكي التلقائي: يختار أفضل محرك (BDF2 / Trapezoidal) + فحص ERC تلقائي + تحقق ngspice SPICE3 تلقائياً';
    } else if (eng === 'ngspice') {
      b.textContent = '🔬 ngspice';
      b.classList.add('active');
      b.title = 'المحرك النشط: ngspice SPICE3 مباشر ' + (ngspiceInfo.available ? '(v' + (ngspiceInfo.version || '') + ')' : '(غير مثبّت)');
    } else if (eng === 'prosim_trap') {
      b.textContent = '📐 Trap';
      b.classList.remove('active');
      b.title = 'المحرك النشط: PROSPICE Trapezoidal';
    } else {
      b.textContent = '⚡ BDF2';
      b.classList.remove('active');
      b.title = 'المحرك النشط: PROSPICE BDF2';
    }
    updateCoordBar();
  }

  async function refreshEngineStatus() {
    try {
      const r = await _origFetch('/api/engine_status');
      const d = await r.json();
      if (d && d.ngspice) ngspiceInfo = d.ngspice;
    } catch (_) {}
    updateEngineButton();
  }

  window.toggleSimEngine = function () {
    const order = ['auto', 'ngspice', 'prosim_bdf2', 'prosim_trap'];
    const cur = order.includes(window.__prosimEngine) ? window.__prosimEngine : 'auto';
    window.__prosimEngine = order[(order.indexOf(cur) + 1) % order.length];
    localStorage.setItem('prosim_engine', window.__prosimEngine);
    updateEngineButton();
    const labels = {
      auto: '🤖 الوضع الذكي التلقائي: كل المحركات تعمل تلقائياً (PROSPICE + ERC + ngspice SPICE3)',
      ngspice: ngspiceInfo.available ? '🔬 تم التبديل إلى محرك ngspice SPICE3 المباشر' : 'ℹ ngspice غير مثبّت — سيعمل ProSim تلقائياً',
      prosim_bdf2: '⚡ محرك PROSPICE BDF2 (اللاخطي والقوى)',
      prosim_trap: '📐 محرك PROSPICE Trapezoidal (الخطي والرنين)'
    };
    if (typeof setStatus === 'function') setStatus(labels[window.__prosimEngine] || '');
    if (typeof components !== 'undefined' && components.length && components.some(c => c.type === 'GND') && typeof runSim === 'function') {
      runSim(true);
    }
  };

  window.toggleLiveAnim = function () {
    window.__prosimAnim = !window.__prosimAnim;
    localStorage.setItem('prosim_anim', window.__prosimAnim ? '1' : '0');
    const b = $('liveAnimBtn');
    if (b) b.classList.toggle('active', window.__prosimAnim);
    if (typeof draw === 'function') draw();
  };

  function addTopbarControls() {
    const actions = document.querySelector('.top-actions');
    if (!actions || $('doctorBtn')) return;
    const ref = $('isisBtn') || actions.lastElementChild;
    const mk = (id, txt, fn, title, cls) => {
      const b = document.createElement('button');
      b.id = id; b.className = 'btn' + (cls ? ' ' + cls : '');
      b.textContent = txt; b.title = title; b.onclick = fn;
      return b;
    };

    const devBtn = mk('devToggleBtn', '🧰 القطع', () => window.toggleDevicesPanel(), 'إظهار/إخفاء شريط DEVICES الجانبي مثل Proteus ISIS');
    const docBtn = mk('doctorBtn', '🩺 فحص + BOM', () => window.openCircuitDoctor(), 'فحص الأخطاء الكهربية (ERC) وحساب مقاومات الحماية وفاتورة القطع (BOM)');
    docBtn.style.background = '#0f766e'; docBtn.style.borderColor = '#14b8a6';
    const engBtn = mk('engineToggleBtn', '⚡ BDF2', () => window.toggleSimEngine(), 'تبديل محرك المحاكاة بين ProSim BDF2 و ngspice SPICE3');
    const cmpBtn = mk('spiceCompareBtn', '⚖️ مقارنة SPICE', () => window.openSpiceCompare(), 'مقارنة دقة الدائرة الحالية بين ProSim و ngspice SPICE3');
    const animBtn = mk('liveAnimBtn', '✨ حي', () => window.toggleLiveAnim(), 'تفعيل/إيقاف أنيميشن تدفق التيار وحالة المنطق وتوهج LED');
    animBtn.classList.toggle('active', window.__prosimAnim);

    actions.insertBefore(devBtn, ref);
    actions.insertBefore(docBtn, ref);
    actions.insertBefore(engBtn, ref);
    actions.insertBefore(cmpBtn, ref);
    actions.insertBefore(animBtn, ref);

    // تحديث نص زر المكتبة ليعكس الحجم الحقيقي (45k+)
    const libBtn = actions.querySelector('.btn-lib');
    if (libBtn) libBtn.textContent = '📚 المكتبة (45k+)';

    refreshEngineStatus();
  }

  /* ---------------- نافذة مُشخّص الأعطال الذكي (ERC) + فاتورة القطع (BOM) ---------------- */
  function getUltraModal(id) {
    let m = $(id);
    if (m) return m;
    m = document.createElement('div');
    m.id = id;
    m.className = 'ultra-modal-bg';
    m.addEventListener('click', e => { if (e.target === m) m.style.display = 'none'; });
    document.body.appendChild(m);
    return m;
  }

  window.focusComponentById = function (cid) {
    if (typeof components === 'undefined') return;
    const c = components.find(x => x.id === cid);
    if (!c) return;
    const m = $('doctorModal');
    if (m) m.style.display = 'none';
    if (typeof view !== 'undefined' && typeof canvas !== 'undefined') {
      view.x = (canvas._cssW || canvas.clientWidth || canvas.width) / 2 - c.x * view.scale;
      view.y = (canvas._cssH || canvas.clientHeight || canvas.height) / 2 - c.y * view.scale;
    }
    if (typeof selectComponent === 'function') selectComponent(c);
    if (typeof draw === 'function') draw();
  };

  window.openCircuitDoctor = async function (defaultTab) {
    const m = getUltraModal('doctorModal');
    m.innerHTML = `<div class="ultra-modal-card">
      <div class="ultra-modal-head">
        <strong style="color:#38bdf8;font-size:15px">🩺 مُشخّص الأعطال الذكي (ERC) وفاتورة القطع (BOM)</strong>
        <button class="btn btn-danger" onclick="document.getElementById('doctorModal').style.display='none'">✕</button>
      </div>
      <div class="ultra-modal-body" id="doctorBody">⏳ جاري فحص الدائرة وحساب الأحمال الحرارية وفاتورة القطع…</div>
    </div>`;
    m.style.display = 'flex';

    try {
      const net = typeof buildNetlist === 'function' ? buildNetlist() : { num_nodes: 0, components: [] };
      const payload = {
        num_nodes: net.num_nodes,
        components: net.components,
        sim_result: (typeof simData !== 'undefined' && simData && simData.data) ? simData.data : null
      };
      const r = await _origFetch('/api/diagnose', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const d = await r.json();
      if (d.status !== 'success') throw new Error(d.message || 'فشل الفحص');

      window.__faultIds = new Set(d.fault_ids || []);
      if (typeof draw === 'function') draw();

      const scoreCol = d.score >= 90 ? '#4ade80' : (d.score >= 60 ? '#facc15' : '#f87171');
      const healthTxt = d.health === 'healthy' ? 'سليمة وجاهزة للعمل ✓' : (d.health === 'warn' ? 'تعمل مع تحذيرات ⚠' : (d.health === 'empty' ? 'البوردة فارغة' : 'توجد أخطاء تحتاج إصلاح ❌'));

      let ercHtml = `
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;background:#0b1120;border:1px solid #1e293b;border-radius:10px;padding:10px 12px;margin-bottom:10px;">
          <div>
            <div style="font-size:12px;color:#94a3b8">تقييم صحة الدائرة</div>
            <div style="font-size:20px;font-weight:800;color:${scoreCol}">${d.score} / 100 — ${healthTxt}</div>
          </div>
          <div style="font-size:12px;color:#cbd5e1">
            ❌ أخطاء: <b>${(d.counts && d.counts.errors) || 0}</b> &nbsp;|&nbsp;
            ⚠ تحذيرات: <b>${(d.counts && d.counts.warnings) || 0}</b> &nbsp;|&nbsp;
            ⚡ القدرة الكلية: <b>${Number(d.total_power_w || 0).toFixed(3)} W</b>
          </div>
        </div>
      `;

      if (!d.issues || !d.issues.length) {
        ercHtml += `<div class="doc-card info" style="color:#86efac">✅ ممتاز! لم يتم اكتشاف أي أخطاء توصيل أو خطر احتراق أو أطراف عائمة في الدائرة.</div>`;
      } else {
        d.issues.forEach(iss => {
          const ico = iss.level === 'error' ? '❌' : (iss.level === 'warn' ? '⚠' : 'ℹ');
          const fixBox = iss.fix ? `<div style="margin-top:5px;color:#86efac;font-size:12px"><b>💡 الحل المقترح:</b> ${iss.fix}</div>` : '';
          const jumpBtn = iss.comp_id != null ? `<button class="btn" style="margin-top:6px;padding:3px 8px;font-size:11px" onclick="focusComponentById(${iss.comp_id})">🎯 تحديد القطعة على اللوحة</button>` : '';
          ercHtml += `<div class="doc-card ${iss.level}">
            <div style="font-weight:700;color:#f8fafc">${ico} ${iss.title}</div>
            <div style="color:#cbd5e1;margin-top:3px;font-size:12px">${iss.msg}</div>
            ${fixBox}${jumpBtn}
          </div>`;
        });
      }

      const sumRows = (d.bom_summary || []).map(row => `
        <tr>
          <td><b>${row.qty}</b></td>
          <td style="direction:ltr;text-align:left;color:#38bdf8;font-family:monospace">${row.refs}</td>
          <td>${row.part}</td>
          <td>${row.value}</td>
          <td style="direction:ltr;text-align:left">${Number(row.max_power_w || 0).toFixed(3)} W</td>
          <td>${row.rating}</td>
        </tr>
      `).join('');

      const bomHtml = `
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px;">
          <div>إجمالي القطع: <b>${d.total_parts || 0}</b> • القدرة الحرارية الكلية: <b>${Number(d.total_power_w || 0).toFixed(3)} W</b></div>
          <button class="btn btn-run" id="dlBomCsvBtn">⬇ تحميل فاتورة القطع (BOM .csv)</button>
        </div>
        <table>
          <thead><tr><th>الكمية</th><th>الرموز</th><th>القطعة</th><th>القيمة</th><th>أقصى قدرة</th><th>التصنيف المقترح</th></tr></thead>
          <tbody>${sumRows || '<tr><td colspan="6" style="text-align:center;color:#94a3b8">لا توجد قطع</td></tr>'}</tbody>
        </table>
      `;

      const body = $('doctorBody');
      body.innerHTML = `
        <div class="ultra-tabs">
          <button class="btn ${defaultTab !== 'bom' ? 'active' : ''}" id="tabErcBtn">🩺 التشخيص الذكي (ERC)</button>
          <button class="btn ${defaultTab === 'bom' ? 'active' : ''}" id="tabBomBtn">📋 فاتورة القطع (BOM)</button>
          <button class="btn" id="clearFaultBtn" style="margin-right:auto">🧹 إخفاء علامات الخطأ</button>
        </div>
        <div id="docPaneErc" style="display:${defaultTab === 'bom' ? 'none' : 'block'}">${ercHtml}</div>
        <div id="docPaneBom" style="display:${defaultTab === 'bom' ? 'block' : 'none'}">${bomHtml}</div>
      `;

      $('tabErcBtn').onclick = () => {
        $('tabErcBtn').classList.add('active'); $('tabBomBtn').classList.remove('active');
        $('docPaneErc').style.display = 'block'; $('docPaneBom').style.display = 'none';
      };
      $('tabBomBtn').onclick = () => {
        $('tabBomBtn').classList.add('active'); $('tabErcBtn').classList.remove('active');
        $('docPaneBom').style.display = 'block'; $('docPaneErc').style.display = 'none';
      };
      $('clearFaultBtn').onclick = () => {
        window.__faultIds.clear();
        if (typeof draw === 'function') draw();
        if (typeof setStatus === 'function') setStatus('تم إخفاء علامات الأعطال عن اللوحة');
      };
      const csvBtn = $('dlBomCsvBtn');
      if (csvBtn) {
        csvBtn.onclick = () => {
          const blob = new Blob([d.bom_csv || ''], { type: 'text/csv;charset=utf-8' });
          const a = document.createElement('a');
          a.href = URL.createObjectURL(blob);
          a.download = 'prosim_bom.csv';
          document.body.appendChild(a); a.click();
          setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
        };
      }
    } catch (err) {
      $('doctorBody').innerHTML = `<div class="doc-card error">❌ تعذّر إكمال الفحص: ${err.message}</div>`;
    }
  };

  /* ---------------- نافذة مقارنة الدقة مع ngspice SPICE3 ---------------- */
  window.openSpiceCompare = async function () {
    const m = getUltraModal('spiceCompareModal');
    m.innerHTML = `<div class="ultra-modal-card">
      <div class="ultra-modal-head">
        <strong style="color:#38bdf8;font-size:15px">⚖️ مقارنة دقة المحاكاة: ProSim BDF2 مقابل ngspice SPICE3</strong>
        <button class="btn btn-danger" onclick="document.getElementById('spiceCompareModal').style.display='none'">✕</button>
      </div>
      <div class="ultra-modal-body" id="spiceCompareBody">⏳ جاري تشغيل المحركين ومقارنة الموجات نقطة بنقطة…</div>
    </div>`;
    m.style.display = 'flex';

    try {
      if (typeof components === 'undefined' || !components.length || !components.some(c => c.type === 'GND')) {
        $('spiceCompareBody').innerHTML = '<div class="doc-card warn">⚠ ارسم دائرة وأضف أرضي (GND) أولاً قبل تشغيل المقارنة.</div>';
        return;
      }
      const net = buildNetlist();
      const r = await _origFetch('/api/compare_ngspice', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          num_nodes: net.num_nodes,
          t_stop: typeof tStopVal !== 'undefined' ? tStopVal : 0.04,
          uic: !!($('uicChk') && $('uicChk').checked),
          components: net.components
        })
      });
      const d = await r.json();
      const body = $('spiceCompareBody');

      if (d.status === 'unavailable') {
        const h = d.install_hint || {};
        body.innerHTML = `
          <div class="doc-card warn">
            <b>ℹ محرك ngspice غير مثبّت حالياً على هذا الجهاز</b>
            <div style="margin-top:6px;line-height:1.8;font-size:12px">
              لتفعيل محرك <b>SPICE3</b> الحقيقي والمقارنة الفورية داخل ProSim:<br>
              • <b>Termux (أندرويد):</b> <code style="background:#060a14;padding:2px 6px;border-radius:4px;direction:ltr;display:inline-block">${h.termux || 'pkg install ngspice'}</code><br>
              • <b>Linux:</b> <code style="background:#060a14;padding:2px 6px;border-radius:4px;direction:ltr;display:inline-block">${h.linux || 'sudo apt install ngspice'}</code><br>
              • <b>Windows:</b> ${h.windows || 'حمّل ngspice وأضفه إلى PATH'}
            </div>
          </div>
          <div style="margin-top:10px;font-weight:700;color:#facc15">كود SPICE Netlist الجاهز للتشغيل الخارجي (.cir):</div>
          <textarea rows="10" readonly style="width:100%;margin-top:5px;direction:ltr;font-family:monospace;font-size:11px">${(d.netlist || '').replace(/</g, '&lt;')}</textarea>
        `;
        return;
      }

      if (d.status === 'unsupported') {
        body.innerHTML = `
          <div class="doc-card warn">
            <b>⚠ هذه الدائرة تحتوي على عناصر خاصة بـ ProSim لا مقابل مباشر لها في التصدير الأساسي لـ ngspice:</b>
            <div style="margin-top:6px;font-size:12px;direction:ltr;text-align:left;color:#fde68a">${(d.unsupported || []).join('<br>')}</div>
          </div>
          <textarea rows="9" readonly style="width:100%;margin-top:8px;direction:ltr;font-family:monospace;font-size:11px">${(d.netlist || '').replace(/</g, '&lt;')}</textarea>
        `;
        return;
      }

      if (d.status !== 'success') {
        body.innerHTML = `<div class="doc-card error">❌ ${d.message || 'فشلت المقارنة'}</div>`;
        return;
      }

      const c = d.comparison;
      const col = c.verdict === 'EXACT' ? '#4ade80' : (c.verdict === 'GOOD' ? '#facc15' : '#f87171');
      const rows = (c.nodes || []).map(nd => `
        <tr>
          <td><b>Node ${nd.node}</b></td>
          <td style="direction:ltr;text-align:left;color:${nd.status === 'PASS' ? '#4ade80' : '#facc15'}"><b>${nd.rms_err_pct}%</b></td>
          <td style="direction:ltr;text-align:left">${nd.peak_err_pct}%</td>
          <td style="direction:ltr;text-align:left">${nd.prosim_max} V / ${nd.prosim_min} V</td>
          <td style="direction:ltr;text-align:left">${nd.ngspice_max} V / ${nd.ngspice_min} V</td>
          <td>${nd.status === 'PASS' ? '✅ مطابق' : (nd.status === 'GOOD' ? '✓ قريب' : '⚠ فرق')}</td>
        </tr>
      `).join('');

      body.innerHTML = `
        <div style="background:#0b1120;border:1px solid #1e293b;border-radius:10px;padding:12px;margin-bottom:10px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;">
          <div>
            <div style="font-size:12px;color:#94a3b8">نسبة التطابق مع ngspice ${d.ngspice_version || ''}</div>
            <div style="font-size:22px;font-weight:800;color:${col}">${c.match_pct}% (${c.verdict})</div>
          </div>
          <div style="font-size:12px;color:#cbd5e1">
            أقصى خطأ RMS: <b>${c.worst_rms_err_pct}%</b><br>
            أقصى خطأ قمة: <b>${c.worst_peak_err_pct}%</b>
          </div>
        </div>
        <table>
          <thead><tr><th>العقدة</th><th>فرق RMS</th><th>فرق Peak</th><th>ProSim (Max/Min)</th><th>ngspice (Max/Min)</th><th>الحالة</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      `;
    } catch (err) {
      $('spiceCompareBody').innerHTML = `<div class="doc-card error">❌ خطأ أثناء المقارنة: ${err.message}</div>`;
    }
  };

  /* ---------------- شريط الإحداثيات + المجس الفوري بالمرور ---------------- */
  function buildHudOverlays() {
    if (!$('ultraCoordBar')) {
      const b = document.createElement('div');
      b.id = 'ultraCoordBar';
      b.textContent = 'X: 0  Y: 0 | 100% | ProSim BDF2';
      document.body.appendChild(b);
    }
    if (!$('ultraHoverTip')) {
      const t = document.createElement('div');
      t.id = 'ultraHoverTip';
      document.body.appendChild(t);
    }
  }

  function updateCoordBar() {
    const b = $('ultraCoordBar');
    if (!b || typeof view === 'undefined') return;
    const eng = window.__prosimEngine === 'auto' ? (ngspiceInfo.available ? 'AUTO (PROSPICE+SPICE3)' : 'AUTO (PROSPICE)') : (window.__prosimEngine === 'ngspice' ? 'ngspice SPICE3' : (window.__prosimEngine === 'prosim_trap' ? 'PROSPICE Trap' : 'PROSPICE BDF2'));
    b.textContent = `X:${Math.round(lastCoord.x)}  Y:${Math.round(lastCoord.y)} | ${Math.round(view.scale * 100)}% | ${eng}`;
  }

  function nodeStats(nodeId) {
    if (nodeId === 0) return { now: 0, dc: 0, rms: 0, vpp: 0 };
    if (typeof simData === 'undefined' || !simData || !simData.data || !simData.data.voltages) return null;
    const arr = simData.data.voltages[nodeId - 1];
    if (!arr || !arr.length) return null;
    const i0 = Math.floor(arr.length * 0.4);
    let s = 0, s2 = 0, mn = Infinity, mx = -Infinity, k = 0;
    for (let i = i0; i < arr.length; i++) {
      const v = arr[i];
      s += v; s2 += v * v; k++;
      if (v < mn) mn = v;
      if (v > mx) mx = v;
    }
    const now = (typeof nodeVoltagesLast !== 'undefined' && nodeVoltagesLast[nodeId] !== undefined)
      ? nodeVoltagesLast[nodeId] : arr[arr.length - 1];
    return { now, dc: s / Math.max(1, k), rms: Math.sqrt(s2 / Math.max(1, k)), vpp: mx - mn };
  }

  function distSeg(p, a, b) {
    const dx = b.x - a.x, dy = b.y - a.y, L = dx * dx + dy * dy;
    let t = L ? ((p.x - a.x) * dx + (p.y - a.y) * dy) / L : 0;
    t = Math.max(0, Math.min(1, t));
    return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy));
  }

  function attachHoverProbe() {
    const cv = $('board');
    if (!cv || cv.dataset.ultraHoverBound) return;
    cv.dataset.ultraHoverBound = '1';
    cv.addEventListener('pointermove', e => {
      if (typeof screenToWorld !== 'function') return;
      const r = cv.getBoundingClientRect();
      const sx = e.clientX - r.left, sy = e.clientY - r.top;
      const w = screenToWorld(sx, sy);
      lastCoord = w;
      updateCoordBar();

      const tip = $('ultraHoverTip');
      if (!tip) return;
      if (typeof simData === 'undefined' || !simData || !simData.net || typeof viewMode === 'undefined' || viewMode !== 'schematic') {
        tip.style.display = 'none';
        return;
      }

      let foundNode = null;
      let extraTitle = '';
      if (typeof findPinNear === 'function') {
        const pin = findPinNear(w.x, w.y);
        if (pin) {
          foundNode = simData.net.getNode(pin.compId, pin.pinIdx);
          const ref = window.__designators[pin.compId] || ('#' + pin.compId);
          extraTitle = ` (${ref}:P${pin.pinIdx})`;
        }
      }
      if (foundNode === null && typeof wires !== 'undefined') {
        const th = 9 / (view.scale || 1);
        for (let i = wires.length - 1; i >= 0; i--) {
          const wr = wires[i];
          const c1 = components.find(c => c.id === wr.from.compId);
          const c2 = components.find(c => c.id === wr.to.compId);
          if (!c1 || !c2) continue;
          const p1 = getPins(c1)[wr.from.pinIdx], p2 = getPins(c2)[wr.to.pinIdx];
          if (!p1 || !p2) continue;
          const mid = { x: p2.x, y: p1.y };
          if (distSeg(w, p1, mid) < th || distSeg(w, mid, p2) < th) {
            foundNode = simData.net.getNode(wr.from.compId, wr.from.pinIdx);
            break;
          }
        }
      }

      if (foundNode === null) {
        tip.style.display = 'none';
        return;
      }
      const st = nodeStats(foundNode);
      if (!st) { tip.style.display = 'none'; return; }
      const logicTag = foundNode === 0 ? 'GND (0V)' : (st.now >= 2.5 ? 'HIGH (1)' : (st.now <= 0.8 ? 'LOW (0)' : 'ANALOG'));
      const logicCol = foundNode === 0 ? '#60a5fa' : (st.now >= 2.5 ? '#f87171' : (st.now <= 0.8 ? '#38bdf8' : '#facc15'));
      tip.innerHTML = `<div style="color:#38bdf8;font-weight:700">Node ${foundNode}${extraTitle} • <span style="color:${logicCol}">${logicTag}</span></div>` +
        `<div>V: <b>${st.now.toFixed(3)}V</b> | DC: ${st.dc.toFixed(3)}V | RMS: ${st.rms.toFixed(3)}V | Vpp: ${st.vpp.toFixed(2)}V</div>`;
      tip.style.left = Math.min(window.innerWidth - 260, e.clientX + 14) + 'px';
      tip.style.top = Math.max(54, e.clientY - 46) + 'px';
      tip.style.display = 'block';
    });
    cv.addEventListener('pointerleave', () => {
      const tip = $('ultraHoverTip');
      if (tip) tip.style.display = 'none';
    });
  }

  /* ---------------- رسم طبقة Proteus ISIS الحية فوق اللوحة ---------------- */
  function ledColorHex(part) {
    const p = String(part || '').toUpperCase();
    if (p.includes('GREEN')) return '#22c55e';
    if (p.includes('BLUE')) return '#3b82f6';
    if (p.includes('YELLOW')) return '#facc15';
    if (p.includes('ORANGE')) return '#f97316';
    if (p.includes('WHITE')) return '#f8fafc';
    return '#ef4444';
  }

  function drawProteusOverlay() {
    if (typeof ctx === 'undefined' || typeof components === 'undefined' || typeof view === 'undefined') return;
    if (typeof viewMode !== 'undefined' && viewMode !== 'schematic') return;

    const refs = computeDesignators();
    const hasSim = typeof simData !== 'undefined' && simData && simData.net && simData.data;
    const net = hasSim ? simData.net : null;

    const _dprU = window.__dpr || 1;
    ctx.save();
    ctx.setTransform(_dprU, 0, 0, _dprU, 0, 0);
    ctx.translate(view.x, view.y);
    ctx.scale(view.scale, view.scale);

    // 1) أنيميشن تدفق التيار على الأسلاك النشطة (Proteus Current Flow)
    if (hasSim && window.__prosimAnim && typeof wires !== 'undefined') {
      ctx.save();
      wires.forEach(w => {
        const c1 = components.find(c => c.id === w.from.compId);
        const c2 = components.find(c => c.id === w.to.compId);
        if (!c1 || !c2) return;
        const p1 = getPins(c1)[w.from.pinIdx], p2 = getPins(c2)[w.to.pinIdx];
        if (!p1 || !p2) return;
        const nId = net.getNode(w.from.compId, w.from.pinIdx);
        const vVal = (typeof nodeVoltagesLast !== 'undefined' ? nodeVoltagesLast[nId] : 0) || 0;
        if (Math.abs(vVal) < 0.05) return;

        ctx.strokeStyle = vVal > 0 ? 'rgba(250, 204, 21, 0.85)' : 'rgba(56, 189, 248, 0.85)';
        ctx.lineWidth = 2.6;
        ctx.setLineDash([4, 14]);
        ctx.lineDashOffset = -(animPhase * (vVal >= 0 ? 1 : -1));
        const pts = (typeof window.getWirePoints === 'function') ? window.getWirePoints(w) : [p1, { x: p2.x, y: p1.y }, p2];
        if (!pts || pts.length < 2) return;
        ctx.beginPath();
        pts.forEach((pt, idx) => (idx === 0 ? ctx.moveTo(pt.x, pt.y) : ctx.lineTo(pt.x, pt.y)));
        ctx.stroke();
      });
      ctx.setLineDash([]);
      ctx.restore();
    }

    // 2) تسميات قياسية (R1, C1, D1, Q1, U1) + توهج LED + دوران الموتور + مربعات المنطق + دوائر الأعطال
    components.forEach(c => {
      // التسمية القياسية فوق القطعة
      const ref = refs[c.id];
      if (ref && !['GND', 'VCC'].includes(c.type)) {
        ctx.save();
        ctx.fillStyle = window.ISIS_ON ? '#1e3a8a' : '#94a3b8';
        ctx.font = 'bold 10px monospace';
        ctx.textAlign = 'center';
        ctx.fillText(ref, c.x, c.y - 26);
        ctx.restore();
      }

      // توهج LED حقيقي حسب شدة التيار + تحذير احتراق
      if (c.type === 'LED' && hasSim && typeof ledCurrents !== 'undefined') {
        const iLed = Number(ledCurrents[c.id] || 0);
        if (iLed > 0.0005) {
          const glowCol = ledColorHex(c.part);
          const intensity = Math.min(1.0, iLed / 0.02);
          ctx.save();
          const rad = 14 + intensity * 18;
          const grad = ctx.createRadialGradient(c.x, c.y, 2, c.x, c.y, rad);
          grad.addColorStop(0, glowCol);
          grad.addColorStop(1, 'rgba(0,0,0,0)');
          ctx.globalAlpha = 0.25 + intensity * 0.55;
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(c.x, c.y, rad, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();

          if (iLed > 0.030) {
            ctx.save();
            ctx.fillStyle = '#ef4444';
            ctx.font = 'bold 11px sans-serif';
            ctx.textAlign = 'center';
            ctx.fillText(`🔥 ${(iLed * 1000).toFixed(0)}mA!`, c.x, c.y - 38);
            ctx.restore();
          }
        }
      }

      // دوران ريشة الموتور الحقيقي حسب الـ RPM أو زاوية السيرفو
      if (c.type === 'MOTOR' && hasSim && typeof motorStats !== 'undefined' && motorStats[c.id]) {
        const ms = motorStats[c.id];
        const isServo = /SERVO|SG90|MG996/i.test(c.part || '') || ms.kind === 'SERVO';
        const angRad = ((isServo ? (ms.angle || 0) : (motorAngles[c.id] || 0)) * Math.PI) / 180;
        ctx.save();
        ctx.translate(c.x, c.y);
        ctx.rotate(angRad);
        ctx.strokeStyle = isServo ? '#facc15' : '#4ade80';
        ctx.lineWidth = 2.2;
        ctx.beginPath();
        if (isServo) {
          ctx.moveTo(0, 0); ctx.lineTo(17, 0);
        } else {
          ctx.moveTo(-15, 0); ctx.lineTo(15, 0);
          ctx.moveTo(0, -15); ctx.lineTo(0, 15);
        }
        ctx.stroke();
        ctx.restore();
      }

      // مربعات الحالة المنطقية (Proteus Pin Logic Indicators: أحمر HIGH / أزرق LOW / أصفر وسط)
      if (hasSim && window.__prosimAnim && c.type !== 'GND') {
        const pins = getPins(c);
        pins.forEach((p, idx) => {
          const nId = net.getNode(c.id, idx);
          const v = (typeof nodeVoltagesLast !== 'undefined' ? nodeVoltagesLast[nId] : undefined);
          if (v === undefined) return;
          ctx.save();
          ctx.fillStyle = nId === 0 ? '#2563eb' : (v >= 2.5 ? '#ef4444' : (v <= 0.8 ? '#2563eb' : '#eab308'));
          ctx.fillRect(p.x - 3.5, p.y - 3.5, 7, 7);
          ctx.strokeStyle = '#0f172a';
          ctx.lineWidth = 0.8;
          ctx.strokeRect(p.x - 3.5, p.y - 3.5, 7, 7);
          ctx.restore();
        });
      }

      // تمييز القطع العاطلة المكتشفة بواسطة Circuit Doctor
      if (window.__faultIds && window.__faultIds.has(c.id)) {
        const pulse = 0.5 + 0.5 * Math.sin(animPhase * 0.25);
        ctx.save();
        ctx.strokeStyle = `rgba(239, 68, 68, ${0.55 + pulse * 0.45})`;
        ctx.lineWidth = 3;
        ctx.setLineDash([6, 4]);
        ctx.beginPath();
        ctx.arc(c.x, c.y, 38 + pulse * 4, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = '#ef4444';
        ctx.font = 'bold 12px sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText('⚠ خطأ', c.x, c.y - 42);
        ctx.restore();
      }
    });

    ctx.restore();
  }

  /* ---------------- حلقة الأنيميشن الخفيفة (تعمل فقط عند وجود محاكاة نشطة) ---------------- */
  function animTick(ts) {
    rafId = requestAnimationFrame(animTick);
    if (!window.__prosimAnim) return;
    const hasSim = typeof simData !== 'undefined' && simData && simData.data;
    const hasFault = window.__faultIds && window.__faultIds.size > 0;
    if (!hasSim && !hasFault) return;
    if (document.hidden) return;
    if (ts - lastFrameTs < 45) return; // ~22 FPS: سلس وخفيف جداً على بطارية الموبايل
    const dt = Math.min(0.1, (ts - lastFrameTs) / 1000 || 0.045);
    lastFrameTs = ts;
    animPhase = (animPhase + dt * 36) % 1000;

    if (hasSim && typeof motorStats !== 'undefined') {
      Object.entries(motorStats).forEach(([id, st]) => {
        const rpm = Math.abs(Number(st && st.rpm) || 0);
        if (rpm > 0.5) {
          // تدوير بصري متناسب مع السرعة (محدود بـ 720 deg/s لكي لا يظهر متوقفاً بسبب aliasing)
          const degPerSec = Math.min(720, Math.max(45, rpm * 0.35));
          motorAngles[id] = ((motorAngles[id] || 0) + degPerSec * dt) % 360;
        }
      });
    }

    if (typeof window.draw === 'function') {
      // منع استدعاء scheduleSave المتكرر أثناء الأنيميشن عبر علم مؤقت
      window.__ultraAnimFrame = true;
      window.draw();
      window.__ultraAnimFrame = false;
    }
  }

  /* ---------------- سلايدرات التعديل اللحظي في خصائص العنصر ---------------- */
  function parseQuickVal(raw) {
    if (typeof raw === 'number') return raw;
    const s = String(raw || '').trim();
    const m = s.match(/^([+-]?\d*\.?\d+(?:[eE][+-]?\d+)?)\s*([pnuµmkKMG]?)/);
    if (!m) return NaN;
    const mult = { '': 1, p: 1e-12, n: 1e-9, u: 1e-6, 'µ': 1e-6, m: 1e-3, k: 1e3, K: 1e3, M: 1e6, G: 1e9 };
    return parseFloat(m[1]) * (mult[m[2]] || 1);
  }

  function fmtEng(v) {
    if (!isFinite(v) || v <= 0) return '1k';
    const units = [[1e6, 'M'], [1e3, 'k'], [1, ''], [1e-3, 'm'], [1e-6, 'u'], [1e-9, 'n'], [1e-12, 'p']];
    for (const [m, u] of units) {
      if (v >= m * 0.999) {
        const n = Number((v / m).toPrecision(3));
        return n + u;
      }
    }
    return v.toExponential(2);
  }

  function enhancePropSheet(c) {
    const body = $('propBody');
    if (!body || !c) return;
    if (['R', 'C', 'CELEC', 'L'].includes(c.type)) {
      const base = parseQuickVal(c.val);
      if (isFinite(base) && base > 0 && !$('ultraTuneWrap')) {
        const wrap = document.createElement('div');
        wrap.id = 'ultraTuneWrap';
        wrap.style.cssText = 'margin-top:8px;padding-top:6px;border-top:1px solid #334155;';
        wrap.innerHTML = `<label style="font-size:11px;color:#38bdf8;display:flex;justify-content:space-between">
          <span>🎛 ضبط لحظي (×0.1 ⇄ ×10)</span><b id="ultraTuneVal">${c.val}</b>
        </label>
        <input type="range" id="ultraTuneSl" min="-1" max="1" step="0.05" value="0" style="width:100%">`;
        body.appendChild(wrap);
        let tm = null;
        $('ultraTuneSl').oninput = function () {
          const nv = fmtEng(base * Math.pow(10, Number(this.value)));
          c.val = nv;
          const lbl = $('ultraTuneVal'); if (lbl) lbl.textContent = nv;
          const inp = body.querySelector('input[type="text"]'); if (inp) inp.value = nv;
          if (typeof draw === 'function') draw();
          clearTimeout(tm);
          tm = setTimeout(() => { if (typeof runSim === 'function') runSim(true); }, 180);
        };
      }
    } else if (['SCR', 'TRIAC'].includes(c.type) && !$('ultraAlphaWrap')) {
      const wrap = document.createElement('div');
      wrap.id = 'ultraAlphaWrap';
      wrap.style.cssText = 'margin-top:8px;padding-top:6px;border-top:1px solid #334155;';
      const curA = c.alpha !== undefined ? c.alpha : '';
      wrap.innerHTML = `<label style="font-size:11px;color:#facc15;display:flex;justify-content:space-between">
        <span>🔥 زاوية الإشعال α (اختياري)</span><b id="ultraAlphaLbl">${curA === '' ? 'من البوابة (Gate)' : curA + '°'}</b>
      </label>
      <div style="display:flex;gap:6px;align-items:center">
        <input type="range" id="ultraAlphaSl" min="5" max="175" value="${curA === '' ? 60 : curA}" style="flex:1">
        <button class="btn" id="ultraAlphaClr" style="padding:3px 7px;font-size:11px">بوابة</button>
      </div>`;
      body.appendChild(wrap);
      let tm = null;
      $('ultraAlphaSl').oninput = function () {
        c.alpha = +this.value;
        $('ultraAlphaLbl').textContent = c.alpha + '°';
        clearTimeout(tm);
        tm = setTimeout(() => { if (typeof runSim === 'function') runSim(true); }, 160);
      };
      $('ultraAlphaClr').onclick = () => {
        delete c.alpha;
        $('ultraAlphaLbl').textContent = 'من البوابة (Gate)';
        if (typeof runSim === 'function') runSim(true);
      };
    }
  }

  /* ---------------- الربط الآمن بدوال التطبيق بعد التحميل ---------------- */
  function hookApp() {
    injectStyles();
    buildHudOverlays();
    buildDevicesPanel();
    addTopbarControls();
    attachHoverProbe();

    // ربط draw لإضافة طبقة Proteus الحيّة بعد رسم editor.js
    if (typeof window.draw === 'function' && !window.draw.__ultraWrapped) {
      const _prevDraw = window.draw;
      window.draw = function () {
        _prevDraw.apply(this, arguments);
        try { drawProteusOverlay(); } catch (_) {}
      };
      window.draw.__ultraWrapped = true;
    }

    // ربط addComponentFromLib لتسجيل القطعة في شريط DEVICES الجانبي
    if (typeof window.addComponentFromLib === 'function' && !window.addComponentFromLib.__ultraWrapped) {
      const _prevAdd = window.addComponentFromLib;
      window.addComponentFromLib = function (item) {
        recordDeviceInPalette(item);
        return _prevAdd.apply(this, arguments);
      };
      window.addComponentFromLib.__ultraWrapped = true;
    }

    // ربط selectComponent لإضافة سلايدرات التعديل اللحظي
    if (typeof window.selectComponent === 'function' && !window.selectComponent.__ultraWrapped) {
      const _prevSel = window.selectComponent;
      window.selectComponent = function (c) {
        const res = _prevSel.apply(this, arguments);
        try { enhancePropSheet(c); } catch (_) {}
        return res;
      };
      window.selectComponent.__ultraWrapped = true;
    }

    // تحديث شريط DEVICES عند تحميل دائرة جاهزة أو مشروع
    if (typeof window.runSim === 'function' && !window.runSim.__ultraWrapped) {
      const _prevRun = window.runSim;
      window.runSim = async function () {
        const res = await _prevRun.apply(this, arguments);
        try {
          renderDevicesPanel();
          updateCoordBar();
          const sd = (typeof simData !== 'undefined' && simData && simData.data) ? simData.data : null;
          if (sd && sd.doctor) {
            window.__faultIds = new Set(sd.doctor.fault_ids || []);
            const db = $('doctorBtn');
            if (db) {
              if (sd.doctor.errors > 0) {
                db.textContent = `🩺 ${sd.doctor.errors} خطأ`;
                db.style.background = '#991b1b'; db.style.borderColor = '#ef4444';
              } else if (sd.doctor.warnings > 0) {
                db.textContent = `🩺 ${sd.doctor.warnings} تحذير`;
                db.style.background = '#92400e'; db.style.borderColor = '#f59e0b';
              } else {
                db.textContent = `🩺 سليم ${sd.doctor.score}%`;
                db.style.background = '#0f766e'; db.style.borderColor = '#14b8a6';
              }
            }
          }
          const cb = $('spiceCompareBtn');
          if (cb && sd && sd.spice_verify && sd.spice_verify.verified) {
            cb.textContent = `⚖️ SPICE ${sd.spice_verify.match_pct}%`;
            cb.style.background = sd.spice_verify.verdict === 'EXACT' ? '#14532d' : '#1e3a8a';
            cb.style.borderColor = sd.spice_verify.verdict === 'EXACT' ? '#4ade80' : '#38bdf8';
          } else if (cb) {
            cb.textContent = '⚖️ مقارنة SPICE';
            cb.style.background = ''; cb.style.borderColor = '';
          }
          if (typeof draw === 'function') draw();
        } catch (_) {}
        return res;
      };
      window.runSim.__ultraWrapped = true;
    }

    // اختصار Shift+P أو L لفتح مكتبة القطع (Pick Devices) بدون تعارض مع اختصار p للمجس
    document.addEventListener('keydown', e => {
      const tag = e.target && e.target.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if ((e.shiftKey && e.key.toLowerCase() === 'p') || (!e.ctrlKey && !e.metaKey && e.key.toLowerCase() === 'l')) {
        if (typeof openLibrary === 'function') { e.preventDefault(); openLibrary(); }
      }
    });

    if (!rafId) rafId = requestAnimationFrame(animTick);
  }

  window.addEventListener('load', () => setTimeout(hookApp, 220));
  window.ProUltra = {
    openDoctor: () => window.openCircuitDoctor(),
    openCompare: () => window.openSpiceCompare(),
    toggleEngine: () => window.toggleSimEngine(),
    toggleDevices: () => window.toggleDevicesPanel()
  };
})();
