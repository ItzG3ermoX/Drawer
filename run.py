"""Runs Drawer on this computer without Docker."""
import os
import socket
import sys
import threading
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
if os.path.exists(".env"):
    with open(".env", encoding="utf-8-sig") as f:
        for row in f:
            key, eq, val = row.strip().partition("=")
            if eq and not key.startswith("#"):
                os.environ.setdefault(key.strip(), val.strip().strip("\"'"))
os.environ.setdefault("DATA_DIR", os.path.join(HERE, "data"))
PORT = int(os.environ.get("PORT", "8095"))


def lan_address():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.255.254", 9))                 # picks a route, sends nothing
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


with socket.socket() as probe:
    if probe.connect_ex(("127.0.0.1", PORT)) == 0:
        sys.exit(f"Port {PORT} is already in use. Drawer may be running already: http://localhost:{PORT}")

from waitress import serve  # noqa: E402

from app.main import app  # noqa: E402

lan = lan_address()
print(f"\n  Drawer is running. Keep this window open.\n\n  On this computer:  http://localhost:{PORT}")
if lan:
    print(f"  On your phone:     http://{lan}:{PORT}")
print("\n  Press Ctrl+C to stop.\n", flush=True)
if "--open" in sys.argv:
    threading.Timer(1.5, webbrowser.open, [f"http://localhost:{PORT}"]).start()
serve(app, host="0.0.0.0", port=PORT, threads=6)
