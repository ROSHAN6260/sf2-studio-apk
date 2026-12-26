# Chaquopy Android Entry Point for SF2 MDL Studio Pro v20 (Dedicated Standalone)
import os
import sys
import threading

sys.dont_write_bytecode = True

_SERVER_THREAD = None
_SERVER_PORT = 0
_LOCK = threading.Lock()


def start_server(preferred_port=8081):
    global _SERVER_THREAD, _SERVER_PORT
    with _LOCK:
        if _SERVER_PORT > 0 and _SERVER_THREAD is not None and _SERVER_THREAD.is_alive():
            return _SERVER_PORT

        import mdl_studio_pro
        try:
            os.makedirs(mdl_studio_pro.BASE_DIR, exist_ok=True)
        except Exception:
            pass

        httpd, bound_port = mdl_studio_pro.start_server(preferred_port)
        _SERVER_PORT = bound_port
        _SERVER_THREAD = threading.Thread(target=httpd.serve_forever, daemon=True)
        _SERVER_THREAD.start()
        return _SERVER_PORT


def stop_server():
    global _SERVER_PORT
    try:
        import mdl_studio_pro
        if mdl_studio_pro.SERVER_REF.get("httpd"):
            mdl_studio_pro.SERVER_REF["httpd"].shutdown()
            mdl_studio_pro.SERVER_REF["httpd"].server_close()
            mdl_studio_pro.SERVER_REF["httpd"] = None
    except Exception:
        pass
    _SERVER_PORT = 0
