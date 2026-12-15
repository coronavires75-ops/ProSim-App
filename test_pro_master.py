"""اختبار النسخة النهائية عالية الدقة (ProSim Proteus Pro Master HD):
1. دائرة مشروع المستخدم الحقيقية: AC 220V + TRF_CT (12-0-12V) + 2x1N4007 + R_gate(2.2k) + SCR BT151 + Motor + Overload LED
   - تشغيل طبيعي + تحكم سرعة + أوفرلود + فحص ERC (0 أخطاء / 0 تحذيرات)
2. تصدير SPICE الكامل (إصلاح مشكلة الصورة): MOTOR + TRF_CT + SCR + REG + LOGIC تصدّر بدون NOT EXPORTED!
3. الوضع التلقائي الذكي (engine='auto'): يشغّل PROSPICE + ERC Doctor تلقائياً في كل محاكاة.
4. دقة HiDPI / Retina على البوردة + جميع العناصر الجديدة (TRF_CT, VCVS, VCCS, CRYSTAL BVD, LAMP, MUX2, FULL_ADDER, DAC4)."""
import os, sys, math
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import build_circuit
import circuit_doctor
import spice_export
import ngspice_bridge
import parts_db

passed = total = 0
def chk(name, cond, info=''):
    global passed, total
    total += 1
    ok = bool(cond)
    passed += ok
    print(f"[{'PASS ✅' if ok else 'FAIL ❌'}] {name}" + (f" | {info}" if info else ""))

print("=== ProSim Proteus Pro Master HD Verification ===")

def sim_ac_ct_scr_project(alpha_deg=30, load_nm=0.0):
    comps = [
        {'id': 1,  'type': 'V',      'part': 'AC-220V',          'pins': [1, 0],          'dc': 0, 'amp': 311, 'freq': 50, 'wave': 'sine'},
        {'id': 2,  'type': 'TRF_CT', 'part': 'TRAN-CT-12-0-12V', 'pins': [1, 0, 2, 0, 3], 'val': 0.0545},
        {'id': 3,  'type': 'D',      'part': '1N4007',           'pins': [2, 4]},
        {'id': 4,  'type': 'D',      'part': '1N4007',           'pins': [3, 4]},
        {'id': 5,  'type': 'R',      'part': 'R_gk',             'pins': [6, 5],          'val': '1k'},
        {'id': 6,  'type': 'SCR',    'part': 'BT151',            'pins': [5, 6, 4],       'vgt': 0.7, 'ih': 0.005, 'alpha': alpha_deg},
        {'id': 7,  'type': 'MOTOR',  'part': 'MOTOR-DC-12V',     'pins': [6, 7],          'load': load_nm},
        {'id': 8,  'type': 'D',      'part': '1N4007',           'pins': [7, 6]},
        {'id': 9,  'type': 'R',      'part': 'R_sense-5W',       'pins': [7, 0],          'val': '0.30'},
        {'id': 10, 'type': 'R',      'part': 'R_filt',           'pins': [7, 8],          'val': '470'},
        {'id': 11, 'type': 'CELEC',  'part': 'C_filt',           'pins': [8, 0],          'val': '100u'},
        {'id': 12, 'type': 'D',      'part': '1N4007',           'pins': [2, 9]},
        {'id': 13, 'type': 'CELEC',  'part': 'C_aux',            'pins': [9, 0],          'val': '220u'},
        {'id': 14, 'type': 'R',      'part': 'R_led',            'pins': [9, 10],         'val': '680'},
        {'id': 15, 'type': 'LED',    'part': 'LED-RED',          'pins': [10, 11],        'vf': 1.85},
        {'id': 16, 'type': 'Q',      'part': 'BC547',            'pins': [8, 11, 0],      'pol': 'NPN'},
    ]
    ck = build_circuit({'num_nodes': 11, 'components': comps}, seed=1)
    r = ck.run_transient(t_stop=0.8, dt_base=0.8 / 2400)
    return r, comps

r_norm, comps_norm = sim_ac_ct_scr_project(alpha_deg=30, load_nm=0.0)
i_led_norm = r_norm[2].get(15, 0.0) * 1000.0
rpm_norm = r_norm[5][7]['rpm']
chk('User Project [AC + Center-Tap + SCR α=30°, Normal Load=0]: Motor spins fast & Overload LED OFF',
    r_norm[-1] and rpm_norm > 600 and i_led_norm < 0.2, f'RPM={rpm_norm:.0f}, I_LED={i_led_norm:.3f}mA')

r_slow, _ = sim_ac_ct_scr_project(alpha_deg=90, load_nm=0.0)
rpm_slow = r_slow[5][7]['rpm']
chk('User Project [SCR Phase Control α=90°, Normal Load=0]: Speed drops smoothly & LED stays OFF',
    r_slow[-1] and 200 < rpm_slow < rpm_norm - 250 and r_slow[2].get(15, 0.0) * 1000.0 < 0.1,
    f'RPM@90°={rpm_slow:.0f} vs RPM@30°={rpm_norm:.0f}')

r_ovl, _ = sim_ac_ct_scr_project(alpha_deg=30, load_nm=0.35)
i_led_ovl = r_ovl[2].get(15, 0.0) * 1000.0
rpm_ovl = r_ovl[5][7]['rpm']
chk('User Project [AC + Center-Tap + SCR Overload Load=0.35]: Motor stalls & Overload LED lights (~17.5mA)',
    r_ovl[-1] and rpm_ovl < 50 and 12.0 <= i_led_ovl <= 25.0, f'RPM={rpm_ovl:.0f}, I_LED={i_led_ovl:.2f}mA')

erc = circuit_doctor.diagnose_circuit({'num_nodes': 11, 'components': comps_norm}, sim_result={'leds': {15: r_norm[2].get(15, 0.0)}, 'powers': r_norm[3]})
chk('User Project [ERC Health Check]: ZERO errors & ZERO warnings',
    erc['counts']['errors'] == 0 and erc['counts']['warnings'] == 0,
    f"errors={erc['counts']['errors']}, warnings={erc['counts']['warnings']}")

# Screenshot fix check: MOTOR + TRF_CT + SCR circuit exports 100% cleanly to ngspice with ZERO NOT EXPORTED!
ok_sp, unsup_sp, net_sp = ngspice_bridge.check_spice_compatibility({'num_nodes': 11, 't_stop': 0.8, 'components': comps_norm})
chk('Screenshot Fix [SPICE Export MOTOR + TRF_CT + SCR]: 100% compatible with ngspice (0 NOT EXPORTED)',
    ok_sp and not unsup_sp and 'Bemf7' in net_sp and 'Cj7' in net_sp and 'L2s2' in net_sp, unsup_sp)

# Also verify REG, Logic Gates, Relay, Opto, Comparator export cleanly to ngspice
mixed_sp = {'num_nodes': 6, 'components': [
    {'id': 1, 'type': 'VCC', 'part': 'V', 'pins': [1], 'val': 12},
    {'id': 2, 'type': 'REG', 'part': '7805', 'pins': [1, 0, 2], 'val': 5},
    {'id': 3, 'type': 'AND', 'part': '74HC08', 'pins': [2, 2, 3]},
    {'id': 4, 'type': 'COMPARATOR', 'part': 'LM393', 'pins': [2, 0, 4], 'val': 5},
    {'id': 5, 'type': 'RELAY', 'part': 'RLY-5V', 'pins': [2, 0, 1, 5], 'val': 5},
    {'id': 6, 'type': 'MOTOR', 'part': 'MOTOR-DC-12V', 'pins': [5, 0], 'load': 0.0},
]}
ok_mix, unsup_mix, _ = ngspice_bridge.check_spice_compatibility(mixed_sp)
chk('SPICE Export [REG + AND + COMPARATOR + RELAY + MOTOR]: 100% compatible with ngspice', ok_mix and not unsup_mix, unsup_mix)

# Standalone TRF_CT check
ck_ct = build_circuit({'num_nodes': 3, 'components': [
    {'id': 1, 'type': 'V', 'part': 'AC', 'pins': [1, 0], 'dc': 0, 'amp': 100, 'freq': 50},
    {'id': 2, 'type': 'TRF_CT', 'part': 'TRAN-CT', 'pins': [1, 0, 2, 0, 3], 'val': 0.1},
    {'id': 3, 'type': 'R', 'part': 'R1', 'pins': [2, 0], 'val': '1k'},
    {'id': 4, 'type': 'R', 'part': 'R2', 'pins': [3, 0], 'val': '1k'},
]}, seed=1)
r_ct = ck_ct.run_transient(t_stop=0.04, dt_base=0.04 / 1200)
s1 = np.array(r_ct[1][2][600:]); s2 = np.array(r_ct[1][3][600:])
chk('New Component [TRF_CT 5-Pin Center-Tap]: S1=+10Vpk, S2=-10Vpk (exact 180° opposite phase)',
    abs(s1.max() - 10.0) < 0.05 and float(np.max(np.abs(s1 + s2))) < 0.05)

# VCVS, VCCS, CRYSTAL BVD, LAMP, MUX2, FULL_ADDER, DAC4
ck = build_circuit({'num_nodes': 2, 'components': [
    {'id': 1, 'type': 'VCC', 'part': 'V', 'pins': [1], 'val': 2.0},
    {'id': 2, 'type': 'VCVS', 'part': 'VCVS', 'pins': [2, 0, 1, 0], 'gain': 3.5},
    {'id': 3, 'type': 'R', 'part': 'R', 'pins': [2, 0], 'val': '1k'},
]}, seed=1)
chk('New Component [VCVS]: 2V * 3.5 = 7.0V', abs(ck.run_transient(t_stop=1e-3, dt_base=1e-5)[1][2][-1] - 7.0) < 1e-3)

ck = build_circuit({'num_nodes': 2, 'components': [
    {'id': 1, 'type': 'VCC', 'part': 'V', 'pins': [1], 'val': 2.0},
    {'id': 2, 'type': 'VCCS', 'part': 'VCCS', 'pins': [0, 2, 1, 0], 'gain': 0.01},
    {'id': 3, 'type': 'R', 'part': 'R', 'pins': [2, 0], 'val': '1k'},
]}, seed=1)
chk('New Component [VCCS]: 2V * 10mS * 1kΩ = 20.0V', abs(ck.run_transient(t_stop=1e-3, dt_base=1e-5)[1][2][-1] - 20.0) < 1e-2)

ck = build_circuit({'num_nodes': 2, 'components': [
    {'id': 1, 'type': 'V', 'part': 'AC', 'pins': [1, 0], 'dc': 0, 'amp': 1, 'freq': 1e6},
    {'id': 2, 'type': 'CRYSTAL', 'part': 'CRYSTAL-1MHz', 'pins': [1, 2], 'val': '1M'},
    {'id': 3, 'type': 'R', 'part': 'R', 'pins': [2, 0], 'val': '50'},
]}, seed=1)
f_x, m_x, _, _ = ck.run_ac_bode_and_stability(f_start=999990.0, f_stop=1000010.0, points=201)
ipk_x = int(np.argmax(m_x[1]))
chk('New Component [CRYSTAL BVD]: exact 1.000000 MHz resonance & -3.52dB peak',
    abs(f_x[ipk_x] - 1e6) < 1.0 and abs(m_x[1][ipk_x] - 20.0 * math.log10(50.0 / 75.0)) < 0.2)

ck = build_circuit({'num_nodes': 1, 'components': [
    {'id': 1, 'type': 'VCC', 'part': 'V', 'pins': [1], 'val': 12.0},
    {'id': 2, 'type': 'LAMP', 'part': 'LAMP-12V-10W', 'pins': [1, 0], 'val': 14.4, 'vnom': 12.0},
]}, seed=1)
chk('New Component [LAMP]: 12V on 14.4Ω dissipates 10.0W', abs(ck.run_transient(t_stop=1e-3, dt_base=1e-5)[3][2] - 10.0) < 0.1)

for sel_v, exp_v in ((5.0, 5.0), (0.0, 0.0)):
    ck = build_circuit({'num_nodes': 4, 'components': [
        {'id': 1, 'type': 'VCC', 'part': 'V', 'pins': [1], 'val': 5.0},
        {'id': 2, 'type': 'V', 'part': 'V', 'pins': [2, 0], 'dc': sel_v},
        {'id': 3, 'type': 'MUX2', 'part': '74HC157-MUX2', 'pins': [0, 1, 2, 3]},
        {'id': 4, 'type': 'R', 'part': 'R', 'pins': [3, 0], 'val': '10k'},
    ]}, seed=1)
    chk(f'New Component [MUX2]: SEL={sel_v}V -> Y={exp_v}V', abs(ck.run_transient(t_stop=1e-3, dt_base=1e-5)[1][3][-1] - exp_v) < 0.1)

ck = build_circuit({'num_nodes': 3, 'components': [
    {'id': 1, 'type': 'VCC', 'part': 'V', 'pins': [1], 'val': 5.0},
    {'id': 2, 'type': 'FULL_ADDER', 'part': '74HC283', 'pins': [1, 1, 1, 2, 3]},
    {'id': 3, 'type': 'R', 'part': 'R', 'pins': [2, 0], 'val': '10k'},
    {'id': 4, 'type': 'R', 'part': 'R', 'pins': [3, 0], 'val': '10k'},
]}, seed=1)
r_fa = ck.run_transient(t_stop=1e-3, dt_base=1e-5)[1]
chk('New Component [FULL_ADDER]: 1+1+1 -> SUM=5V, Cout=5V', r_fa[2][-1] > 4.8 and r_fa[3][-1] > 4.8)

ck = build_circuit({'num_nodes': 2, 'components': [
    {'id': 1, 'type': 'VCC', 'part': 'V', 'pins': [1], 'val': 5.0},
    {'id': 2, 'type': 'DAC4', 'part': 'DAC-4BIT-R2R', 'pins': [0, 1, 0, 1, 2], 'vref': 5.0},
    {'id': 3, 'type': 'R', 'part': 'R', 'pins': [2, 0], 'val': '100k'},
]}, seed=1)
chk('New Component [DAC4]: code 1010 = 3.125V', abs(ck.run_transient(t_stop=1e-3, dt_base=1e-5)[1][2][-1] - 3.125) < 0.02)

# HiDPI Retina Canvas & Automatic Engine Mode UI checks
html = open(os.path.join(ROOT, 'templates/index.html'), encoding='utf-8').read()
spjs = open(os.path.join(ROOT, 'static/schematic_pro.js'), encoding='utf-8').read()
pujs = open(os.path.join(ROOT, 'static/proteus_ultra.js'), encoding='utf-8').read()
chk('HiDPI/Retina Canvas: devicePixelRatio scaling enabled in index.html & schematic_pro.js',
    'window.devicePixelRatio' in html and 'ctx.setTransform(dpr, 0, 0, dpr, 0, 0)' in html and 'ctx.setTransform(dpr, 0, 0, dpr, 0, 0)' in spjs)
chk('Auto-Engine Mode: proteus_ultra.js defaults to auto & auto-updates Doctor + SPICE badges',
    "'auto'" in pujs and 'sd.doctor' in pujs and 'sd.spice_verify' in pujs)
chk('parts_db: TRAN-CT-12-0-12V searchable in catalog', parts_db.search_catalog(query='TRAN-CT', limit=5)['total_matched'] >= 2)

print(f"\nSummary: {passed}/{total} Pro Master HD tests passed.")
sys.exit(0 if passed == total else 1)
