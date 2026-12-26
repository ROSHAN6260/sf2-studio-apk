#!/usr/bin/env python3
"""
SF2 Asset Bundle Studio Pro v5.0 — Native Termux Server (Port 8085)
Auto-launched & auto-closed by SF2 Bundle Studio Pro (~600 KB Android APK).
"""
import importlib.util
import http.server
import json
import os
import socketserver
import sys
import threading
import traceback
import types
import urllib.parse
import urllib.request

PORT = 8085
VERSION = "5.4.0"
BASE_DIR = "/sdcard/SF2"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SERVER_REF = {"httpd": None}

# Pure-Python LZ4 fallback only if native lz4 is not installed yet
if importlib.util.find_spec("lz4") is None and "lz4" not in sys.modules:
    try:
        import _lz4_pure
        lz4_pkg = types.ModuleType("lz4")
        lz4_pkg.__path__ = []
        lz4_pkg.block = _lz4_pure
        sys.modules["lz4"] = lz4_pkg
        sys.modules["lz4.block"] = _lz4_pure
    except Exception:
        pass

import bundle_editor


def _read_exact(rfile, length):
    chunks = []
    rem = int(length or 0)
    while rem > 0:
        part = rfile.read(min(rem, 65536))
        if not part:
            break
        chunks.append(part)
        rem -= len(part)
    return b"".join(chunks)


class ReusableHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class BundleHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_json(self, obj, code=200):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def send_html(self, html_str, code=200):
        data = html_str.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            if parsed.path in ("/", "/index.html"):
                return self.send_html(bundle_editor.HTML_PAGE)
            if parsed.path == "/api/ping":
                return self.send_json({"ok": True, "version": VERSION, "engine": "native_termux"})
            if parsed.path == "/api/shutdown":
                self.send_json({"ok": True, "closing": True})
                threading.Thread(
                    target=lambda: SERVER_REF["httpd"] and SERVER_REF["httpd"].shutdown(),
                    daemon=True,
                ).start()
                return
            if bundle_editor.handle_get(self, parsed, qs):
                return
            self.send_json({"error": f"Not found: {parsed.path}"}, 404)
        except Exception as e:
            traceback.print_exc()
            try:
                self.send_json({"error": f"{type(e).__name__}: {e}"}, 500)
            except Exception:
                pass

    def do_POST(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            length = int(self.headers.get("Content-Length") or 0)
            body = _read_exact(self.rfile, length) if length > 0 else b""
            if bundle_editor.handle_post(self, parsed, qs, body):
                return
            self.send_json({"error": f"Not found: {parsed.path}"}, 404)
        except Exception as e:
            traceback.print_exc()
            try:
                self.send_json({"error": f"{type(e).__name__}: {e}"}, 500)
            except Exception:
                pass


def _ping_existing(port=PORT):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=0.6) as r:
            if r.status == 200:
                return json.loads(r.read().decode("utf-8"))
    except Exception:
        pass
    return None


def start_server(port=PORT):
    os.makedirs(BASE_DIR, exist_ok=True)
    bundle_editor.configure(BASE_DIR, SCRIPT_DIR)
    bundle_editor.reload_runtime_modules()
    httpd = ReusableHTTPServer(("127.0.0.1", int(port)), BundleHandler)
    SERVER_REF["httpd"] = httpd
    return httpd, httpd.server_address[1]


if __name__ == "__main__":
    existing = _ping_existing(PORT)
    if existing and existing.get("version") == VERSION:
        print(f"[OK] SF2 Bundle Studio v{VERSION} already running on 127.0.0.1:{PORT}", flush=True)
        sys.exit(0)
    elif existing:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/shutdown", timeout=0.8)
            import time
            time.sleep(0.4)
        except Exception:
            pass

    httpd, bound_port = start_server(PORT)
    print(f"\n========================================================")
    print(f"  SF2 Bundle Studio Pro v{VERSION} (Native Termux Engine)")
    print(f"  Running on http://127.0.0.1:{bound_port}/")
    print(f"========================================================\n", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
