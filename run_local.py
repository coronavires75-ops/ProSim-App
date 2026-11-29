"""تشغيل ProSim محليًا (أوفلاين): يفتح المتصفح تلقائيًا. الاستخدام:  python run_local.py   [--port 5000] [--no-browser]"""
import os, sys, socket, threading, time, webbrowser

def _need(mod, pip_name=None):
    try:
        __import__(mod)
    except ImportError:
        print(f"\n[خطأ] المكتبة '{mod}' غير مثبّتة.\nثبّتها بالأمر:\n    pip install -r requirements.txt\n(أو استخدم RUN_WINDOWS.bat / run_linux_mac.sh فهما يثبّتان كل شيء تلقائيًا)")
        sys.exit(1)

def _free(port):
    for p in [port] + list(range(port + 1, port + 20)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if os.name != 'nt': s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)   # لا تعتبر TIME_WAIT بورتًا مشغولًا
            try:
                s.bind(('127.0.0.1', p)); return p
            except OSError:
                continue
    return port

if __name__ == "__main__":
    _need('flask'); _need('numpy')
    argv = sys.argv[1:]
    port = int(argv[argv.index('--port') + 1]) if '--port' in argv else int(os.environ.get('PROSIM_PORT', 5000))
    port = _free(port)
    open_browser = '--no-browser' not in argv and not os.environ.get('PROSIM_NO_BROWSER')
    from app import app
    url = f"http://127.0.0.1:{port}"
    print("=" * 56 + f"\n  ProSim جاهز:  {url}\n  اترك هذه النافذة مفتوحة أثناء الاستخدام (Ctrl+C للإيقاف)\n" + "=" * 56)
    if open_browser:
        threading.Thread(target=lambda: (time.sleep(1.2), webbrowser.open(url)), daemon=True).start()
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
