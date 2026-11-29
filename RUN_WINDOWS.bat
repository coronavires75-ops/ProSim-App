@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo [خطأ] Python غير مثبّت. نزّله من https://www.python.org/downloads/ وفعّل خيار "Add Python to PATH" ثم أعد التشغيل.
  pause & exit /b 1
)
if not exist .venv ( echo إنشاء بيئة معزولة... & python -m venv .venv )
call .venv\Scripts\activate.bat
python -m pip install --quiet --upgrade pip
python -m pip install --quiet Flask numpy
python run_local.py
pause
