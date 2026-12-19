#!/usr/bin/env python3
"""
SF2 Asset Bundle Studio Pro v4.0 — Dedicated Standalone Server
Runs on http://127.0.0.1:8080/ with Universal Texture Decoder, FSB5 Vorbis & SOUNDS_JUNE Audio,
MAJA_LOVE Font Auto-Scaler, Auto .bak Backups, Quick MDL XML Replace & Hybrid Termux Bridge!
"""
import http.server
import json
import os
import socketserver
import threading
import urllib.parse

import bundle_editor

PORT = 8080
BASE_DIR = "/sdcard/SF2"
SERVER_REF = {"httpd": None}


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
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        if parsed.path in ("/", "/index.html"):
            return self.send_html(bundle_editor.HTML_PAGE)
        if parsed.path == "/api/ping":
            return self.send_json({"ok": True, "version": "4.0"})
        if parsed.path == "/api/shutdown":
            self.send_json({"ok": True})
            threading.Thread(
                target=lambda: SERVER_REF["httpd"] and SERVER_REF["httpd"].shutdown(),
                daemon=True,
            ).start()
            return
        if bundle_editor.handle_get(self, parsed, qs):
            return
        self.send_json({"error": f"Not found: {parsed.path}"}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length > 0 else b""
        if bundle_editor.handle_post(self, parsed, qs, body):
            return
        self.send_json({"error": f"Not found: {parsed.path}"}, 404)



def sync_termux_helper_to_sdcard():
    """Automatically writes the embedded sf2_termux_helper.py to /sdcard/SF2/.sf2_bundle_studio/ so no 2nd ZIP is ever needed."""
    try:
        src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sf2_termux_helper.py")
        if not os.path.isfile(src):
            return
        dst_dir = os.path.join(BASE_DIR, ".sf2_bundle_studio")
        os.makedirs(dst_dir, exist_ok=True)
        dst = os.path.join(dst_dir, "sf2_termux_helper.py")
        with open(src, "rb") as sf:
            data = sf.read()
        if (not os.path.isfile(dst)) or open(dst, "rb").read() != data:
            with open(dst, "wb") as df:
                df.write(data)
    except Exception:
        pass

def start_server(preferred_port=PORT):
    os.makedirs(BASE_DIR, exist_ok=True)
    sync_termux_helper_to_sdcard()
    bundle_editor.configure(BASE_DIR, os.path.join(BASE_DIR, ".sf2_bundle_studio"))
    bundle_editor.reload_runtime_modules()
    for p in range(int(preferred_port), int(preferred_port) + 20):
        try:
            httpd = ReusableHTTPServer(("127.0.0.1", p), BundleHandler)
            SERVER_REF["httpd"] = httpd
            return httpd, httpd.server_address[1]
        except OSError:
            continue
    raise RuntimeError("No free localhost port available (8080-8099)")


if __name__ == "__main__":
    httpd, bound_port = start_server(PORT)
    print(f"\n========================================================")
    print(f"  SF2 Asset Bundle Studio Pro v4.0 (UAB Edition)")
    print(f"  Open in Chrome: http://127.0.0.1:{bound_port}/")
    print(f"========================================================\n", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
