"""اختبار النسخة الاحترافية النهائية (ProSim Proteus Pro Master):
1. دائرة مشروع المستخدم (تحكم سرعة الماتور + لمبة الأوفرلود)
2. جميع العناصر المضافة (VCVS, VCCS, CRYSTAL BVD, LAMP, BUZZER, LOGIC_PROBE, MUX2, FULL_ADDER, DAC4)
3. التحقق من إصلاح رمز SCR وتكامل الواجهة و SPICE."""
import os, sys, math
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import build_circuit
import circuit_doctor
import spice_export

passed = total = 0
def chk(name, cond, info=''):
    global passed, total
    total += 1
    ok = bool(cond)
    passed += ok
    print(f"[{'PASS ✅' if ok else 'FAIL ❌'}] {name}" + (f" | {info}" if info else ""))

print("=== ProSim Proteus Pro Master Verification ===")

def sim_user_project(pot_pct=85, load_nm=0.0):
    comps = [
        {'id': 1,  'type': 'V',     'part': 'DC-12V',       'pins': [1, 0],    'dc': 12, 'amp': 0, 'freq': 0, 'wave': 'sine'},
        {'id': 2,  'type': 'POT3',  'part': 'POT-B10K',     'pins': [0, 1, 2], 'val': '10k', 'pct': pot_pct},
        {'id': 3,  'type': 'M',     'part': 'IRFZ44N',      'pins': [2, 1, 3], 'pol': 'N'},
        {'id': 4,  'type': 'MOTOR', 'part': 'MOTOR-DC-12V', 'pins': [3, 4],    'load': load_nm},
        {'id': 5,  'type': 'D',     'part': '1N4007',       'pins': [4, 3]},
        {'id': 6,  'type': 'R',     'part': 'R_sense-5W',   'pins': [4, 0],    'val': '0.27'},
        {'id': 7,  'type': 'R',     'part': 'R_base',       'pins': [4, 5],    'val': '1k'},
        {'id': 8,  'type': 'Q',     'part': 'BC547',        'pins': [5, 6, 0], 'pol': 'NPN'},
        {'id': 9,  'type': 'R',     'part': 'R_led',        'pins': [1, 7],    'val': '470'},
        {'id': 10, 'type': 'LED',   'part': 'LED-RED',      'pins': [7, 6],    'vf': 1.85},
    ]
    ck = build_circuit({'num_nodes': 7, 'components': comps}, seed=1)
    r = ck.run_transient(t_stop=1.2, dt_base=1.2 / 1200)
    return r, comps

r_norm, comps_norm = sim_user_project(pot_pct=85, load_nm=0.0)
i_led_norm = r_norm[2].get(10, 0.0) * 1000.0
rpm_norm = r_norm[5][4]['rpm']
chk('User Project [Normal Load=0]: Motor spins fast & Overload LED is OFF',
    r_norm[-1] and rpm_norm > 600 and i_led_norm < 0.2,
    f'RPM={rpm_norm:.0f}, I_LED={i_led_norm:.3f}mA')

r_slow, _ = sim_user_project(pot_pct=55, load_nm=0.0)
rpm_slow = r_slow[5][4]['rpm']
chk('User Project [Speed Control]: Lowering POT 85%->55% reduces motor RPM smoothly & LED stays OFF',
    r_slow[-1] and 200 < rpm_slow < rpm_norm - 200 and r_slow[2].get(10, 0.0) * 1000.0 < 0.2,
    f'RPM@55%={rpm_slow:.0f} vs RPM@85%={rpm_norm:.0f}')

r_ovl, _ = sim_user_project(pot_pct=85, load_nm=0.35)
i_led_ovl = r_ovl[2].get(10, 0.0) * 1000.0
rpm_ovl = r_ovl[5][4]['rpm']
chk('User Project [Overload Load=0.35]: Motor stalls & Overload LED turns ON brightly (~21mA)',
    r_ovl[-1] and rpm_ovl < 50 and 15.0 <= i_led_ovl <= 26.0,
    f'RPM={rpm_ovl:.0f}, I_LED={i_led_ovl:.2f}mA')

erc = circuit_doctor.diagnose_circuit({'num_nodes': 7, 'components': comps_norm}, sim_result={'leds': {10: r_norm[2].get(10, 0.0)}, 'powers': r_norm[3]})
chk('User Project [ERC Health Check]: Zero errors & zero warnings',
    erc['counts']['errors'] == 0 and erc['counts']['warnings'] == 0, f"errors={erc['counts']['errors']}, warnings={erc['counts']['warnings']}")

# VCVS
ck = build_circuit({'num_nodes': 2, 'components': [
    {'id': 1, 'type': 'VCC', 'part': 'V', 'pins': [1], 'val': 2.0},
    {'id': 2, 'type': 'VCVS', 'part': 'VCVS', 'pins': [2, 0, 1, 0], 'gain': 3.5},
    {'id': 3, 'type': 'R', 'part': 'R', 'pins': [2, 0], 'val': '1k'},
]}, seed=1)
v_vcvs = ck.run_transient(t_stop=1e-3, dt_base=1e-5)[1][2][-1]
chk('New Component [VCVS]: 2V * 3.5 = 7.0V', abs(v_vcvs - 7.0) < 1e-3, f'Vout={v_vcvs:.4f}V')

# VCCS
ck = build_circuit({'num_nodes': 2, 'components': [
    {'id': 1, 'type': 'VCC', 'part': 'V', 'pins': [1], 'val': 2.0},
    {'id': 2, 'type': 'VCCS', 'part': 'VCCS', 'pins': [0, 2, 1, 0], 'gain': 0.01},
    {'id': 3, 'type': 'R', 'part': 'R', 'pins': [2, 0], 'val': '1k'},
]}, seed=1)
v_vccs = ck.run_transient(t_stop=1e-3, dt_base=1e-5)[1][2][-1]
chk('New Component [VCCS]: 2V * 10mS * 1kΩ = 20.0V', abs(v_vccs - 20.0) < 1e-2, f'Vout={v_vccs:.4f}V')

# CRYSTAL BVD (Q ≈ 318,000 -> BW ≈ 3 Hz around exact 1.000000 MHz -> exact theory peak = 20*log10(50/75) = -3.52 dB!)
ck = build_circuit({'num_nodes': 2, 'components': [
    {'id': 1, 'type': 'V', 'part': 'AC', 'pins': [1, 0], 'dc': 0, 'amp': 1, 'freq': 1e6},
    {'id': 2, 'type': 'CRYSTAL', 'part': 'CRYSTAL-1MHz', 'pins': [1, 2], 'val': '1M'},
    {'id': 3, 'type': 'R', 'part': 'R', 'pins': [2, 0], 'val': '50'},
]}, seed=1)
f_x, m_x, _, _ = ck.run_ac_bode_and_stability(f_start=999990.0, f_stop=1000010.0, points=201)
ipk_x = int(np.argmax(m_x[1]))
expected_pk = 20.0 * math.log10(50.0 / (50.0 + 25.0))
chk('New Component [CRYSTAL BVD High-Q]: resonates at 1.000000 MHz with exact -3.52dB peak',
    abs(f_x[ipk_x] - 1e6) < 1.0 and abs(m_x[1][ipk_x] - expected_pk) < 0.2,
    f'f_res={f_x[ipk_x]:.2f}Hz, peak={m_x[1][ipk_x]:.2f}dB (theory {expected_pk:.2f}dB)')

# LAMP
ck = build_circuit({'num_nodes': 1, 'components': [
    {'id': 1, 'type': 'VCC', 'part': 'V', 'pins': [1], 'val': 12.0},
    {'id': 2, 'type': 'LAMP', 'part': 'LAMP-12V-10W', 'pins': [1, 0], 'val': 14.4, 'vnom': 12.0},
]}, seed=1)
r_lmp = ck.run_transient(t_stop=1e-3, dt_base=1e-5)
chk('New Component [LAMP]: 12V on 14.4Ω dissipates 10.0W', abs(r_lmp[3][2] - 10.0) < 0.1, f'P={r_lmp[3][2]}W')

# MUX2
for sel_v, exp_v in ((5.0, 5.0), (0.0, 0.0)):
    ck = build_circuit({'num_nodes': 4, 'components': [
        {'id': 1, 'type': 'VCC', 'part': 'V', 'pins': [1], 'val': 5.0},
        {'id': 2, 'type': 'V', 'part': 'V', 'pins': [2, 0], 'dc': sel_v},
        {'id': 3, 'type': 'MUX2', 'part': '74HC157-MUX2', 'pins': [0, 1, 2, 3]},
        {'id': 4, 'type': 'R', 'part': 'R', 'pins': [3, 0], 'val': '10k'},
    ]}, seed=1)
    vy = ck.run_transient(t_stop=1e-3, dt_base=1e-5)[1][3][-1]
    chk(f'New Component [MUX2]: SEL={sel_v}V -> Y={exp_v}V', abs(vy - exp_v) < 0.1, f'Y={vy:.2f}V')

# FULL_ADDER
ck = build_circuit({'num_nodes': 3, 'components': [
    {'id': 1, 'type': 'VCC', 'part': 'V', 'pins': [1], 'val': 5.0},
    {'id': 2, 'type': 'FULL_ADDER', 'part': '74HC283', 'pins': [1, 1, 1, 2, 3]},
    {'id': 3, 'type': 'R', 'part': 'R', 'pins': [2, 0], 'val': '10k'},
    {'id': 4, 'type': 'R', 'part': 'R', 'pins': [3, 0], 'val': '10k'},
]}, seed=1)
r_fa = ck.run_transient(t_stop=1e-3, dt_base=1e-5)[1]
chk('New Component [FULL_ADDER]: 1+1+1 -> SUM=5V, Cout=5V', r_fa[2][-1] > 4.8 and r_fa[3][-1] > 4.8)

# DAC4
ck = build_circuit({'num_nodes': 2, 'components': [
    {'id': 1, 'type': 'VCC', 'part': 'V', 'pins': [1], 'val': 5.0},
    {'id': 2, 'type': 'DAC4', 'part': 'DAC-4BIT-R2R', 'pins': [0, 1, 0, 1, 2], 'vref': 5.0},
    {'id': 3, 'type': 'R', 'part': 'R', 'pins': [2, 0], 'val': '100k'},
]}, seed=1)
vdac = ck.run_transient(t_stop=1e-3, dt_base=1e-5)[1][2][-1]
chk('New Component [DAC4]: code 1010 (10/16 * 5V) = 3.125V', abs(vdac - 3.125) < 0.02, f'Vout={vdac:.4f}V')

# UI & SPICE Export Checks
syms = open(os.path.join(ROOT, 'static/symbols.js'), encoding='utf-8').read()
chk('symbols.js: SCR pin labels fixed (K top, A bottom matching solver)', "txt('K', 33, -26" in syms and "txt('A', 33, 30" in syms)
html = open(os.path.join(ROOT, 'templates/index.html'), encoding='utf-8').read()
chk('index.html: User Motor Speed + Overload LED preset registered & schematic_pro.js loaded',
    'motor_overload_project' in html and 'schematic_pro.js' in html)
sp_net = spice_export.spice_netlist({'components': [
    {'id': 1, 'type': 'VCVS', 'pins': [2, 0, 1, 0], 'gain': 2},
    {'id': 2, 'type': 'CRYSTAL', 'pins': [1, 2], 'val': '4M'},
    {'id': 3, 'type': 'LOGIC_PROBE', 'pins': [2]},
]})
chk('spice_export: exports VCVS & CRYSTAL BVD & ignores LOGIC_PROBE cleanly',
    'E1 2 0 1 0 2' in sp_net and 'L2x ' in sp_net and 'NOT EXPORTED' not in sp_net)

print(f"\nSummary: {passed}/{total} Pro Master tests passed.")
sys.exit(0 if passed == total else 1)
