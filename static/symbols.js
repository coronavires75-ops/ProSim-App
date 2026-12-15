/* مكتبة رموز Proteus ISIS / IEEE-ANSI الكاملة — كل عنصر له رمز قياسي دقيق متطابق 100% مع getPins و solver.py */
function drawSymbolPro(c) {
  let t = c.type;
  if (t === 'TRIAC' && /SCR|BT15|TYN|2N506|C106|THYR/i.test(c.part || '')) t = 'SCR';

  const L = (x1, y1, x2, y2) => { ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke(); };
  const tri = (x1, y1, x2, y2, x3, y3) => { ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.lineTo(x3, y3); ctx.closePath(); ctx.stroke(); };
  const txt = (s, x, y, col, sz) => { ctx.save(); ctx.fillStyle = col || '#94a3b8'; ctx.font = `bold ${sz || 9}px monospace`; ctx.textAlign = 'center'; ctx.fillText(s, x, y); ctx.restore(); };
  const dot = (x, y, r) => { ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill(); };
  const box = (x, y, w, h, bg) => { ctx.fillStyle = bg || '#0b1120'; ctx.fillRect(x, y, w, h); ctx.strokeRect(x, y, w, h); };

  if (t === 'POT') {
    L(-40, 0, -22, 0);
    ctx.beginPath(); ctx.moveTo(-22, 0); ctx.lineTo(-18, -8); ctx.lineTo(-10, 8); ctx.lineTo(-2, -8); ctx.lineTo(6, 8); ctx.lineTo(14, -8); ctx.lineTo(22, 0); ctx.lineTo(40, 0); ctx.stroke();
    L(-14, 15, 14, -15);
    ctx.beginPath(); ctx.moveTo(14, -15); ctx.lineTo(6, -13); ctx.lineTo(12, -7); ctx.closePath(); ctx.fill();
    txt((c.pct ?? 50) + '%', 0, -17, '#f59e0b', 8);
    return true;
  }
  if (t === 'POT3') {
    L(-40, 0, -22, 0); L(22, 0, 40, 0);
    ctx.beginPath(); ctx.moveTo(-22, 0); ctx.lineTo(-18, -7); ctx.lineTo(-10, 7); ctx.lineTo(-2, -7); ctx.lineTo(6, 7); ctx.lineTo(14, -7); ctx.lineTo(22, 0); ctx.stroke();
    L(0, -30, 0, -10);
    ctx.beginPath(); ctx.moveTo(0, -7); ctx.lineTo(-5, -14); ctx.lineTo(5, -14); ctx.closePath(); ctx.fill();
    txt((c.pct ?? 50) + '%', 18, -16, '#f59e0b', 8);
    return true;
  }
  if (t === 'LDR') {
    ctx.save(); ctx.globalAlpha = 0.45; ctx.beginPath(); ctx.arc(0, 0, 21, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
    L(-40, 0, -18, 0);
    ctx.beginPath(); ctx.moveTo(-18, 0); ctx.lineTo(-14, -7); ctx.lineTo(-7, 7); ctx.lineTo(0, -7); ctx.lineTo(7, 7); ctx.lineTo(14, -7); ctx.lineTo(18, 0); ctx.lineTo(40, 0); ctx.stroke();
    L(-18, -22, -8, -12); L(-8, -12, -13, -12); L(-8, -12, -8, -17);
    L(-10, -26, 0, -16); L(0, -16, -5, -16); L(0, -16, 0, -21);
    return true;
  }
  if (t === 'NTC') {
    L(-40, 0, -22, 0); ctx.strokeRect(-22, -7, 44, 14); L(22, 0, 40, 0);
    L(-18, 14, -10, 14); L(-10, 14, 14, -14);
    txt('-t°', 16, -12, '#f59e0b', 8);
    return true;
  }
  if (t === 'FUSE') {
    L(-40, 0, -22, 0); L(22, 0, 40, 0);
    ctx.strokeRect(-22, -9, 44, 18);
    ctx.beginPath(); ctx.moveTo(-22, 0); ctx.bezierCurveTo(-10, -10, 10, 10, 22, 0); ctx.stroke();
    return true;
  }
  if (t === 'CELEC') {
    L(-40, 0, -5, 0); L(-5, -15, -5, 15); L(5, 0, 40, 0);
    ctx.beginPath(); ctx.arc(13, 0, 16, Math.PI * 0.72, Math.PI * 1.28, false); ctx.stroke();
    txt('+', -14, -9, '#ef4444', 11);
    return true;
  }
  if (t === 'Z') {
    L(-40, 0, -12, 0); L(12, 0, 40, 0);
    tri(-12, -11, 12, 0, -12, 11);
    ctx.beginPath(); ctx.moveTo(7, -14); ctx.lineTo(12, -11); ctx.lineTo(12, 11); ctx.lineTo(17, 14); ctx.stroke();
    return true;
  }
  if (t === 'LED') {
    const iLed = (typeof ledCurrents !== 'undefined' && ledCurrents[c.id]) ? Number(ledCurrents[c.id]) : 0;
    const lit = iLed > 0.0008;
    const p = String(c.part || '').toUpperCase();
    const col = p.includes('GREEN') ? '#22c55e' : (p.includes('BLUE') ? '#3b82f6' : (p.includes('YELLOW') ? '#facc15' : (p.includes('WHITE') ? '#f8fafc' : '#ef4444')));
    L(-40, 0, -12, 0); L(12, 0, 40, 0);
    ctx.beginPath(); ctx.moveTo(-12, -11); ctx.lineTo(12, 0); ctx.lineTo(-12, 11); ctx.closePath();
    if (lit) { ctx.save(); ctx.fillStyle = col; ctx.fill(); ctx.restore(); }
    ctx.stroke();
    L(12, -11, 12, 11);
    ctx.save(); if (lit) ctx.strokeStyle = col;
    L(2, -14, 11, -23); L(11, -23, 6, -23); L(11, -23, 11, -18);
    L(10, -10, 19, -19); L(19, -19, 14, -19); L(19, -19, 19, -14);
    ctx.restore();
    return true;
  }
  if (t === 'I') {
    L(-40, 0, -18, 0); L(18, 0, 40, 0);
    ctx.beginPath(); ctx.arc(0, 0, 18, 0, Math.PI * 2); ctx.fillStyle = '#0b1120'; ctx.fill(); ctx.stroke();
    L(-10, 0, 10, 0); ctx.beginPath(); ctx.moveTo(10, 0); ctx.lineTo(3, -5); ctx.lineTo(3, 5); ctx.closePath(); ctx.fill();
    return true;
  }
  if (t === 'AMMETER') {
    L(-40, 0, -18, 0); L(18, 0, 40, 0);
    ctx.beginPath(); ctx.arc(0, 0, 18, 0, Math.PI * 2); ctx.fillStyle = '#0b1120'; ctx.fill(); ctx.stroke();
    txt('A', 0, 5, '#10b981', 15); txt('+', -12, -8, '#ef4444', 9);
    return true;
  }
  if (t === 'VCVS' || t === 'VCCS') {
    L(-40, -16, -20, -16); L(-40, 16, -20, 16); L(40, -16, 20, -16); L(40, 16, 20, 16);
    ctx.beginPath(); ctx.moveTo(0, -24); ctx.lineTo(24, 0); ctx.lineTo(0, 24); ctx.lineTo(-24, 0); ctx.closePath();
    ctx.fillStyle = '#0b1120'; ctx.fill(); ctx.stroke();
    txt(t === 'VCVS' ? 'E' : 'G', 0, 4, '#facc15', 12);
    txt('+', -29, -19, '#ef4444', 8); txt('−', -29, 25, '#94a3b8', 8);
    txt('c+', 29, -19, '#38bdf8', 7); txt('c−', 29, 25, '#94a3b8', 7);
    return true;
  }
  if (t === 'CRYSTAL') {
    L(-40, 0, -11, 0); L(11, 0, 40, 0);
    L(-11, -13, -11, 13); L(11, -13, 11, 13);
    ctx.strokeRect(-6, -15, 12, 30);
    return true;
  }
  if (t === 'LAMP') {
    const pwr = (typeof simData !== 'undefined' && simData && simData.data && simData.data.powers) ? Number(simData.data.powers[c.id] || 0) : 0;
    L(-40, 0, -18, 0); L(18, 0, 40, 0);
    ctx.beginPath(); ctx.arc(0, 0, 18, 0, Math.PI * 2);
    ctx.fillStyle = pwr > 0.05 ? `rgba(250, 204, 21, ${Math.min(0.95, 0.25 + pwr / 6)})` : '#0b1120';
    ctx.fill(); ctx.stroke();
    L(-12, -12, 12, 12); L(-12, 12, 12, -12);
    return true;
  }
  if (t === 'BUZZER') {
    const pwr = (typeof simData !== 'undefined' && simData && simData.data && simData.data.powers) ? Number(simData.data.powers[c.id] || 0) : 0;
    L(-40, 0, -16, 0); L(16, 0, 40, 0);
    ctx.beginPath(); ctx.arc(0, 4, 16, Math.PI, 0, false); ctx.closePath();
    ctx.fillStyle = pwr > 0.01 ? '#78350f' : '#0b1120'; ctx.fill(); ctx.stroke();
    if (pwr > 0.01) {
      ctx.save(); ctx.strokeStyle = '#facc15';
      ctx.beginPath(); ctx.arc(0, -10, 8, Math.PI * 1.2, Math.PI * 1.8); ctx.stroke();
      ctx.beginPath(); ctx.arc(0, -10, 14, Math.PI * 1.2, Math.PI * 1.8); ctx.stroke();
      ctx.restore();
    }
    txt('BZ', 0, 2, '#e2e8f0', 8);
    return true;
  }
  if (t === 'WATTMETER') {
    box(-26, -26, 52, 52);
    [[-16, 'V+', -1], [16, 'V−', -1], [-16, 'I+', 1], [16, 'I−', 1]].forEach(([y, n, s]) => { L(s * 40, y, s * 26, y); txt(n, s * 15, y + 3, '#94a3b8', 8); });
    txt('W', 0, 7, '#facc15', 20); return true;
  }
  if (t === 'NE555_8') {
    box(-26, -36, 52, 72);
    const P = [[40, 30, 'GND', 1], [-40, -30, 'TRIG', -1], [40, 10, 'OUT', 1], [-40, 30, 'RST', -1], [-40, 10, 'CTRL', -1], [-40, -10, 'THR', -1], [40, -10, 'DIS', 1], [40, -30, 'VCC', 1]];
    P.forEach(([x, y, n, side]) => { L(x, y, side * 26, y); txt(n, side < 0 ? -15 : 15, y + 3, '#94a3b8', 7); });
    txt('555', 0, 4, '#e2e8f0', 12); return true;
  }
  if (t === 'NE555') {
    box(-26, -24, 52, 48);
    L(-40, -16, -26, -16); L(-40, 16, -26, 16); L(40, -16, 26, -16); L(40, 16, 26, 16);
    txt('TR', -16, -13, '#94a3b8', 7); txt('TH', -16, 19, '#94a3b8', 7); txt('DS', 16, -13, '#94a3b8', 7); txt('Q', 16, 19, '#94a3b8', 7);
    txt('555', 0, 4, '#e2e8f0', 11); return true;
  }
  if (t === 'VMETER') {
    L(-40, 0, -18, 0); L(18, 0, 40, 0); ctx.beginPath(); ctx.arc(0, 0, 18, 0, Math.PI * 2); ctx.fillStyle = '#0b1120'; ctx.fill(); ctx.stroke();
    txt('V', 0, 5, '#e2e8f0', 15); txt('+', -12, -8, '#f87171', 9); return true;
  }
  if (t === 'OSC') {
    ctx.fillStyle = '#0f291a'; ctx.fillRect(-26, -26, 58, 52); ctx.strokeRect(-26, -26, 58, 52); ctx.fillStyle = '#031208'; ctx.fillRect(-18, -20, 46, 34); ctx.strokeStyle = '#16a34a'; ctx.strokeRect(-18, -20, 46, 34);
    ctx.beginPath(); for (let i = 0; i <= 40; i++) { const x = -16 + i, y = -3 + Math.sin(i / 40 * Math.PI * 4) * 9; i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); } ctx.strokeStyle = '#facc15'; ctx.lineWidth = 1.4; ctx.stroke(); ctx.lineWidth = 2.2; ctx.strokeStyle = '#38bdf8';
    [[-18, 'A', '#facc15'], [-6, 'B', '#38bdf8'], [6, 'C', '#f87171'], [18, 'D', '#4ade80']].forEach(([y, n, col]) => { L(-40, y, -26, y); txt(n, -32, y - 2, col, 8); }); txt('OSC', 8, 23, '#94a3b8', 7); return true;
  }
  if (t === 'SCR') {
    L(20, -35, 20, -11); L(8, -11, 32, -11);
    tri(8, 13, 32, 13, 20, -11);
    L(20, 13, 20, 35);
    L(-40, 0, -6, 0); L(-6, 0, 12, -11);
    txt('K', 33, -26, '#94a3b8', 9); txt('A', 33, 30, '#94a3b8', 9); txt('G', -30, -6, '#94a3b8', 9);
    return true;
  }
  if (t === 'TRIAC') {
    L(20, -35, 20, -18); tri(8, -18, 32, -18, 20, 0); L(8, 0, 32, 0); tri(8, 18, 32, 18, 20, 0); L(20, 18, 20, 35);
    L(-40, 0, -6, 0); L(-6, 0, 12, 0); txt('MT1', 38, -26, '#94a3b8', 8); txt('MT2', 38, 32, '#94a3b8', 8); txt('G', -30, -6); return true;
  }
  if (t === 'GATE_FIRING') {
    box(-26, -18, 52, 36, '#1e1b4b');
    L(-40, 0, -26, 0); L(26, 0, 40, 0);
    txt(`α=${c.alpha ?? 60}°`, 0, 4, '#facc15', 10);
    txt('REF', -18, -6, '#94a3b8', 6); txt('G', 19, -6, '#4ade80', 7);
    return true;
  }
  if (t === 'RELAY_SPDT' || t === 'RELAY') {
    box(-26, -26, 52, 52);
    if (t === 'RELAY') { L(-40, -16, -26, -16); L(-40, 16, -26, 16); L(40, -16, 26, -16); L(40, 16, 26, 16); txt('COIL', -12, 3, '#94a3b8', 7); txt('NO', 15, 3, '#94a3b8', 7); }
    else { [-16, 0, 16].forEach(y => L(-40, y, -26, y)); L(40, -14, 26, -14); L(40, 14, 26, 14); txt('C+', -16, -12, '#94a3b8', 7); txt('COM', -12, 3, '#94a3b8', 7); txt('C−', -16, 20, '#94a3b8', 7); txt('NO', 16, -10, '#94a3b8', 7); txt('NC', 16, 18, '#94a3b8', 7); }
    ctx.strokeRect(-20, -8, 10, 16); return true;
  }
  if (t === 'UJT') {
    if (/PUT|6027|6028/i.test(c.part || '')) {
      L(20, -35, 20, -13); tri(8, -13, 32, -13, 20, 11); L(8, 11, 32, 11); L(20, 11, 20, 35); L(-40, 0, -6, 0); L(-6, 0, 14, -6);
      txt('A', 32, -26); txt('K', 32, 30); txt('G', -30, -6); txt('PUT', -12, 26, '#94a3b8', 8); return true;
    }
    ctx.save(); ctx.globalAlpha = 0.35; ctx.beginPath(); ctx.arc(8, 0, 25, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
    L(12, -20, 12, 20); L(12, -14, 20, -14); L(20, -14, 20, -35); L(12, 14, 20, 14); L(20, 14, 20, 35); L(-40, 0, -14, 0); L(-14, 0, 12, 8);
    ctx.beginPath(); ctx.moveTo(12, 8); ctx.lineTo(3, 9); ctx.lineTo(6, 2); ctx.closePath(); ctx.fill();
    txt('B2', 33, -26, '#94a3b8', 8); txt('B1', 33, 32, '#94a3b8', 8); txt('E', -30, -6); return true;
  }
  if (t === 'OPTOTRIAC' || t === 'OPTO') {
    box(-26, -26, 52, 52);
    L(-40, -16, -14, -16); L(-40, 16, -14, 16); L(-14, -16, -14, -6); L(-14, 16, -14, 6); tri(-20, -6, -8, -6, -14, 6); L(-20, 6, -8, 6);
    L(-4, -6, 4, -2); L(-4, 2, 4, 6); L(40, -16, 14, -16); L(40, 16, 14, 16); L(14, -16, 14, 16);
    if (t === 'OPTOTRIAC') { tri(8, -8, 20, -8, 14, 0); tri(8, 8, 20, 8, 14, 0); txt('MT1', 30, -20, '#94a3b8', 7); txt('MT2', 30, 26, '#94a3b8', 7); }
    else { txt('C', 30, -20, '#94a3b8', 7); txt('E', 30, 26, '#94a3b8', 7); }
    txt('A', -32, -20, '#94a3b8', 7); txt('K', -32, 26, '#94a3b8', 7); return true;
  }
  if (t === 'DIAC') {
    L(-40, 0, -14, 0); L(14, 0, 40, 0); tri(-14, -12, -14, 12, 0, 0); tri(14, -12, 14, 12, 0, 0); L(-14, -12, -14, 12); L(14, -12, 14, 12); return true;
  }
  if (t === 'Q') {
    const pnp = (c.pol || 'NPN') === 'PNP';
    ctx.save(); ctx.globalAlpha = 0.35; ctx.beginPath(); ctx.arc(2, 0, 27, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
    L(-40, 0, -10, 0); L(-10, -16, -10, 16); L(-10, -7, 20, -27); L(20, -27, 20, -35); L(-10, 7, 20, 27); L(20, 27, 20, 35);
    ctx.beginPath(); if (!pnp) { ctx.moveTo(20, 27); ctx.lineTo(12, 26); ctx.lineTo(17, 19); } else { ctx.moveTo(-10, 7); ctx.lineTo(-1, 9); ctx.lineTo(-4, 16); } ctx.closePath(); ctx.fill();
    txt('B', -30, -6); txt('C', 30, -30); txt('E', 30, 38); return true;
  }
  if (t === 'M') {
    const p = (c.pol || 'N') === 'P';
    L(-40, 0, -14, 0); L(-14, -16, -14, 16); [[-16, -8], [-4, 4], [8, 16]].forEach(([a, b]) => L(-6, a, -6, b));
    L(-6, -12, 20, -12); L(20, -12, 20, -35); L(-6, 12, 20, 12); L(20, 12, 20, 35); L(-6, 0, 20, 0); L(20, 0, 20, 12);
    ctx.beginPath(); if (!p) { ctx.moveTo(-6, 0); ctx.lineTo(2, -4); ctx.lineTo(2, 4); } else { ctx.moveTo(8, 0); ctx.lineTo(0, -4); ctx.lineTo(0, 4); } ctx.closePath(); ctx.fill();
    txt('G', -30, -6); txt('D', 30, -28); txt('S', 30, 34); return true;
  }
  if (t === 'TRF') {
    L(-40, -16, -14, -16); L(-40, 16, -14, 16); L(40, -16, 14, -16); L(40, 16, 14, 16);
    for (let k = 0; k < 4; k++) { ctx.beginPath(); ctx.arc(-14, -12 + k * 8, 4, -Math.PI / 2, Math.PI / 2); ctx.stroke(); ctx.beginPath(); ctx.arc(14, -12 + k * 8, 4, Math.PI / 2, -Math.PI / 2); ctx.stroke(); }
    L(-3, -18, -3, 18); L(3, -18, 3, 18); return true;
  }
  if (t === 'TRF_CT') {
    L(-40, -16, -14, -16); L(-40, 16, -14, 16);
    for (let k = 0; k < 4; k++) { ctx.beginPath(); ctx.arc(-14, -12 + k * 8, 4, -Math.PI / 2, Math.PI / 2); ctx.stroke(); }
    L(-3, -22, -3, 22); L(3, -22, 3, 22);
    L(40, -20, 14, -20); L(40, 0, 14, 0); L(40, 20, 14, 20);
    for (let k = 0; k < 2; k++) { ctx.beginPath(); ctx.arc(14, -15 + k * 10, 5, Math.PI / 2, -Math.PI / 2); ctx.stroke(); }
    for (let k = 0; k < 2; k++) { ctx.beginPath(); ctx.arc(14, 5 + k * 10, 5, Math.PI / 2, -Math.PI / 2); ctx.stroke(); }
    dot(14, 0, 2.5);
    txt('CT', 29, -4, '#3b82f6', 8); txt('S1', 29, -23, '#94a3b8', 7); txt('S2', 29, 28, '#94a3b8', 7);
    return true;
  }
  if (t === 'BRIDGE') {
    ctx.beginPath(); ctx.moveTo(0, -26); ctx.lineTo(26, 0); ctx.lineTo(0, 26); ctx.lineTo(-26, 0); ctx.closePath(); ctx.stroke();
    L(-40, -16, -18, -16); L(-18, -16, -13, -13); L(-40, 16, -18, 16); L(-18, 16, -13, 13); L(40, -16, 18, -16); L(18, -16, 13, -13); L(40, 16, 18, 16); L(18, 16, 13, 13);
    tri(-3, -17, 3, -17, 0, -11); tri(-3, 17, 3, 17, 0, 11); txt('~', -20, 4, '#38bdf8', 12); txt('+', 20, -18, '#f87171', 11); txt('−', 20, 24, '#94a3b8', 11); return true;
  }
  if (t === 'OP' || t === 'COMPARATOR' || t === 'PID') {
    tri(-26, -26, -26, 26, 30, 0); L(-40, -12, -26, -12); L(-40, 12, -26, 12); L(30, 0, 40, 0);
    txt(t === 'PID' ? 'SP' : '+', -19, -9, '#f87171', 10); txt(t === 'PID' ? 'FB' : '−', -19, 17, '#94a3b8', 10); if (t !== 'OP') txt(t === 'PID' ? 'PID' : 'CMP', -2, 3, '#e2e8f0', 9); return true;
  }
  if (['AND', 'OR', 'NAND', 'NOR', 'XOR', 'XNOR'].includes(t)) {
    const inv = /^(NAND|NOR|XNOR)$/.test(t), orLike = /OR$/.test(t); const xr = t === 'XOR' || t === 'XNOR';
    ctx.beginPath();
    if (!orLike) { ctx.moveTo(-22, -17); ctx.lineTo(2, -17); ctx.arc(2, 0, 17, -Math.PI / 2, Math.PI / 2); ctx.lineTo(-22, 17); ctx.closePath(); }
    else { ctx.moveTo(-24, -17); ctx.quadraticCurveTo(8, -17, 24, 0); ctx.quadraticCurveTo(8, 17, -24, 17); ctx.quadraticCurveTo(-12, 0, -24, -17); }
    ctx.stroke(); if (xr) { ctx.beginPath(); ctx.moveTo(-29, -17); ctx.quadraticCurveTo(-17, 0, -29, 17); ctx.stroke(); }
    L(-40, -12, -22, -12); L(-40, 12, -22, 12);
    const xe = orLike ? 24 : 19; if (inv) { ctx.beginPath(); ctx.arc(xe + 3.5, 0, 3.5, 0, Math.PI * 2); ctx.stroke(); L(xe + 7, 0, 40, 0); } else L(xe, 0, 40, 0);
    return true;
  }
  if (t === 'NOT' || t === 'BUF' || t === 'SCHMITT') {
    tri(-16, -15, -16, 15, 14, 0); L(-40, 0, -16, 0);
    if (t === 'NOT' || t === 'SCHMITT') { ctx.beginPath(); ctx.arc(17.5, 0, 3.5, 0, Math.PI * 2); ctx.stroke(); L(21, 0, 40, 0); } else L(14, 0, 40, 0);
    if (t === 'SCHMITT') { L(-11, 4, -5, 4); L(-5, 4, -3, -4); L(-3, -4, 3, -4); L(-9, 4, -7, -4); L(-7, -4, -3, -4); }
    return true;
  }
  if (t === 'DFF' || t === 'JKFF') {
    box(-26, -24, 52, 48);
    [-16, 0, 16].forEach(y => L(-40, y, -26, y)); [-14, 14].forEach(y => L(26, y, 40, y));
    L(-26, -4, -20, 0); L(-20, 0, -26, 4);
    txt(t === 'DFF' ? 'D' : 'J', -17, -13, '#38bdf8', 8); txt(t === 'DFF' ? 'R' : 'K', -17, 19, '#38bdf8', 8);
    txt('Q', 17, -11, '#4ade80', 8); txt('Q̅', 17, 17, '#f87171', 8); txt(t, 2, 3, '#e2e8f0', 9);
    return true;
  }
  if (t === 'COUNTER4') {
    box(-26, -28, 52, 56);
    L(-40, -14, -26, -14); L(-40, 14, -26, 14); L(-26, -18, -20, -14); L(-20, -14, -26, -10);
    [-21, -7, 7, 21].forEach((y, i) => { L(26, y, 40, y); txt('Q' + i, 17, y + 3, '#4ade80', 7); });
    txt('R', -17, 17, '#f87171', 8); txt('CNT4', -2, 3, '#e2e8f0', 8);
    return true;
  }
  if (t === 'MUX2') {
    ctx.beginPath(); ctx.moveTo(-24, -24); ctx.lineTo(24, -14); ctx.lineTo(24, 14); ctx.lineTo(-24, 24); ctx.closePath();
    ctx.fillStyle = '#0b1120'; ctx.fill(); ctx.stroke();
    L(-40, -12, -24, -12); L(-40, 12, -24, 12); L(0, 19, 0, 32); L(24, 0, 40, 0);
    txt('0', -16, -9, '#94a3b8', 8); txt('1', -16, 15, '#94a3b8', 8); txt('S', 8, 28, '#facc15', 8); txt('MUX', 2, 3, '#e2e8f0', 8);
    return true;
  }
  if (t === 'FULL_ADDER') {
    box(-26, -24, 52, 48);
    [-16, 0, 16].forEach(y => L(-40, y, -26, y)); [-14, 14].forEach(y => L(26, y, 40, y));
    txt('A', -18, -13, '#38bdf8', 8); txt('B', -18, 3, '#38bdf8', 8); txt('Ci', -16, 19, '#94a3b8', 7);
    txt('S', 18, -11, '#4ade80', 8); txt('Co', 16, 17, '#facc15', 7); txt('Σ', 0, 5, '#e2e8f0', 14);
    return true;
  }
  if (t === 'DAC4') {
    box(-26, -26, 52, 52);
    [-18, -6, 6, 18].forEach((y, i) => { L(-40, y, -26, y); txt('D' + i, -17, y + 3, '#38bdf8', 7); });
    L(26, 0, 40, 0); txt('OUT', 14, -4, '#4ade80', 7); txt('DAC', 4, 9, '#facc15', 9);
    return true;
  }
  if (t === 'MCU') {
    box(-28, -24, 56, 48, '#1e1b4b');
    ctx.beginPath(); ctx.arc(0, -24, 5, 0, Math.PI); ctx.stroke();
    L(-40, 0, -28, 0); L(28, 0, 40, 0);
    txt('A0', -19, 3, '#38bdf8', 7); txt('OUT', 18, 3, '#4ade80', 7);
    txt((c.part || 'MCU').slice(0, 9), 0, -7, '#facc15', 8); txt('VSM', 0, 16, '#94a3b8', 7);
    return true;
  }
  if (t === 'LOGIC_TOGGLE') {
    const hi = !!c.closed;
    L(16, 0, 38, 0); box(-18, -14, 34, 28, hi ? '#b91c1c' : '#1d4ed8');
    txt(hi ? '1' : '0', -1, 5, '#ffffff', 14); return true;
  }
  if (t === 'LOGIC_PROBE') {
    L(-38, 0, -16, 0);
    let stateTxt = '?', bg = '#1e293b';
    if (typeof simData !== 'undefined' && simData && simData.net && typeof nodeVoltagesLast !== 'undefined') {
      const nId = simData.net.getNode(c.id, 0);
      const v = nodeVoltagesLast[nId];
      if (v !== undefined) {
        if (v >= 2.5) { stateTxt = '1'; bg = '#b91c1c'; }
        else if (v <= 0.8) { stateTxt = '0'; bg = '#1d4ed8'; }
        else { stateTxt = 'X'; bg = '#a16207'; }
      }
    }
    box(-16, -14, 34, 28, bg); txt(stateTxt, 1, 5, '#ffffff', 14); return true;
  }
  if (t === 'LM35' || t === 'HCSR04') {
    L(18, 0, 38, 0); box(-24, -15, 42, 30, '#1e1b4b');
    txt(t === 'LM35' ? `${c.val}°C` : `${c.val}cm`, -3, 4, '#facc15', 9); return true;
  }
  if (t === 'BCD7') {
    box(-24, -28, 48, 56, '#090d16');
    [-16, -5, 5, 16].forEach(y => L(-40, y, -24, y));
    const d = (typeof bcdStats !== 'undefined' && bcdStats[c.id] !== undefined) ? (bcdStats[c.id] & 15) : 0;
    const MAP = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F, 0x77, 0x7C, 0x39, 0x5E, 0x79, 0x71];
    const mask = MAP[d] || 0;
    const segs = [[-10, -20, 10, -20], [12, -18, 12, -2], [12, 2, 12, 18], [-10, 20, 10, 20], [-12, 2, -12, 18], [-12, -18, -12, -2], [-10, 0, 10, 0]];
    ctx.save(); ctx.lineCap = 'round'; ctx.lineWidth = 3.5;
    segs.forEach(([x1, y1, x2, y2], bit) => { ctx.strokeStyle = (mask & (1 << bit)) ? '#ef4444' : '#1f2937'; L(x1, y1, x2, y2); });
    ctx.restore(); return true;
  }
  if (t === 'SW' || t === 'PUSH_BTN') {
    const closed = t === 'SW' ? c.closed !== false : !!c.closed;
    L(-40, 0, -14, 0); L(14, 0, 40, 0); dot(-14, 0, 2.6); dot(14, 0, 2.6);
    if (closed) L(-14, 0, 14, 0); else L(-14, 0, 11, -15);
    if (t === 'PUSH_BTN') { L(-3, -22, -3, closed ? -4 : -14); L(-9, -22, 3, -22); }
    return true;
  }
  if (t === 'SW_SPDT') {
    const up = c.closed !== false;
    L(-40, 0, -14, 0); L(14, -16, 40, -16); L(14, 16, 40, 16);
    dot(-14, 0, 2.8); dot(14, -16, 2.5); dot(14, 16, 2.5);
    L(-14, 0, 14, up ? -16 : 16); return true;
  }
  if (t === 'L') {
    L(-40, 0, -24, 0); L(24, 0, 40, 0);
    for (let k = 0; k < 4; k++) { ctx.beginPath(); ctx.arc(-18 + k * 12, 0, 6, Math.PI, 0); ctx.stroke(); } return true;
  }
  if (t === 'REG') {
    box(-26, -18, 52, 36, '#0f172a'); L(-40, 0, -26, 0); L(26, 0, 40, 0); L(0, 18, 0, 30);
    txt(c.part.slice(0, 8), 0, 4, '#e2e8f0', 10); txt('IN', -19, -6, '#94a3b8', 7); txt('OUT', 17, -6, '#94a3b8', 7); txt(/317|337/.test(c.part) ? 'ADJ' : 'GND', 9, 28, '#94a3b8', 7);
    return true;
  }
  return false;
}
