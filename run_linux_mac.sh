#!/usr/bin/env bash
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "[خطأ] python3 غير مثبّت"; exit 1; }
[ -d .venv ] || { echo "إنشاء بيئة معزولة..."; python3 -m venv .venv; }
. .venv/bin/activate
python -m pip install --quiet --upgrade pip && python -m pip install --quiet Flask numpy
python run_local.py "$@"
