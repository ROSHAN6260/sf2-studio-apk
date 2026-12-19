# Chaquopy Android Entry Point for SF2 Asset Bundle Studio Pro v4.0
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
    def __new__(cls, name=""):
        obj = int.__new__(cls, 0)
        obj._stub_name = name
        return obj

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return _StubAttr(f"{self._stub_name}.{name}")

    def __call__(self, *args, **kwargs):
        raise RuntimeError(f"Optional native decoder '{self._stub_name}' handled by SF2 Universal TexDec / Termux Bridge")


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


def set_native_lib_dir(path):
    if path:
        os.environ["SF2_NATIVE_LIB_DIR"] = str(path)


def _install_safe_shims():
    if "fmod_toolkit" in sys.modules and not hasattr(sys.modules["fmod_toolkit"], "__path__"):
        del sys.modules["fmod_toolkit"]

    if importlib.util.find_spec("lz4") is None and "lz4" not in sys.modules:
        import _lz4_pure
        lz4_pkg = types.ModuleType("lz4")
        lz4_pkg.__path__ = []
        lz4_pkg.block = _lz4_pure
        sys.modules["lz4"] = lz4_pkg
        sys.modules["lz4.block"] = _lz4_pure

    if not any(isinstance(f, _OptionalNativeStubFinder) for f in sys.meta_path):
        sys.meta_path.append(_OptionalNativeStubFinder())


def start_server(preferred_port=8080):
    global _SERVER_THREAD, _SERVER_PORT
    with _LOCK:
        if _SERVER_PORT > 0 and _SERVER_THREAD is not None and _SERVER_THREAD.is_alive():
            return _SERVER_PORT

        _install_safe_shims()
        import bundle_studio_pro
        httpd, bound_port = bundle_studio_pro.start_server(preferred_port)
        _SERVER_PORT = bound_port
        _SERVER_THREAD = threading.Thread(target=httpd.serve_forever, daemon=True)
        _SERVER_THREAD.start()
        return _SERVER_PORT


def stop_server():
    global _SERVER_PORT
    try:
        import bundle_studio_pro
        if bundle_studio_pro.SERVER_REF.get("httpd"):
            bundle_studio_pro.SERVER_REF["httpd"].shutdown()
            bundle_studio_pro.SERVER_REF["httpd"].server_close()
            bundle_studio_pro.SERVER_REF["httpd"] = None
    except Exception:
        pass
    _SERVER_PORT = 0
