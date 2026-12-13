# ProSim — محاكي دوائر إلكترونية (محرّر + محرك SPICE-like + أوسيلوسكوب)

يعمل **أوفلاين بالكامل** على جهازك (لا إنترنت ولا حساب). محرك الحل: Python + NumPy، والواجهة: متصفح.

## تشغيل سريع
| النظام | الأمر |
|---|---|
| Windows | انقر مرتين على **`RUN_WINDOWS.bat`** (يثبّت المتطلبات تلقائيًا ويفتح المتصفح) |
| Linux / macOS | `./run_linux_mac.sh` |
| يدويًا | `pip install -r requirements.txt` ثم `python run_local.py` ثم افتح http://127.0.0.1:5000 |

المتطلبات: Python 3.9+ ، Flask ، NumPy. استخدم Chrome أو Edge (اختُبر على Chromium). لو ظهرت نسخة قديمة اضغط Ctrl+Shift+R.
تطبيق سطح مكتب (EXE): `pip install -r requirements-desktop.txt` ثم `python desktop_app.py` — أو استخدم GitHub Actions في `.github/workflows`.

## الاستخدام
1. **📚 المكتبة** → اختر قطعة، أو من القائمة العلوية افتح دائرة جاهزة (41 دائرة).
2. **🔌 توصيل سلك** (W) بين الأطراف، وضع **GND**، ثم **▶ تشغيل** (Space).
3. **🖥️ الأوسيلوسكوب**: 4 قنوات، trigger، cursors، FFT، Bode، XY، قياسات وزاوية الطور. أو ضع قطعة `OSCILLOSCOPE` و`VOLTMETER` و`WATTMETER` على اللوحة.
4. **Play / Pause / Stop** لعرض الجهود والموجات لحظيًا. **🎨 ISIS** لتبديل المظهر.
5. **📁 ملف**: حفظ/فتح مشروع (`.json`) • تصدير **SPICE `.cir`** • تصدير PNG. يوجد حفظ تلقائي واستعادة.

اختصارات (اضغط `?` داخل البرنامج): Delete • R تدوير • Ctrl+Z/Y تراجع/إعادة • Ctrl+C/V/D نسخ/لصق/تكرار • Ctrl+A • Shift+نقر/سحب تحديد متعدد • Ctrl+S/O/E/P • عجلة الماوس zoom.

## 📷 رسمة بخط اليد → دائرة (اختياري)
من **📁 ملف ← رسمة بخط اليد** (أو الزرار العائم). تحتاج **إنترنت ومفتاح Gemini API** (تدخله في النافذة، يُحفظ في متصفحك فقط، وتُرسل الصورة لخدمة Google).
النموذج بيقرأ الرسمة كـ **netlist (عقد)**، وبعدها ProSim بيتحقق كهربيًا (GND، أطراف عائمة، قصر، قيم غير مقروءة، نوع غير مدعوم، أطراف خاطئة) ويعرض **تقريرًا بجانب صورتك**. لو فيه أخطاء، الدائرة بتتحمّل **بدون تشغيل** للتصحيح اليدوي.
⚠ قراءة خط اليد قد تخطئ؛ **قارن دائمًا التقرير بصورتك** قبل الاعتماد على النتائج. لا توجد قراءة "محلية": لو فشلت الخدمة بتظهر رسالة صريحة بدل اختراع دائرة.
**أمان:** لا تضع مفاتيح API داخل ملفات البناء/EXE. ملف `.env` (إن استخدمته) خارج Git عبر `.gitignore`.

## الدقة — وإزاي تتأكد منها
* التكامل الزمني: Trapezoidal (دوائر خطية) / BDF2 (مع اللاخطية والتبديل) + Newton مع تحديد قفزة الوصلات + نقطة تشغيل DC أولًا.
* **تحقق ذاتي** لكل تشغيل: إعادة الحل بخطوة أدق ومقارنة (RMS + إحصاءات للمذبذبات)، وكشف عدم التقارب والقصر والمعادلات المتضاربة، ورفض الخطوة الفاشلة وتنصيفها مثل SPICE. الشارة بالأعلى: `✓ موثّق` / `✓ موثّق • نموذج عام` / `≈ تقارب جزئي` / `⚠ غير موثوق`.
* **fuzz عشوائي:** 65 دائرة RLC عشوائية مطابقة لحل phasors مستقل (أسوأ خطأ 0.52%). **39 اختبار دوائر كتب جامعية** بنتائج نظرية (مذبذبات، مرشحات، مقومات، مضخمات، boost، SCR وdimmer بزوايا إشعال…) في `bench_textbook.py` — كلها تعدّي.
* لأي دايود/ترانزستور/MOSFET: افتح خصائص القطعة والصق سطر **`.MODEL`** الرسمي (D / NPN / PNP / NMOS / PMOS). يُعرض ما طُبّق وما تُجوهل.
* **المقارنة مع SPICE حقيقي:** صدّر `.cir` وشغّله في ngspice/LTspice (`ngspice -b prosim_circuit.cir`)، أو شغّل `python test_vs_ngspice.py` (يحتاج ngspice مثبّتًا).
* اختبارات: `pip install -r requirements-dev.txt && playwright install chromium && python run_tests.py`. التفاصيل: **`MODEL_COVERAGE.md`**.

## حدود معروفة (بصراحة)
محركات 3-phase/stepper بنموذج بطرفين (DC motor فقط فيزيائي) • SCR/TRIAC نموذج سلوكي (بوابة وصلة حقيقية + IGT/IH) • .SUBCKT بدون POLY وB-sources والتعبيرات {} (تظهر كتحذير) • MOSFET بـ Level-1 فقط (Level 3 يتحول لـ Level 1 مع تحذير) • بوابات منطقية بعتبة 2.5V بلا تأخير • خطوة زمنية ثابتة (التحقق الذاتي بخطوة أدق يعوّضه) • المتحكم ينفّذ مجموعة فرعية من Arduino (analogRead/digitalWrite/analogWrite/delay/if/while/lcd.print) وليس محاكاة معالج كاملة.
لم تُجرَ المقارنة المباشرة مع ngspice/Proteus داخل بيئة التطوير (غير متاحة)؛ المرجع كان حلولًا رياضية مستقلة.

## الهيكل
`app.py` (Flask + بناء الدائرة) • `solver.py` (محرك MNA) • `models.py` (سجل النماذج + قارئ .MODEL) • `spice_export.py` • `parts_db.py` (كتالوج) • `templates/index.html` + `static/*.js` (واجهة، محرر `editor.js`، أوسيلوسكوب `scope.js`، أجهزة `instruments.js`) • `legacy/` نسخة قديمة غير مستخدمة.

---
# English
Offline circuit simulator: schematic editor + SPICE-style engine + 4-channel oscilloscope. **Run:** `RUN_WINDOWS.bat` / `./run_linux_mac.sh` / `pip install -r requirements.txt && python run_local.py` → http://127.0.0.1:5000.
Save/open projects (`.json`), export **SPICE `.cir`** (ngspice/LTspice/PSpice), PNG; paste official `.MODEL` cards per part; built-in self-verification badge. Tests: `python run_tests.py`. See `MODEL_COVERAGE.md` for what is verified vs approximate. Not supported: `.SUBCKT`, OPTOTRIAC, UJT. Direct ngspice/Proteus comparison was not run in the dev environment.
