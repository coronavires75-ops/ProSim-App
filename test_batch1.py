"""اختبارات الدفعة الأولى (الباك إند + العقل):
- spice_export (BRIDGE, AMMETER, SW_SPDT, UIC, meters)
- ngspice_bridge (status, compatibility, deck generation, wrdata parsing, waveform comparison)
- circuit_doctor (ERC, LED E24 auto-resistor calculator, thermal overload, BOM + CSV)
- sketch_ai (model priority & model name reporting)
تشغيل: python3 test_batch1.py"""
import os, sys, json, math, tempfile
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import spice_export
import ngspice_bridge
import circuit_doctor
import sketch_ai

passed = total = 0

def chk(name, cond, info=''):
    global passed, total
    total += 1
    ok = bool(cond)
    passed += ok
    print(f"[{'PASS ✅' if ok else 'FAIL ❌'}] {name}" + (f" | {info}" if info else ""))

print("=== Batch 1 Verification (ngspice_bridge + circuit_doctor + spice_export + sketch_ai) ===")

# 1. spice_export enhancements
rc_br = {
    'num_nodes': 4, 't_stop': 0.04, 'uic': True,
    'components': [
        {'id': 1, 'type': 'V', 'part': 'AC', 'pins': [1, 2], 'dc': 0, 'amp': 17, 'freq': 50, 'wave': 'sine'},
        {'id': 2, 'type': 'BRIDGE', 'part': 'KBP206', 'pins': [1, 2, 3, 0]},
        {'id': 3, 'type': 'AMMETER', 'part': 'A', 'pins': [3, 4]},
        {'id': 4, 'type': 'R', 'part': 'R', 'pins': [4, 0], 'val': '100'},
        {'id': 5, 'type': 'VMETER', 'part': 'VM', 'pins': [4, 0]},
        {'id': 6, 'type': 'OSC', 'part': 'OSC', 'pins': [1, 4, 0, 0]},
    ]
}
net = spice_export.spice_netlist(rc_br)
chk('spice_export: BRIDGE exported as 4 diodes', all(f'D2{x} ' in net for x in 'abcd'))
chk('spice_export: AMMETER exported as 0V source', 'Vam3 3 4 DC 0' in net)
chk('spice_export: VMETER/OSC ignored silently (no NOT EXPORTED)', 'NOT EXPORTED' not in net)
chk('spice_export: UIC flag propagated to .tran', ' uic' in net)

# 2. ngspice_bridge
st = ngspice_bridge.ngspice_status()
chk('ngspice_bridge: status dict well-formed', isinstance(st['available'], bool) and 'termux' in st['install_hint'])
compat_ok, unsup, _ = ngspice_bridge.check_spice_compatibility(rc_br)
chk('ngspice_bridge: BRIDGE+AMMETER+VMETER circuit is SPICE-compatible', compat_ok and not unsup, unsup)

mcu_ckt = {'num_nodes': 2, 'components': [{'id': 1, 'type': 'MCU', 'part': 'ATmega328P', 'pins': [1, 2]}]}
compat_bad, unsup_bad, _ = ngspice_bridge.check_spice_compatibility(mcu_ckt)
chk('ngspice_bridge: MCU flagged as unsupported for direct SPICE', (not compat_bad) and len(unsup_bad) == 1)

deck_tr = ngspice_bridge.build_ngspice_deck(rc_br, mode='transient', out_path='/tmp/o.txt')
chk('ngspice_bridge: transient deck has wrdata v(1)..v(4) & i(Vam3)', 'wrdata /tmp/o.txt v(1) v(2) v(3) v(4) i(Vam3)' in deck_tr)
deck_ac = ngspice_bridge.build_ngspice_deck(rc_br, mode='bode', out_path='/tmp/ac.txt')
chk('ngspice_bridge: bode deck injects AC 1 & .ac', ' AC 1' in deck_ac and '.ac dec ' in deck_ac and 'vr(1) vi(1)' in deck_ac)

# Test parse_wrdata_matrix for both formats (singlescale and paired)
with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as tf1:
    tf1.write("0.0 1.0 2.0\n0.001 1.5 2.5\n0.002 2.0 3.0\n")
    p1 = tf1.name
with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as tf2:
    tf2.write("0.0 1.0 0.0 2.0\n0.001 1.5 0.001 2.5\n0.002 2.0 0.002 3.0\n")
    p2 = tf2.name
try:
    t_s, c_s = ngspice_bridge.parse_wrdata_matrix(p1, 2)
    t_p, c_p = ngspice_bridge.parse_wrdata_matrix(p2, 2)
    chk('ngspice_bridge: parse_wrdata singlescale format', len(t_s) == 3 and abs(c_s[1][-1] - 3.0) < 1e-9)
    chk('ngspice_bridge: parse_wrdata paired format', len(t_p) == 3 and abs(c_p[1][-1] - 3.0) < 1e-9)
finally:
    os.unlink(p1); os.unlink(p2)

# Test compare_waveforms
tt = np.linspace(0, 0.02, 500)
y_a = 10.0 * np.sin(2 * math.pi * 50 * tt)
y_b = 10.01 * np.sin(2 * math.pi * 50 * tt)
cmp_r = ngspice_bridge.compare_waveforms(tt, [y_a], tt, [y_b])
chk('ngspice_bridge: compare_waveforms EXACT match (<0.5% RMS)', cmp_r['verdict'] == 'EXACT' and cmp_r['match_pct'] > 99.8, f"match={cmp_r['match_pct']}%")

# 3. circuit_doctor (ERC + LED Calculator + Thermal + BOM)
# 3a. Healthy circuit
healthy = {
    'num_nodes': 2,
    'components': [
        {'id': 1, 'type': 'V', 'part': 'DC-5V', 'pins': [1, 0], 'dc': 5},
        {'id': 2, 'type': 'R', 'part': 'RES', 'pins': [1, 2], 'val': '220'},
        {'id': 3, 'type': 'LED', 'part': 'LED-RED', 'pins': [2, 0], 'vf': 1.85},
    ]
}
rep_ok = circuit_doctor.diagnose_circuit(healthy, sim_result={'leds': {'3': 0.014}, 'powers': {'2': 0.045}})
chk('circuit_doctor: healthy LED circuit scores 100', rep_ok['score'] == 100 and rep_ok['health'] == 'healthy', rep_ok['issues'])
chk('circuit_doctor: BOM has 3 parts & CSV header', rep_ok['total_parts'] == 3 and 'Designators' in rep_ok['bom_csv'])

# 3b. LED directly across 5V without resistor -> recommends 220Ω (E24)
bad_led = {
    'num_nodes': 1,
    'components': [
        {'id': 1, 'type': 'V', 'part': 'DC-5V', 'pins': [1, 0], 'dc': 5},
        {'id': 2, 'type': 'LED', 'part': 'LED-RED', 'pins': [1, 0], 'vf': 1.85},
    ]
}
rep_led = circuit_doctor.diagnose_circuit(bad_led)
led_err = next((x for x in rep_led['issues'] if x['code'] == 'LED_NO_RESISTOR'), None)
chk('circuit_doctor: detects unprotected LED & calculates 220Ω E24', led_err is not None and '220Ω' in (led_err['fix'] or '') and 2 in rep_led['fault_ids'], led_err['fix'] if led_err else 'None')

# 3c. Missing GND + floating SCR pin + shorted source + thermal overload
broken = {
    'num_nodes': 4,
    'components': [
        {'id': 1, 'type': 'V', 'part': 'DC-12V', 'pins': [1, 1], 'dc': 12},
        {'id': 2, 'type': 'SCR', 'part': 'BT151', 'pins': [1, 2, 3]},
        {'id': 3, 'type': 'R', 'part': 'R1', 'pins': [2, 4], 'val': '10'},
    ]
}
rep_brk = circuit_doctor.diagnose_circuit(broken, sim_result={'powers': {'3': 2.5}})
codes = {x['code'] for x in rep_brk['issues']}
chk('circuit_doctor: detects NO_GND, SHORT_SOURCE, FLOATING_PIN, THERMAL_OVERLOAD',
    {'NO_GND', 'SHORT_SOURCE', 'FLOATING_PIN', 'THERMAL_OVERLOAD'}.issubset(codes), sorted(codes))

# 3d. Parallel conflicting sources
par_v = {
    'num_nodes': 1,
    'components': [
        {'id': 1, 'type': 'VCC', 'part': 'VCC+5V', 'pins': [1], 'val': 5},
        {'id': 2, 'type': 'VCC', 'part': 'VCC+12V', 'pins': [1], 'val': 12},
    ]
}
rep_pv = circuit_doctor.diagnose_circuit(par_v)
chk('circuit_doctor: detects PARALLEL_VSOURCE conflict', any(x['code'] == 'PARALLEL_VSOURCE' for x in rep_pv['issues']))

# 4. sketch_ai upgrades
chk('sketch_ai: strong vision models prioritized before lite',
    sketch_ai.DEFAULT_MODELS.index('gemini-2.5-flash') < sketch_ai.DEFAULT_MODELS.index('gemini-3.5-flash-lite'),
    sketch_ai.DEFAULT_MODELS)
chk('sketch_ai: rule 13 completeness check in PROMPT', 'COMPLETENESS CHECK' in sketch_ai.PROMPT)

with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as mf:
    json.dump({
        'title': 'RC', 'components': [
            {'id': 1, 'type': 'V', 'dc': 5, 'nets': {'+': 'A', '-': '0'}},
            {'id': 2, 'type': 'R', 'val': '1k', 'nets': {'1': 'A', '2': '0'}}
        ]
    }, mf)
    mock_path = mf.name
try:
    os.environ['PROSIM_SKETCH_MOCK'] = mock_path
    r_sk = sketch_ai.analyze_sketch_hybrid(b'\x89PNG fake', mime_type='image/png')
    chk('sketch_ai: analyze_sketch_hybrid returns model metadata', r_sk.get('success') and r_sk.get('model') == 'mock')
finally:
    os.environ.pop('PROSIM_SKETCH_MOCK', None)
    os.unlink(mock_path)

print(f"\nSummary: {passed}/{total} Batch 1 tests passed.")
sys.exit(0 if passed == total else 1)
