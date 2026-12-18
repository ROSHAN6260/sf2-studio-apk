# Chaquopy Android Entry Point for SF2 All-in-One Studio V3.2 Pro (Standalone)
import importlib
import importlib.util
import os
import sys
import threading
import types

sys.dont_write_bytecode = True

_SERVER_THREAD = None
_SERVER_PORT = 0
_LOCK = threading.Lock()


class _OptionalStub(types.ModuleType):
    def __getattr__(self, name):
        return None


def _install_safe_shims():
    # Ensure optional C/C++ decoders never break UnityPy import on Android
    for opt in ("fmod_toolkit", "pyfmodex", "etcpak", "texture2ddecoder", "brotli"):
        if opt not in sys.modules and importlib.util.find_spec(opt) is None:
            sys.modules[opt] = _OptionalStub(opt)

    # Pure-Python LZ4 fallback if native lz4 wheel is not bundled
    if importlib.util.find_spec("lz4") is None and "lz4" not in sys.modules:
        import _lz4_pure
        lz4_pkg = types.ModuleType("lz4")
        lz4_pkg.block = _lz4_pure
        sys.modules["lz4"] = lz4_pkg
        sys.modules["lz4.block"] = _lz4_pure


def start_server(preferred_port=8080, external_override_dir="/sdcard/SF2/.sf2_studio"):
    global _SERVER_THREAD, _SERVER_PORT
    with _LOCK:
        if _SERVER_PORT > 0 and _SERVER_THREAD is not None and _SERVER_THREAD.is_alive():
            return _SERVER_PORT

        _install_safe_shims()

        # Optional: allow user hot-updating scripts via /sdcard/SF2/.sf2_studio/
        if external_override_dir and os.path.isdir(external_override_dir):
            if os.path.isfile(os.path.join(external_override_dir, "bundle_editor.py")) or os.path.isfile(
                os.path.join(external_override_dir, "mdl_editor.py")
            ):
                if external_override_dir not in sys.path:
                    sys.path.insert(0, external_override_dir)

        import sf2_studio

        # Ensure /sdcard/SF2 exists if storage permission granted
        try:
            os.makedirs(sf2_studio.BASE_DIR, exist_ok=True)
        except Exception:
            pass

        # In standalone APK, embedded libraries are already packaged — skip Termux pkg/pip setup!
        with sf2_studio.SETUP_LOCK:
            sf2_studio.SETUP_STATE["ready"] = True
            sf2_studio.SETUP_STATE["running"] = False
            sf2_studio.SETUP_STATE["status"] = "ready"
            sf2_studio.SETUP_STATE["required_ok"] = True
            sf2_studio.SETUP_STATE["banner"] = "Standalone Embedded Python Ready!"

        sf2_studio.load_studio_modules(force_reload=False)

        httpd = None
        bound_port = int(preferred_port)
        for p in range(bound_port, bound_port + 20):
            try:
                httpd = sf2_studio.ReusableHTTPServer(("127.0.0.1", p), sf2_studio.Handler)
                bound_port = p
                break
            except OSError:
                continue
        if httpd is None:
            raise RuntimeError("No free localhost port available (8080-8099)")

        sf2_studio.SERVER_REF["httpd"] = httpd
        _SERVER_PORT = bound_port
        _SERVER_THREAD = threading.Thread(target=httpd.serve_forever, daemon=True)
        _SERVER_THREAD.start()
        return _SERVER_PORT


def stop_server():
    global _SERVER_PORT
    try:
        import sf2_studio
        if sf2_studio.SERVER_REF.get("httpd"):
            sf2_studio.SERVER_REF["httpd"].shutdown()
            sf2_studio.SERVER_REF["httpd"].server_close()
            sf2_studio.SERVER_REF["httpd"] = None
    except Exception:
        pass
    _SERVER_PORT = 0
