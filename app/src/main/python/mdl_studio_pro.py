#!/usr/bin/env python3
"""
SF2 MDL Studio Pro v20 — Standalone Blender-Style Landscape 3D Armor & Pose Editor
Runs independently from Bundle Studio on http://127.0.0.1:8081/mdl (pure Python stdlib, zero pip installs!)
"""
import http.server
import json
import os
import socketserver
import threading
import urllib.parse

import mdl_editor

PORT = 8081
BASE_DIR = "/sdcard/SF2"
SERVER_REF = {"httpd": None}


class ReusableHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class MDLHandler(http.server.BaseHTTPRequestHandler):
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
            self.send_response(302)
            self.send_header("Location", "/mdl")
            self.end_headers()
            return
        if parsed.path == "/api/shutdown":
            self.send_json({"ok": True})
            threading.Thread(target=lambda: SERVER_REF["httpd"] and SERVER_REF["httpd"].shutdown(), daemon=True).start()
            return
        if mdl_editor.handle_get(self, parsed, qs):
            return
        self.send_json({"error": f"Not found: {parsed.path}"}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length > 0 else b""
        if mdl_editor.handle_post(self, parsed, qs, body):
            return
        self.send_json({"error": f"Not found: {parsed.path}"}, 404)


def start_server(preferred_port=PORT):
    os.makedirs(BASE_DIR, exist_ok=True)
    for p in range(int(preferred_port), int(preferred_port) + 20):
        try:
            httpd = ReusableHTTPServer(("127.0.0.1", p), MDLHandler)
            SERVER_REF["httpd"] = httpd
            return httpd, httpd.server_address[1]
        except OSError:
            continue
    raise RuntimeError("No free port available (8081-8100)")


if __name__ == "__main__":
    httpd, bound_port = start_server(PORT)
    print(f"\n====================================================")
    print(f"  SF2 MDL Studio Pro v20 (Blender Landscape UI)")
    print(f"  Open in Chrome: http://127.0.0.1:{bound_port}/mdl")
    print(f"====================================================\n", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
