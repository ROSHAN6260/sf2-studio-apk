#!/usr/bin/env python3
"""
SF2 Asset Bundle Studio Pro v4.3 — Dedicated Standalone + Full-Auto Hybrid Server
"""
import base64
import http.server
import json
import os
import socketserver
import threading
import traceback
import urllib.parse

import bundle_editor

PORT = 8080
BASE_DIR = "/sdcard/SF2"
SERVER_REF = {"httpd": None}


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
                return self.send_json({"ok": True, "version": "4.3"})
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


def sync_termux_helper_to_sdcard():
    """Unconditionally writes embedded sf2_termux_helper.py to /sdcard/SF2/.sf2_bundle_studio/."""
    try:
        import _embedded_helper
        data = base64.b64decode(_embedded_helper.HELPER_B64)
        dst_dir = os.path.join(BASE_DIR, ".sf2_bundle_studio")
        os.makedirs(dst_dir, exist_ok=True)
        dst = os.path.join(dst_dir, "sf2_termux_helper.py")
        if (not os.path.isfile(dst)) or open(dst, "rb").read() != data:
            with open(dst, "wb") as df:
                df.write(data)
        return dst
    except Exception as e:
        print(f"[WARN] sync_termux_helper_to_sdcard: {e}", flush=True)
        return ""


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
    print(f"  SF2 Asset Bundle Studio Pro v4.3 (Full Auto Edition)")
    print(f"  Open in Chrome: http://127.0.0.1:{bound_port}/")
    print(f"========================================================\n", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
