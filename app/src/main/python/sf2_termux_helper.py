#!/usr/bin/env python3
"""
SF2 Termux Hybrid Helper Bridge v4.3 (http://127.0.0.1:8090)
Fully Automatic Background Engine for SF2 Bundle Studio Pro APK:
- Auto-checks all Termux libraries on startup & auto-installs missing ones silently
- FFmpeg Universal Audio Decoder (MP3 / M4A / FLAC / 24-bit & 32-bit WAV -> PCM16 WAV)
- Native Texture Decoder (ASTC / ETC / BC / PVRTC / Crunch) & ASTC Encoder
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
import urllib.request
from collections import deque

PORT = 8090
SERVER_REF = {"httpd": None}

BRIDGE_SPECS = [
    {"id": "ffmpeg", "label": "FFmpeg", "kind": "binary", "check": "ffmpeg", "termux_pkg": "ffmpeg", "pip": None, "desc": "MP3 / M4A / 24-bit & 32-bit WAV Audio Decoder"},
    {"id": "texture2ddecoder", "label": "texture2ddecoder", "kind": "module", "check": "texture2ddecoder", "termux_pkg": None, "pip": "texture2ddecoder", "desc": "Extra ASTC / Crunch / PVRTC Decoder"},
    {"id": "astc_encoder", "label": "astc-encoder-py", "kind": "module", "check": "astc_encoder", "termux_pkg": None, "pip": "astc-encoder-py", "desc": "Fast ASTC 4x4 / 6x6 Texture Encoder"},
    {"id": "lz4", "label": "lz4 (native)", "kind": "module", "check": "lz4", "termux_pkg": None, "pip": "lz4", "desc": "Fast Native LZ4 Compression"},
]

ASTC_FORMATS = {
    48: (4, 4), 49: (5, 5), 50: (6, 6), 51: (8, 8), 52: (10, 10), 53: (12, 12),
    54: (4, 4), 55: (5, 5), 56: (6, 6), 57: (8, 8), 58: (10, 10), 59: (12, 12),
}

INSTALL_LOCK = threading.Lock()
INSTALL_STATE = {"running": False, "done": True, "current": "", "logs": deque(maxlen=220), "error": ""}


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
        "ok": True, "bridge_version": "4.3", "port": PORT,
        "items": items, "missing": missing,
        "installing": INSTALL_STATE["running"],
        "current_install": INSTALL_STATE["current"],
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
        if INSTALL_STATE["running"]:
            return
        INSTALL_STATE["running"] = True
        INSTALL_STATE["done"] = False
        INSTALL_STATE["error"] = ""
        INSTALL_STATE["logs"].clear()
    try:
        wanted = [sp for sp in BRIDGE_SPECS if (not pkg_ids or sp["id"] in pkg_ids)]
        for sp in wanted:
            if _check_spec(sp):
                _log(f"[OK] {sp['label']} already installed.")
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


def _read_exact(rfile, length):
    chunks = []
    rem = length
    while rem > 0:
        part = rfile.read(min(rem, 65536))
        if not part:
            break
        chunks.append(part)
        rem -= len(part)
    return b"".join(chunks)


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
        try:
            p = urllib.parse.urlparse(self.path).path
            if p in ("/", "/bridge/status", "/bridge/ping"):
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
            if p == "/bridge/shutdown":
                self.send_json({"ok": True, "closing": True})
                threading.Thread(
                    target=lambda: SERVER_REF["httpd"] and SERVER_REF["httpd"].shutdown(),
                    daemon=True,
                ).start()
                return
            return self.send_json({"error": "Not found"}, 404)
        except Exception as e:
            return self.send_json({"error": f"{type(e).__name__}: {e}"}, 500)

    def do_POST(self):
        try:
            p = urllib.parse.urlparse(self.path).path
            length = int(self.headers.get("Content-Length") or 0)
            body = _read_exact(self.rfile, length) if length > 0 else b""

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
                    return self.send_json({"error": "ffmpeg Termux mein install nahi hai"}, 503)
                req = json.loads(body.decode("utf-8"))
                raw = base64.b64decode(req["raw_b64"])
                ext = req.get("ext") or ".audio"
                rate = int(req.get("rate") or 44100)
                ch = int(req.get("channels") or 1)
                with tempfile.TemporaryDirectory() as tmpdir:
                    in_p = os.path.join(tmpdir, "in" + ext)
                    out_p = os.path.join(tmpdir, "out.wav")
                    with open(in_p, "wb") as f:
                        f.write(raw)
                    res = subprocess.run(
                        [ffmpeg_bin, "-y", "-i", in_p, "-vn", "-acodec", "pcm_s16le", "-ar", str(rate), "-ac", str(ch), out_p],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
                    )
                    if res.returncode != 0 or not os.path.isfile(out_p):
                        return self.send_json({"error": f"FFmpeg error: {(res.stderr or '')[-250:]}"}, 500)
                    with open(out_p, "rb") as f:
                        wav_bytes = f.read()
                self.send_response(200)
                self._cors_headers()
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(wav_bytes)))
                self.end_headers()
                self.wfile.write(wav_bytes)
                return

            if p == "/bridge/decode_tex":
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

            if p == "/bridge/encode_tex":
                import astc_encoder
                req = json.loads(body.decode("utf-8"))
                rgba = base64.b64decode(req["rgba_b64"])
                w, h = int(req["w"]), int(req["h"])
                bx, by = int(req.get("bx", 4)), int(req.get("by", 4))
                cfg = astc_encoder.ASTCConfig(astc_encoder.ASTCProfile.LDR_SRGB, bx, by, 1, 60.0)
                ctx = astc_encoder.ASTCContext(cfg)
                astc_img = astc_encoder.ASTCImage(astc_encoder.ASTCType.U8, w, h, 1, rgba)
                enc_bytes = ctx.compress(astc_img, astc_encoder.ASTCSwizzle.from_str("RGBA"))
                self.send_response(200)
                self._cors_headers()
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(enc_bytes)))
                self.end_headers()
                self.wfile.write(enc_bytes)
                return

            return self.send_json({"error": "Not found"}, 404)
        except Exception as e:
            return self.send_json({"error": f"{type(e).__name__}: {e}"}, 500)


def _already_running():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/bridge/ping", timeout=0.8) as r:
            return r.status == 200
    except Exception:
        return False


def _auto_check_and_install_missing():
    """Silently auto-installs any missing optional Termux libraries in background on helper launch."""
    st = get_bridge_status()
    if st["missing"]:
        _log(f"[AutoCheck] Missing libraries detected: {st['missing']} — auto-installing in background...")
        _run_install_worker(st["missing"])


if __name__ == "__main__":
    if _already_running():
        print(f"[OK] SF2 Termux Helper pehle se http://127.0.0.1:{PORT} par chal raha hai!", flush=True)
        sys.exit(0)
    httpd = ReusableServer(("127.0.0.1", PORT), BridgeHandler)
    SERVER_REF["httpd"] = httpd
    threading.Thread(target=_auto_check_and_install_missing, daemon=True).start()
    print(f"\n======================================================")
    print(f"  SF2 Termux Hybrid Helper Bridge v4.3 (Full Auto)")
    print(f"  Listening on http://127.0.0.1:{PORT}")
    print(f"======================================================\n", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
