/* ============================================================================
   ProSim Proteus VSM Studio — واجهة جميع محركات المعالجة والتحليل والمعالجات
   • زر "🧠 محركات VSM" في الشريط العلوي لفتح لوحة محركات المعالجة الكاملة:
     1) اختيار محرك الحل الزمني: PROSPICE BDF2 | PROSPICE Trapezoidal | ngspice SPICE3
     2) محرك المسح المستمر ومنحنيات I-V (.DC Sweep)
     3) محرك مسح قيم العناصر (.STEP — عائلة المنحنيات)
     4) محرك مونت كارلو لتحليل التفاوت (.MC — غلاف Min/Max/Mean)
     5) محرك فورييه والتوافقيات وجودة القدرة (.FOUR — THD / Ripple / CF)
     6) محرك الاستقرار والتردد (.AC — Bode / Phase Margin / Gain Margin)
     7) استعراض جميع أنوية المعالجات VSM (AVR / PIC / 8051 / ARM STM32 / ESP32 / RP2040 / Z80 / 8086)
   • ترقية لوحة خصائص الـ MCU بقوالب جاهزة لكل معمارية + زر تشغيل فوري + شاشة Serial Output
   ============================================================================ */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const COLORS = ['#facc15', '#38bdf8', '#4ade80', '#f87171', '#c084fc', '#fb923c', '#2dd4bf', '#f472b6', '#a3e635'];

  const MCU_TEMPLATES = {
    AVR: {
      label: 'AVR / Arduino C++ (5V)',
      code: 'void setup() {\n  pinMode(9, OUTPUT);\n}\nvoid loop() {\n  digitalWrite(9, HIGH);\n  delay(5);\n  digitalWrite(9, LOW);\n  delay(5);\n}'
    },
    PIC: {
      label: 'Microchip PIC mikroC / XC8 (5V)',
      code: 'void main() {\n  TRISB = 0;\n  while(1) {\n    PORTB = 1;\n    Delay_ms(5);\n    PORTB = 0;\n    Delay_ms(5);\n  }\n}'
    },
    '8051': {
      label: 'Intel 8051 / AT89C51 Keil C51 (5V)',
      code: 'void main() {\n  while(1) {\n    P1 = 0xFF;\n    delay_ms(5);\n    P1 = 0x00;\n    delay_ms(5);\n  }\n}'
    },
    ARM: {
      label: 'ARM Cortex-M / STM32 HAL (3.3V)',
      code: 'int main() {\n  while(1) {\n    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_SET);\n    HAL_Delay(5);\n    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_RESET);\n    HAL_Delay(5);\n  }\n}'
    },
    ESP_PY: {
      label: 'ESP32 / RP2040 MicroPython (3.3V)',
      code: 'import time\nled = Pin(25, Pin.OUT)\nwhile True:\n    led.on()\n    time.sleep_ms(5)\n    led.off()\n    time.sleep_ms(5)'
    },
    ASM: {
      label: 'Z80 / 8086 / 68000 VSM Assembly',
      code: '; VSM Assembly Square Wave\nSTART:\n  MOV A, 1\n  OUT 1, A\n  DELAY 5\n  MOV A, 0\n  OUT 1, A\n  DELAY 5\n  JMP START'
    }
  };

  function drawGraph(cv, cfg) {
    if (!cv) return;
    const W = cv.width = Math.max(460, cv.parentElement ? cv.parentElement.clientWidth - 8 : 640);
    const H = cv.height = 250;
    const g = cv.getContext('2d');
    g.fillStyle = '#030b06';
    g.fillRect(0, 0, W, H);

    const pad = { l: 56, r: 16, t: 22, b: 30 };
    const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;

    g.strokeStyle = '#12301f'; g.lineWidth = 1;
    for (let i = 0; i <= 10; i++) {
      const x = pad.l + i * pw / 10;
      g.beginPath(); g.moveTo(x, pad.t); g.lineTo(x, pad.t + ph); g.stroke();
    }
    for (let j = 0; j <= 6; j++) {
      const y = pad.t + j * ph / 6;
      g.beginPath(); g.moveTo(pad.l, y); g.lineTo(pad.l + pw, y); g.stroke();
    }
    g.strokeStyle = '#2a6a45'; g.lineWidth = 1.4;
    g.strokeRect(pad.l, pad.t, pw, ph);

    if (cfg.kind === 'bars') {
      const items = cfg.bars || [];
      if (!items.length) {
        g.fillStyle = '#94a3b8'; g.font = '12px sans-serif'; g.textAlign = 'center';
        g.fillText('لا توجد توافقيات مترددة (الإشارة DC ثابتة)', W / 2, H / 2);
        return;
      }
      const maxV = Math.max(1e-6, ...items.map(b => b.v));
      const bw = Math.max(12, Math.min(44, (pw / items.length) * 0.65));
      items.forEach((b, i) => {
        const cx = pad.l + (i + 0.5) * (pw / items.length);
        const bh = (b.v / maxV) * (ph - 16);
        g.fillStyle = i === 0 ? '#4ade80' : '#38bdf8';
        g.fillRect(cx - bw / 2, pad.t + ph - bh, bw, bh);
        g.fillStyle = '#e2e8f0'; g.font = 'bold 10px monospace'; g.textAlign = 'center';
        g.fillText(b.label, cx, pad.t + ph + 14);
        g.fillStyle = '#facc15';
        g.fillText(b.v.toFixed(2) + 'V', cx, pad.t + ph - bh - 4);
      });
      g.fillStyle = '#4ade80'; g.font = 'bold 11px monospace'; g.textAlign = 'left';
      g.fillText(cfg.title || '', pad.l + 6, 14);
      return;
    }

    const series = cfg.series || [];
    const xs = cfg.x || [];
    if (!xs.length || !series.length) return;

    const logX = !!cfg.logX;
    const xMap = v => logX ? Math.log10(Math.max(1e-9, v)) : v;
    const xMin = xMap(xs[0]), xMax = xMap(xs[xs.length - 1]);
    const xSpan = (xMax - xMin) || 1;

    let yMin = Infinity, yMax = -Infinity;
    const scanY = arr => { for (const v of arr) { if (isFinite(v)) { if (v < yMin) yMin = v; if (v > yMax) yMax = v; } } };
    series.forEach(s => scanY(s.y || []));
    if (cfg.band) { scanY(cfg.band.min || []); scanY(cfg.band.max || []); }
    if (!isFinite(yMin) || !isFinite(yMax)) { yMin = -1; yMax = 1; }
    if (Math.abs(yMax - yMin) < 1e-6) { yMin -= 1; yMax += 1; }
    const padY = (yMax - yMin) * 0.08;
    yMin -= padY; yMax += padY;
    const ySpan = yMax - yMin;

    const px = v => pad.l + ((xMap(v) - xMin) / xSpan) * pw;
    const py = v => pad.t + ph - ((v - yMin) / ySpan) * ph;

    if (cfg.band && cfg.band.min && cfg.band.max) {
      g.save();
      g.fillStyle = 'rgba(56, 189, 248, 0.22)';
      g.beginPath();
      for (let i = 0; i < xs.length; i++) {
        const x = px(xs[i]), y = py(cfg.band.max[i]);
        i === 0 ? g.moveTo(x, y) : g.lineTo(x, y);
      }
      for (let i = xs.length - 1; i >= 0; i--) {
        g.lineTo(px(xs[i]), py(cfg.band.min[i]));
      }
      g.closePath();
      g.fill();
      g.restore();
    }

    series.forEach((s, idx) => {
      const ys = s.y || [];
      g.save();
      g.strokeStyle = s.color || COLORS[idx % COLORS.length];
      g.lineWidth = s.width || 2;
      if (s.dash) g.setLineDash(s.dash);
      g.beginPath();
      for (let i = 0; i < Math.min(xs.length, ys.length); i++) {
        const x = px(xs[i]), y = py(ys[i]);
        i === 0 ? g.moveTo(x, y) : g.lineTo(x, y);
      }
      g.stroke();
      g.restore();
    });

    g.fillStyle = '#94a3b8'; g.font = '10px monospace'; g.textAlign = 'right';
    for (let j = 0; j <= 6; j++) {
      const val = yMax - (j / 6) * ySpan;
      g.fillText(Math.abs(val) >= 100 ? val.toFixed(0) : val.toFixed(2), pad.l - 5, pad.t + j * ph / 6 + 3);
    }
    g.textAlign = 'center';
    for (let i = 0; i <= 5; i++) {
      const frac = i / 5;
      const xv = logX ? Math.pow(10, xMin + frac * xSpan) : (xMin + frac * xSpan);
      const lbl = cfg.xFmt ? cfg.xFmt(xv) : (Math.abs(xv) < 0.01 && xv !== 0 ? (xv * 1000).toFixed(2) + 'm' : xv.toFixed(2));
      g.fillText(lbl, pad.l + frac * pw, pad.t + ph + 14);
    }
    g.fillStyle = '#4ade80'; g.font = 'bold 11px monospace'; g.textAlign = 'left';
    g.fillText(cfg.title || '', pad.l + 6, 14);
    if (cfg.xLabel) {
      g.fillStyle = '#cbd5e1'; g.textAlign = 'right';
      g.fillText(cfg.xLabel, pad.l + pw, pad.t + ph + 26);
    }
  }

  function ensureModal() {
    let m = $('vsmStudioModal');
    if (m) return m;
    m = document.createElement('div');
    m.id = 'vsmStudioModal';
    m.className = 'ultra-modal-bg';
    m.addEventListener('click', e => { if (e.target === m) m.style.display = 'none'; });
    document.body.appendChild(m);
    return m;
  }

  function buildNodeOptions(net) {
    const n = Math.max(1, net.num_nodes || 1);
    let opts = '';
    for (let k = 1; k <= n; k++) opts += `<option value="${k}" ${k === n ? 'selected' : ''}>Node ${k}</option>`;
    return opts;
  }

  function setActiveTransientEngine(engId) {
    window.__prosimEngine = engId;
    localStorage.setItem('prosim_engine', engId);
    const b = $('engineToggleBtn');
    if (b) {
      b.textContent = engId === 'auto' ? '🤖 تلقائي (الكل)' : (engId === 'ngspice' ? '🔬 ngspice' : (engId === 'prosim_trap' ? '📐 Trap' : '⚡ BDF2'));
      b.classList.toggle('active', engId !== 'prosim_bdf2' && engId !== 'prosim');
    }
    if (typeof setStatus === 'function') {
      const names = { prosim_bdf2: 'PROSPICE BDF2', prosim_trap: 'PROSPICE Trapezoidal', ngspice: 'ngspice SPICE3' };
      setStatus(`🧠 تم تفعيل محرك المعالجة: ${names[engId] || engId}`);
    }
    if (typeof components !== 'undefined' && components.length && components.some(c => c.type === 'GND') && typeof runSim === 'function') {
      runSim(true);
    }
  }

  window.openVsmStudio = async function (initialTab) {
    const m = ensureModal();
    const hasCircuit = typeof components !== 'undefined' && components.length > 0 && components.some(c => c.type === 'GND');
    const net = hasCircuit && typeof buildNetlist === 'function' ? buildNetlist() : { num_nodes: 1, components: [] };
    const nodeOpts = buildNodeOptions(net);

    const srcOpts = net.components
      .filter(c => ['V', 'VCC', 'I'].includes(c.type))
      .map(c => `<option value="${c.id}">#${c.id} ${c.part || c.type}</option>`).join('') || '<option value="">لا يوجد مصدر</option>';

    const sweepCompOpts = net.components
      .filter(c => ['R', 'C', 'CELEC', 'L', 'POT', 'POT3', 'SCR', 'TRIAC', 'GATE_FIRING', 'V', 'VCC'].includes(c.type))
      .map(c => `<option value="${c.id}">#${c.id} ${c.part || c.type} (${c.type})</option>`).join('') || '<option value="">لا توجد عناصر</option>';

    const curEng = (!window.__prosimEngine || window.__prosimEngine === 'prosim') ? 'auto' : window.__prosimEngine;

    m.innerHTML = `<div class="ultra-modal-card" style="width:min(940px,97vw)">
      <div class="ultra-modal-head">
        <strong style="color:#38bdf8;font-size:15px">🧠 محركات المعالجة والتحليل الشاملة — Proteus VSM / PROSPICE</strong>
        <button class="btn btn-danger" onclick="document.getElementById('vsmStudioModal').style.display='none'">✕</button>
      </div>
      <div class="ultra-modal-body">
        <div class="ultra-tabs" id="vsmTabs">
          <button class="btn active" data-vtab="engines">⚙️ المحركات والأنوية (9)</button>
          <button class="btn" data-vtab="dc">📈 مسح DC / I-V (.DC)</button>
          <button class="btn" data-vtab="param">🌈 مسح القيم (.STEP)</button>
          <button class="btn" data-vtab="mc">🎲 مونت كارلو (.MC)</button>
          <button class="btn" data-vtab="four">🌊 فورييه وجودة القدرة (.FOUR)</button>
          <button class="btn" data-vtab="stab">🎯 الاستقرار وBode (.AC)</button>
        </div>

        <div id="vpane-engines">
          <div style="background:#0b1120;border:1px solid #1e293b;border-radius:10px;padding:10px 12px;margin-bottom:10px">
            <div style="font-weight:700;color:#38bdf8;margin-bottom:6px">اختر محرك الحل الزمني الأساسي (Transient Solver):</div>
            <div style="display:flex;gap:8px;flex-wrap:wrap" id="vsmSolverBtns">
              <button class="btn ${curEng === 'auto' ? 'active' : ''}" data-eng="auto">🤖 تلقائي (الكل شغال أوتوماتيك)</button>
              <button class="btn ${curEng === 'prosim_bdf2' ? 'active' : ''}" data-eng="prosim_bdf2">⚡ PROSPICE BDF2 (اللاخطي والقوى)</button>
              <button class="btn ${curEng === 'prosim_trap' ? 'active' : ''}" data-eng="prosim_trap">📐 PROSPICE Trapezoidal (الخطي والرنين)</button>
              <button class="btn ${curEng === 'ngspice' ? 'active' : ''}" data-eng="ngspice">🔬 ngspice SPICE3F5 / XSPICE</button>
            </div>
          </div>
          <div id="vsmEnginesGrid">⏳ جاري تحميل حالة جميع محركات المعالجة والأنوية…</div>
        </div>

        <div id="vpane-dc" style="display:none">
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:end;margin-bottom:8px">
            <div><label style="font-size:11px;color:#94a3b8;display:block">المصدر الممسوح</label><select id="dcSrc" class="btn">${srcOpts}</select></div>
            <div><label style="font-size:11px;color:#94a3b8;display:block">من (V/A)</label><input id="dcStart" type="number" step="any" value="0" style="width:76px;background:#060a14;color:#fff;border:1px solid #334155;border-radius:6px;padding:5px"></div>
            <div><label style="font-size:11px;color:#94a3b8;display:block">إلى (V/A)</label><input id="dcStop" type="number" step="any" value="12" style="width:76px;background:#060a14;color:#fff;border:1px solid #334155;border-radius:6px;padding:5px"></div>
            <div><label style="font-size:11px;color:#94a3b8;display:block">عقدة الخرج</label><select id="dcNode" class="btn">${nodeOpts}</select></div>
            <div><label style="font-size:11px;color:#94a3b8;display:block">العرض</label><select id="dcPlotMode" class="btn"><option value="vout">V(out) vs Vin</option><option value="iv">I(source) mA vs Vin (I-V Curve)</option></select></div>
            <button class="btn btn-run" id="runDcBtn">▶ تشغيل .DC</button>
          </div>
          <canvas id="vsmDcCanvas" style="width:100%;border-radius:8px;border:1px solid #1e293b"></canvas>
          <div id="vsmDcMeta" style="margin-top:6px;font-size:12px;color:#94a3b8">اضغط تشغيل لرسم منحنى النقل أو منحنى I-V الحقيقي.</div>
        </div>

        <div id="vpane-param" style="display:none">
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:end;margin-bottom:8px">
            <div><label style="font-size:11px;color:#94a3b8;display:block">العنصر</label><select id="psComp" class="btn">${sweepCompOpts}</select></div>
            <div><label style="font-size:11px;color:#94a3b8;display:block">الخاصية</label><select id="psParam" class="btn"><option value="val">القيمة (val)</option><option value="alpha">زاوية الإشعال (alpha°)</option><option value="pct">نسبة POT (%)</option><option value="dc">جهد DC</option><option value="amp">سعة AC</option><option value="freq">تردد Hz</option></select></div>
            <div><label style="font-size:11px;color:#94a3b8;display:block">البداية</label><input id="psStart" type="text" placeholder="تلقائي" style="width:76px;background:#060a14;color:#fff;border:1px solid #334155;border-radius:6px;padding:5px"></div>
            <div><label style="font-size:11px;color:#94a3b8;display:block">النهاية</label><input id="psStop" type="text" placeholder="تلقائي" style="width:76px;background:#060a14;color:#fff;border:1px solid #334155;border-radius:6px;padding:5px"></div>
            <div><label style="font-size:11px;color:#94a3b8;display:block">الخطوات</label><input id="psSteps" type="number" min="2" max="9" value="5" style="width:60px;background:#060a14;color:#fff;border:1px solid #334155;border-radius:6px;padding:5px"></div>
            <div><label style="font-size:11px;color:#94a3b8;display:block">العقدة</label><select id="psNode" class="btn">${nodeOpts}</select></div>
            <button class="btn btn-run" id="runParamBtn">▶ تشغيل .STEP</button>
          </div>
          <canvas id="vsmParamCanvas" style="width:100%;border-radius:8px;border:1px solid #1e293b"></canvas>
          <div id="vsmParamMeta" style="margin-top:6px;font-size:12px;color:#94a3b8"></div>
        </div>

        <div id="vpane-mc" style="display:none">
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:end;margin-bottom:8px">
            <div><label style="font-size:11px;color:#94a3b8;display:block">عدد الجولات</label><input id="mcRuns" type="number" min="3" max="20" value="10" style="width:70px;background:#060a14;color:#fff;border:1px solid #334155;border-radius:6px;padding:5px"></div>
            <div><label style="font-size:11px;color:#94a3b8;display:block">التفاوت (±%)</label><input id="mcTol" type="number" min="1" max="25" value="5" style="width:70px;background:#060a14;color:#fff;border:1px solid #334155;border-radius:6px;padding:5px"></div>
            <div><label style="font-size:11px;color:#94a3b8;display:block">العقدة</label><select id="mcNode" class="btn">${nodeOpts}</select></div>
            <button class="btn btn-run" id="runMcBtn">▶ تشغيل مونت كارلو (.MC)</button>
          </div>
          <canvas id="vsmMcCanvas" style="width:100%;border-radius:8px;border:1px solid #1e293b"></canvas>
          <div id="vsmMcMeta" style="margin-top:6px;font-size:12px;color:#94a3b8"></div>
        </div>

        <div id="vpane-four" style="display:none">
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:end;margin-bottom:8px">
            <div><label style="font-size:11px;color:#94a3b8;display:block">العقدة</label><select id="fourNode" class="btn">${nodeOpts}</select></div>
            <button class="btn btn-run" id="runFourBtn">▶ تحليل التوافقيات وجودة القدرة (.FOUR)</button>
          </div>
          <canvas id="vsmFourCanvas" style="width:100%;border-radius:8px;border:1px solid #1e293b"></canvas>
          <div id="vsmFourMeta" style="margin-top:6px;font-size:12px;color:#94a3b8"></div>
        </div>

        <div id="vpane-stab" style="display:none">
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:end;margin-bottom:8px">
            <div><label style="font-size:11px;color:#94a3b8;display:block">العقدة</label><select id="stabNode" class="btn">${nodeOpts}</select></div>
            <button class="btn btn-run" id="runStabBtn">▶ تحليل الاستقرار وهامش الطور (.AC)</button>
          </div>
          <canvas id="vsmStabCanvas" style="width:100%;border-radius:8px;border:1px solid #1e293b"></canvas>
          <div id="vsmStabMeta" style="margin-top:6px;font-size:12px;color:#94a3b8"></div>
        </div>
      </div>
    </div>`;
    m.style.display = 'flex';

    const switchTab = tab => {
      m.querySelectorAll('#vsmTabs button').forEach(b => b.classList.toggle('active', b.dataset.vtab === tab));
      ['engines', 'dc', 'param', 'mc', 'four', 'stab'].forEach(k => {
        const p = $('vpane-' + k);
        if (p) p.style.display = k === tab ? 'block' : 'none';
      });
    };
    $('vsmTabs').addEventListener('click', e => {
      const b = e.target.closest('button[data-vtab]');
      if (b) switchTab(b.dataset.vtab);
    });
    if (initialTab) switchTab(initialTab);

    $('vsmSolverBtns').addEventListener('click', e => {
      const b = e.target.closest('button[data-eng]');
      if (!b) return;
      $('vsmSolverBtns').querySelectorAll('button').forEach(x => x.classList.remove('active'));
      b.classList.add('active');
      setActiveTransientEngine(b.dataset.eng);
    });

    fetch('/api/engines').then(r => r.json()).then(d => {
      const grid = $('vsmEnginesGrid');
      if (!grid || d.status !== 'ok') return;
      const engCards = (d.engines || []).map(e => `
        <div class="doc-card ${e.available ? 'info' : 'warn'}" style="margin-bottom:6px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
            <b>${e.ar}</b>
            <span style="font-size:11px;color:${e.available ? '#4ade80' : '#facc15'}">${e.available ? '✅ نشط' : '⚙ يحتاج تثبيت'}</span>
          </div>
          <div style="font-size:11px;color:#94a3b8;margin-top:2px">${e.name} — ${e.desc}</div>
        </div>`).join('');
      const mcuRows = (d.mcu_cores || []).map(c => `
        <tr><td><b>${c.id}</b></td><td>${c.name}</td><td style="color:#38bdf8">${c.syntax}</td><td>${c.vdd}V</td></tr>`).join('');
      grid.innerHTML = `
        <div style="font-weight:700;color:#4ade80;margin-bottom:6px">محركات المعالجة والتحليل المتاحة (${(d.engines || []).length}):</div>
        ${engCards}
        <div style="font-weight:700;color:#facc15;margin:10px 0 4px">أنوية المعالجات الدقيقة VSM المدمجة (${(d.mcu_cores || []).length} عائلات):</div>
        <table><thead><tr><th>النواة</th><th>المعالجات المدعومة</th><th>لغة البرمجة</th><th>الجهد</th></tr></thead><tbody>${mcuRows}</tbody></table>
      `;
    }).catch(() => {});

    const needCircuitMsg = elId => {
      if (!hasCircuit) { $(elId).innerHTML = '<div class="doc-card warn">⚠ ارسم دائرة وأضف أرضي (GND) على البوردة أولاً.</div>'; return true; }
      return false;
    };

    $('runDcBtn').onclick = async () => {
      if (needCircuitMsg('vsmDcMeta')) return;
      $('vsmDcMeta').textContent = '⏳ جاري حساب المسح المستمر (.DC)…';
      try {
        const res = await fetch('/api/analysis/dc_sweep', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            num_nodes: net.num_nodes, components: net.components,
            source_id: $('dcSrc').value || null,
            v_start: +$('dcStart').value, v_stop: +$('dcStop').value,
            points: 45, out_node: +$('dcNode').value
          })
        }).then(r => r.json());
        if (res.status !== 'success') throw new Error(res.message);
        const mode = $('dcPlotMode').value;
        const ys = mode === 'iv' ? res.source_current_ma : res.voltages[res.out_node - 1];
        drawGraph($('vsmDcCanvas'), {
          x: res.sweep,
          series: [{ y: ys, color: mode === 'iv' ? '#4ade80' : '#facc15', width: 2.4 }],
          title: mode === 'iv' ? `I-V Curve: I(${res.source_part}) [mA] vs ${res.source_part} [${res.unit}]` : `DC Transfer: V(Node ${res.out_node}) [V] vs ${res.source_part} [${res.unit}]`,
          xLabel: `${res.source_part} (${res.unit})`
        });
        $('vsmDcMeta').innerHTML = `✅ تم المسح من <b>${res.sweep[0]}${res.unit}</b> إلى <b>${res.sweep[res.sweep.length - 1]}${res.unit}</b> (${res.sweep.length} نقطة) | أقصى خرج: <b>${Math.max(...ys).toFixed(3)} ${mode === 'iv' ? 'mA' : 'V'}</b> | أدنى خرج: <b>${Math.min(...ys).toFixed(3)} ${mode === 'iv' ? 'mA' : 'V'}</b>`;
      } catch (e) { $('vsmDcMeta').innerHTML = `<span style="color:#f87171">❌ ${e.message}</span>`; }
    };

    $('runParamBtn').onclick = async () => {
      if (needCircuitMsg('vsmParamMeta')) return;
      $('vsmParamMeta').textContent = '⏳ جاري تشغيل مسح القيم (.STEP)…';
      try {
        const res = await fetch('/api/analysis/param_sweep', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            num_nodes: net.num_nodes, components: net.components,
            t_stop: typeof tStopVal !== 'undefined' ? tStopVal : 0.02,
            uic: !!($('uicChk') && $('uicChk').checked),
            comp_id: $('psComp').value || null,
            param: $('psParam').value,
            start: $('psStart').value.trim() || null,
            stop: $('psStop').value.trim() || null,
            steps: +$('psSteps').value,
            out_node: +$('psNode').value
          })
        }).then(r => r.json());
        if (res.status !== 'success') throw new Error(res.message);
        drawGraph($('vsmParamCanvas'), {
          x: res.times,
          series: res.curves.map((c, i) => ({ y: c.y, color: COLORS[i % COLORS.length], width: 2 })),
          title: `Parametric Sweep (.STEP): ${res.comp_part}.${res.param} @ Node ${res.out_node}`,
          xLabel: 'Time (s)'
        });
        const rows = res.curves.map((c, i) => `<tr><td style="color:${COLORS[i % COLORS.length]}">● ${c.label}</td><td>${c.vmax}V</td><td>${c.vrms}V</td><td>${c.vavg}V</td></tr>`).join('');
        $('vsmParamMeta').innerHTML = `<table><thead><tr><th>القيمة</th><th>Vmax</th><th>Vrms</th><th>Vavg</th></tr></thead><tbody>${rows}</tbody></table>`;
      } catch (e) { $('vsmParamMeta').innerHTML = `<span style="color:#f87171">❌ ${e.message}</span>`; }
    };

    $('runMcBtn').onclick = async () => {
      if (needCircuitMsg('vsmMcMeta')) return;
      $('vsmMcMeta').textContent = '⏳ جاري تشغيل محاكاة مونت كارلو الإحصائية (.MC)…';
      try {
        const res = await fetch('/api/analysis/monte_carlo', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            num_nodes: net.num_nodes, components: net.components,
            t_stop: typeof tStopVal !== 'undefined' ? tStopVal : 0.02,
            uic: !!($('uicChk') && $('uicChk').checked),
            runs: +$('mcRuns').value, tol_pct: +$('mcTol').value,
            out_node: +$('mcNode').value
          })
        }).then(r => r.json());
        if (res.status !== 'success') throw new Error(res.message);
        drawGraph($('vsmMcCanvas'), {
          x: res.times,
          band: { min: res.min_env, max: res.max_env },
          series: [
            { y: res.max_env, color: '#38bdf8', width: 1.2, dash: [4, 3] },
            { y: res.min_env, color: '#38bdf8', width: 1.2, dash: [4, 3] },
            { y: res.nominal, color: '#facc15', width: 2.4 }
          ],
          title: `Monte Carlo (${res.runs} runs, ±${res.tol_pct}%) @ Node ${res.out_node} | Yellow=Nominal, Blue=Min/Max Envelope`,
          xLabel: 'Time (s)'
        });
        const s = res.stats;
        $('vsmMcMeta').innerHTML = `✅ Nominal RMS: <b>${s.nominal_rms}V</b> | المدى: <b>${s.min_rms}V .. ${s.max_rms}V</b> | الانحراف المعياري σ: <b>${s.std_rms}V</b> | نسبة الانتشار الكلي: <b style="color:${s.spread_pct > 15 ? '#f87171' : '#4ade80'}">${s.spread_pct}%</b>`;
      } catch (e) { $('vsmMcMeta').innerHTML = `<span style="color:#f87171">❌ ${e.message}</span>`; }
    };

    $('runFourBtn').onclick = async () => {
      if (needCircuitMsg('vsmFourMeta')) return;
      $('vsmFourMeta').textContent = '⏳ جاري حساب التوافقيات وجودة القدرة (.FOUR)…';
      try {
        const res = await fetch('/api/analysis/fourier', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            num_nodes: net.num_nodes, components: net.components,
            t_stop: typeof tStopVal !== 'undefined' ? tStopVal : 0.04,
            out_node: +$('fourNode').value
          })
        }).then(r => r.json());
        if (res.status !== 'success') throw new Error(res.message);
        drawGraph($('vsmFourCanvas'), {
          kind: 'bars',
          bars: (res.harmonics || []).map(h => ({ label: `H${h.order}`, v: h.amp_v })),
          title: `Fourier Harmonics (.FOUR) @ Node ${res.out_node} | f0=${res.fundamental_hz}Hz | THD=${res.thd_pct != null ? res.thd_pct + '%' : '—'}`
        });
        const hRows = (res.harmonics || []).map(h => `<tr><td>H${h.order}</td><td>${h.freq_hz} Hz</td><td>${h.amp_v} V</td><td>${h.rel_pct}%</td><td>${h.db} dB</td></tr>`).join('');
        $('vsmFourMeta').innerHTML = `
          <div style="margin-bottom:6px">
            <b>V_DC:</b> ${res.v_dc}V &nbsp;|&nbsp; <b>True RMS:</b> ${res.v_rms}V &nbsp;|&nbsp; <b>Vpp:</b> ${res.v_pp}V &nbsp;|&nbsp;
            <b>THD:</b> <span style="color:#facc15">${res.thd_pct != null ? res.thd_pct + '%' : '—'}</span> &nbsp;|&nbsp;
            <b>Ripple:</b> ${res.ripple_pct != null ? res.ripple_pct + '%' : '—'} &nbsp;|&nbsp;
            <b>Crest Factor:</b> ${res.crest_factor} &nbsp;|&nbsp; <b>Power:</b> ${res.total_power_w}W
          </div>
          ${hRows ? `<table><thead><tr><th>التوافقية</th><th>التردد</th><th>السعة</th><th>النسبة %</th><th>dB</th></tr></thead><tbody>${hRows}</tbody></table>` : ''}
        `;
      } catch (e) { $('vsmFourMeta').innerHTML = `<span style="color:#f87171">❌ ${e.message}</span>`; }
    };

    $('runStabBtn').onclick = async () => {
      if (needCircuitMsg('vsmStabMeta')) return;
      $('vsmStabMeta').textContent = '⏳ جاري تحليل الاستقرار وهامش الطور (.AC)…';
      try {
        const res = await fetch('/api/analysis/stability', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            num_nodes: net.num_nodes, components: net.components,
            out_node: +$('stabNode').value
          })
        }).then(r => r.json());
        if (res.status !== 'success') throw new Error(res.message);
        drawGraph($('vsmStabCanvas'), {
          x: res.freqs, logX: true,
          xFmt: v => v >= 1e6 ? (v / 1e6).toFixed(0) + 'MHz' : (v >= 1e3 ? (v / 1e3).toFixed(0) + 'kHz' : v.toFixed(0) + 'Hz'),
          series: [{ y: res.mags_db, color: '#c084fc', width: 2.3 }],
          title: `AC Bode Magnitude (dB) @ Node ${res.out_node} | Peak: ${res.metrics.peak_db} dB`,
          xLabel: 'Frequency (Log)'
        });
        const mt = res.metrics;
        $('vsmStabMeta').innerHTML = `
          <div class="doc-card info">
            <b>الحكم:</b> ${mt.verdict}<br>
            <b>أقصى كسب:</b> ${mt.peak_db} dB @ ${mt.peak_hz} Hz &nbsp;|&nbsp;
            <b>fL (−3dB):</b> ${mt.fl_hz ?? '—'} Hz &nbsp;|&nbsp; <b>fH (−3dB):</b> ${mt.fh_hz ?? '—'} Hz<br>
            <b>Unity-Gain (0dB):</b> ${mt.f_ugb_hz ?? '—'} Hz &nbsp;|&nbsp;
            <b>Phase Margin:</b> ${mt.phase_margin_deg != null ? mt.phase_margin_deg + '°' : '—'} &nbsp;|&nbsp;
            <b>Gain Margin:</b> ${mt.gain_margin_db != null ? mt.gain_margin_db + ' dB' : '—'}
          </div>
        `;
      } catch (e) { $('vsmStabMeta').innerHTML = `<span style="color:#f87171">❌ ${e.message}</span>`; }
    };
  };

  function enhanceMcuProps(c) {
    if (!c || c.type !== 'MCU') return;
    const body = $('propBody');
    if (!body || $('vsmMcuToolbar')) return;
    const ta = body.querySelector('textarea');
    if (!ta) return;

    const bar = document.createElement('div');
    bar.id = 'vsmMcuToolbar';
    bar.style.cssText = 'display:flex;gap:5px;flex-wrap:wrap;align-items:center;margin:6px 0;';
    const opts = Object.entries(MCU_TEMPLATES).map(([k, v]) => `<option value="${k}">${v.label}</option>`).join('');
    bar.innerHTML = `
      <select id="vsmMcuArchSel" class="btn" style="flex:1;min-width:150px"><option value="">📥 قالب جاهز (AVR/PIC/8051/STM32/Py/ASM)…</option>${opts}</select>
      <button class="btn btn-run" id="vsmMcuRunBtn">⚡ ترجمة وتشغيل</button>
    `;
    ta.parentNode.insertBefore(bar, ta);

    $('vsmMcuArchSel').onchange = function () {
      const tpl = MCU_TEMPLATES[this.value];
      if (!tpl) return;
      ta.value = tpl.code;
      c.code = tpl.code;
      if (typeof runSim === 'function') runSim(true);
    };
    $('vsmMcuRunBtn').onclick = () => {
      c.code = ta.value;
      if (typeof runSim === 'function') runSim(false);
    };

    if (typeof simData !== 'undefined' && simData && simData.data && simData.data.mcu_logs && simData.data.mcu_logs.length) {
      const logBox = document.createElement('div');
      logBox.style.cssText = 'margin-top:6px;padding:6px 8px;background:#060a14;border:1px solid #334155;border-radius:6px;font:11px monospace;color:#4ade80;max-height:70px;overflow:auto;direction:ltr';
      logBox.textContent = 'Serial: ' + simData.data.mcu_logs.slice(-6).join(' | ');
      body.appendChild(logBox);
    }
  }

  function initVsmUi() {
    const actions = document.querySelector('.top-actions');
    if (actions && !$('vsmStudioBtn')) {
      const btn = document.createElement('button');
      btn.id = 'vsmStudioBtn';
      btn.className = 'btn';
      btn.style.background = '#6d28d9';
      btn.style.borderColor = '#8b5cf6';
      btn.textContent = '🧠 محركات VSM';
      btn.title = 'جميع محركات المعالجة والتحليل (PROSPICE / ngspice / DC Sweep / Parametric / Monte Carlo / Fourier / Stability / VSM MCUs)';
      btn.onclick = () => window.openVsmStudio();
      const ref = $('doctorBtn') || $('isisBtn') || actions.lastElementChild;
      actions.insertBefore(btn, ref);
    }

    if (typeof window.selectComponent === 'function' && !window.selectComponent.__vsmWrapped) {
      const _prev = window.selectComponent;
      window.selectComponent = function (c) {
        const r = _prev.apply(this, arguments);
        try { enhanceMcuProps(c); } catch (_) {}
        return r;
      };
      window.selectComponent.__vsmWrapped = true;
    }
  }

  window.addEventListener('load', () => setTimeout(initVsmUi, 320));
  window.ProVSM = { open: tab => window.openVsmStudio(tab), setEngine: setActiveTransientEngine, templates: MCU_TEMPLATES };
})();
