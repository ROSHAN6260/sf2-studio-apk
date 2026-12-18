#!/usr/bin/env python3
# ==============================================================================
# SF2 All-in-One Studio V3.2 Pro — Modular Main Launcher (sf2_studio.py)
# Created by: Roshan X (Concept, Workflow & Direction)
# Co-developed with: Leela (AI Coding Assistant)
#
# Architecture (3 Independent Files):
#   1. sf2_studio.py     -> Server, Live Auto Library Installer & Safe Router
#   2. bundle_editor.py  -> AssetBundle, Texture, Audio (FSB5) & Font Editor
#   3. mdl_editor.py     -> 3D Model Editor, Cloth, Capsules & presets.json
# ==============================================================================
import argparse
import html
import importlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading
import traceback
import types
import urllib.parse
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.dont_write_bytecode = True

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
if SCRIPT_DIR and SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)


class _DummyFmod(types.ModuleType):
    def __getattr__(self, name):
        return None


if "fmod_toolkit" not in sys.modules and importlib.util.find_spec("fmod_toolkit") is None:
    _df = _DummyFmod("fmod_toolkit")
    _df.__path__ = []
    sys.modules["fmod_toolkit"] = _df


def _is_termux():
    return os.path.isdir("/data/data/com.termux") or shutil.which("pkg") is not None


if _is_termux():
    _tbin = "/data/data/com.termux/files/usr/bin"
    _cur_path = os.environ.get("PATH", "")
    if _tbin not in _cur_path.split(":"):
        os.environ["PATH"] = _tbin + (":" + _cur_path if _cur_path else "")


def _pkg_bin():
    return shutil.which("pkg") or (
        "/data/data/com.termux/files/usr/bin/pkg"
        if os.path.isfile("/data/data/com.termux/files/usr/bin/pkg")
        else None
    )


def init_workspace_dir():
    preferred = "/sdcard/SF2"
    try:
        os.makedirs(preferred, exist_ok=True)
        test_f = os.path.join(preferred, ".write_test")
        with open(test_f, "wb") as tf:
            tf.write(b"ok")
        os.remove(test_f)
        return preferred
    except Exception:
        fallback = os.path.expanduser("~/SF2")
        try:
            os.makedirs(fallback, exist_ok=True)
            return fallback
        except Exception:
            return os.getcwd()


BASE_DIR = init_workspace_dir()
FALLBACK_DIRS = [BASE_DIR, SCRIPT_DIR, "/sdcard/SF2", "/sdcard/Bundle CE", "/sdcard/Top", "/sdcard/Download", os.path.expanduser("~/SF2")]
SERVER_REF = {"httpd": None}

# ==============================================================================
# CRASH-ISOLATED MODULE LOADER (bundle_editor.py & mdl_editor.py)
# ==============================================================================
MODULE_LOCK = threading.Lock()
MODULES = {
    "bundle": None,
    "bundle_err": "",
    "mdl": None,
    "mdl_err": "",
}


def _load_one_module(mod_name, force_reload=False):
    importlib.invalidate_caches()
    if force_reload and mod_name in sys.modules:
        return importlib.reload(sys.modules[mod_name])
    return importlib.import_module(mod_name)


def load_studio_modules(force_reload=False):
    with MODULE_LOCK:
        # 1. Bundle Editor
        try:
            bmod = _load_one_module("bundle_editor", force_reload=force_reload)
            if hasattr(bmod, "configure"):
                bmod.configure(BASE_DIR, SCRIPT_DIR, FALLBACK_DIRS)
            if hasattr(bmod, "reload_runtime_modules"):
                bmod.reload_runtime_modules()
            MODULES["bundle"] = bmod
            MODULES["bundle_err"] = ""
        except Exception:
            MODULES["bundle"] = None
            MODULES["bundle_err"] = traceback.format_exc()
            print("[WARN] bundle_editor.py load error (3D Editor phir bhi chalta rahega):", flush=True)
            print(MODULES["bundle_err"], flush=True)

        # 2. 3D Model Editor
        try:
            mmod = _load_one_module("mdl_editor", force_reload=force_reload)
            if hasattr(mmod, "configure"):
                mmod.configure(BASE_DIR, SCRIPT_DIR)
            MODULES["mdl"] = mmod
            MODULES["mdl_err"] = ""
        except Exception:
            MODULES["mdl"] = None
            MODULES["mdl_err"] = traceback.format_exc()
            print("[WARN] mdl_editor.py load error (Bundle Editor phir bhi chalta rahega):", flush=True)
            print(MODULES["mdl_err"], flush=True)


def _reload_runtime_modules():
    importlib.invalidate_caches()
    with MODULE_LOCK:
        bmod = MODULES.get("bundle")
    if bmod is not None and hasattr(bmod, "reload_runtime_modules"):
        try:
            bmod.reload_runtime_modules()
        except Exception:
            pass
    elif bmod is None:
        load_studio_modules(force_reload=True)


def check_decoders():
    bmod = MODULES.get("bundle")
    mmod = MODULES.get("mdl")
    return {
        "texture2ddecoder": importlib.util.find_spec("texture2ddecoder") is not None,
        "astc_encoder_py": importlib.util.find_spec("astc_encoder") is not None,
        "fonttools": importlib.util.find_spec("fontTools") is not None,
        "astcenc_cli": shutil.which("astcenc") is not None,
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "vorbis_profiles": len(getattr(bmod, "VORBIS_CRC_TABLE", {})) if bmod else 0,
        "presets_json": bool(mmod.find_presets_json()) if (mmod and hasattr(mmod, "find_presets_json")) else False,
        "modules": {
            "bundle_editor": bmod is not None,
            "mdl_editor": mmod is not None,
        },
    }


# ==============================================================================
# LIVE AUTO LIBRARY SCANNER & INSTALLER
# ==============================================================================
DEPENDENCY_SPECS = [
    {"id": "pillow", "label": "Pillow (PIL)", "kind": "module", "check": "PIL", "pip": "pillow", "termux_pkg": "python-pillow", "required": True, "desc": "Textures, PNG & Atlas Engine"},
    {"id": "UnityPy", "label": "UnityPy", "kind": "module", "check": "UnityPy", "pip": "UnityPy", "termux_pkg": None, "required": True, "desc": "Unity AssetBundle Reader & Packer"},
    {"id": "fonttools", "label": "fontTools", "kind": "module", "check": "fontTools", "pip": "fonttools", "termux_pkg": None, "required": True, "desc": "MAJA_LOVE Font Auto-Scaler"},
    {"id": "lz4", "label": "lz4", "kind": "module", "check": "lz4", "pip": "lz4", "termux_pkg": None, "required": True, "desc": "Fast LZ4 Bundle Compression"},
    {"id": "texture2ddecoder", "label": "texture2ddecoder", "kind": "module", "check": "texture2ddecoder", "pip": "texture2ddecoder", "termux_pkg": None, "required": False, "desc": "ASTC / ETC2 / Crunch Texture Decoder"},
    {"id": "astc_encoder", "label": "astc-encoder-py", "kind": "module", "check": "astc_encoder", "pip": "astc-encoder-py", "termux_pkg": None, "required": False, "desc": "Fast ASTC 4x4 / 6x6 Texture Encoder"},
    {"id": "ffmpeg", "label": "ffmpeg", "kind": "binary", "check": "ffmpeg", "pip": None, "termux_pkg": "ffmpeg", "required": False, "desc": "MP3 / Audio Format Decoder"},
]

SETUP_LOCK = threading.Lock()
SETUP_STATE = {
    "ready": False,
    "running": False,
    "status": "scanning",
    "banner": "Scanning installed libraries...",
    "current_pkg": "",
    "missing_names": [],
    "items": [],
    "logs": deque(maxlen=250),
    "done_count": 0,
    "total_count": len(DEPENDENCY_SPECS),
    "required_ok": False,
}


def _setup_log(msg):
    text = str(msg).rstrip("\r\n")
    if not text:
        return
    try:
        print(text, flush=True)
    except Exception:
        pass
    with SETUP_LOCK:
        SETUP_STATE["logs"].append(text)


def _is_spec_installed(spec):
    importlib.invalidate_caches()
    if spec["kind"] == "binary":
        return shutil.which(spec["check"]) is not None
    return importlib.util.find_spec(spec["check"]) is not None


def scan_dependencies():
    items = []
    missing = []
    done = 0
    req_ok = True
    for spec in DEPENDENCY_SPECS:
        ok = _is_spec_installed(spec)
        if ok:
            done += 1
        else:
            missing.append(spec["label"])
            if spec["required"]:
                req_ok = False
        items.append({
            "id": spec["id"],
            "label": spec["label"],
            "required": spec["required"],
            "desc": spec["desc"],
            "state": "installed" if ok else "not_installed",
            "detail": "Installed" if ok else "This library has not been installed",
        })
    with SETUP_LOCK:
        SETUP_STATE["items"] = items
        SETUP_STATE["missing_names"] = missing
        SETUP_STATE["done_count"] = done
        SETUP_STATE["total_count"] = len(items)
        SETUP_STATE["required_ok"] = req_ok
        if not missing:
            SETUP_STATE["ready"] = True
            SETUP_STATE["status"] = "ready"
            SETUP_STATE["banner"] = "All libraries are installed — Ready!"
            SETUP_STATE["current_pkg"] = ""
        else:
            SETUP_STATE["ready"] = False
            SETUP_STATE["status"] = "installing"
            SETUP_STATE["banner"] = f"This library has not been installed: {', '.join(missing)}"
    if req_ok:
        _reload_runtime_modules()
    return missing


def _stream_install_cmd(cmd):
    env = dict(os.environ)
    env["DEBIAN_FRONTEND"] = "noninteractive"
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    out_tail = []
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            env=env,
        )
        if proc.stdout:
            for raw_line in proc.stdout:
                line = raw_line.replace("\r", "\n").strip()
                if line:
                    for sub in line.splitlines():
                        sub = sub.strip()
                        if sub:
                            _setup_log(sub)
                            out_tail.append(sub)
                            if len(out_tail) > 40:
                                out_tail.pop(0)
        rc = proc.wait()
        return rc == 0, "\n".join(out_tail)
    except Exception as e:
        _setup_log(f"[ERROR] Command failed: {e}")
        return False, str(e)


def _update_item_state(item_id, state, detail):
    with SETUP_LOCK:
        done = 0
        req_ok = True
        for it in SETUP_STATE["items"]:
            if it["id"] == item_id:
                it["state"] = state
                it["detail"] = detail
            if it["state"] == "installed":
                done += 1
            elif it["required"]:
                req_ok = False
        SETUP_STATE["done_count"] = done
        SETUP_STATE["required_ok"] = req_ok


def _install_dependencies_worker():
    with SETUP_LOCK:
        if SETUP_STATE["running"]:
            return
        SETUP_STATE["running"] = True
        SETUP_STATE["status"] = "installing"

    try:
        in_termux = _is_termux()
        pkg_exe = _pkg_bin()
        pkg_updated = False
        clang_tried = False

        _setup_log("=======================================================")
        _setup_log("  SF2 Studio Auto-Setup: Scanning missing libraries...")
        _setup_log("=======================================================")

        for spec in DEPENDENCY_SPECS:
            if _is_spec_installed(spec):
                _update_item_state(spec["id"], "installed", "Installed")
                continue

            lbl = spec["label"]
            with SETUP_LOCK:
                SETUP_STATE["current_pkg"] = lbl
                SETUP_STATE["banner"] = f"This library has not been installed: {lbl} — Installing..."

            _update_item_state(spec["id"], "installing", "This library has not been installed — Installing...")
            _setup_log(f"\n[NOT INSTALLED] This library has not been installed: {lbl}")
            _setup_log(f"[INSTALLING] Starting installation for {lbl}...")

            installed = False

            if in_termux and spec["termux_pkg"] and pkg_exe:
                if not pkg_updated:
                    _setup_log("[PKG] Updating Termux package index...")
                    _stream_install_cmd([pkg_exe, "update", "-y"])
                    pkg_updated = True
                _setup_log(f"[PKG] Installing {spec['termux_pkg']} ...")
                _stream_install_cmd([pkg_exe, "install", "-y", spec["termux_pkg"]])
                if _is_spec_installed(spec):
                    installed = True

            if not installed and spec["pip"]:
                if importlib.util.find_spec("pip") is None and in_termux and pkg_exe:
                    _setup_log("[PIP] Installing python-pip via Termux pkg...")
                    _stream_install_cmd([pkg_exe, "install", "-y", "python-pip"])
                _setup_log(f"[PIP] Installing {spec['pip']} ...")
                ok, tail = _stream_install_cmd([
                    sys.executable, "-m", "pip", "install", "--prefer-binary", spec["pip"]
                ])
                if _is_spec_installed(spec):
                    installed = True
                elif (
                    not installed
                    and in_termux
                    and pkg_exe
                    and spec["required"]
                    and not clang_tried
                    and any(k in tail.lower() for k in ("clang", "gcc", "c compiler", "build_ext"))
                    and shutil.which("clang") is None
                ):
                    clang_tried = True
                    _setup_log("[BUILD] Compiler needed for wheel build — installing clang...")
                    _stream_install_cmd([pkg_exe, "install", "-y", "clang"])
                    _setup_log(f"[PIP] Retrying {spec['pip']} ...")
                    _stream_install_cmd([
                        sys.executable, "-m", "pip", "install", "--prefer-binary", spec["pip"]
                    ])
                    if _is_spec_installed(spec):
                        installed = True

            if installed or _is_spec_installed(spec):
                _update_item_state(spec["id"], "installed", "Installed successfully")
                _setup_log(f"[OK] {lbl} installed successfully!")
            else:
                _update_item_state(spec["id"], "failed", "Install failed — check internet & retry")
                _setup_log(f"[FAILED] Could not install {lbl}!")

        _reload_runtime_modules()

        with SETUP_LOCK:
            req_failed = [it["label"] for it in SETUP_STATE["items"] if it["required"] and it["state"] != "installed"]
            opt_failed = [it["label"] for it in SETUP_STATE["items"] if (not it["required"]) and it["state"] != "installed"]
            SETUP_STATE["current_pkg"] = ""
            if not req_failed and not opt_failed:
                SETUP_STATE["ready"] = True
                SETUP_STATE["status"] = "ready"
                SETUP_STATE["banner"] = "All libraries installed! Opening SF2 Studio..."
                _setup_log("\n[DONE] All libraries are installed! Launching SF2 Studio...")
            elif not req_failed:
                SETUP_STATE["status"] = "partial_ready"
                SETUP_STATE["banner"] = f"Core libraries ready! Optional skipped: {', '.join(opt_failed)}"
                _setup_log(f"\n[DONE] Core libraries ready (optional failed: {', '.join(opt_failed)}).")
            else:
                SETUP_STATE["ready"] = False
                SETUP_STATE["status"] = "failed"
                SETUP_STATE["banner"] = f"This library has not been installed: {', '.join(req_failed)}"
                _setup_log(f"\n[ERROR] Required libraries missing: {', '.join(req_failed)}. Tap Retry when online.")
    finally:
        with SETUP_LOCK:
            SETUP_STATE["running"] = False


def start_dependency_setup_async():
    missing = scan_dependencies()
    if not missing:
        print("[OK] Sabhi zaroori libraries pehle se installed hain — fast launch!", flush=True)
        return False
    print(f"[SETUP] This library has not been installed: {', '.join(missing)}", flush=True)
    print("[SETUP] Live installer started — open app/browser to view progress!", flush=True)
    threading.Thread(target=_install_dependencies_worker, daemon=True).start()
    return True


def get_setup_status_payload():
    with SETUP_LOCK:
        return {
            "ready": SETUP_STATE["ready"],
            "running": SETUP_STATE["running"],
            "status": SETUP_STATE["status"],
            "banner": SETUP_STATE["banner"],
            "current_pkg": SETUP_STATE["current_pkg"],
            "missing_names": list(SETUP_STATE["missing_names"]),
            "items": [dict(x) for x in SETUP_STATE["items"]],
            "logs": list(SETUP_STATE["logs"]),
            "done_count": SETUP_STATE["done_count"],
            "total_count": SETUP_STATE["total_count"],
            "required_ok": SETUP_STATE["required_ok"],
        }


SETUP_HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>SF2 Studio — Library Installer</title>
<style>
  :root {
    --bg: #090d16; --surface: #111827; --surface-2: #161f33; --border: #243047;
    --text: #f1f5f9; --muted: #94a3b8; --accent: #38bdf8; --primary: #6366f1;
    --success: #10b981; --warn: #f59e0b; --danger: #ef4444;
  }
  * { box-sizing: border-box; font-family: 'Inter', system-ui, -apple-system, sans-serif; }
  body {
    margin: 0; background: var(--bg); color: var(--text); min-height: 100vh;
    display: flex; flex-direction: column; align-items: center; padding: 16px;
  }
  .wrap { width: 100%; max-width: 720px; }
  .hdr {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    background: linear-gradient(180deg, #131c2e 0%, #0f1625 100%);
    border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; margin-bottom: 12px;
  }
  .brand { display: flex; align-items: center; gap: 11px; }
  .logo {
    width: 38px; height: 38px; border-radius: 10px;
    background: linear-gradient(135deg, var(--primary), var(--accent));
    display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 14px; color: #fff;
  }
  .brand h1 { margin: 0; font-size: 16px; color: #fff; }
  .brand small { color: var(--muted); font-size: 11.5px; }
  .banner {
    background: rgba(245, 158, 11, 0.14); border: 1px solid rgba(245, 158, 11, 0.45);
    color: #fde68a; border-radius: 12px; padding: 12px 14px; margin-bottom: 12px;
    font-size: 13px; font-weight: 600; display: flex; align-items: center; gap: 10px;
  }
  .banner.ok { background: rgba(16, 185, 129, 0.15); border-color: rgba(16, 185, 129, 0.45); color: #6ee7b7; }
  .banner.err { background: rgba(239, 68, 68, 0.15); border-color: rgba(239, 68, 68, 0.45); color: #fca5a5; }
  .spin {
    width: 18px; height: 18px; border: 2.5px solid rgba(56, 189, 248, 0.25);
    border-top-color: var(--accent); border-radius: 50%; animation: sp 0.8s linear infinite; flex-shrink: 0;
  }
  @keyframes sp { to { transform: rotate(360deg); } }
  .card {
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 14px; margin-bottom: 12px;
  }
  .prog-head { display: flex; justify-content: space-between; font-size: 12px; color: var(--muted); margin-bottom: 7px; }
  .prog-track { width: 100%; height: 9px; background: #0b1220; border-radius: 999px; overflow: hidden; border: 1px solid #1e293b; }
  .prog-fill { height: 100%; width: 0%; background: linear-gradient(90deg, var(--primary), var(--accent), var(--success)); transition: width 0.35s ease; }
  .lib-row {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 9px 10px; border-radius: 9px; background: #0b1220; border: 1px solid #1b2538; margin-top: 7px;
  }
  .lib-name { font-size: 13px; font-weight: 700; color: #f8fafc; }
  .lib-desc { font-size: 11px; color: var(--muted); margin-top: 2px; }
  .pill {
    font-size: 11px; font-weight: 700; padding: 4px 9px; border-radius: 999px; white-space: nowrap; flex-shrink: 0;
  }
  .pill.installed { background: rgba(16, 185, 129, 0.16); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.4); }
  .pill.not_installed { background: rgba(245, 158, 11, 0.16); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.4); }
  .pill.installing { background: rgba(56, 189, 248, 0.16); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.45); }
  .pill.failed { background: rgba(239, 68, 68, 0.16); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.45); }
  .req-tag { font-size: 9.5px; color: #38bdf8; margin-left: 5px; opacity: 0.85; }
  .opt-tag { font-size: 9.5px; color: #94a3b8; margin-left: 5px; }
  .term-title { font-size: 12px; font-weight: 700; color: var(--accent); margin: 0 0 8px 0; display: flex; justify-content: space-between; }
  pre#logBox {
    margin: 0; background: #050810; color: #cbd5e1; border: 1px solid #1b2538; border-radius: 10px;
    padding: 10px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px;
    line-height: 1.45; height: 210px; overflow-y: auto; white-space: pre-wrap; word-break: break-word;
  }
  .actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
  .btn {
    border: none; border-radius: 8px; padding: 9px 14px; font-size: 12.5px; font-weight: 700;
    cursor: pointer; color: #fff; background: var(--primary);
  }
  .btn.green { background: var(--success); }
  .btn.warn { background: var(--warn); color: #090d16; }
  .btn.danger { background: rgba(239, 68, 68, 0.16); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.45); }
</style>
</head>
<body>
<div class="wrap">
  <div class="hdr">
    <div class="brand">
      <div class="logo">SF2</div>
      <div>
        <h1>SF2 Studio — Auto Library Setup</h1>
        <small>Required libraries check &amp; live Termux installer</small>
      </div>
    </div>
    <button class="btn danger" style="padding:6px 10px; font-size:11.5px;" onclick="stopSrv()">Stop</button>
  </div>

  <div class="banner" id="bannerBox">
    <div class="spin" id="spinIcon"></div>
    <span id="bannerText">Scanning installed libraries...</span>
  </div>

  <div class="card">
    <div class="prog-head">
      <span id="progLabel">Checking libraries...</span>
      <span id="progCount">0 / 7</span>
    </div>
    <div class="prog-track"><div class="prog-fill" id="progFill"></div></div>
    <div id="libList"></div>
    <div class="actions" id="actionBar" style="display:none;">
      <button class="btn warn" id="btnRetry" onclick="retryInstall()">Retry Missing Libraries</button>
      <button class="btn green" id="btnContinue" style="display:none;" onclick="continueToStudio()">Open SF2 Studio Now</button>
    </div>
  </div>

  <div class="card">
    <div class="term-title">
      <span>Termux Live Install Process</span>
      <span id="runBadge" style="color:#34d399;">Running...</span>
    </div>
    <pre id="logBox">Connecting to Termux installer...</pre>
  </div>
</div>

<script>
let RELOADING = false;
function esc(s) { return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
function labelState(st) {
  if (st === 'installed') return 'Installed ✓';
  if (st === 'installing') return 'Installing...';
  if (st === 'failed') return 'Failed ✗';
  return 'Not Installed';
}

async function pollSetup() {
  if (RELOADING) return;
  try {
    const res = await fetch('/api/setup_status', { cache: 'no-store' });
    const d = await res.json();
    const banner = document.getElementById('bannerBox');
    const bTxt = document.getElementById('bannerText');
    const spin = document.getElementById('spinIcon');
    bTxt.textContent = d.banner || 'Checking...';
    banner.className = 'banner' + (d.ready || d.status === 'partial_ready' ? ' ok' : (d.status === 'failed' ? ' err' : ''));
    spin.style.display = d.running ? 'block' : 'none';

    const pct = d.total_count ? Math.round((d.done_count / d.total_count) * 100) : 0;
    document.getElementById('progFill').style.width = pct + '%';
    document.getElementById('progCount').textContent = `${d.done_count} / ${d.total_count} (${pct}%)`;
    document.getElementById('progLabel').textContent = d.running
      ? (d.current_pkg ? `Installing ${d.current_pkg}... App ko band na karein` : 'Installing missing libraries...')
      : (d.ready ? 'All libraries installed! Launching Studio...' : 'Setup paused — action required');
    document.getElementById('runBadge').textContent = d.running ? 'Installing...' : (d.ready ? 'Complete ✓' : 'Waiting');

    document.getElementById('libList').innerHTML = (d.items || []).map(it => `
      <div class="lib-row">
        <div style="min-width:0;">
          <div class="lib-name">${esc(it.label)}<span class="${it.required ? 'req-tag' : 'opt-tag'}">${it.required ? 'REQUIRED' : 'OPTIONAL'}</span></div>
          <div class="lib-desc">${esc(it.desc)} — ${esc(it.detail || '')}</div>
        </div>
        <span class="pill ${esc(it.state)}">${labelState(it.state)}</span>
      </div>
    `).join('');

    const logBox = document.getElementById('logBox');
    const txt = (d.logs || []).join('\n') || 'Waiting for Termux output...';
    const atBottom = (logBox.scrollHeight - logBox.scrollTop - logBox.clientHeight) < 40;
    if (logBox.textContent !== txt) {
      logBox.textContent = txt;
      if (atBottom) logBox.scrollTop = logBox.scrollHeight;
    }

    const actBar = document.getElementById('actionBar');
    const btnCont = document.getElementById('btnContinue');
    if (!d.running && !d.ready) {
      actBar.style.display = 'flex';
      btnCont.style.display = d.required_ok ? 'inline-block' : 'none';
    } else {
      actBar.style.display = 'none';
    }

    if (d.ready) {
      RELOADING = true;
      setTimeout(() => { window.location.replace('/'); }, 900);
      return;
    }
  } catch (e) {}
  setTimeout(pollSetup, 650);
}

async function retryInstall() {
  document.getElementById('actionBar').style.display = 'none';
  await fetch('/api/setup_retry', { method: 'POST' });
  pollSetup();
}
async function continueToStudio() {
  await fetch('/api/setup_continue', { method: 'POST' });
  window.location.replace('/');
}
async function stopSrv() {
  try { await fetch('/api/shutdown', { method: 'POST' }); } catch (e) {}
  document.getElementById('bannerText').textContent = 'Server stopped.';
}

pollSetup();
</script>
</body>
</html>
"""


MODULE_ERROR_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>__MOD__ — Module Error</title>
<style>
  body { margin:0; background:#090d16; color:#f1f5f9; font-family:system-ui,sans-serif; padding:18px; }
  .card { max-width:720px; margin:20px auto; background:#111827; border:1px solid #ef4444; border-radius:14px; padding:18px; }
  h2 { margin:0 0 8px 0; color:#fca5a5; font-size:17px; }
  p { margin:0 0 12px 0; color:#94a3b8; font-size:13px; line-height:1.5; }
  pre { background:#050810; color:#fecaca; padding:12px; border-radius:10px; overflow-x:auto; font-size:11.5px; border:1px solid #243047; }
  .row { display:flex; gap:8px; flex-wrap:wrap; margin-top:12px; }
  .btn { border:none; border-radius:8px; padding:9px 14px; font-size:12.5px; font-weight:700; cursor:pointer; color:#fff; background:#6366f1; text-decoration:none; display:inline-block; }
  .btn.green { background:#10b981; }
</style>
</head>
<body>
  <div class="card">
    <h2>__MOD__ load nahi ho paya (Crash Isolated)</h2>
    <p>Sirf <b>__MOD__</b> mein error hai — aapka doosra module bilkul safe hai aur kaam kar raha hai. File fix karke <b>Reload Modules</b> dabayein.</p>
    <pre>__ERR__</pre>
    <div class="row">
      <button class="btn green" onclick="reloadMods()">Reload Modules</button>
      <a class="btn" href="__URL__">__LBL__</a>
    </div>
  </div>
  <script>
    async function reloadMods() {
      await fetch('/api/reload_modules', { method: 'POST' });
      location.reload();
    }
  </script>
</body>
</html>"""


def make_module_error_html(mod_filename, err_text, other_url, other_label):
    return (
        MODULE_ERROR_HTML_TEMPLATE
        .replace("__MOD__", html.escape(mod_filename))
        .replace("__ERR__", html.escape(err_text or "Module file missing or failed to load."))
        .replace("__URL__", html.escape(other_url))
        .replace("__LBL__", html.escape(other_label))
    )


class Handler(BaseHTTPRequestHandler):
    def send_json(self, payload, code=200):
        raw = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def send_html(self, html_str, code=200):
        raw = html_str.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)

            if parsed.path == "/":
                with SETUP_LOCK:
                    is_ready = SETUP_STATE["ready"]
                if not is_ready:
                    return self.send_html(SETUP_HTML_PAGE)
                bmod = MODULES.get("bundle")
                if bmod is not None:
                    return self.send_html(bmod.HTML_PAGE)
                return self.send_html(
                    make_module_error_html("bundle_editor.py", MODULES.get("bundle_err", ""), "/mdl", "Open 3D Model Editor"),
                    code=500,
                )

            elif parsed.path == "/api/setup_status":
                return self.send_json(get_setup_status_payload())

            elif parsed.path == "/api/ping":
                with SETUP_LOCK:
                    is_ready = SETUP_STATE["ready"]
                return self.send_json({
                    "ok": True,
                    "ready": is_ready,
                    "app": "SF2 All-in-One Studio V3.2 Pro (Modular)",
                    "base_dir": BASE_DIR,
                    "modules": {
                        "bundle_editor": MODULES.get("bundle") is not None,
                        "mdl_editor": MODULES.get("mdl") is not None,
                    },
                })

            elif parsed.path == "/api/diag":
                return self.send_json(check_decoders())

            # ---------- MDL 3D EDITOR ROUTES (mdl_editor.py) ----------
            elif parsed.path in ("/mdl", "/mdl/") or parsed.path.startswith("/mdl/api/"):
                mmod = MODULES.get("mdl")
                if mmod is None:
                    if parsed.path in ("/mdl", "/mdl/"):
                        return self.send_html(
                            make_module_error_html("mdl_editor.py", MODULES.get("mdl_err", ""), "/", "Back to Bundle Editor"),
                            code=500,
                        )
                    return self.send_json({"error": "mdl_editor.py failed to load", "detail": MODULES.get("mdl_err", "")}, 500)
                if mmod.handle_get(self, parsed, qs):
                    return
                return self.send_json({"error": f"Unknown MDL GET route: {parsed.path}"}, 404)

            # ---------- BUNDLE EDITOR ROUTES (bundle_editor.py) ----------
            bmod = MODULES.get("bundle")
            if bmod is None:
                return self.send_json({"error": "bundle_editor.py failed to load", "detail": MODULES.get("bundle_err", "")}, 500)
            if bmod.handle_get(self, parsed, qs):
                return
            return self.send_json({"error": f"Unknown GET route: {parsed.path}"}, 404)
        except Exception as e:
            traceback.print_exc()
            self.send_json({"error": str(e)}, 500)

    def do_POST(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)

            if parsed.path == "/api/setup_retry":
                threading.Thread(target=_install_dependencies_worker, daemon=True).start()
                return self.send_json({"ok": True})

            elif parsed.path == "/api/setup_continue":
                _reload_runtime_modules()
                with SETUP_LOCK:
                    if SETUP_STATE["required_ok"]:
                        SETUP_STATE["ready"] = True
                        SETUP_STATE["status"] = "ready"
                return self.send_json({"ok": True})

            elif parsed.path == "/api/reload_modules":
                load_studio_modules(force_reload=True)
                return self.send_json({
                    "ok": True,
                    "bundle_editor": MODULES.get("bundle") is not None,
                    "mdl_editor": MODULES.get("mdl") is not None,
                    "bundle_err": MODULES.get("bundle_err", ""),
                    "mdl_err": MODULES.get("mdl_err", ""),
                })

            elif parsed.path == "/api/shutdown":
                self.send_json({"status": "Shutting down SF2 All-in-One Studio..."})
                def _stop():
                    print("\n[SF2 Studio] Server stopped from Web UI.")
                    if SERVER_REF["httpd"]:
                        SERVER_REF["httpd"].shutdown()
                    os._exit(0)
                threading.Timer(0.25, _stop).start()
                return

            # ---------- MDL 3D EDITOR POST ROUTES (mdl_editor.py) ----------
            elif parsed.path.startswith("/mdl/api/"):
                mmod = MODULES.get("mdl")
                if mmod is None:
                    return self.send_json({"error": "mdl_editor.py failed to load", "detail": MODULES.get("mdl_err", "")}, 500)
                if mmod.handle_post(self, parsed, qs, body):
                    return
                return self.send_json({"error": f"Unknown MDL POST route: {parsed.path}"}, 404)

            # ---------- BUNDLE EDITOR POST ROUTES (bundle_editor.py) ----------
            bmod = MODULES.get("bundle")
            if bmod is None:
                return self.send_json({"error": "bundle_editor.py failed to load", "detail": MODULES.get("bundle_err", "")}, 500)
            if bmod.handle_post(self, parsed, qs, body):
                return
            return self.send_json({"error": f"Unknown POST route: {parsed.path}"}, 404)
        except Exception as e:
            traceback.print_exc()
            self.send_json({"error": str(e)}, 500)

    def log_message(self, format, *args):
        pass


class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


def open_in_chrome(url):
    cmds = [
        ["am", "start", "-n", "com.android.chrome/com.google.android.apps.chrome.Main", "-a", "android.intent.action.VIEW", "-d", url],
        ["am", "start", "-a", "android.intent.action.VIEW", "-d", url],
        ["termux-open-url", url],
    ]
    for cmd in cmds:
        if shutil.which(cmd[0]):
            try:
                res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if res.returncode == 0:
                    return
            except Exception:
                pass
    try:
        webbrowser.open(url)
    except Exception:
        pass


load_studio_modules(force_reload=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="SF2 All-in-One Studio V3.2 Pro (Modular)")
    ap.add_argument("--port", type=int, default=8080, help="Starting HTTP port (default 8080)")
    ap.add_argument("--no-browser", action="store_true", help="Do not auto-open Chrome (for APK WebView launcher)")
    args = ap.parse_args()

    os.makedirs(BASE_DIR, exist_ok=True)
    httpd = None
    port = args.port
    for p in range(args.port, args.port + 11):
        try:
            httpd = ReusableHTTPServer(("127.0.0.1", p), Handler)
            port = p
            break
        except OSError:
            continue
    if httpd is None:
        raise SystemExit(f"[ERROR] Ports {args.port}-{args.port+10} sab busy hain! Purana server band karke dobara chalayein.")

    url = f"http://127.0.0.1:{port}"
    SERVER_REF["httpd"] = httpd
    start_dependency_setup_async()
    print("=======================================================")
    print("  SF2 All-in-One Studio V3.2 Pro — Modular Edition")
    print("  1) sf2_studio.py  2) bundle_editor.py  3) mdl_editor.py")
    print("=======================================================")
    print(f"Main Studio URL  : {url}/")
    print(f"3D Model Editor  : {url}/mdl")
    print(f"Workspace Folder : {BASE_DIR}")
    print(f"Active Engines   : {check_decoders()}")
    if not args.no_browser:
        print("Opening in Chrome... ('Stop' button ya Ctrl+C se band karein)")
        threading.Timer(0.7, open_in_chrome, args=(url,)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        httpd.server_close()
