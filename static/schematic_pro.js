/* ============================================================================
   ProSim Proteus Schematic Pro — محرك الرسم الاحترافي (Proteus ISIS / ARES / Breadboard)
   • شبكة هندسية مزدوجة (20px فرعية + 100px رئيسية) + إطار لوحة Proteus القياسي
   • توجيه أسلاك ذكي متعامد يتفادى أجسام العناصر تلقائياً (Obstacle-Aware Manhattan Routing)
   • أقواس قفز تلقائية (Wire Jump Arcs / Hops) عند تقاطع سلكين من عقدتين مختلفتين
   • نقاط لحام قياسية (Junction Dots) + بطاقات جهد غير متداخلة (واحدة لكل عقدة)
   • عرض ARES PCB احترافي وعرض Breadboard واقعي + زر "✨ ترتيب" + زر "⚡ اضغط أوفرلود على الماتور"
   ============================================================================ */
(function () {
  'use strict';

  function segHitsBox(a, b, c) {
    const pad = 26;
    const minX = c.x - pad, maxX = c.x + pad, minY = c.y - pad, maxY = c.y + pad;
    if (Math.abs(a.x - b.x) < 0.5) {
      const x = a.x, y0 = Math.min(a.y, b.y), y1 = Math.max(a.y, b.y);
      return x > minX && x < maxX && y1 > minY && y0 < maxY;
    }
    if (Math.abs(a.y - b.y) < 0.5) {
      const y = a.y, x0 = Math.min(a.x, b.x), x1 = Math.max(a.x, b.x);
      return y > minY && y < maxY && x1 > minX && x0 < maxX;
    }
    return false;
  }

  function routeWire(w) {
    const c1 = components.find(c => c.id === w.from.compId);
    const c2 = components.find(c => c.id === w.to.compId);
    if (!c1 || !c2) return null;
    const p1 = getPins(c1)[w.from.pinIdx], p2 = getPins(c2)[w.to.pinIdx];
    if (!p1 || !p2) return null;
    if (Math.abs(p1.x - p2.x) < 1 || Math.abs(p1.y - p2.y) < 1) return [p1, p2];

    const others = components.filter(c => c.id !== c1.id && c.id !== c2.id && c.type !== 'GND');
    const score = pts => {
      let pen = 0;
      for (let i = 0; i < pts.length - 1; i++) {
        for (const oc of others) if (segHitsBox(pts[i], pts[i + 1], oc)) pen += 10;
      }
      return pen + (pts.length - 2) * 0.2;
    };

    const candHV = [p1, { x: p2.x, y: p1.y }, p2];
    const candVH = [p1, { x: p1.x, y: p2.y }, p2];
    const sHV = score(candHV), sVH = score(candVH);
    if (sHV === 0 || sVH === 0) return sHV <= sVH ? candHV : candVH;

    const midX = Math.round(((p1.x + p2.x) / 2) / 20) * 20;
    const midY = Math.round(((p1.y + p2.y) / 2) / 20) * 20;
    const candZ1 = [p1, { x: midX, y: p1.y }, { x: midX, y: p2.y }, p2];
    const candZ2 = [p1, { x: p1.x, y: midY }, { x: p2.x, y: midY }, p2];
    const all = [candHV, candVH, candZ1, candZ2];
    let best = candHV, bestS = sHV;
    for (const ca of all) {
      const sc = score(ca);
      if (sc < bestS) { bestS = sc; best = ca; }
    }
    return best;
  }
  window.getWirePoints = routeWire;

  function drawWireWithHops(pts, hops) {
    ctx.beginPath();
    for (let i = 0; i < pts.length - 1; i++) {
      const a = pts[i], b = pts[i + 1];
      const isHoriz = Math.abs(a.y - b.y) < 0.5;
      const segHops = isHoriz
        ? hops.filter(h => Math.abs(h.y - a.y) < 1 && h.x > Math.min(a.x, b.x) + 7 && h.x < Math.max(a.x, b.x) - 7)
            .sort((u, v) => (a.x < b.x ? u.x - v.x : v.x - u.x))
        : [];
      if (i === 0) ctx.moveTo(a.x, a.y);
      if (!segHops.length) {
        ctx.lineTo(b.x, b.y);
      } else {
        const dir = b.x >= a.x ? 1 : -1;
        for (const h of segHops) {
          ctx.lineTo(h.x - dir * 6, a.y);
          ctx.arc(h.x, a.y, 6, dir > 0 ? Math.PI : 0, dir > 0 ? 0 : Math.PI, dir < 0);
        }
        ctx.lineTo(b.x, b.y);
      }
    }
    ctx.stroke();
  }

  function drawGridAndSheet() {
    const isis = !!window.ISIS_ON;
    const x0 = Math.floor((-view.x / view.scale - 200) / 100) * 100;
    const y0 = Math.floor((-view.y / view.scale - 200) / 100) * 100;
    const cw = canvas._cssW || canvas.clientWidth || canvas.width;
    const ch = canvas._cssH || canvas.clientHeight || canvas.height;
    const x1 = x0 + Math.ceil((cw / view.scale) / 100) * 100 + 400;
    const y1 = y0 + Math.ceil((ch / view.scale) / 100) * 100 + 400;

    ctx.save();
    ctx.strokeStyle = isis ? 'rgba(180, 180, 120, 0.28)' : 'rgba(51, 65, 85, 0.28)';
    ctx.lineWidth = 0.8;
    ctx.beginPath();
    for (let x = x0; x <= x1; x += 100) { ctx.moveTo(x, y0); ctx.lineTo(x, y1); }
    for (let y = y0; y <= y1; y += 100) { ctx.moveTo(x0, y); ctx.lineTo(x1, y); }
    ctx.stroke();

    if (view.scale >= 0.45) {
      ctx.fillStyle = isis ? '#b5b58a' : '#253247';
      for (let x = x0; x <= x1; x += 20) {
        for (let y = y0; y <= y1; y += 20) {
          ctx.fillRect(x - 0.7, y - 0.7, 1.4, 1.4);
        }
      }
    }

    ctx.strokeStyle = isis ? '#1d4ed8' : 'rgba(56, 189, 248, 0.28)';
    ctx.lineWidth = 1.6;
    ctx.strokeRect(-40, -20, 1120, 680);
    ctx.fillStyle = isis ? '#1d4ed8' : 'rgba(148, 163, 184, 0.45)';
    ctx.font = 'bold 10px monospace';
    ctx.textAlign = 'right';
    ctx.fillText('PROSIM PROTEUS PRO — SCHEMATIC SHEET A4', 1070, 652);
    ctx.restore();
  }

  function drawPCBMode(net) {
    ctx.fillStyle = '#053b2c';
    ctx.fillRect(0, 0, canvas._cssW || canvas.clientWidth || canvas.width, canvas._cssH || canvas.clientHeight || canvas.height);
    ctx.save();
    ctx.translate(view.x, view.y);
    ctx.scale(view.scale, view.scale);
    ctx.fillStyle = 'rgba(16, 185, 129, 0.16)';
    for (let x = -200; x < 1400; x += 20) for (let y = -200; y < 900; y += 20) ctx.fillRect(x, y, 1.5, 1.5);

    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    wires.forEach((w, idx) => {
      const pts = routeWire(w);
      if (!pts) return;
      const nId = net ? net.getNode(w.from.compId, w.from.pinIdx) : null;
      ctx.strokeStyle = nId === 0 ? '#3b82f6' : (idx % 2 === 0 ? '#dc2626' : '#ef4444');
      ctx.lineWidth = nId === 0 ? 5.0 : 3.8;
      ctx.beginPath();
      pts.forEach((p, i) => (i === 0 ? ctx.moveTo(p.x, p.y) : ctx.lineTo(p.x, p.y)));
      ctx.stroke();
    });

    components.forEach(c => {
      ctx.save();
      ctx.strokeStyle = '#e2e8f0'; ctx.lineWidth = 1.4;
      ctx.strokeRect(c.x - 28, c.y - 20, 56, 40);
      ctx.fillStyle = '#f8fafc'; ctx.font = 'bold 10px monospace'; ctx.textAlign = 'center';
      ctx.fillText((window.__designators && window.__designators[c.id]) || c.part, c.x, c.y - 24);
      ctx.fillStyle = '#94a3b8'; ctx.font = '9px monospace';
      ctx.fillText(String(c.part || c.type).slice(0, 10), c.x, c.y + 4);
      ctx.restore();
      getPins(c).forEach(p => {
        ctx.fillStyle = '#fbbf24'; ctx.beginPath(); ctx.arc(p.x, p.y, 6.2, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#053b2c'; ctx.beginPath(); ctx.arc(p.x, p.y, 2.4, 0, Math.PI * 2); ctx.fill();
      });
    });
    ctx.restore();
  }

  function drawBreadboardMode() {
    ctx.fillStyle = '#1e293b'; ctx.fillRect(0, 0, canvas._cssW || canvas.clientWidth || canvas.width, canvas._cssH || canvas.clientHeight || canvas.height);
    ctx.save();
    ctx.translate(view.x, view.y);
    ctx.scale(view.scale, view.scale);
    ctx.fillStyle = '#f8fafc'; ctx.fillRect(-20, 0, 1080, 620);
    ctx.strokeStyle = '#64748b'; ctx.lineWidth = 3; ctx.strokeRect(-20, 0, 1080, 620);
    ctx.strokeStyle = '#ef4444'; ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.moveTo(0, 26); ctx.lineTo(1040, 26); ctx.moveTo(0, 578); ctx.lineTo(1040, 578); ctx.stroke();
    ctx.strokeStyle = '#2563eb';
    ctx.beginPath(); ctx.moveTo(0, 44); ctx.lineTo(1040, 44); ctx.moveTo(0, 596); ctx.lineTo(1040, 596); ctx.stroke();
    ctx.fillStyle = '#e2e8f0'; ctx.fillRect(-16, 298, 1072, 24);
    ctx.fillStyle = '#475569';
    for (let x = 20; x < 1030; x += 20) {
      for (let y = 70; y < 560; y += 20) {
        if (y >= 292 && y <= 326) continue;
        ctx.fillRect(x - 2, y - 2, 4, 4);
      }
    }
    const jCols = ['#ef4444', '#2563eb', '#10b981', '#f59e0b', '#8b5cf6', '#06b6d4'];
    wires.forEach((w, idx) => {
      const c1 = components.find(c => c.id === w.from.compId), c2 = components.find(c => c.id === w.to.compId);
      if (!c1 || !c2) return;
      const p1 = getPins(c1)[w.from.pinIdx], p2 = getPins(c2)[w.to.pinIdx];
      if (!p1 || !p2) return;
      ctx.strokeStyle = jCols[idx % jCols.length]; ctx.lineWidth = 3.2; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(p1.x, p1.y);
      ctx.quadraticCurveTo((p1.x + p2.x) / 2, Math.min(p1.y, p2.y) - 34, p2.x, p2.y);
      ctx.stroke();
    });
    components.forEach(c => {
      drawComponent(c);
      getPins(c).forEach(p => {
        ctx.fillStyle = '#94a3b8'; ctx.beginPath(); ctx.arc(p.x, p.y, 3.6, 0, Math.PI * 2); ctx.fill();
      });
    });
    ctx.restore();
  }

  window.draw = function drawProMaster() {
    const dpr = window.__dpr || Math.min(3, Math.max(1, window.devicePixelRatio || 1));
    const cssW = canvas._cssW || canvas.clientWidth || canvas.width;
    const cssH = canvas._cssH || canvas.clientHeight || canvas.height;
    if (canvas.width !== Math.round(cssW * dpr) || canvas.height !== Math.round(cssH * dpr)) {
      canvas.width = Math.round(cssW * dpr);
      canvas.height = Math.round(cssH * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.clearRect(0, 0, cssW, cssH);
    const net = simData ? buildNetlist() : null;

    if (viewMode === 'pcb') { drawPCBMode(net); return; }
    if (viewMode === 'breadboard') { drawBreadboardMode(); return; }

    ctx.save();
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.translate(view.x, view.y);
    ctx.scale(view.scale, view.scale);

    drawGridAndSheet();

    const routed = [];
    const vertSegs = [];
    wires.forEach(w => {
      const pts = routeWire(w);
      if (!pts) return;
      const nodeId = net ? net.getNode(w.from.compId, w.from.pinIdx) : null;
      const vVal = nodeId !== null ? (nodeVoltagesLast[nodeId] || 0) : null;
      routed.push({ w, pts, nodeId, vVal });
      for (let i = 0; i < pts.length - 1; i++) {
        const a = pts[i], b = pts[i + 1];
        if (Math.abs(a.x - b.x) < 0.5) {
          vertSegs.push({ x: a.x, y0: Math.min(a.y, b.y), y1: Math.max(a.y, b.y), nodeId, w });
        }
      }
    });

    const bestBadgeByNode = {};
    routed.forEach(item => {
      const hops = [];
      for (let i = 0; i < item.pts.length - 1; i++) {
        const a = item.pts[i], b = item.pts[i + 1];
        if (Math.abs(a.y - b.y) < 0.5) {
          const x0 = Math.min(a.x, b.x), x1 = Math.max(a.x, b.x), y = a.y;
          vertSegs.forEach(vs => {
            if (vs.w === item.w) return;
            if (item.nodeId !== null && vs.nodeId !== null && item.nodeId === vs.nodeId) return;
            if (vs.x > x0 + 8 && vs.x < x1 - 8 && y > vs.y0 + 8 && y < vs.y1 - 8) {
              hops.push({ x: vs.x, y });
            }
          });
          const segLen = x1 - x0;
          if (item.nodeId && item.nodeId !== 0 && item.vVal !== null && segLen >= 40) {
            if (!bestBadgeByNode[item.nodeId] || segLen > bestBadgeByNode[item.nodeId].len) {
              bestBadgeByNode[item.nodeId] = { x: (x0 + x1) / 2, y: y - 7, len: segLen, v: item.vVal };
            }
          }
        }
      }

      ctx.strokeStyle = item.vVal === null
        ? '#10b981'
        : (item.nodeId === 0 ? '#3b82f6' : (Math.abs(item.vVal) > 8 ? '#ef4444' : (Math.abs(item.vVal) < 0.15 ? '#0ea5e9' : '#f59e0b')));
      ctx.lineWidth = 2.4;
      drawWireWithHops(item.pts, hops);
    });

    const pinDeg = {};
    wires.forEach(w => {
      [w.from, w.to].forEach(e => {
        const k = e.compId + ':' + e.pinIdx;
        pinDeg[k] = (pinDeg[k] || 0) + 1;
      });
    });
    ctx.fillStyle = '#10b981';
    Object.keys(pinDeg).forEach(k => {
      if (pinDeg[k] < 2) return;
      const [id, pi] = k.split(':').map(Number);
      const c = components.find(x => x.id === id);
      if (!c) return;
      const p = getPins(c)[pi];
      if (!p) return;
      ctx.beginPath(); ctx.arc(p.x, p.y, 4.4, 0, Math.PI * 2); ctx.fill();
    });

    if (wireStart) {
      ctx.strokeStyle = '#facc15'; ctx.lineWidth = 2.2; ctx.setLineDash([6, 4]);
      ctx.beginPath(); ctx.moveTo(wireStart.x, wireStart.y); ctx.lineTo(pointerWorld.x, wireStart.y); ctx.lineTo(pointerWorld.x, pointerWorld.y); ctx.stroke();
      ctx.setLineDash([]);
    }

    components.forEach(c => {
      drawComponent(c);
      getPins(c).forEach(p => {
        ctx.fillStyle = '#ef4444';
        ctx.beginPath(); ctx.arc(p.x, p.y, 3.6, 0, Math.PI * 2); ctx.fill();
      });
    });

    Object.values(bestBadgeByNode).forEach(b => {
      const txt = `${b.v.toFixed(2)}V`;
      ctx.save();
      ctx.font = 'bold 9.5px monospace';
      const tw = ctx.measureText(txt).width + 10;
      ctx.fillStyle = 'rgba(15,23,42,0.9)';
      ctx.fillRect(b.x - tw / 2, b.y - 11, tw, 14);
      ctx.strokeStyle = 'rgba(56,189,248,0.45)';
      ctx.lineWidth = 0.8;
      ctx.strokeRect(b.x - tw / 2, b.y - 11, tw, 14);
      ctx.fillStyle = '#38bdf8';
      ctx.textAlign = 'center';
      ctx.fillText(txt, b.x, b.y - 1);
      ctx.restore();
    });

    probes.forEach(pr => {
      const c = components.find(x => x.id === pr.compId);
      if (!c) return;
      const p = getPins(c)[pr.pinIdx];
      if (!p) return;
      ctx.fillStyle = pr.color; ctx.beginPath(); ctx.arc(p.x, p.y - 12, 5.8, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#fff'; ctx.font = 'bold 10px sans-serif'; ctx.textAlign = 'center';
      ctx.fillText(pr.label, p.x, p.y - 21);
      if (net) {
        const nv = nodeVoltagesLast[net.getNode(pr.compId, pr.pinIdx)];
        if (nv !== undefined) { ctx.fillStyle = '#facc15'; ctx.fillText(nv.toFixed(2) + ' V', p.x, p.y - 33); }
      }
    });

    ctx.restore();
  };

  window.tidyBoard = function () {
    if (!components.length) return;
    if (typeof saveUndo === 'function') saveUndo();
    components.forEach(c => {
      c.x = Math.round(c.x / 20) * 20;
      c.y = Math.round(c.y / 20) * 20;
    });
    if (typeof fitCircuit === 'function') fitCircuit();
    else draw();
    if (typeof setStatus === 'function') setStatus('✨ تم محاذاة وترتيب الدائرة على الشبكة');
  };

  function updateOverloadPill() {
    const motor = (typeof components !== 'undefined') ? components.find(c => c.type === 'MOTOR') : null;
    let pill = document.getElementById('motorOverloadFab');
    if (!motor) {
      if (pill) pill.style.display = 'none';
      return;
    }
    if (!pill) {
      pill = document.createElement('button');
      pill.id = 'motorOverloadFab';
      pill.className = 'btn';
      pill.style.cssText = 'position:fixed;bottom:124px;left:14px;z-index:9000;border-radius:999px;padding:9px 14px;font:700 13px system-ui;box-shadow:0 6px 18px #0008;cursor:pointer;';
      pill.onclick = () => {
        const m = components.find(c => c.type === 'MOTOR');
        if (!m) return;
        const overloaded = (Number(m.load) || 0) >= 0.15;
        m.load = overloaded ? 0.0 : 0.35;
        updateOverloadPill();
        if (typeof selected !== 'undefined' && selected && selected.id === m.id && typeof selectComponent === 'function') selectComponent(m);
        if (typeof runSim === 'function') runSim(false);
      };
      document.body.appendChild(pill);
    }
    const isOvl = (Number(motor.load) || 0) >= 0.15;
    pill.style.display = 'inline-flex';
    pill.style.background = isOvl ? 'linear-gradient(135deg,#dc2626,#991b1b)' : 'linear-gradient(135deg,#d97706,#b45309)';
    pill.style.borderColor = isOvl ? '#fca5a5' : '#fde68a';
    pill.textContent = isOvl ? '🔥 أوفرلود نشط (اضغط لإزالة الحمل)' : '⚡ اضغط أوفرلود على الماتور';
  }
  window.updateOverloadPill = updateOverloadPill;

  window.addEventListener('load', () => setTimeout(() => {
    const bbar = document.querySelector('.bottom-bar');
    if (bbar && !document.getElementById('tidyBtn')) {
      const b = document.createElement('button');
      b.id = 'tidyBtn'; b.className = 'btn'; b.textContent = '✨ ترتيب';
      b.title = 'محاذاة العناصر على الشبكة وتوسيط اللوحة';
      b.onclick = () => window.tidyBoard();
      bbar.insertBefore(b, bbar.lastElementChild);
    }
    setInterval(updateOverloadPill, 500);
  }, 260));
})();
