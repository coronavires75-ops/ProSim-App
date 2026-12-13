"""يشغّل كل الاختبارات بأمر واحد (يشغّل السيرفر تلقائيًا لو غير شغّال):  python run_tests.py
المتطلبات: pip install -r requirements-dev.txt  &&  playwright install chromium   (اختبار الواجهة فقط)"""
import subprocess, sys, time, socket, os
def up(): 
    with socket.socket() as s: s.settimeout(0.5); return s.connect_ex(('127.0.0.1', 5000)) == 0
srv = None
if not up():
    env = dict(os.environ, PROSIM_NO_BROWSER='1'); srv = subprocess.Popen([sys.executable, 'run_local.py', '--no-browser'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        time.sleep(0.5)
        if up(): break
suites = [('دقة الدوائر الخطية', 'bench_linear.py'), ('دقة نماذج الأجهزة + كشف الأعطال', 'bench_devices.py'), ('دوائر كتب جامعية (مذبذبات، مرشحات، مقومات، SCR، dimmer، boost...)', 'bench_textbook.py'), ('تغطية العناصر التماثلية', 'coverage_analog.py'), ('تغطية الدوائر الرقمية', 'coverage_digital.py'), ('fuzz: دوائر خطية عشوائية مقابل حل phasors مستقل', 'fuzz_linear.py 10 7'), ('استيراد الرسمة: تحقق كهربي + صحة رقمية', 'test_sketch_import.py'), ('واجهة الرسمة (متصفح)', 'test_sketch_ui.py'), ('واجهة المحرر (متصفح)', 'test_ui.py'), ('الأوسيلوسكوب (متصفح)', 'test_scope_ui.py'), ('أجهزة القياس + Play (متصفح)', 'test_instruments_ui.py'), ('لصق .MODEL من الخصائص (متصفح)', 'test_model_ui.py'), ('كل الدوائر الجاهزة بلا تحذيرات دقة', 'test_presets_accuracy.py'), ('إصلاحات ديسمبر: breakpoints، op-amp، Gummel-Poon، AC حول نقطة التشغيل، أميتر، تصدير', 'test_fixes.py'), ('العناصر: UJT/PUT/OPTOTRIAC، سعات الوصلات، IKF، RB، SUBCKT، المحول، POT، LDR/NTC، الريلاي، MCU', 'test_components.py')]
res = []
for name, f in suites:
    print(f'\n===== {name} ({f}) ====='); out = subprocess.run([sys.executable, *f.split()], capture_output=True, text=True)
    txt = out.stdout + out.stderr; print('\n'.join(l for l in txt.splitlines() if 'FAIL' in l or 'passed' in l or '/' in l[-12:] or 'Error' in l)[:1500])
    res.append((name, 'FAIL' not in txt and 'Traceback' not in txt))
print('\n' + '=' * 50); [print(('✅' if ok else '❌'), n) for n, ok in res]
if srv: srv.terminate()
sys.exit(0 if all(ok for _, ok in res) else 1)
