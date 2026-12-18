# Chaquopy Android Entry Point for SF2 All-in-One Studio V3.2 Pro (Standalone)
import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import os
import sys
import threading
import types

sys.dont_write_bytecode = True

_SERVER_THREAD = None
_SERVER_PORT = 0
_LOCK = threading.Lock()

_OPTIONAL_NATIVE_PKGS = (
    "fmod_toolkit",
    "pyfmodex",
    "etcpak",
    "texture2ddecoder",
    "brotli",
    "decrunch",
    "UnityPyBoost",
)


class _StubAttr(int):
    """Safe placeholder that works as int/bitmask, callable, or nested attribute."""
    def __new__(cls, name=""):
        obj = int.__new__(cls, 0)
        obj._stub_name = name
        return obj

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return _StubAttr(f"{self._stub_name}.{name}")

    def __call__(self, *args, **kwargs):
        raise RuntimeError(f"Optional native decoder '{self._stub_name}' is not bundled in Standalone APK")


class _StubPackage(types.ModuleType):
    def __init__(self, fullname):
        super().__init__(fullname)
        self.__file__ = f"<stub:{fullname}>"
        self.__path__ = []
        self.__package__ = fullname

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return _StubAttr(f"{self.__name__}.{name}")


class _OptionalNativeStubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path, target=None):
        root = fullname.split(".", 1)[0]
        if root not in _OPTIONAL_NATIVE_PKGS:
            return None
        return importlib.machinery.ModuleSpec(fullname, self, is_package=True)

    def create_module(self, spec):
        return _StubPackage(spec.name)

    def exec_module(self, module):
        pass


def _install_safe_shims():
    # Remove any non-package dummy fmod_toolkit so package-aware stub handles submodules cleanly
    if "fmod_toolkit" in sys.modules and not hasattr(sys.modules["fmod_toolkit"], "__path__"):
        del sys.modules["fmod_toolkit"]

    # Pure-Python LZ4 fallback if native lz4 wheel is not bundled
    if importlib.util.find_spec("lz4") is None and "lz4" not in sys.modules:
        import _lz4_pure
        lz4_pkg = types.ModuleType("lz4")
        lz4_pkg.__path__ = []
        lz4_pkg.block = _lz4_pure
        sys.modules["lz4"] = lz4_pkg
        sys.modules["lz4.block"] = _lz4_pure

    # Append fallback finder at the END of sys.meta_path so real installed wheels ALWAYS win first
    if not any(isinstance(f, _OptionalNativeStubFinder) for f in sys.meta_path):
        sys.meta_path.append(_OptionalNativeStubFinder())


def start_server(preferred_port=8080):
    global _SERVER_THREAD, _SERVER_PORT
    with _LOCK:
        if _SERVER_PORT > 0 and _SERVER_THREAD is not None and _SERVER_THREAD.is_alive():
            return _SERVER_PORT

        _install_safe_shims()

        import sf2_studio

        try:
            os.makedirs(sf2_studio.BASE_DIR, exist_ok=True)
        except Exception:
            pass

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
