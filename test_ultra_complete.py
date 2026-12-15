"""اختبارات النسخة الكاملة ProSim Proteus Ultra (جميع المحركات + مكتبة Proteus + المحرك المزدوج + الفحص الذكي).
تشغيل: python3 test_ultra_complete.py"""
import os, sys, math
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import parts_db
import models
from solver import ProCircuitSolver
import circuit_doctor
import spice_export
import ngspice_bridge

passed = total = 0
def chk(name, cond, info=''):
    global passed, total
    total += 1
    ok = bool(cond)
    passed += ok
    print(f"[{'PASS ✅' if ok else 'FAIL ❌'}] {name}" + (f" | {info}" if info else ""))

print("=== ProSim Proteus Ultra Complete Verification ===")

# 1. Catalog & Motors coverage
chk('parts_db: catalog loaded (>45,000 parts)', len(parts_db.CATALOG) > 45000, f"total={len(parts_db.CATALOG)}")
motors_in_db = [x for x in parts_db.CATALOG if x['type'] == 'MOTOR']
chk('parts_db: >= 30 Proteus motors available', len(motors_in_db) >= 30, f"motors={len(motors_in_db)}")

for q in ('MOTOR-DC-12V', 'MOTOR-SERVO-SG90', 'MOTOR-STEPPER-BIPOLAR-NEMA17', 'MOTOR-BLDC-3PH-2200KV',
          'MOTOR-INDUCTION-3PH-380V', 'MOTOR-UNIVERSAL-220V', 'IRLZ44N', '1N34A', 'TLC555', 'OSCILLOSCOPE', 'DC-VOLTMETER'):
    res = parts_db.search_catalog(query=q, limit=5)
    chk(f'parts_db search: {q}', res['total_matched'] >= 1, res['items'][0]['part'] if res['items'] else 'missing')

# Verify DC-VOLTMETER is VMETER and NE555 is NE555_8
vm = parts_db.search_catalog(query='DC-VOLTMETER', limit=1)['items'][0]
chk('parts_db: DC-VOLTMETER uses VMETER type', vm['type'] == 'VMETER', vm['type'])
n555 = [x for x in parts_db.CATALOG if x['part'] == 'NE555'][0]
chk('parts_db: NE555 uses real 8-pin NE555_8 type', n555['type'] == 'NE555_8', n555['type'])

# 2. Authentic SPICE models coverage in models.py
for part_nm, expected_kind in [('1N34A', 'D'), ('MBR1645', 'D'), ('BC337', 'NPN'), ('TIP120', 'NPN'),
                                ('MJ2955', 'PNP'), ('IRLZ44N', 'NMOS'), ('IRF4905', 'PMOS'), ('J201', 'NMOS'), ('IRG4PC50U', 'NMOS')]:
    chk(f'models.LIB authentic SPICE model: {part_nm}', part_nm in models.LIB and models.LIB[part_nm]['kind'] == expected_kind)

# 3. Simulate EVERY major Proteus motor family in solver.py
motor_tests = [
    ('MOTOR-DC-12V', 12.0, 0.0, 0.0),
    ('MOTOR-775-24V', 24.0, 0.0, 0.0),
    ('MOTOR-N20-GEAR', 6.0, 0.0, 0.0),
    ('MOTOR-SHUNT-24V', 24.0, 0.0, 0.0),
    ('MOTOR-SERIES-24V', 24.0, 0.0, 0.0),
    ('MOTOR-BLDC-24V', 24.0, 0.0, 0.0),
    ('MOTOR-STEPPER-BIPOLAR-NEMA17', 12.0, 0.0, 0.0),
    ('MOTOR-SERVO-SG90', 2.5, 0.0, 0.0),
    ('MOTOR-UNIVERSAL-220V', 0.0, 311.0, 50.0),
    ('MOTOR-INDUCTION-3PH-380V', 0.0, 311.0, 50.0),
    ('MOTOR-SYNCHRONOUS-3PH', 0.0, 311.0, 50.0),
]
for mpart, dc, amp, freq in motor_tests:
    ck = ProCircuitSolver(num_nodes=1)
    ck.add_vsource(1, 0, dc=dc, amp=amp, freq=freq, wave='sine')
    ck.add_motor(1, 0, part=mpart, load_torque=0.0, id_tag=10)
    r = ck.run_transient(t_stop=0.06, dt_base=0.06 / 600)
    ms = r[5][10]
    converged = r[-1]
    if 'SERVO' in mpart:
        chk(f'Motor sim ({mpart}): servo moves toward ~90deg', converged and 40.0 <= ms['angle'] <= 115.0, f"angle={ms['angle']:.1f}°")
    else:
        chk(f'Motor sim ({mpart}): spins up cleanly', converged and ms['rpm'] > 10.0 and ms['current'] > 0.01, f"rpm={ms['rpm']:.0f}, I={ms['current']:.2f}A")

# 4. Germanium 1N34A forward drop check (~0.30V vs Silicon 0.7V)
ck_ge = ProCircuitSolver(num_nodes=2)
mp_ge, note_ge = models.resolve({}, 'D', '1N34A', None)
ck_ge.add_vsource(1, 0, dc=5.0); ck_ge.add_resistor(1, 2, 1000.0)
ck_ge.add_element({'type': 'D', 'pins': [2, 0], 'part': '1N34A', **mp_ge})
vd_ge = ck_ge.run_transient(t_stop=1e-3, dt_base=1e-5)[1][2][-1]
chk('Germanium 1N34A Vf ≈ 0.30V (not Silicon 0.7V)', 0.22 <= vd_ge <= 0.38, f"Vf={vd_ge:.3f}V")

# 5. Logic-level IRLZ44N MOSFET turns on strongly at Vgs=5V
ck_mos = ProCircuitSolver(num_nodes=3)
mp_m, _ = models.resolve({}, 'M', 'IRLZ44N', None)
ck_mos.add_vsource(1, 0, dc=12.0); ck_mos.add_vsource(2, 0, dc=5.0)
ck_mos.add_resistor(1, 3, 10.0)
ck_mos.add_element({'type': 'M', 'pins': [2, 3, 0], 'part': 'IRLZ44N', **{k: mp_m[k] for k in ('vth', 'kp', 'lambda', 'pol')}})
vd_m = ck_mos.run_transient(t_stop=1e-3, dt_base=1e-5)[1][3][-1]
chk('Logic-level IRLZ44N @ Vgs=5V pulls drain < 0.5V', vd_m < 0.5, f"Vds={vd_m:.3f}V")

# 6. Check HTML / SW / Workflow wiring
html = open(os.path.join(ROOT, 'templates/index.html'), encoding='utf-8').read()
chk('index.html loads proteus_ultra.js', 'proteus_ultra.js' in html)
sw = open(os.path.join(ROOT, 'service-worker.js'), encoding='utf-8').read()
chk('service-worker.js caches proteus_ultra.js (v4)', any(v in sw for v in ('prosim-shell-v8', 'prosim-shell-v7', 'prosim-shell-v6', 'prosim-shell-v5', 'prosim-shell-v4')) and 'proteus_ultra.js' in sw)
yml = open(os.path.join(ROOT, '.github/workflows/build_all.yml'), encoding='utf-8').read()
chk('build_all.yml bundles ngspice_bridge & circuit_doctor for EXE & iOS',
    '--hidden-import=ngspice_bridge' in yml and '--hidden-import=circuit_doctor' in yml and 'ngspice_bridge.py' in yml and 'circuit_doctor.py' in yml and 'proteus_engines.py' in yml)

print(f"\nSummary: {passed}/{total} Complete Ultra tests passed.")
sys.exit(0 if passed == total else 1)
