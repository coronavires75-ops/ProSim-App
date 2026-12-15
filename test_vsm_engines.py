"""اختبارات جميع محركات المعالجة والتحليل والمعالجات الدقيقة (Proteus VSM / PROSPICE)."""
import os, sys, math
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from solver import ProCircuitSolver
import mcu
import parts_db

passed = total = 0
def chk(name, cond, info=''):
    global passed, total
    total += 1
    ok = bool(cond)
    passed += ok
    print(f"[{'PASS ✅' if ok else 'FAIL ❌'}] {name}" + (f" | {info}" if info else ""))

print("=== Proteus VSM Processing Engines & Multi-Core MCU Verification ===")

def run_mcu_sim(part, code, t_stop=0.025, vin_dc=0.0):
    ck = ProCircuitSolver(num_nodes=2)
    ck.add_vsource(1, 0, dc=vin_dc)
    ck.add_mcu(1, 2, code=code, part=part)
    ck.add_resistor(2, 0, 1000.0)
    r = ck.run_transient(t_stop=t_stop, dt_base=t_stop / 2500)
    return np.array(r[0]), np.array(r[1][2]), ck

# 1) AVR / Arduino C++
t, v, ck = run_mcu_sim('ATmega328P', 'void setup(){pinMode(9,OUTPUT);}\nvoid loop(){ digitalWrite(9,HIGH); delay(5); digitalWrite(9,LOW); delay(5); }')
chk('VSM MCU [AVR/Arduino]: 5V square wave toggles cleanly', v.max() > 4.5 and v.min() < 0.2 and not ck.mcu_errors, f'{v.min():.2f}..{v.max():.2f}V')

# 2) Microchip PIC (PIC16F877A)
t, v, ck = run_mcu_sim('PIC16F877A', 'void main() { TRISB = 0; while(1) { PORTB = 1; Delay_ms(5); PORTB = 0; Delay_ms(5); } }')
chk('VSM MCU [PIC16F877A mikroC]: PORTB toggles 0..5V', v.max() > 4.5 and v.min() < 0.2 and not ck.mcu_errors, f'{v.min():.2f}..{v.max():.2f}V')

# 3) Intel 8051 (AT89C51)
t, v, ck = run_mcu_sim('AT89C51-8051', 'sbit LED = P1^0;\nvoid main() { while(1) { P1 = 0xFF; delay_ms(5); P1 = 0x00; delay_ms(5); } }')
chk('VSM MCU [8051 Keil C51]: P1 toggles 0..5V', v.max() > 4.5 and v.min() < 0.2 and not ck.mcu_errors, f'{v.min():.2f}..{v.max():.2f}V')

# 4) ARM Cortex-M (STM32F103C8) — 3.3V logic
t, v, ck = run_mcu_sim('STM32F103C8', 'int main() { while(1) { HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_SET); HAL_Delay(5); HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_RESET); HAL_Delay(5); } }')
chk('VSM MCU [ARM STM32 HAL]: 3.3V logic output', 3.0 < v.max() < 3.4 and v.min() < 0.2 and not ck.mcu_errors, f'{v.min():.2f}..{v.max():.2f}V')

# 5) RP2040 Pico MicroPython — 3.3V
t, v, ck = run_mcu_sim('RP2040-PICO', 'import time\nled = Pin(25, Pin.OUT)\nwhile True:\n    led.on()\n    time.sleep_ms(5)\n    led.off()\n    time.sleep_ms(5)')
chk('VSM MCU [RP2040 MicroPython]: 3.3V Pin toggles', 3.0 < v.max() < 3.4 and v.min() < 0.2 and not ck.mcu_errors, f'{v.min():.2f}..{v.max():.2f}V')

# 6) TI MSP430 — 3.3V
t, v, ck = run_mcu_sim('MSP430G2553', 'int main() { P1DIR = 1; while(1) { P1OUT = 1; __delay_cycles(5000); P1OUT = 0; __delay_cycles(5000); } }')
chk('VSM MCU [TI MSP430]: P1OUT toggles at 3.3V', 3.0 < v.max() < 3.4 and v.min() < 0.2 and not ck.mcu_errors, f'{v.min():.2f}..{v.max():.2f}V')

# 7) Z80 / 8086 Assembly
t, v, ck = run_mcu_sim('Z80-CPU', '; Z80 test\nLOOP:\n  LD A, 1\n  OUT 1, A\n  DELAY 5\n  LD A, 0\n  OUT 1, A\n  DELAY 5\n  JP LOOP')
chk('VSM MCU [Z80/8086 Assembly]: OUT/DELAY/JP loop toggles 0..5V', v.max() > 4.5 and v.min() < 0.2 and not ck.mcu_errors, f'{v.min():.2f}..{v.max():.2f}V')

# 8) Python with if/else is NOT misdetected as ASM
py_lm35 = "temp = A0 * 100\nlcdPrint(f'Temp: {temp:.1f} C')\nif temp > 35:\n    digitalWrite(HIGH)\nelse:\n    digitalWrite(LOW)"
chk('VSM MCU [_looks_like_asm]: Python if/else NOT misdetected as ASM', not mcu._looks_like_asm(py_lm35))

# 9) Security check
t, v, ck = run_mcu_sim('ATmega328P', 'void loop(){ system("rm -rf"); }')
chk('VSM MCU Security: blocks unsafe system() calls', any('غير مدعومة' in e for e in ck.mcu_errors))

# 10) Catalog check for VSM processors
for proc in ('ATTINY85-AVR', 'PIC16F877A', 'DSPIC33FJ128', 'AT89S52-8051', 'STM32F407VG', 'LPC2138-ARM7', 'RP2040-PICO', 'MSP430G2553', 'Z80-CPU', 'INTEL-8086', 'MOTOROLA-68000'):
    r = parts_db.search_catalog(query=proc, limit=2)
    chk(f'parts_db VSM processor: {proc}', r['total_matched'] >= 1)

# 11) All 9 processing engines via proteus_engines
try:
    import proteus_engines as pe
    st = pe.get_all_engines_status()
    chk('proteus_engines: 9 processing engines & 6 MCU core families registered',
        len(st['engines']) == 9 and len(st['mcu_cores']) == 6,
        f"engines={len(st['engines'])}, cores={len(st['mcu_cores'])}")

    zener_ckt = {
        'num_nodes': 2,
        'components': [
            {'id': 1, 'type': 'V', 'part': 'DC-12V', 'pins': [1, 0], 'dc': 12},
            {'id': 2, 'type': 'R', 'part': 'Rs', 'pins': [1, 2], 'val': '470'},
            {'id': 3, 'type': 'Z', 'part': '1N4733A', 'pins': [0, 2], 'val': 5.1},
        ]
    }
    dc_r = pe.run_dc_sweep(zener_ckt, source_id=1, v_start=0, v_stop=12, points=25, out_node=2)
    v_out = dc_r['voltages'][1]
    chk('Engine [.DC Sweep]: Zener 5.1V transfer curve (0V->0V, 12V->~5.1V)',
        dc_r['status'] == 'success' and abs(v_out[0]) < 0.05 and 4.8 <= v_out[-1] <= 5.35,
        f'V(0V)={v_out[0]:.2f}V, V(12V)={v_out[-1]:.2f}V')

    div_ckt = {
        'num_nodes': 2, 't_stop': 0.002,
        'components': [
            {'id': 1, 'type': 'V', 'part': 'DC-10V', 'pins': [1, 0], 'dc': 10},
            {'id': 2, 'type': 'R', 'part': 'R1', 'pins': [1, 2], 'val': '1k'},
            {'id': 3, 'type': 'R', 'part': 'R2', 'pins': [2, 0], 'val': '1k'},
        ]
    }
    ps_r = pe.run_param_sweep(div_ckt, comp_id=3, param='val', start=500, stop=2000, steps=4, out_node=2)
    chk('Engine [.STEP Parametric Sweep]: R2=500..2k gives 3.33V..6.67V',
        len(ps_r['curves']) == 4 and abs(ps_r['curves'][0]['vavg'] - 3.333) < 0.05 and abs(ps_r['curves'][-1]['vavg'] - 6.667) < 0.05)

    mc_r = pe.run_monte_carlo(div_ckt, runs=8, tol_pct=10.0, out_node=2, seed=7)
    chk('Engine [.MC Monte Carlo]: nominal=5V & non-zero tolerance envelope',
        abs(mc_r['stats']['nominal_rms'] - 5.0) < 0.02 and mc_r['stats']['spread_pct'] > 1.0,
        f"spread={mc_r['stats']['spread_pct']}%")

    ac_ckt = {
        'num_nodes': 1, 't_stop': 0.08,
        'components': [
            {'id': 1, 'type': 'V', 'part': 'AC-10V', 'pins': [1, 0], 'dc': 0, 'amp': 10, 'freq': 50, 'wave': 'sine'},
            {'id': 2, 'type': 'R', 'part': 'R1', 'pins': [1, 0], 'val': '100'},
        ]
    }
    fr_r = pe.run_fourier_pq(ac_ckt, out_node=1)
    chk('Engine [.FOUR Fourier/PQ]: 10V 50Hz sine -> Vrms=7.07V, THD=0.0%, P=0.5W',
        abs(fr_r['v_rms'] - 7.071) < 0.05 and fr_r['thd_pct'] is not None and fr_r['thd_pct'] < 0.1 and abs(fr_r['total_power_w'] - 0.5) < 0.02,
        f"Vrms={fr_r['v_rms']}V, THD={fr_r['thd_pct']}%")

    rc_ckt = {
        'num_nodes': 2,
        'components': [
            {'id': 1, 'type': 'V', 'part': 'AC', 'pins': [1, 0], 'dc': 0, 'amp': 1, 'freq': 1000, 'wave': 'sine'},
            {'id': 2, 'type': 'R', 'part': 'R1', 'pins': [1, 2], 'val': '1k'},
            {'id': 3, 'type': 'C', 'part': 'C1', 'pins': [2, 0], 'val': '100n'},
        ]
    }
    st_r = pe.run_stability_analysis(rc_ckt, out_node=2)
    fc = st_r['metrics']['fh_hz']
    chk('Engine [.AC Stability/Bode]: RC lowpass fc(-3dB) ≈ 1591.5 Hz',
        fc is not None and abs(fc - 1591.55) / 1591.55 < 0.02, f"fc={fc}Hz")
except ModuleNotFoundError as e:
    print(f"[INFO] Skipped app-coupled tests ({e})")

print(f"\nSummary: {passed}/{total} VSM engine tests passed.")
sys.exit(0 if passed == total else 1)
