#!/usr/bin/env python3
"""
SF2 Termux Hybrid Helper Bridge v4.0 (http://127.0.0.1:8090)
Provides optional native tools (ffmpeg, astcenc, texture2ddecoder, astc-encoder-py)
and 1-click library auto-installation for SF2 Bundle Studio Pro APK!
"""
import base64
import http.server
import importlib.util
import io
import json
import os
import shutil
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from collections import deque

PORT = 8090

BRIDGE_SPECS = [
    {"id": "ffmpeg", "label": "FFmpeg", "kind": "binary", "check": "ffmpeg", "termux_pkg": "ffmpeg", "pip": None, "desc": "MP3 / M4A / FLAC / AAC Audio Decoder"},
    {"id": "texture2ddecoder", "label": "texture2ddecoder", "kind": "module", "check": "texture2ddecoder", "termux_pkg": None, "pip": "texture2ddecoder", "desc": "Extra ASTC / Crunch / PVRTC Decoder"},
    {"id": "astc_encoder", "label": "astc-encoder-py", "kind": "module", "check": "astc_encoder", "termux_pkg": None, "pip": "astc-encoder-py", "desc": "Fast ASTC 4x4 / 6x6 Texture Encoder"},
    {"id": "astcenc", "label": "astcenc CLI", "kind": "binary", "check": "astcenc", "termux_pkg": "astc-encoder", "pip": None, "desc": "ARM ASTC CLI Encoder/Decoder"},
    {"id": "lz4", "label": "lz4 (native)", "kind": "module", "check": "lz4", "termux_pkg": None, "pip": "lz4", "desc": "Fast Native LZ4 Compression"},
]

ASTC_FORMATS = {
    48: (4, 4), 49: (5, 5), 50: (6, 6), 51: (8, 8), 52: (10, 10), 53: (12, 12),
    54: (4, 4), 55: (5, 5), 56: (6, 6), 57: (8, 8), 58: (10, 10), 59: (12, 12),
}

INSTALL_LOCK = threading.Lock()
INSTALL_STATE = {"running": False, "done": True, "current": "", "logs": deque(maxlen=160), "error": ""}


def _check_spec(sp):
    importlib.invalidate_caches()
    if sp["kind"] == "binary":
        return shutil.which(sp["check"]) is not None
    return importlib.util.find_spec(sp["check"]) is not None


def get_bridge_status():
    items = []
    missing = []
    for sp in BRIDGE_SPECS:
        ok = _check_spec(sp)
        items.append({
            "id": sp["id"], "label": sp["label"], "installed": ok,
            "desc": sp["desc"], "termux_pkg": sp["termux_pkg"], "pip": sp["pip"],
        })
        if not ok:
            missing.append(sp["id"])
    return {
        "ok": True, "bridge_version": "4.0", "port": PORT,
        "items": items, "missing": missing,
        "installing": INSTALL_STATE["running"],
    }


def _log(msg):
    txt = str(msg).rstrip("\r\n")
    if not txt:
        return
    print(txt, flush=True)
    with INSTALL_LOCK:
        INSTALL_STATE["logs"].append(txt)


def _run_install_worker(pkg_ids):
    with INSTALL_LOCK:
        INSTALL_STATE["running"] = True
        INSTALL_STATE["done"] = False
        INSTALL_STATE["error"] = ""
        INSTALL_STATE["logs"].clear()
    try:
        wanted = [sp for sp in BRIDGE_SPECS if (not pkg_ids or sp["id"] in pkg_ids)]
        for sp in wanted:
            if _check_spec(sp):
                _log(f"[OK] {sp['label']} pehle se installed hai.")
                continue
            with INSTALL_LOCK:
                INSTALL_STATE["current"] = sp["label"]
            cmds = []
            if sp["termux_pkg"] and shutil.which("pkg"):
                cmds.append(["pkg", "install", "-y", sp["termux_pkg"]])
            if sp["pip"]:
                cmds.append([sys.executable, "-m", "pip", "install", "--prefer-binary", sp["pip"]])
            for cmd in cmds:
                _log(f"$ {' '.join(cmd)}")
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
                for line in proc.stdout:
                    _log(line)
                proc.wait()
                if proc.returncode == 0:
                    _log(f"[INSTALLED] {sp['label']}")
                    break
                else:
                    _log(f"[WARN] Exit code {proc.returncode} for {sp['label']}")
    except Exception as e:
        with INSTALL_LOCK:
            INSTALL_STATE["error"] = str(e)
        _log(f"[ERROR] {e}")
    finally:
        with INSTALL_LOCK:
            INSTALL_STATE["running"] = False
            INSTALL_STATE["done"] = True
            INSTALL_STATE["current"] = ""


class ReusableServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class BridgeHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def send_json(self, obj, code=200):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self._cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors_headers()
        self.end_headers()

    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path
        if p in ("/", "/bridge/status"):
            return self.send_json(get_bridge_status())
        if p == "/bridge/install_status":
            with INSTALL_LOCK:
                return self.send_json({
                    "running": INSTALL_STATE["running"],
                    "done": INSTALL_STATE["done"],
                    "current": INSTALL_STATE["current"],
                    "error": INSTALL_STATE["error"],
                    "logs": list(INSTALL_STATE["logs"]),
                })
        return self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        p = urllib.parse.urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length > 0 else b""

        if p == "/bridge/install":
            req = json.loads(body.decode("utf-8") or "{}")
            pkgs = req.get("packages") or []
            if INSTALL_STATE["running"]:
                return self.send_json({"ok": True, "already_running": True})
            threading.Thread(target=_run_install_worker, args=(pkgs,), daemon=True).start()
            return self.send_json({"ok": True, "started": True})

        if p == "/bridge/audio_decode":
            ffmpeg_bin = shutil.which("ffmpeg")
            if not ffmpeg_bin:
                return self.send_json({"error": "ffmpeg Termux mein install nahi hai (Install dabayein)"}, 503)
            try:
                req = json.loads(body.decode("utf-8"))
                raw = base64.b64decode(req["raw_b64"])
                ext = req.get("ext") or ".audio"
                rate = int(req.get("rate") or 44100)
                ch = int(req.get("channels") or 1)
                with tempfile.TemporaryDirectory() as tmpdir:
                    in_p = os.path.join(tmpdir, "in" + ext)
                    out_p = os.path.join(tmpdir, "out.wav")
                    open(in_p, "wb").write(raw)
                    subprocess.run(
                        [ffmpeg_bin, "-y", "-i", in_p, "-acodec", "pcm_s16le", "-ar", str(rate), "-ac", str(ch), out_p],
                        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                    wav_bytes = open(out_p, "rb").read()
                self.send_response(200)
                self._cors_headers()
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(wav_bytes)))
                self.end_headers()
                self.wfile.write(wav_bytes)
                return
            except Exception as e:
                return self.send_json({"error": str(e)}, 500)

        if p == "/bridge/decode_tex":
            try:
                from PIL import Image
                req = json.loads(body.decode("utf-8"))
                raw = base64.b64decode(req["raw_b64"])
                w, h, fmt = int(req["w"]), int(req["h"]), int(req["fmt"])
                img = None
                try:
                    import texture2ddecoder
                    dec = None
                    if fmt == 34: dec = texture2ddecoder.decode_etc1(raw, w, h)
                    elif fmt == 45: dec = texture2ddecoder.decode_etc2(raw, w, h)
                    elif fmt == 46: dec = texture2ddecoder.decode_etc2a1(raw, w, h)
                    elif fmt == 47: dec = texture2ddecoder.decode_etc2a8(raw, w, h)
                    elif fmt in ASTC_FORMATS:
                        bx, by = ASTC_FORMATS[fmt]
                        dec = texture2ddecoder.decode_astc(raw, w, h, bx, by)
                    elif fmt == 10: dec = texture2ddecoder.decode_bc1(raw, w, h)
                    elif fmt == 12: dec = texture2ddecoder.decode_bc3(raw, w, h)
                    elif fmt == 25: dec = texture2ddecoder.decode_bc7(raw, w, h)
                    elif fmt in (30, 31): dec = texture2ddecoder.decode_pvrtc(raw, w, h, True)
                    elif fmt in (32, 33): dec = texture2ddecoder.decode_pvrtc(raw, w, h, False)
                    elif fmt in (28, 29, 64, 65):
                        unpacked = texture2ddecoder.unpack_crunch(raw)
                        if fmt == 28: dec = texture2ddecoder.decode_bc1(unpacked, w, h)
                        elif fmt == 29: dec = texture2ddecoder.decode_bc3(unpacked, w, h)
                        elif fmt == 64: dec = texture2ddecoder.decode_etc1(unpacked, w, h)
                        elif fmt == 65: dec = texture2ddecoder.decode_etc2a8(unpacked, w, h)
                    if dec:
                        img = Image.frombytes("RGBA", (w, h), dec, "raw", "BGRA").transpose(Image.FLIP_TOP_BOTTOM)
                except Exception:
                    pass
                if img is None and fmt in ASTC_FORMATS and shutil.which("astcenc"):
                    bx, by = ASTC_FORMATS[fmt]
                    blocks_x = (w + bx - 1) // bx
                    blocks_y = (h + by - 1) // by
                    hdr = struct.pack("<IBBB3s3s3s", 0x5CA1AB13, bx, by, 1, w.to_bytes(3, "little"), h.to_bytes(3, "little"), (1).to_bytes(3, "little"))
                    with tempfile.TemporaryDirectory() as td:
                        ip, op = os.path.join(td, "in.astc"), os.path.join(td, "out.tga")
                        open(ip, "wb").write(hdr + raw[: blocks_x * blocks_y * 16])
                        subprocess.run([shutil.which("astcenc"), "-ds", ip, op, "-silent"], check=True)
                        img = Image.open(op).convert("RGBA").transpose(Image.FLIP_TOP_BOTTOM)
                if img is None:
                    return self.send_json({"error": f"Format {fmt} not decoded in Termux"}, 422)
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                png_b = buf.getvalue()
                self.send_response(200)
                self._cors_headers()
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(png_b)))
                self.end_headers()
                self.wfile.write(png_b)
                return
            except Exception as e:
                return self.send_json({"error": str(e)}, 500)

        return self.send_json({"error": "Not found"}, 404)


if __name__ == "__main__":
    httpd = ReusableServer(("127.0.0.1", PORT), BridgeHandler)
    print(f"\n======================================================")
    print(f"  SF2 Termux Hybrid Helper Bridge v4.0")
    print(f"  Listening on http://127.0.0.1:{PORT}")
    print(f"  Ab SF2 Bundle Studio Pro APK kholein — auto-connect!")
    print(f"======================================================\n", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
