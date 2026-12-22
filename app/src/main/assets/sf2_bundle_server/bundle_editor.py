#!/usr/bin/env python3
# ==============================================================================
# SF2 All-in-One Studio V3.1 Pro — Bundle Editor Module (bundle_editor.py)
# Handles: AssetBundle Viewer/Editor, Textures (ASTC/RGBA32), Sprites/.plist,
#          FSB5 Vorbis/IMA-ADPCM/PCM16 Audio Engine, MAJA_LOVE Font Auto-Scaler,
#          Direct Folder Packer & Bundle Creator UI.
# ==============================================================================
import base64
import copy
import importlib
import importlib.util
import io
import json
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import types
import uuid
import wave
import zlib
import urllib.request
import datetime
try:
    import _tex_universal as TEX_UNI
except Exception:
    TEX_UNI = None

sys.dont_write_bytecode = True


class _DummyFmod(types.ModuleType):
    def __getattr__(self, name):
        return None


if "fmod_toolkit" not in sys.modules and importlib.util.find_spec("fmod_toolkit") is None:
    _df = _DummyFmod("fmod_toolkit")
    _df.__path__ = []
    sys.modules["fmod_toolkit"] = _df

UnityPy = None
Image = None
UNITYPY_IMPORT_ERROR = ""


def reload_runtime_modules():
    global UnityPy, Image, UNITYPY_IMPORT_ERROR
    importlib.invalidate_caches()
    try:
        import UnityPy as _up
        UnityPy = _up
        UNITYPY_IMPORT_ERROR = ""
    except Exception as _e:
        UnityPy = None
        UNITYPY_IMPORT_ERROR = f"{type(_e).__name__}: {_e}"
        print(f"[ERROR] UnityPy import failed: {UNITYPY_IMPORT_ERROR}", flush=True)
    try:
        from PIL import Image as _im
        Image = _im
    except Exception:
        Image = None


reload_runtime_modules()

BASE_DIR = "/sdcard/SF2"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
FALLBACK_DIRS = [BASE_DIR, SCRIPT_DIR, "/sdcard/SF2", "/sdcard/Bundle CE", "/sdcard/Top", "/sdcard/Download", os.path.expanduser("~/SF2")]
MAJA_REF_FILE = os.path.join(BASE_DIR, "maja_ref_metrics.json")

UNITY_LOCK = threading.Lock()
STATE = {
    "env": None,
    "filename": "bundle.unity3d",
    "source_path": "",
    "obj_map": {},
    "img_cache": {},
    "tex_size_override": {},
    "sprite_override": {},
}

ASTC_FORMATS = {
    48: (4, 4), 49: (5, 5), 50: (6, 6), 51: (8, 8), 52: (10, 10), 53: (12, 12),
    54: (4, 4), 55: (5, 5), 56: (6, 6), 57: (8, 8), 58: (10, 10), 59: (12, 12),
}


def configure(base_dir, script_dir=None, fallback_dirs=None):
    global BASE_DIR, SCRIPT_DIR, FALLBACK_DIRS, MAJA_REF_FILE
    BASE_DIR = base_dir
    if script_dir:
        SCRIPT_DIR = script_dir
    if fallback_dirs is not None:
        FALLBACK_DIRS = list(fallback_dirs)
    MAJA_REF_FILE = os.path.join(BASE_DIR, "maja_ref_metrics.json")


EMBEDDED_TEMPLATE_B64 = """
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
dynXazn7VdHcaNaOY1HKmaFKI8Uyr7OnLE9dDaaWJFuJQGL91l6I8o1f79ntntPrLnlb2em9FOdrVkNa78hwqm3wNicbyj5YDi3T
Y10fz+eDYXc1U4RGZ5U1ajTad2gJJczxvj+yFY3H+AIVR53J0k9EQW8JkdsclVFvonSEzs5dZEwuTEg53CBm1IypmOyPGzyJtG3b
qxc6UhOSnpcb3kJmsaWFNTmaFGebmTJaBFljiGpbeJYV5YnJbNN3vJQPCapoyhi7tcl5TllLyjYmndRutQc5j9fFGl3vrYbjHlVK
6yggVYWbBfuFsm4HBGGP2kZN2NikJIyocrTPHGfYVGoymZBLjdy2ZLVJ5eWqThsLezEqNISbICidEbMFLe0UC6uJvrIUDI1tNJRm
F5Pm1AK1m6FfY0uh9GZu1siG9ZGNEooWpwaJshNm6ax9bo/4GJm15JXV0gRkYLcMY8uGMp/l9qAe1Bu0iE72bUuud8n+TLaR3kgc
mgOuUe/HjSWx46bwmvy1jkdmio8Wnt122np7RO8TS7dW8mqKzGak27ECjQt8pDbTiUxv6yrr07sJxeZxqih9R+iGyIorVjuJ3amb
WlOmWkaNr3ddM1Tauc/KJLXTd15PiclMcqeFl4ZSXdRGPT8eqjUibAsrt91t7iJ/Pk8jXlmw4lyIVm602PbmqupE2S4VtiOfLfdt
VTXlpkxoSz9F1IEptMm6wxFhSRsMSdd2iDNSmCZDwtvdocIOekM7aS17rVFGqWGUpnW/PeGDtpLq+007XPhIjxr7zRm/pGDkyYI/
X2NksNqt+Vm4S4Ycka84qkbN/QlDCU0/2YfTVVCsW7k7VwmFH0YdvxswsaiZUjzcmeFoNqTlfBD1J5G46o/yjULo7eFgQCxYtu7L
Q38c1tajTbfh09Y09rvLlERNITG3E3fV7NFjjOlSiWRslAEa60uBDojlbInNB9ms51MjGbVYN0ma4SIJeQUZN6X5CNlu2Gzgue2m
08aKOeLjqDx2FHyQqe0NG26Ivme25V2f6lnd5dBsWMEg1hrzZj2XaxO35teb2ryN+vaiEUhNst/cj1DZ91qrgeLnRJuaCrthabhF
Z4WjfLm1VtOOtRKSvCTXc78lIeQ4NAgBBgSKFa3JiluqmN/ZRKq27kquEO4MWzKtnuKwnbjGr9wpPhCGS1Mbx/2sxpuTaI1J5iYZ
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
""".replace("\n", "")

# 169 Official FMOD/Unity FSB5 Vorbis Setup CRC32 -> blocksize_byte entries
VORBIS_CRC_TABLE_B64 = """
eNpNlk2WdicIhPfyjTPgRwGztZzsPY99wc45PejSV4WiCu4/f1RkH1er+vO31vqLhZ1ZK+38+Vt+4DklId4wTOOs2AM9XGLlwK2S
R2Y3Pbbn6au4y1ekycCqlCxraEd3mg4sE3etD9lS911z1CLMzZxnieYupIiGScdhpVEea07XLnfxOX12nG3RLzlheuSk5G4nI2pg
1RFZnf5yh62Igbukjtke8lboKq+QtwB54o++LaklhNcwZK/cp2Hc65PI5jTs6TIbAnk3kxOdRxxRI5XZPfwd0v5g+iJ2HQ5yZd3f
dyA8asXNA8O2btU9sFL5sU4gSdVSvIbvZOGE+sszy4/AzVxQJy0h9e1DeFHv3i9ZhLJyzT6lLTur8i0gKymU2AfctiCg3wNbziGO
Tr5q2X3xPcieiv3o+u4fkkOIc905lrmsmTS0404h5zTSU19H9fS+J0KQVuOF4YeMGuatOfk3rBNre9fBhJL4zmbaFC2RjQ+1hvAv
ezH7C4/UtmxIzTabNnBVVOi41XCjRS1/kZtlbXy0fhdqYdBm3m7NiX//3sBW4agzCxBfZcjuO0C0KffVhhvJSbsDhNax8MDYGIDH
3l0Ii/e9eXQKGlj5BYdirlJ+osn7i6VYouR8dbJbVP5EG94msErGb7aom0TuJg8N73QIn/2thbIrm81tJIMM3/t74UEy6ucwI/6a
ym3+yy0jkr1v38NXc/jSgBZu0/mCj32QZbXIjFYH20seXKSW2rGkXhWKdujXLEoHeKHlWS6S2cHgGHrvdDjDbBQ+/MGirSwdP1Jk
fo7ou2oHde5l0pcdMitEoAMDUexuvRgbPWIPb7cTRkGUxldFvz5UOuxqyLC4LEvTwE2ERpGHKCp0iZ9GBaTBlunARCZriQ3EWYyV
L3LXE7bowCNPN0jx/wmchcKtPwv3gFEXBNG80Tac6O7lX3BMCqXgud9xOhnevnL/FsjvFmLnW9A7fM6zjF+H0j17zMH07UPVDgbe
E1HSkDrzSHMNzGuIt4tamXtdGEfbKEJfcPB8guT7JbwhG7ZerEhGFrqcfUaERramrkL0NsEceGg+qyXkV512x1FDjJOpvzxgM6jI
6fleNJ9r/i5bMVGYyK8V+WFKp8SX5xLUClGnEa3emSjZ8JaI2TYKYcG3Hwbv7DMvktnXEPEzrtbs0l/RZAxLt6FgAO0WS4q4Bt18
CO2Rd0xahOjXLt9dkMlHi9og7MtM/07uO5/ofeMp5u7tZG053ISD10ufzyAG1LAZt02h6gmRnl1Y5jUmRMhdtJeHa1Ha/E7fixkR
/qWffrtEvBafh4a79jtLDXAkfA6GK+ZHT76iaV325zRWujnrw8xhPki6gzIWVzA0G+2fUdDiPOiKBvbzvfbvf2KF+uU=
""".replace("\n", "")

VORBIS_CRC_TABLE = {
    int(k): int(v)
    for k, v in json.loads(zlib.decompress(base64.b64decode(VORBIS_CRC_TABLE_B64)).decode("utf-8")).items()
}


def resolve_bundle_path(p):
    if os.path.isfile(p):
        return p
    bname = os.path.basename(p)
    for d in FALLBACK_DIRS:
        cand = os.path.join(d, bname)
        if os.path.isfile(cand):
            return cand
    return p


def _decode_with_texture2ddecoder(raw, w, h, fmt):
    import texture2ddecoder
    dec = None
    if fmt == 34:
        dec = texture2ddecoder.decode_etc1(raw, w, h)
    elif fmt == 45:
        dec = texture2ddecoder.decode_etc2(raw, w, h)
    elif fmt == 46:
        dec = texture2ddecoder.decode_etc2a1(raw, w, h)
    elif fmt == 47:
        dec = texture2ddecoder.decode_etc2a8(raw, w, h)
    elif fmt in ASTC_FORMATS:
        bx, by = ASTC_FORMATS[fmt]
        dec = texture2ddecoder.decode_astc(raw, w, h, bx, by)
    elif fmt == 10:
        dec = texture2ddecoder.decode_bc1(raw, w, h)
    elif fmt == 12:
        dec = texture2ddecoder.decode_bc3(raw, w, h)
    elif fmt in (28, 29, 64, 65):
        unpacked = texture2ddecoder.unpack_crunch(raw)
        if fmt == 28:
            dec = texture2ddecoder.decode_bc1(unpacked, w, h)
        elif fmt == 29:
            dec = texture2ddecoder.decode_bc3(unpacked, w, h)
        elif fmt == 64:
            dec = texture2ddecoder.decode_etc1(unpacked, w, h)
        elif fmt == 65:
            dec = texture2ddecoder.decode_etc2a8(unpacked, w, h)
    if dec:
        img = Image.frombytes("RGBA", (w, h), dec, "raw", "BGRA")
        return img.transpose(Image.FLIP_TOP_BOTTOM)
    return None


def _read_texture_raw_bytes(data):
    raw = b""
    try:
        if hasattr(data, "get_image_data"):
            raw = bytes(data.get_image_data() or b"")
    except Exception:
        pass
    if not raw:
        try:
            raw = bytes(getattr(data, "image_data", b"") or b"")
        except Exception:
            pass
    if not raw:
        try:
            sd = getattr(data, "m_StreamData", None)
            if sd is not None and STATE.get("env") is not None:
                spath = getattr(sd, "path", "") if not isinstance(sd, dict) else sd.get("path", "")
                off = int(getattr(sd, "offset", 0) if not isinstance(sd, dict) else sd.get("offset", 0) or 0)
                sz = int(getattr(sd, "size", 0) if not isinstance(sd, dict) else sd.get("size", 0) or 0)
                res_name = os.path.basename(spath or "")
                if res_name and sz > 0 and res_name in STATE["env"].file.files:
                    rf = STATE["env"].file.files[res_name]
                    rb = bytes(rf.bytes) if hasattr(rf, "bytes") else bytes(rf.save())
                    raw = rb[off : off + sz]
        except Exception:
            pass
    return raw


def decode_texture_to_pil(tex_obj):
    pid_key = str(tex_obj.path_id)
    if pid_key in STATE["img_cache"]:
        return STATE["img_cache"][pid_key]

    with UNITY_LOCK:
        if pid_key in STATE["img_cache"]:
            return STATE["img_cache"][pid_key]

        data = tex_obj.read()
        w = int(getattr(data, "m_Width", 0) or 0)
        h = int(getattr(data, "m_Height", 0) or 0)
        fmt = int(getattr(data, "m_TextureFormat", 0) or 0)
        raw = _read_texture_raw_bytes(data)

        # Tier 0: Fast & exact Universal Decoder for ALL uncompressed RGB/RGBA/16-bit/8-bit formats first!
        # (Guarantees RGB24, RGBA32, ARGB32, BGRA32, RGB565, RGBA4444, ARGB4444, Alpha8, R8, RG16, R16 NEVER fail!)
        if TEX_UNI is not None and raw and w > 0 and h > 0 and fmt in (1, 2, 3, 4, 5, 7, 9, 13, 14, 17, 20, 62, 63):
            try:
                img = TEX_UNI.decode_universal(raw, w, h, fmt)
                if img is not None:
                    STATE["img_cache"][pid_key] = img
                    return img
            except Exception:
                pass

        # Tier 1: UnityPy native data.image
        native_err = ""
        try:
            img = data.image
            if img is not None:
                img = img.convert("RGBA")
                STATE["img_cache"][pid_key] = img
                return img
        except Exception as e1:
            native_err = str(e1)

        if not raw or w <= 0 or h <= 0:
            raise RuntimeError(f"Empty texture data (w={w}, h={h}, fmt={fmt}) {native_err}")

        # Tier 2-4: Universal 4-Tier Decoder (Python t2d -> APK libt2d_sf2.so -> APK libsf2_texdec.so -> Pure Python -> astcenc -> Termux Bridge!)
        if TEX_UNI is not None:
            try:
                img = TEX_UNI.decode_universal(raw, w, h, fmt)
                if img is not None:
                    STATE["img_cache"][pid_key] = img
                    return img
            except Exception as e2:
                native_err = f"{native_err} | uni: {e2}"

        # Legacy fallback
        try:
            img = _decode_with_texture2ddecoder(raw, w, h, fmt)
            if img is not None:
                STATE["img_cache"][pid_key] = img
                return img
        except Exception as e3:
            native_err = f"{native_err} | t2d: {e3}"

        fname = TEX_UNI.get_format_name(fmt) if TEX_UNI else f"Fmt {fmt}"
        raise RuntimeError(f"{fname} ({w}x{h}): {native_err}")


def decode_object_image(obj):
    if obj.type.name == "Texture2D":
        return decode_texture_to_pil(obj)
    elif obj.type.name == "Sprite":
        spid = str(obj.path_id)
        with UNITY_LOCK:
            stree = obj.read_typetree()
        tex_pid = str(stree.get("m_RD", {}).get("texture", {}).get("m_PathID", 0))
        tex_obj = STATE["obj_map"].get(tex_pid)
        if not tex_obj:
            raise RuntimeError(f"Parent Texture2D (PathID {tex_pid}) not found")
        parent_img = decode_texture_to_pil(tex_obj)
        tw, th = parent_img.size
        ov = STATE["sprite_override"].get(spid)
        rect = ov["m_Rect"] if ov and "m_Rect" in ov else stree.get("m_Rect", {})
        rx = float(rect.get("x", 0))
        ry = float(rect.get("y", 0))
        rw = float(rect.get("width", tw))
        rh = float(rect.get("height", th))
        left = max(0, int(round(rx)))
        upper = max(0, int(round(th - (ry + rh))))
        right = min(tw, int(round(rx + rw)))
        lower = min(th, int(round(th - ry)))
        if right <= left or lower <= upper:
            return parent_img
        return parent_img.crop((left, upper, right, lower))
    raise RuntimeError("Object has no image")


def make_placeholder_svg(title, subtitle):
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="160" viewBox="0 0 240 160">'
        '<rect width="240" height="160" fill="#161b22" rx="8"/>'
        '<rect x="8" y="8" width="224" height="144" fill="none" stroke="#f85149" stroke-dasharray="4 3" rx="6"/>'
        f'<text x="120" y="70" fill="#ff7b72" font-family="sans-serif" font-size="12" font-weight="bold" text-anchor="middle">{title}</text>'
        f'<text x="120" y="92" fill="#8b949e" font-family="sans-serif" font-size="10" text-anchor="middle">{subtitle}</text>'
        '</svg>'
    )
    return svg.encode("utf-8")


class RawStreamFile:
    def __init__(self, data: bytes):
        self.bytes = data
        self.flags = 0

    def save(self):
        return self.bytes


def build_quad_vertex_data(w, h, ppu=100.0):
    hw = (float(w) / ppu) * 0.5
    hh = (float(h) / ppu) * 0.5
    positions = [-hw, hh, 0.0, hw, hh, 0.0, -hw, -hh, 0.0, hw, -hh, 0.0]
    uvs = [0.0] * 8
    return struct.pack("<12f8f", *(positions + uvs)), hw, hh


def make_render_data_key():
    u = uuid.uuid4().bytes
    d0, d1, d2, d3 = struct.unpack("<4I", u)
    local_id = struct.unpack("<q", os.urandom(8))[0]
    return [{"data[0]": d0, "data[1]": d1, "data[2]": d2, "data[3]": d3}, local_id]


# ==============================================================================
# V3.1 AUDIO ENGINE — 100% Exact SF2 Format (music Vorbis + SOUNDS PCM16 + SOUNDS_JUNE IMA-ADPCM)
# Verified against original SF2 bundles: 32-byte alignment, Vorbis Seek Table, flags=1, LoadType=0
# ==============================================================================
FSB5_FREQ_TO_CODE = {
    8000: 1, 11000: 2, 11025: 3, 16000: 4, 22050: 5,
    24000: 6, 32000: 7, 44100: 8, 48000: 9,
}
FSB5_CODE_TO_FREQ = {v: k for k, v in FSB5_FREQ_TO_CODE.items()}

IMA_INDEX_TABLE = (-1, -1, -1, -1, 2, 4, 6, 8, -1, -1, -1, -1, 2, 4, 6, 8)
IMA_STEP_TABLE = (
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31,
    34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143,
    157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658,
    724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024,
    3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899,
    15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767
)


def apply_audioclip_typetree(tree, name, ameta, cab_name, offset, size):
    """Writes exact SF2-verified AudioClip fields (m_LoadType=0, m_PreloadAudioData, m_Legacy3D, etc.)."""
    tree["m_Name"] = name
    tree["m_LoadType"] = 0  # DecompressOnLoad (exact match to SF2 music, SOUNDS & SOUNDS_JUNE!)
    tree["m_Channels"] = int(ameta["channels"])
    tree["m_Frequency"] = int(ameta["frequency"])
    tree["m_BitsPerSample"] = int(ameta["bits_per_sample"])
    tree["m_Length"] = float(ameta["length"])
    tree["m_IsTrackerFormat"] = False
    tree["m_Ambisonic"] = False
    tree["m_SubsoundIndex"] = 0
    tree["m_PreloadAudioData"] = bool(ameta.get("compression_format") == 1)
    tree["m_LoadInBackground"] = False
    tree["m_Legacy3D"] = True
    tree["m_CompressionFormat"] = int(ameta["compression_format"])
    tree["m_Resource"] = {
        "m_Source": f"archive:/{cab_name}/{cab_name}.resource",
        "m_Offset": int(offset),
        "m_Size": int(size),
    }


def append_aligned_resource(buf: bytearray, blob: bytes, align: int = 32):
    pad = (align - (len(buf) % align)) % align
    if pad:
        buf.extend(b"\x00" * pad)
    off = len(buf)
    buf.extend(blob)
    pad2 = (align - (len(buf) % align)) % align
    if pad2:
        buf.extend(b"\x00" * pad2)
    return off


def parse_fsb5_header(raw_bytes: bytes):
    if len(raw_bytes) < 68 or raw_bytes[:4] != b"FSB5":
        raise ValueError("Invalid FSB5 header")
    magic, fver, n_samples, sh_sz, nt_sz, d_sz, mode = struct.unpack_from("<4sIIIIII", raw_bytes, 0)
    hdr_len = 60 if fver >= 1 else 64
    if len(raw_bytes) < hdr_len + 8:
        raise ValueError("Truncated FSB5 sample header")
    sample_hdr = struct.unpack_from("<Q", raw_bytes, hdr_len)[0]
    has_chunks = bool(sample_hdr & 1)
    freq_code = (sample_hdr >> 1) & 0xF
    ch_bit = (sample_hdr >> 5) & 0x1
    nframes = (sample_hdr >> 34) & 0x3FFFFFFF
    channels = 2 if ch_bit else 1
    frequency = FSB5_CODE_TO_FREQ.get(freq_code, 44100)

    pos = hdr_len + 8
    end_sh = min(len(raw_bytes), hdr_len + sh_sz)
    while has_chunks and pos + 4 <= end_sh:
        ch_hdr = struct.unpack_from("<I", raw_bytes, pos)[0]
        pos += 4
        has_chunks = bool(ch_hdr & 1)
        csize = (ch_hdr >> 1) & 0xFFFFFF
        ctype = (ch_hdr >> 25) & 0x7F
        if pos + csize > end_sh:
            break
        if ctype == 1 and csize >= 1:
            channels = raw_bytes[pos]
        elif ctype == 2 and csize >= 4:
            frequency = struct.unpack_from("<I", raw_bytes, pos)[0]
        pos += csize

    duration = float(nframes) / float(frequency) if frequency > 0 else 1.0
    if mode == 15:
        comp_fmt, codec_tag = 1, "FSB5-Vorbis"
    elif mode == 7:
        comp_fmt, codec_tag = 2, "FSB5-IMAADPCM"
    elif mode == 2:
        comp_fmt, codec_tag = 0, "FSB5-PCM16"
    else:
        comp_fmt, codec_tag = 0, f"FSB5-Mode{mode}"
    return {
        "channels": channels,
        "frequency": frequency,
        "bits_per_sample": 16,
        "length": duration,
        "compression_format": comp_fmt,
        "codec_tag": codec_tag,
    }


def parse_ogg_vorbis_packets(ogg_bytes: bytes):
    """Pure-Python Ogg Vorbis parser -> (packets, packet_end_granules, last_valid_granule)."""
    pos = 0
    n = len(ogg_bytes)
    packets = []
    packet_granules = {}
    cur_pkt = bytearray()
    last_granule = 0
    stream_serial = None

    while pos + 27 <= n:
        if ogg_bytes[pos:pos + 4] != b"OggS":
            nxt = ogg_bytes.find(b"OggS", pos + 1)
            if nxt < 0:
                break
            pos = nxt
            continue
        ver = ogg_bytes[pos + 4]
        if ver != 0:
            raise ValueError(f"Unsupported Ogg version {ver}")
        granule = struct.unpack_from("<q", ogg_bytes, pos + 6)[0]
        serial = struct.unpack_from("<I", ogg_bytes, pos + 14)[0]
        n_segs = ogg_bytes[pos + 26]
        if pos + 27 + n_segs > n:
            break
        seg_table = ogg_bytes[pos + 27:pos + 27 + n_segs]
        data_pos = pos + 27 + n_segs
        body_len = sum(seg_table)
        if data_pos + body_len > n:
            break

        if stream_serial is None:
            stream_serial = serial
        if serial == stream_serial:
            if granule > 0:
                last_granule = granule
            p = data_pos
            last_completed_idx = -1
            for seg_len in seg_table:
                cur_pkt.extend(ogg_bytes[p:p + seg_len])
                p += seg_len
                if seg_len < 255:
                    last_completed_idx = len(packets)
                    packets.append(bytes(cur_pkt))
                    cur_pkt.clear()
            if last_completed_idx >= 3 and granule > 0:
                packet_granules[last_completed_idx - 3] = granule
        pos = data_pos + body_len

    if cur_pkt:
        packets.append(bytes(cur_pkt))
    return packets, packet_granules, last_granule


def try_build_fsb5_vorbis_from_ogg(ogg_bytes: bytes):
    """Packs a compatible .ogg Vorbis stream into exact SF2 FSB5 Vorbis (mode=15, flags=1, seek table, 32B aligned)."""
    if len(ogg_bytes) < 64 or ogg_bytes[:4] != b"OggS":
        return None, "Not an Ogg file"
    packets, pkt_granules, last_granule = parse_ogg_vorbis_packets(ogg_bytes)
    if len(packets) < 4:
        return None, "Too few Ogg packets"
    ident_pkt, comment_pkt, setup_pkt = packets[0], packets[1], packets[2]
    if len(ident_pkt) < 30 or ident_pkt[:7] != b"\x01vorbis":
        return None, "Not a Vorbis identification packet"
    if len(comment_pkt) < 7 or comment_pkt[:7] != b"\x03vorbis":
        return None, "Missing Vorbis comment packet"
    if len(setup_pkt) < 7 or setup_pkt[:7] != b"\x05vorbis":
        return None, "Missing Vorbis setup packet"

    channels = ident_pkt[11]
    sample_rate = struct.unpack_from("<I", ident_pkt, 12)[0]
    blocksize_byte = ident_pkt[28]
    if channels not in (1, 2) or sample_rate <= 0:
        return None, f"Unsupported channels={channels} or rate={sample_rate}"

    setup_crc = zlib.crc32(setup_pkt) & 0xFFFFFFFF
    expected_bs = VORBIS_CRC_TABLE.get(setup_crc)
    if expected_bs is None:
        return None, f"Vorbis setup CRC32 {setup_crc} not in FMOD 169-entry table"
    if expected_bs != 0 and expected_bs != blocksize_byte:
        return None, f"Vorbis blocksize mismatch ({blocksize_byte} != {expected_bs})"

    audio_pkts = packets[3:]
    if not audio_pkts:
        return None, "No Vorbis audio packets"

    payload = bytearray()
    seek_table = bytearray()
    seek_step = max(16384, sample_rate)
    next_seek_target = seek_step

    for idx, pkt in enumerate(audio_pkts):
        plen = len(pkt)
        if plen > 0xFFFF:
            return None, f"Vorbis packet too large ({plen} bytes)"
        payload.extend(struct.pack("<H", plen))
        payload.extend(pkt)
        g = pkt_granules.get(idx)
        if g is not None and g >= next_seek_target and idx + 1 < len(audio_pkts):
            seek_table.extend(struct.pack("<II", int(g) & 0xFFFFFFFF, len(payload)))
            next_seek_target = g + seek_step

    payload.extend(b"\x00\x00")
    pad_d = (32 - (len(payload) % 32)) % 32
    if pad_d:
        payload.extend(b"\x00" * pad_d)

    nframes = last_granule if last_granule > 0 else max(1, len(audio_pkts) * 512)
    freq_code = FSB5_FREQ_TO_CODE.get(sample_rate, 0)
    has_extra_freq = (freq_code == 0)
    ch_bit = 1 if channels == 2 else 0

    sample_hdr = (
        1
        | ((freq_code & 0xF) << 1)
        | ((ch_bit & 0x1) << 5)
        | ((nframes & 0x3FFFFFFF) << 34)
    )
    sh_buf = bytearray(struct.pack("<Q", sample_hdr))
    if has_extra_freq:
        freq_chunk_hdr = (2 << 25) | (4 << 1) | 1
        sh_buf.extend(struct.pack("<II", freq_chunk_hdr, sample_rate))

    vorbis_chunk_size = 8 + len(seek_table)
    vorbis_chunk_hdr = (11 << 25) | (vorbis_chunk_size << 1) | 0
    sh_buf.extend(struct.pack("<III", vorbis_chunk_hdr, setup_crc, len(seek_table)))
    if seek_table:
        sh_buf.extend(seek_table)

    pad_sh = (32 - ((60 + len(sh_buf)) % 32)) % 32
    if pad_sh:
        sh_buf.extend(b"\x00" * pad_sh)

    header = struct.pack(
        "<4sIIIIIIII24s",
        b"FSB5", 1, 1, len(sh_buf), 0, len(payload),
        15, 1, 0, os.urandom(24),
    )
    duration = float(nframes) / float(sample_rate)
    return bytes(header + sh_buf + payload), {
        "channels": channels,
        "frequency": sample_rate,
        "bits_per_sample": 16,
        "length": duration,
        "compression_format": 1,
        "codec_tag": "FSB5-Vorbis",
        "setup_crc": setup_crc,
        "seek_entries": len(seek_table) // 8,
    }


def _resample_pcm16_pure_python(raw_pcm, channels, src_rate, dst_rate, dst_channels):
    total_frames = len(raw_pcm) // (2 * channels)
    if total_frames <= 0:
        return raw_pcm, channels, src_rate, 0
    if src_rate == dst_rate and channels == dst_channels:
        return raw_pcm, channels, src_rate, total_frames
    samples = struct.unpack(f"<{total_frames * channels}h", raw_pcm[:total_frames * channels * 2])
    if channels == 2 and dst_channels == 1:
        samples = [(samples[i] + samples[i + 1]) >> 1 for i in range(0, len(samples), 2)]
        channels = 1
    elif channels == 1 and dst_channels == 2:
        st = []
        for s in samples:
            st.append(s)
            st.append(s)
        samples = st
        channels = 2
    if src_rate != dst_rate:
        new_frames = max(1, int(round(total_frames * (dst_rate / float(src_rate)))))
        ratio = float(total_frames - 1) / float(max(1, new_frames - 1)) if new_frames > 1 else 0.0
        out = []
        for fi in range(new_frames):
            pos = fi * ratio
            i0 = int(pos)
            i1 = min(total_frames - 1, i0 + 1)
            frac = pos - i0
            for ch in range(channels):
                v0 = samples[i0 * channels + ch]
                v1 = samples[i1 * channels + ch]
                val = int(round(v0 + (v1 - v0) * frac))
                out.append(max(-32768, min(32767, val)))
        return struct.pack(f"<{len(out)}h", *out), channels, dst_rate, new_frames
    return struct.pack(f"<{len(samples)}h", *samples), channels, src_rate, total_frames


def encode_fmod_imaadpcm(raw_pcm: bytes, channels: int):
    """Pure-Python FMOD FSB5 IMA-ADPCM encoder (mode=7, 64 samples / 36 bytes per channel per block — exact SOUNDS_JUNE format)."""
    total_frames = len(raw_pcm) // (2 * channels)
    if total_frames <= 0:
        return b"", 0
    samples = struct.unpack(f"<{total_frames * channels}h", raw_pcm[:total_frames * channels * 2])
    padded_frames = ((total_frames + 63) // 64) * 64
    num_blocks = padded_frames // 64

    ch_data = []
    for ch in range(channels):
        arr = [samples[i * channels + ch] for i in range(total_frames)]
        if padded_frames > total_frames:
            arr.extend([0] * (padded_frames - total_frames))
        ch_data.append(arr)

    out = bytearray()
    step_idx = [0] * channels

    for blk in range(num_blocks):
        base = blk * 64
        preds = [0] * channels
        for ch in range(channels):
            p0 = ch_data[ch][base]
            preds[ch] = p0
            if blk == 0 and padded_frames > 1:
                d0 = abs(ch_data[ch][base + 1] - p0)
                idx0 = 0
                while idx0 < 88 and IMA_STEP_TABLE[idx0] < d0:
                    idx0 += 1
                step_idx[ch] = idx0
            out.extend(struct.pack("<hBB", p0, step_idx[ch], 0))

        ch_nibbles = []
        for ch in range(channels):
            arr = ch_data[ch]
            pred = preds[ch]
            si = step_idx[ch]
            nibs = bytearray(32)
            for k in range(64):
                target = arr[base + k]
                step = IMA_STEP_TABLE[si]
                diff = target - pred
                code = 0
                if diff < 0:
                    code = 8
                    diff = -diff
                vpdiff = step >> 3
                if diff >= step:
                    code |= 4; diff -= step; vpdiff += step
                step >>= 1
                if diff >= step:
                    code |= 2; diff -= step; vpdiff += step
                step >>= 1
                if diff >= step:
                    code |= 1; vpdiff += step
                pred = pred - vpdiff if (code & 8) else pred + vpdiff
                if pred > 32767:
                    pred = 32767
                elif pred < -32768:
                    pred = -32768
                si += IMA_INDEX_TABLE[code]
                if si < 0:
                    si = 0
                elif si > 88:
                    si = 88
                if (k & 1) == 0:
                    nibs[k >> 1] = code
                else:
                    nibs[k >> 1] |= (code << 4)
            step_idx[ch] = si
            ch_nibbles.append(nibs)

        if channels == 1:
            out.extend(ch_nibbles[0])
        else:
            for pos in range(0, 32, 2):
                for ch in range(channels):
                    out.extend(ch_nibbles[ch][pos:pos + 2])

    return bytes(out), padded_frames


def _build_fsb5_simple(payload: bytes, channels: int, framerate: int, nframes: int, mode_id: int, comp_fmt: int, codec_tag: str):
    """Builds exact 96-byte-header + 32-byte-aligned FSB5 (matches SF2 SOUNDS & SOUNDS_JUNE)."""
    duration = float(nframes) / float(framerate) if framerate else 0.0
    freq_code = FSB5_FREQ_TO_CODE.get(framerate, 0)
    has_extra_freq = (freq_code == 0)
    ch_bit = 1 if channels == 2 else 0
    sample_hdr = (
        (1 if has_extra_freq else 0)
        | ((freq_code & 0xF) << 1)
        | ((ch_bit & 0x1) << 5)
        | ((nframes & 0x3FFFFFFF) << 34)
    )
    sh_buf = bytearray(struct.pack("<Q", sample_hdr))
    if has_extra_freq:
        chunk_hdr = (2 << 25) | (4 << 1) | 0
        sh_buf.extend(struct.pack("<II", chunk_hdr, framerate))
    pad_sh = (32 - ((60 + len(sh_buf)) % 32)) % 32
    if len(sh_buf) < 36:
        sh_buf.extend(b"\x00" * (36 - len(sh_buf)))
    elif pad_sh:
        sh_buf.extend(b"\x00" * pad_sh)

    pad_d = (32 - (len(payload) % 32)) % 32
    data_padded = payload + (b"\x00" * pad_d)
    header = struct.pack(
        "<4sIIIIIIII24s",
        b"FSB5", 1, 1, len(sh_buf), 0, len(data_padded),
        mode_id, 0, 0, os.urandom(24),
    )
    return header + bytes(sh_buf) + data_padded, {
        "channels": channels,
        "frequency": framerate,
        "bits_per_sample": 16,
        "length": duration,
        "compression_format": comp_fmt,
        "codec_tag": codec_tag,
    }


def build_fsb5_pcm16_from_wav(wav_bytes: bytes, target_rate=None, target_channels=None):
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        nframes = wf.getnframes()
        raw_pcm = wf.readframes(nframes)
    if sampwidth != 2:
        raise ValueError(f"WAV must be 16-bit PCM (got {sampwidth * 8}-bit)")
    if (target_rate and target_rate != framerate) or (target_channels and target_channels != channels):
        raw_pcm, channels, framerate, nframes = _resample_pcm16_pure_python(
            raw_pcm, channels, framerate, target_rate or framerate, target_channels or channels,
        )
    return _build_fsb5_simple(raw_pcm, channels, framerate, nframes, 2, 0, f"FSB5-PCM16-{framerate}Hz-{channels}ch")


def build_fsb5_imaadpcm_from_wav(wav_bytes: bytes, target_rate=None, target_channels=None):
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        nframes = wf.getnframes()
        raw_pcm = wf.readframes(nframes)
    if sampwidth != 2:
        raise ValueError(f"WAV must be 16-bit PCM (got {sampwidth * 8}-bit)")
    if (target_rate and target_rate != framerate) or (target_channels and target_channels != channels):
        raw_pcm, channels, framerate, nframes = _resample_pcm16_pure_python(
            raw_pcm, channels, framerate, target_rate or framerate, target_channels or channels,
        )
    adpcm_bytes, padded_frames = encode_fmod_imaadpcm(raw_pcm, channels)
    return _build_fsb5_simple(adpcm_bytes, channels, framerate, padded_frames, 7, 2, f"FSB5-IMAADPCM-{framerate}Hz-{channels}ch")


def _parse_any_wav_to_pcm16_wav(raw_bytes: bytes):
    """Pure-Python universal WAV normalizer: handles 8-bit, 16-bit, 24-bit, 32-bit PCM AND 32-bit IEEE Float WAV!"""
    if len(raw_bytes) < 44 or raw_bytes[:4] != b"RIFF" or raw_bytes[8:12] != b"WAVE":
        return None
    pos = 12
    fmt_tag = channels = rate = bps = None
    data_chunk = None
    while pos + 8 <= len(raw_bytes):
        cid = raw_bytes[pos : pos + 4]
        csz = struct.unpack_from("<I", raw_bytes, pos + 4)[0]
        pos += 8
        cdata = raw_bytes[pos : pos + csz]
        pos += csz + (csz & 1)
        if cid == b"fmt " and len(cdata) >= 16:
            fmt_tag, channels, rate, _br, _ba, bps = struct.unpack_from("<HHIIHH", cdata, 0)
            if fmt_tag == 0xFFFE and len(cdata) >= 26:  # WAVE_FORMAT_EXTENSIBLE
                sub_tag = struct.unpack_from("<H", cdata, 24)[0]
                fmt_tag = sub_tag
        elif cid == b"data":
            data_chunk = cdata
    if not data_chunk or not channels or not rate or not bps:
        return None
    if fmt_tag == 1 and bps == 16:
        # Rebuild clean standard WAV so Python wave.open never chokes on extra metadata chunks
        out_io = io.BytesIO()
        with wave.open(out_io, "wb") as wf:
            wf.setnchannels(channels); wf.setsampwidth(2); wf.setframerate(rate)
            wf.writeframes(data_chunk[: (len(data_chunk) // (2 * channels)) * (2 * channels)])
        return out_io.getvalue()
    pcm16 = None
    if fmt_tag == 1 and bps == 8:
        pcm16 = struct.pack(f"<{len(data_chunk)}h", *((b - 128) << 8 for b in data_chunk))
    elif fmt_tag == 1 and bps == 24:
        cnt = len(data_chunk) // 3
        out = bytearray(cnt * 2)
        for i in range(cnt):
            # Top 16 bits of little-endian signed 24-bit sample
            out[i * 2] = data_chunk[i * 3 + 1]
            out[i * 2 + 1] = data_chunk[i * 3 + 2]
        pcm16 = bytes(out)
    elif fmt_tag == 1 and bps == 32:
        cnt = len(data_chunk) // 4
        vals = struct.unpack_from(f"<{cnt}i", data_chunk)
        pcm16 = struct.pack(f"<{cnt}h", *(v >> 16 for v in vals))
    elif fmt_tag == 3 and bps == 32:  # IEEE 32-bit float WAV
        cnt = len(data_chunk) // 4
        vals = struct.unpack_from(f"<{cnt}f", data_chunk)
        pcm16 = struct.pack(f"<{cnt}h", *(max(-32768, min(32767, int(v * 32767.0))) for v in vals))
    if pcm16 is None:
        return None
    frame_bytes = 2 * channels
    pcm16 = pcm16[: (len(pcm16) // frame_bytes) * frame_bytes]
    out_io = io.BytesIO()
    with wave.open(out_io, "wb") as wf:
        wf.setnchannels(channels); wf.setsampwidth(2); wf.setframerate(rate)
        wf.writeframes(pcm16)
    return out_io.getvalue()


def _decode_audio_via_termux_bridge(raw_bytes: bytes, ext: str, t_rate: int, t_ch: int):
    payload = json.dumps({
        "raw_b64": base64.b64encode(raw_bytes).decode("ascii"),
        "ext": ext or ".audio", "rate": t_rate, "channels": t_ch,
    }).encode("utf-8")
    last_err = ""
    for attempt in range(2):
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:8090/bridge/audio_decode",
                data=payload, headers={"Content-Type": "application/json"}, method="POST",
            )
            with urllib.request.urlopen(req, timeout=90) as resp:
                if resp.status == 200:
                    return resp.read(), ""
        except urllib.error.HTTPError as he:
            try:
                err_d = json.loads(he.read().decode("utf-8", "ignore"))
                last_err = err_d.get("error", str(he))
            except Exception:
                last_err = str(he)
            break
        except Exception as e:
            last_err = str(e)
            if attempt == 0:
                import time
                time.sleep(1.0)
    return None, last_err


def convert_audio_to_fsb5(raw_bytes: bytes, filename: str, audio_mode: str = "auto_adpcm"):
    if raw_bytes[:4] == b"FSB5":
        return raw_bytes, parse_fsb5_header(raw_bytes)

    ext = os.path.splitext((filename or "").lower())[1]

    if audio_mode not in ("force_adpcm_mono", "force_pcm_mono", "pcm_44k") and (ext == ".ogg" or raw_bytes[:4] == b"OggS"):
        try:
            fsb_vorb, vmeta = try_build_fsb5_vorbis_from_ogg(raw_bytes)
            if fsb_vorb is not None:
                return fsb_vorb, vmeta
        except Exception:
            pass

    use_adpcm = audio_mode in ("auto_adpcm", "force_adpcm_mono")
    if audio_mode in ("force_adpcm_mono", "force_pcm_mono"):
        t_rate, t_ch = 44100, 1
    elif audio_mode == "auto_22k_mono":
        t_rate, t_ch = 22050, 1
    elif audio_mode == "auto_22k_stereo":
        t_rate, t_ch = 22050, 2
    else:
        t_rate, t_ch = 44100, 1 if use_adpcm else 2

    # 1. Try direct WAV (8-bit, 16-bit, 24-bit, 32-bit PCM & 32-bit Float WAV — works 100% offline!)
    if ext == ".wav" or raw_bytes[:4] == b"RIFF":
        try:
            norm_wav = _parse_any_wav_to_pcm16_wav(raw_bytes) or raw_bytes
            if use_adpcm:
                return build_fsb5_imaadpcm_from_wav(
                    norm_wav,
                    target_rate=t_rate if audio_mode == "force_adpcm_mono" else None,
                    target_channels=t_ch if audio_mode == "force_adpcm_mono" else None,
                )
            if audio_mode in ("auto_44k_stereo", "pcm_44k"):
                return build_fsb5_pcm16_from_wav(norm_wav)
            return build_fsb5_pcm16_from_wav(norm_wav, target_rate=t_rate, target_channels=t_ch)
        except Exception as wav_err:
            print(f"[Audio] Direct WAV parse failed for {filename} ({wav_err}) -> falling back to FFmpeg/Termux Bridge...", flush=True)

    # 2. Local FFmpeg or Automatic Termux Hybrid Audio Bridge (handles MP3, M4A, AAC, FLAC, OPUS, ADPCM WAV, etc.)
    ffmpeg_bin = shutil.which("ffmpeg")
    wav_bytes = None
    bridge_err = ""
    if ffmpeg_bin:
        with tempfile.TemporaryDirectory() as tmpdir:
            in_p = os.path.join(tmpdir, "in" + (ext or ".audio"))
            out_p = os.path.join(tmpdir, "out.wav")
            with open(in_p, "wb") as f:
                f.write(raw_bytes)
            subprocess.run(
                [ffmpeg_bin, "-y", "-i", in_p, "-vn", "-acodec", "pcm_s16le", "-ar", str(t_rate), "-ac", str(t_ch), out_p],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            with open(out_p, "rb") as f:
                wav_bytes = f.read()
    else:
        wav_bytes, bridge_err = _decode_audio_via_termux_bridge(raw_bytes, ext or ".audio", t_rate, t_ch)

    if not wav_bytes:
        raise RuntimeError(
            f"'{filename}' ({ext or 'Audio'}) decode nahi ho paya ({bridge_err or 'Termux FFmpeg unavailable'}). "
            f"App restart karein ya Libraries tab mein Scan Now dabayein."
        )
    if use_adpcm:
        return build_fsb5_imaadpcm_from_wav(wav_bytes)
    return build_fsb5_pcm16_from_wav(wav_bytes)

def apply_sprite_rect_meta(stree, aname, rx, ry, rw, rh, tex_path_id, ppu=100.0, px=0.5, py=0.5):
    vbytes, hw, hh = build_quad_vertex_data(rw, rh, ppu)
    stree["m_Name"] = aname
    stree["m_Rect"] = {"x": float(rx), "y": float(ry), "width": float(rw), "height": float(rh)}
    stree["m_Offset"] = {"x": 0.0, "y": 0.0}
    stree["m_Border"] = {"x": 0.0, "y": 0.0, "z": 0.0, "w": 0.0}
    stree["m_PixelsToUnits"] = ppu
    stree["m_Pivot"] = {"x": float(px), "y": float(py)}
    stree["m_Extrude"] = 1
    stree["m_IsPolygon"] = False
    stree["m_RenderDataKey"] = make_render_data_key()
    stree["m_SpriteAtlas"] = {"m_FileID": 0, "m_PathID": 0}
    stree["m_PhysicsShape"] = [[{"x": -hw, "y": hh}, {"x": -hw, "y": -hh}, {"x": hw, "y": -hh}, {"x": hw, "y": hh}]]
    rd = stree["m_RD"]
    rd["texture"] = {"m_FileID": 0, "m_PathID": tex_path_id}
    rd["alphaTexture"] = {"m_FileID": 0, "m_PathID": 0}
    rd["textureRect"] = {"x": float(rx), "y": float(ry), "width": float(rw), "height": float(rh)}
    rd["textureRectOffset"] = {"x": 0.0, "y": 0.0}
    rd["atlasRectOffset"] = {"x": -1.0, "y": -1.0}
    rd["settingsRaw"] = 0
    rd["uvTransform"] = {"x": ppu, "y": float(rx) + float(rw) * 0.5, "z": ppu, "w": float(ry) + float(rh) * 0.5}
    rd["downscaleMultiplier"] = 1.0
    if rd.get("m_SubMeshes"):
        sm = rd["m_SubMeshes"][0]
        sm["firstByte"] = 0
        sm["indexCount"] = 6
        sm["topology"] = 0
        sm["baseVertex"] = 0
        sm["firstVertex"] = 0
        sm["vertexCount"] = 4
        sm["localAABB"] = {"m_Center": {"x": 0.0, "y": 0.0, "z": 0.0}, "m_Extent": {"x": hw, "y": hh, "z": 0.0}}
    if "m_IndexBuffer" in rd:
        ib = rd["m_IndexBuffer"]
        quad_idx = struct.pack("<6H", 0, 1, 2, 2, 1, 3)
        rd["m_IndexBuffer"] = list(quad_idx) if isinstance(ib, list) else quad_idx
    if "m_VertexData" in rd:
        rd["m_VertexData"]["m_VertexCount"] = 4
        rd["m_VertexData"]["m_DataSize"] = vbytes


def apply_sprite_meta(stree, aname, w, h, tex_path_id, ppu=100.0, px=0.5, py=0.5):
    apply_sprite_rect_meta(stree, aname, 0.0, 0.0, w, h, tex_path_id, ppu=ppu, px=px, py=py)


def parse_plist_frames(xml_bytes, tex_w, tex_h):
    raw_clean = xml_bytes.lstrip(b"\xef\xbb\xbf\r\n\t ")
    plist_data = plistlib.loads(raw_clean)
    meta = plist_data.get("metadata", {}) or {}
    sx, sy = 1.0, 1.0
    size_str = meta.get("size") or ""
    snums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", str(size_str))]
    if len(snums) >= 2 and snums[0] > 0 and snums[1] > 0 and tex_w > 0 and tex_h > 0:
        sx = float(tex_w) / snums[0]
        sy = float(tex_h) / snums[1]

    frames_dict = plist_data.get("frames", {}) or {}
    frames = []
    for raw_name, fdict in frames_dict.items():
        if not isinstance(fdict, dict):
            continue
        px = py = pw = ph = None
        rect_str = fdict.get("frame") or fdict.get("textureRect") or ""
        nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", str(rect_str))]
        if len(nums) >= 4:
            px, py, pw, ph = nums[0], nums[1], nums[2], nums[3]
        elif all(k in fdict for k in ("x", "y", "width", "height")):
            px, py, pw, ph = float(fdict["x"]), float(fdict["y"]), float(fdict["width"]), float(fdict["height"])
        if px is None:
            continue
        rotated = bool(fdict.get("rotated") or fdict.get("textureRotated"))
        if rotated:
            pw, ph = ph, pw
        px *= sx
        py *= sy
        pw *= sx
        ph *= sy
        unity_y = max(0.0, float(tex_h) - py - ph)
        clean_name = re.sub(r"\.(png|jpg|jpeg)$", "", str(raw_name).strip(), flags=re.IGNORECASE)
        frames.append({"name": clean_name, "x": px, "y": unity_y, "w": pw, "h": ph})
    return frames


def index_env(env, filename, source_path=""):
    STATE["env"] = env
    STATE["filename"] = filename
    STATE["source_path"] = source_path
    STATE["obj_map"] = {}
    STATE["img_cache"] = {}
    STATE["tex_size_override"] = {}
    STATE["sprite_override"] = {}
    items = []
    for obj in env.objects:
        pid = str(obj.path_id)
        STATE["obj_map"][pid] = obj
        name = ""
        try:
            data = obj.read()
            name = getattr(data, "m_Name", "") or getattr(data, "name", "") or ""
        except Exception:
            try:
                tree = obj.read_typetree()
                if isinstance(tree, dict):
                    name = tree.get("m_Name") or ""
            except Exception:
                pass
        items.append({"path_id": pid, "type": obj.type.name, "name": name})
    return {"filename": filename, "items": items}


# ==============================================================================
# MAJA_LOVE Font Auto-Scaler, Smart Texture Encoder, Direct Folder Packer
# ==============================================================================
DEFAULT_MAJA_REF = {
    "source": "majallab.ttf (Built-in Exact)",
    "upm": 1000,
    "cap_h": 523.0,
    "cap_ratio": 0.523,
    "asc_ratio": 0.752,
    "desc_ratio": -0.248,
    "gap_ratio": 0.058,
}


def load_maja_ref():
    try:
        if os.path.isfile(MAJA_REF_FILE):
            return json.load(open(MAJA_REF_FILE, "r", encoding="utf-8"))
    except Exception:
        pass
    return dict(DEFAULT_MAJA_REF)


def measure_ttf_bytes(ttf_bytes: bytes):
    from fontTools.ttLib import TTFont
    font = TTFont(io.BytesIO(ttf_bytes))
    upm = int(font["head"].unitsPerEm)
    hhea = font["hhea"]
    asc, desc, gap = int(hhea.ascent), int(hhea.descent), int(hhea.lineGap)
    cap_heights = []
    y_max_all, y_min_all = asc, desc
    if "glyf" in font:
        cmap = font.getBestCmap() or {}
        glyf = font["glyf"]
        for ch in "HMEATINOBD018":
            gname = cmap.get(ord(ch))
            if gname and gname in glyf:
                g = glyf[gname]
                if getattr(g, "numberOfContours", 0) != 0:
                    try:
                        g.recalcBounds(glyf)
                        if g.yMax > g.yMin:
                            cap_heights.append(g.yMax - g.yMin)
                    except Exception:
                        pass
        for gname in glyf.keys():
            g = glyf[gname]
            if getattr(g, "numberOfContours", 0) != 0:
                try:
                    if hasattr(g, "yMax") and g.yMax > y_max_all:
                        y_max_all = g.yMax
                    if hasattr(g, "yMin") and g.yMin < y_min_all:
                        y_min_all = g.yMin
                except Exception:
                    pass
    if cap_heights:
        cap_heights.sort()
        cap_h = float(cap_heights[len(cap_heights) // 2])
    elif "OS/2" in font and getattr(font["OS/2"], "sCapHeight", 0) > 0:
        cap_h = float(font["OS/2"].sCapHeight)
    else:
        cap_h = float(max(1, asc)) * 0.72
    return {
        "upm": upm,
        "cap_h": cap_h,
        "cap_ratio": round(cap_h / float(upm), 5),
        "asc_ratio": round(float(asc) / float(upm), 5),
        "desc_ratio": round(float(desc) / float(upm), 5),
        "gap_ratio": round(float(gap) / float(upm), 5),
        "y_max": int(y_max_all),
        "y_min": int(y_min_all),
    }


def _clamp_i16(v):
    return max(-32768, min(32767, int(round(v))))


def _clamp_u16(v):
    return max(0, min(65535, int(round(v))))


def autoscale_ttf_bytes(ttf_bytes: bytes, user_mult: float = 1.0):
    from fontTools.ttLib import TTFont
    ref = load_maja_ref()
    cur = measure_ttf_bytes(ttf_bytes)
    target_cap = float(ref["cap_ratio"]) * float(user_mult)
    scale = max(0.25, min(3.5, target_cap / max(0.05, float(cur["cap_ratio"]))))
    new_upm = max(64, min(16384, int(round(cur["upm"] / scale))))

    font = TTFont(io.BytesIO(ttf_bytes))
    font["head"].unitsPerEm = new_upm

    if "CFF " in font:
        try:
            top_dict = font["CFF "].cff.topDictIndex[0]
            fm = 1.0 / float(new_upm)
            top_dict.FontMatrix = [fm, 0, 0, fm, 0, 0]
        except Exception:
            pass

    new_asc = _clamp_i16(new_upm * float(ref["asc_ratio"]))
    new_desc = _clamp_i16(new_upm * float(ref["desc_ratio"]))
    new_gap = _clamp_i16(new_upm * float(ref["gap_ratio"]))

    if "hhea" in font:
        font["hhea"].ascent = new_asc
        font["hhea"].descent = new_desc
        font["hhea"].lineGap = new_gap
    if "OS/2" in font:
        os2 = font["OS/2"]
        os2.sTypoAscender = new_asc
        os2.sTypoDescender = new_desc
        os2.sTypoLineGap = new_gap
        os2.usWinAscent = _clamp_u16(max(abs(new_asc), max(0, cur["y_max"])))
        os2.usWinDescent = _clamp_u16(max(abs(new_desc), abs(min(0, cur["y_min"]))))
        if hasattr(os2, "sCapHeight") and getattr(os2, "version", 0) >= 2:
            os2.sCapHeight = _clamp_i16(cur["cap_h"])

    out = io.BytesIO()
    font.save(out)
    return out.getvalue(), {
        "old_upm": cur["upm"],
        "new_upm": new_upm,
        "scale": round(scale, 3),
        "ref_source": ref.get("source", "majallab.ttf"),
    }


def apply_texture_smart(tex_obj, img, tex_fmt="RGBA32", new_name=None, stream_buf=None, cab_name=None):
    rgba_img = img.convert("RGBA")
    w, h = rgba_img.size
    fmt_map = {"ASTC_4x4": 48, "ASTC_6x6": 50, "ASTC_8x8": 51, "ETC2_RGBA8": 47}
    target_id = fmt_map.get(tex_fmt, 4)

    raw_bytes = None
    final_fmt = 4
    if target_id != 4:
        try:
            from UnityPy.enums import TextureFormat
            from UnityPy.export import Texture2DConverter
            tf = TextureFormat(target_id)
            try:
                enc_bytes, out_tf = Texture2DConverter.image_to_texture2d(rgba_img, tf, flip=True)
            except TypeError:
                enc_bytes, out_tf = Texture2DConverter.image_to_texture2d(rgba_img, tf)
            if enc_bytes:
                raw_bytes = bytes(enc_bytes)
                final_fmt = int(out_tf)
        except Exception as e:
            if target_id in (48, 50, 51):
                bx = {48: 4, 50: 6, 51: 8}[target_id]
                try:
                    import astc_encoder
                    flipped = rgba_img.transpose(Image.FLIP_TOP_BOTTOM).tobytes()
                    cfg = astc_encoder.ASTCConfig(astc_encoder.ASTCProfile.LDR_SRGB, bx, bx, 1, 60.0)
                    ctx = astc_encoder.ASTCContext(cfg)
                    aimg = astc_encoder.ASTCImage(astc_encoder.ASTCType.U8, w, h, 1, flipped)
                    enc_b = ctx.compress(aimg, astc_encoder.ASTCSwizzle.from_str("RGBA"))
                    if enc_b:
                        raw_bytes = bytes(enc_b)
                        final_fmt = target_id
                except Exception:
                    pass
            if raw_bytes is None:
                print(f"[TextureEncode] {tex_fmt} fallback to RGBA32 ({e})")

    if raw_bytes is None:
        raw_bytes = rgba_img.transpose(Image.FLIP_TOP_BOTTOM).tobytes()
        final_fmt = 4

    data = tex_obj.read()
    if new_name is not None:
        data.m_Name = new_name
    data.m_Width = w
    data.m_Height = h
    data.m_TextureFormat = final_fmt
    data.m_MipCount = 1
    data.m_CompleteImageSize = len(raw_bytes)
    if hasattr(data, "m_MipsStripped"):
        data.m_MipsStripped = 0
    if hasattr(data, "m_StreamingMipmaps"):
        data.m_StreamingMipmaps = False
    if hasattr(data, "m_PlatformBlob"):
        data.m_PlatformBlob = []

    sd = getattr(data, "m_StreamData", None)
    if stream_buf is not None and cab_name:
        offset = len(stream_buf)
        stream_buf.extend(raw_bytes)
        res_path = f"archive:/{cab_name}/{cab_name}.resS"
        if sd is not None:
            if hasattr(sd, "offset"):
                sd.offset, sd.size, sd.path = offset, len(raw_bytes), res_path
            elif isinstance(sd, dict):
                sd["offset"], sd["size"], sd["path"] = offset, len(raw_bytes), res_path
        data.image_data = b""
    else:
        if sd is not None:
            if hasattr(sd, "offset"):
                sd.offset, sd.size, sd.path = 0, 0, ""
            elif isinstance(sd, dict):
                sd["offset"], sd["size"], sd["path"] = 0, 0, ""
        data.image_data = raw_bytes
    data.save()
    return final_fmt


def pack_folder_fast(folder_path, bundle_name, tex_fmt="ASTC_4x4", audio_mode="auto_adpcm", custom_prefix="", out_dir=None):
    if out_dir is None:
        out_dir = BASE_DIR
    folder_path = folder_path.rstrip("/\\")
    if not os.path.isdir(folder_path):
        raise FileNotFoundError(f"Folder nahi mila: {folder_path}")

    tpl_default = os.path.join(BASE_DIR, "template.bundle")
    if os.path.isfile(tpl_default):
        env = UnityPy.load(tpl_default)
    elif globals().get("EMBEDDED_TEMPLATE_B64"):
        env = UnityPy.load(zlib.decompress(base64.b64decode(EMBEDDED_TEMPLATE_B64)))
    else:
        raise RuntimeError("Embedded template.bundle nahi mila!")

    sf = next(f for f in env.file.files.values() if hasattr(f, "objects"))
    env.file.files = {sf.name: sf}

    ab_obj = next(o for o in sf.objects.values() if o.type.name == "AssetBundle")
    tpl_tex = next((o for o in sf.objects.values() if o.type.name == "Texture2D"), None)
    tpl_spr = next((o for o in sf.objects.values() if o.type.name == "Sprite"), None)
    tpl_txt = next((o for o in sf.objects.values() if o.type.name == "TextAsset"), None)
    tpl_aud = next((o for o in sf.objects.values() if o.type.name == "AudioClip"), None)

    base_spr_tree = tpl_spr.read_typetree() if tpl_spr else None
    base_txt_tree = tpl_txt.read_typetree() if tpl_txt else None
    base_aud_tree = tpl_aud.read_typetree() if tpl_aud else None

    existing_pids = set(sf.objects.keys())
    keep_ids = {ab_obj.path_id}
    pid_cur = [max(existing_pids) + 1 if existing_pids else 2]

    def alloc_pid():
        while pid_cur[0] in existing_pids or pid_cur[0] in keep_ids:
            pid_cur[0] += 1
        p = pid_cur[0]
        pid_cur[0] += 1
        return p

    def clone_obj(tpl_o, pid):
        cl = copy.copy(tpl_o)
        cl.path_id = pid
        sf.objects[pid] = cl
        return cl

    new_cab = "CAB-" + uuid.uuid4().hex
    ress_buf = bytearray()
    res_aud_buf = bytearray()
    preload, container, manifest = [], [], []
    counts = {"tex": 0, "spr": 0, "txt": 0, "aud": 0, "vorbis": 0, "pcm": 0}

    base_dir_name = os.path.basename(folder_path)
    smart_prefix_map = {
        "ui": "UI",
        "textures": "Textures",
        "gamedata": "gamedata",
        "music": "gamedata/music",
        "musics": "gamedata/music",
        "sounds": "gamedata/sounds",
        "sounds_june": "gamedata/sounds",
        "models": "gamedata/models",
        "xml": "gamedata/xml",
        "locations": "gamedata/locations",
    }
    clean_custom = (custom_prefix or "").strip().strip("/")
    auto_prefix = clean_custom if clean_custom else smart_prefix_map.get(base_dir_name.lower(), "")

    def make_cpath(rel_dir, name_no_ext):
        parts_p = [p for p in (auto_prefix, rel_dir.replace("\\", "/").strip("."), name_no_ext) if p]
        return "/".join(parts_p)

    def add_standalone_image(img_path, cpath, base_name, ppu=100.0):
        img = Image.open(img_path).convert("RGBA")
        w, h = img.size
        tpid, spid = alloc_pid(), alloc_pid()
        tobj, sobj = clone_obj(tpl_tex, tpid), clone_obj(tpl_spr, spid)
        apply_texture_smart(tobj, img, tex_fmt=tex_fmt, new_name=base_name, stream_buf=ress_buf, cab_name=new_cab)
        st = copy.deepcopy(base_spr_tree)
        apply_sprite_meta(st, base_name, w, h, tpid, ppu=ppu)
        sobj.save_typetree(st)
        idx = len(preload)
        preload.append({"m_FileID": 0, "m_PathID": spid})
        preload.append({"m_FileID": 0, "m_PathID": tpid})
        container.append([cpath, {"preloadIndex": idx, "preloadSize": 2, "asset": {"m_FileID": 0, "m_PathID": tpid}}])
        container.append([cpath, {"preloadIndex": idx, "preloadSize": 2, "asset": {"m_FileID": 0, "m_PathID": spid}}])
        keep_ids.update((tpid, spid))
        counts["tex"] += 1
        counts["spr"] += 1
        manifest.append(f"[IMG] {cpath} ({w}x{h})")

    def add_atlas_sheet(canvas, frames, cpath, atlas_name, ppu=100.0):
        tpid = alloc_pid()
        tobj = clone_obj(tpl_tex, tpid)
        apply_texture_smart(tobj, canvas, tex_fmt=tex_fmt, new_name=atlas_name, stream_buf=ress_buf, cab_name=new_cab)
        keep_ids.add(tpid)
        counts["tex"] += 1
        idx = len(preload)
        psize = 1 + len(frames)
        preload.append({"m_FileID": 0, "m_PathID": tpid})
        container.append([cpath, {"preloadIndex": idx, "preloadSize": psize, "asset": {"m_FileID": 0, "m_PathID": tpid}}])
        for fr in frames:
            spid = alloc_pid()
            sobj = clone_obj(tpl_spr, spid)
            st = copy.deepcopy(base_spr_tree)
            apply_sprite_rect_meta(st, fr["name"], fr["x"], fr["y"], fr["w"], fr["h"], tpid, ppu=ppu)
            sobj.save_typetree(st)
            preload.append({"m_FileID": 0, "m_PathID": spid})
            container.append([cpath, {"preloadIndex": idx, "preloadSize": psize, "asset": {"m_FileID": 0, "m_PathID": spid}}])
            keep_ids.add(spid)
            counts["spr"] += 1
        manifest.append(f"[ATLAS] {cpath} ({canvas.size[0]}x{canvas.size[1]}, {len(frames)} sprites)")

    for root, dirs, files in os.walk(folder_path):
        dirs.sort()
        files.sort()
        rel = os.path.relpath(root, folder_path).replace("\\", "/")
        full_rel = f"{auto_prefix}/{rel}" if auto_prefix and rel != "." else (auto_prefix or rel)

        parts_r = [p for p in full_rel.split("/") if p and p != "."]
        if len(parts_r) >= 3 and parts_r[0] == "UI" and parts_r[1] == "Atlases":
            png_files = [f for f in files if f.lower().endswith(".png")]
            plist_files = [f for f in files if f.lower().endswith(".plist")]
            sub_name = parts_r[-1]
            cpath = "/".join(parts_r)
            if png_files and plist_files and len(png_files) == 1:
                im = Image.open(os.path.join(root, png_files[0])).convert("RGBA")
                frs = parse_plist_frames(open(os.path.join(root, plist_files[0]), "rb").read(), im.width, im.height)
                if frs:
                    add_atlas_sheet(im, frs, cpath, sub_name, ppu=100.0)
                    continue
            if png_files:
                imgs = [(os.path.splitext(f)[0], Image.open(os.path.join(root, f)).convert("RGBA")) for f in png_files]
                if len(imgs) == 1:
                    spn, im = imgs[0]
                    add_atlas_sheet(im, [{"name": spn, "x": 0, "y": 0, "w": im.width, "h": im.height}], cpath, sub_name, ppu=100.0)
                else:
                    imgs.sort(key=lambda t: t[1].height, reverse=True)
                    PAD, MAX_W = 2, 2048
                    x, y, rh, mx = PAD, PAD, 0, 0
                    placed = []
                    for spn, im in imgs:
                        if x + im.width + PAD > MAX_W:
                            x, y, rh = PAD, y + rh + PAD, 0
                        placed.append((spn, x, y, im.width, im.height))
                        x += im.width + PAD
                        mx = max(mx, x)
                        rh = max(rh, im.height)
                    W, H = mx, y + rh + PAD
                    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                    frs = []
                    for (spn, px, py, w, h), (_, im) in zip(placed, imgs):
                        canvas.paste(im, (px, py))
                        frs.append({"name": spn, "x": px, "y": H - py - h, "w": w, "h": h})
                    add_atlas_sheet(canvas, frs, cpath, sub_name, ppu=100.0)
            continue

        for fn in files:
            low = fn.lower()
            fp = os.path.join(root, fn)
            base = os.path.splitext(fn)[0]
            if low.endswith(".plist"):
                continue
            if low.endswith((".png", ".jpg", ".jpeg")) and tpl_tex and tpl_spr:
                cpath = make_cpath(rel, base)
                plist_same = os.path.join(root, base + ".plist")
                ppu_val = 1.0 if ("Effects" in full_rel or "Locations" in full_rel) else 100.0
                if os.path.isfile(plist_same):
                    im = Image.open(fp).convert("RGBA")
                    frs = parse_plist_frames(open(plist_same, "rb").read(), im.width, im.height)
                    if frs:
                        add_atlas_sheet(im, frs, cpath, base, ppu=ppu_val)
                        continue
                add_standalone_image(fp, cpath, base, ppu=ppu_val)
            elif low.endswith((".wav", ".ogg", ".mp3", ".fsb")) and tpl_aud:
                cpath = make_cpath(rel, base)
                fsb, ameta = convert_audio_to_fsb5(open(fp, "rb").read(), fn, audio_mode=audio_mode)
                apid = alloc_pid()
                aobj = clone_obj(tpl_aud, apid)
                a_off = append_aligned_resource(res_aud_buf, fsb, 32)
                at = copy.deepcopy(base_aud_tree)
                apply_audioclip_typetree(at, base, ameta, new_cab, a_off, len(fsb))
                aobj.save_typetree(at)
                idx = len(preload)
                preload.append({"m_FileID": 0, "m_PathID": apid})
                container.append([cpath, {"preloadIndex": idx, "preloadSize": 1, "asset": {"m_FileID": 0, "m_PathID": apid}}])
                keep_ids.add(apid)
                counts["aud"] += 1
                if ameta.get("compression_format") == 1:
                    counts["vorbis"] += 1
                else:
                    counts["pcm"] += 1
                manifest.append(f"[AUD] {cpath} ({ameta.get('codec_tag', 'FSB5')}, {len(fsb)/1024:.1f} KB)")
            elif tpl_txt and not low.endswith((".txt", ".bak", ".py", ".zip", ".apk")):
                cpath = make_cpath(rel, base)
                raw_b = open(fp, "rb").read()
                tpid = alloc_pid()
                tobj = clone_obj(tpl_txt, tpid)
                tt = copy.deepcopy(base_txt_tree)
                tt["m_Name"] = base
                tt["m_Script"] = raw_b.decode("utf-8", "surrogateescape")
                tobj.save_typetree(tt)
                idx = len(preload)
                preload.append({"m_FileID": 0, "m_PathID": tpid})
                container.append([cpath, {"preloadIndex": idx, "preloadSize": 1, "asset": {"m_FileID": 0, "m_PathID": tpid}}])
                keep_ids.add(tpid)
                counts["txt"] += 1
                manifest.append(f"[FILE] {cpath} ({len(raw_b)} B)")

    ab_tree = ab_obj.read_typetree()
    ab_tree["m_Name"] = bundle_name
    ab_tree["m_AssetBundleName"] = bundle_name
    ab_tree["m_PreloadTable"] = preload
    ab_tree["m_Container"] = container
    ab_obj.save_typetree(ab_tree)

    for pid in list(sf.objects.keys()):
        if pid not in keep_ids:
            del sf.objects[pid]

    sf.name = new_cab
    new_files = {new_cab: sf}
    if len(ress_buf) > 0:
        new_files[f"{new_cab}.resS"] = RawStreamFile(bytes(ress_buf))
    if len(res_aud_buf) > 0:
        new_files[f"{new_cab}.resource"] = RawStreamFile(bytes(res_aud_buf))
    env.file.files = new_files

    packed = env.file.save(packer="lz4")
    os.makedirs(out_dir, exist_ok=True)
    out_file = os.path.join(out_dir, bundle_name)
    with open(out_file, "wb") as f:
        f.write(packed)
    man_file = os.path.join(out_dir, f"{bundle_name}_manifest.txt")
    with open(man_file, "w", encoding="utf-8") as f:
        f.write(
            f"Bundle: {bundle_name} ({len(packed)/(1024*1024):.2f} MB) | Tex: {tex_fmt} | Audio: {audio_mode} (Vorbis:{counts['vorbis']}, PCM:{counts['pcm']})\n"
        )
        f.write("\n".join(manifest))
    return out_file, len(packed), counts, man_file



def _safe_filename(name, fallback="unnamed"):
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", (name or "").strip()).strip("._")
    return s or fallback


def _get_primary_sf_and_ab():
    env = STATE.get("env")
    if not env:
        raise RuntimeError("Koi bundle loaded nahi hai!")
    sf = next((f for f in env.file.files.values() if hasattr(f, "objects")), None)
    if sf is None:
        raise RuntimeError("Bundle mein SerializedFile nahi mila!")
    ab_obj = next((o for o in sf.objects.values() if o.type.name == "AssetBundle"), None)
    return env, sf, ab_obj


def _refresh_items_snapshot():
    items = []
    STATE["obj_map"] = {}
    env = STATE.get("env")
    if not env:
        return items
    for obj in env.objects:
        pid = str(obj.path_id)
        STATE["obj_map"][pid] = obj
        name = ""
        try:
            data = obj.read()
            name = getattr(data, "m_Name", "") or getattr(data, "name", "") or ""
        except Exception:
            try:
                tree = obj.read_typetree()
                if isinstance(tree, dict):
                    name = tree.get("m_Name") or ""
            except Exception:
                pass
        items.append({"path_id": pid, "type": obj.type.name, "name": name})
    return items


def _read_audioclip_raw(tree):
    res_info = tree.get("m_Resource") if isinstance(tree, dict) else None
    if isinstance(res_info, dict) and res_info.get("m_Source"):
        src_name = os.path.basename(res_info["m_Source"])
        off = int(res_info.get("m_Offset", 0) or 0)
        sz = int(res_info.get("m_Size", 0) or 0)
        res_file = STATE["env"].file.files.get(src_name) if STATE.get("env") else None
        if res_file is not None:
            raw_stream = bytes(res_file.bytes) if hasattr(res_file, "bytes") else b""
            return raw_stream[off:off + sz] if sz > 0 else raw_stream[off:]
    return b""


def extract_all_assets_to_folder(out_folder=None):
    env, sf, _ = _get_primary_sf_and_ab()
    bname = _safe_filename(os.path.splitext(STATE.get("filename") or "bundle")[0], "bundle")
    target_dir = out_folder or os.path.join(BASE_DIR, f"extracted_{bname}")
    os.makedirs(target_dir, exist_ok=True)
    counts = {"textures": 0, "plists": 0, "texts": 0, "audio": 0, "fonts": 0, "errors": 0}

    sprites_by_tex = {}
    for obj in list(env.objects):
        if obj.type.name == "Sprite":
            try:
                stree = obj.read_typetree()
                tpid = str(stree.get("m_RD", {}).get("texture", {}).get("m_PathID", 0))
                sprites_by_tex.setdefault(tpid, []).append((str(obj.path_id), stree))
            except Exception:
                pass

    for obj in list(env.objects):
        tname = obj.type.name
        pid = str(obj.path_id)
        try:
            tree = obj.read_typetree()
            raw_name = tree.get("m_Name", "") or f"{tname}_{pid}"
            safe_n = _safe_filename(raw_name, f"{tname}_{pid}")
            if tname == "Texture2D":
                d_tex = os.path.join(target_dir, "Textures")
                os.makedirs(d_tex, exist_ok=True)
                img = decode_texture_to_pil(obj)
                img.save(os.path.join(d_tex, f"{safe_n}.png"), format="PNG")
                counts["textures"] += 1
                linked = sprites_by_tex.get(pid, [])
                if len(linked) >= 2:
                    tw, th = img.size
                    frames_dict = {}
                    for spid, stree in linked:
                        ov = STATE["sprite_override"].get(spid)
                        rect = ov["m_Rect"] if ov and "m_Rect" in ov else stree.get("m_Rect", {})
                        rx, ry = float(rect.get("x", 0)), float(rect.get("y", 0))
                        rw, rh = float(rect.get("width", tw)), float(rect.get("height", th))
                        px, py = int(round(rx)), max(0, int(round(th - ry - rh)))
                        pw, ph = int(round(rw)), int(round(rh))
                        sp_name = stree.get("m_Name", f"sprite_{spid}")
                        frames_dict[f"{sp_name}.png"] = {
                            "frame": f"{{{{{px},{py}}},{{{pw},{ph}}}}}",
                            "offset": "{0,0}",
                            "rotated": False,
                            "sourceColorRect": f"{{{{0,0}},{{{pw},{ph}}}}}",
                            "sourceSize": f"{{{pw},{ph}}}",
                        }
                    plist_obj = {"frames": frames_dict, "metadata": {"format": 2, "size": f"{{{tw},{th}}}", "textureFileName": f"{safe_n}.png"}}
                    with open(os.path.join(d_tex, f"{safe_n}.plist"), "wb") as pf:
                        pf.write(plistlib.dumps(plist_obj))
                    counts["plists"] += 1
            elif tname == "TextAsset":
                d_txt = os.path.join(target_dir, "TextAssets")
                os.makedirs(d_txt, exist_ok=True)
                sc = tree.get("m_Script", "")
                raw_b = sc.encode("utf-8", "surrogateescape") if isinstance(sc, str) else bytes(sc)
                is_xml = raw_b.lstrip()[:5].startswith((b"<?xml", b"<Scen", b"<"))
                ext = ".xml" if is_xml else (".txt" if all(32 <= b < 127 or b in (9, 10, 13) for b in raw_b[:200]) else ".bytes")
                with open(os.path.join(d_txt, f"{safe_n}{ext}"), "wb") as tf:
                    tf.write(raw_b)
                counts["texts"] += 1
            elif tname == "AudioClip":
                d_aud = os.path.join(target_dir, "Audio")
                os.makedirs(d_aud, exist_ok=True)
                raw_a = _read_audioclip_raw(tree)
                if raw_a:
                    with open(os.path.join(d_aud, f"{safe_n}.fsb"), "wb") as af:
                        af.write(raw_a)
                    counts["audio"] += 1
            elif tname == "Font":
                d_fnt = os.path.join(target_dir, "Fonts")
                os.makedirs(d_fnt, exist_ok=True)
                fdata = bytes(tree.get("m_FontData", b""))
                if fdata:
                    with open(os.path.join(d_fnt, f"{safe_n}.ttf"), "wb") as ff:
                        ff.write(fdata)
                    counts["fonts"] += 1
        except Exception:
            counts["errors"] += 1
    return target_dir, counts


def edit_loaded_texture_image(pid, op, params):
    obj = STATE["obj_map"].get(pid)
    if not obj or obj.type.name != "Texture2D":
        raise ValueError("Texture2D object nahi mila!")
    img = decode_texture_to_pil(obj).convert("RGBA")
    if op == "flip_h":
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    elif op == "flip_v":
        img = img.transpose(Image.FLIP_TOP_BOTTOM)
    elif op == "rot90":
        img = img.transpose(Image.ROTATE_270)
    elif op == "resize":
        nw = max(4, min(4096, int(params.get("width", img.width) or img.width)))
        nh = max(4, min(4096, int(params.get("height", img.height) or img.height)))
        resample = getattr(Image, "Resampling", Image).LANCZOS if hasattr(getattr(Image, "Resampling", Image), "LANCZOS") else Image.BICUBIC
        img = img.resize((nw, nh), resample)
    elif op == "tint":
        hex_col = (params.get("color") or "#fbbf24").lstrip("#")
        if len(hex_col) != 6:
            hex_col = "fbbf24"
        tr, tg, tb = int(hex_col[0:2], 16), int(hex_col[2:4], 16), int(hex_col[4:6], 16)
        strength = max(0.05, min(1.0, float(params.get("strength", 0.45) or 0.45)))
        r, g, b, a = img.split()
        tint_rgb = Image.new("RGB", img.size, (tr, tg, tb))
        blended = Image.blend(img.convert("RGB"), tint_rgb, strength)
        br, bg, bb = blended.split()
        img = Image.merge("RGBA", (br, bg, bb, a))
    else:
        raise ValueError(f"Unknown image edit op: {op}")

    tfmt = params.get("tex_format") or "RGBA32"
    with UNITY_LOCK:
        final_fmt = apply_texture_smart(obj, img, tex_fmt=tfmt)
        STATE["img_cache"][pid] = img
        STATE["tex_size_override"][pid] = (img.size[0], img.size[1], final_fmt)
    return img.size[0], img.size[1], final_fmt


def delete_asset_from_loaded_bundle(pid_str):
    env, sf, ab_obj = _get_primary_sf_and_ab()
    pid_int = int(pid_str)
    obj = sf.objects.get(pid_int)
    if obj is None:
        raise ValueError("Object not found in loaded bundle!")
    if obj.type.name == "AssetBundle":
        raise ValueError("AssetBundle root object delete nahi kar sakte!")

    tname = obj.type.name
    del sf.objects[pid_int]
    STATE["img_cache"].pop(pid_str, None)
    STATE["tex_size_override"].pop(pid_str, None)
    STATE["sprite_override"].pop(pid_str, None)

    if ab_obj is not None:
        ab_tree = ab_obj.read_typetree()
        old_preload = ab_tree.get("m_PreloadTable", [])
        old_container = ab_tree.get("m_Container", [])
        new_container = [c for c in old_container if str(c[1].get("asset", {}).get("m_PathID")) != pid_str]
        new_preload = []
        rebuilt_container = []
        for cpath, cinfo in new_container:
            apid = cinfo.get("asset", {}).get("m_PathID")
            idx = len(new_preload)
            new_preload.append({"m_FileID": 0, "m_PathID": apid})
            c2 = copy.deepcopy(cinfo)
            c2["preloadIndex"] = idx
            c2["preloadSize"] = 1
            rebuilt_container.append([cpath, c2])
        ab_tree["m_PreloadTable"] = new_preload if new_preload else [p for p in old_preload if str(p.get("m_PathID")) != pid_str]
        ab_tree["m_Container"] = rebuilt_container
        ab_obj.save_typetree(ab_tree)

    return tname, _refresh_items_snapshot()


def add_asset_to_loaded_bundle(asset_kind, name, container_path, raw_bytes, orig_filename="", tex_format="RGBA32", audio_mode="auto_adpcm", ppu=100.0):
    env, sf, ab_obj = _get_primary_sf_and_ab()
    next_pid = (max(sf.objects.keys()) + 1) if sf.objects else 2
    cab_name = sf.name

    def _clone(tpl_o, pid):
        cl = copy.copy(tpl_o)
        cl.path_id = pid
        sf.objects[pid] = cl
        return cl

    added_pids = []
    if asset_kind == "Texture2D":
        tpl_tex = next((o for o in sf.objects.values() if o.type.name == "Texture2D"), None)
        tpl_spr = next((o for o in sf.objects.values() if o.type.name == "Sprite"), None)
        if tpl_tex is None:
            raise ValueError("Is bundle mein koi Texture2D template nahi hai — naya texture bundle banane ke liye '+ Create New Bundle' tab use karein.")
        img = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
        w, h = img.size
        tpid = next_pid
        next_pid += 1
        tobj = _clone(tpl_tex, tpid)
        final_fmt = apply_texture_smart(tobj, img, tex_fmt=tex_format, new_name=name)
        STATE["img_cache"][str(tpid)] = img
        STATE["tex_size_override"][str(tpid)] = (w, h, final_fmt)
        added_pids.append(tpid)
        if tpl_spr is not None:
            spid = next_pid
            next_pid += 1
            sobj = _clone(tpl_spr, spid)
            stree = copy.deepcopy(tpl_spr.read_typetree())
            apply_sprite_meta(stree, name, w, h, tpid, ppu=ppu)
            sobj.save_typetree(stree)
            added_pids.append(spid)
    elif asset_kind == "TextAsset":
        tpl_txt = next((o for o in sf.objects.values() if o.type.name == "TextAsset"), None)
        if tpl_txt is None:
            raise ValueError("Is bundle mein koi TextAsset template nahi hai — '+ Create New Bundle' tab use karein.")
        tpid = next_pid
        tobj = _clone(tpl_txt, tpid)
        ttree = copy.deepcopy(tpl_txt.read_typetree())
        ttree["m_Name"] = name
        ttree["m_Script"] = raw_bytes.decode("utf-8", "surrogateescape")
        tobj.save_typetree(ttree)
        added_pids.append(tpid)
    elif asset_kind == "AudioClip":
        tpl_aud = next((o for o in sf.objects.values() if o.type.name == "AudioClip"), None)
        if tpl_aud is None:
            raise ValueError("Is bundle mein koi AudioClip template nahi hai — '+ Create New Bundle' tab use karein.")
        fsb_bytes, ameta = convert_audio_to_fsb5(raw_bytes, orig_filename or f"{name}.ogg", audio_mode=audio_mode)
        apid = next_pid
        aobj = _clone(tpl_aud, apid)
        atree = copy.deepcopy(tpl_aud.read_typetree())
        res_name = f"{cab_name}.resource"
        res_file = env.file.files.get(res_name)
        if res_file is None:
            ex_src = (atree.get("m_Resource") or {}).get("m_Source", "")
            if ex_src:
                cand_name = os.path.basename(ex_src)
                if cand_name in env.file.files:
                    res_name = cand_name
                    res_file = env.file.files[res_name]
        if res_file is None:
            rbuf = bytearray()
            off = append_aligned_resource(rbuf, fsb_bytes, 32)
            env.file.files[res_name] = RawStreamFile(bytes(rbuf))
        else:
            rbuf = bytearray(bytes(res_file.bytes) if hasattr(res_file, "bytes") else b"")
            off = append_aligned_resource(rbuf, fsb_bytes, 32)
            res_file.bytes = bytes(rbuf)
        apply_audioclip_typetree(atree, name, ameta, res_name.replace(".resource", ""), off, len(fsb_bytes))
        atree["m_Resource"]["m_Source"] = f"archive:/{cab_name}/{res_name}"
        aobj.save_typetree(atree)
        added_pids.append(apid)
    else:
        raise ValueError(f"Unsupported asset kind: {asset_kind}")

    if ab_obj is not None and added_pids:
        ab_tree = ab_obj.read_typetree()
        preload = ab_tree.get("m_PreloadTable", [])
        container = ab_tree.get("m_Container", [])
        idx = len(preload)
        for p in added_pids:
            preload.append({"m_FileID": 0, "m_PathID": p})
            container.append([container_path, {"preloadIndex": idx, "preloadSize": len(added_pids), "asset": {"m_FileID": 0, "m_PathID": p}}])
        ab_tree["m_PreloadTable"] = preload
        ab_tree["m_Container"] = container
        ab_obj.save_typetree(ab_tree)

    return added_pids, _refresh_items_snapshot()


def batch_replace_from_folder(folder_path, tex_format="RGBA32", audio_mode="auto_adpcm", font_autoscale=True):
    env, sf, _ = _get_primary_sf_and_ab()
    folder_path = (folder_path or "").strip().rstrip("/\\")
    if not os.path.isdir(folder_path):
        raise FileNotFoundError(f"Folder nahi mila: {folder_path}")

    by_type_name = {}
    for pid, obj in STATE["obj_map"].items():
        tname = obj.type.name
        if tname not in ("Texture2D", "TextAsset", "AudioClip", "Font"):
            continue
        try:
            tr = obj.read_typetree()
            nm = (tr.get("m_Name") or "").strip().lower()
            if nm:
                by_type_name.setdefault((tname, nm), []).append((pid, obj))
        except Exception:
            pass

    stats = {"textures": 0, "texts": 0, "audio": 0, "fonts": 0, "unmatched": 0, "replaced_names": []}
    for root, dirs, files in os.walk(folder_path):
        dirs.sort()
        files.sort()
        for fn in files:
            low = fn.lower()
            fp = os.path.join(root, fn)
            stem = os.path.splitext(fn)[0].strip().lower()
            if low.endswith((".png", ".jpg", ".jpeg")):
                targets = by_type_name.get(("Texture2D", stem))
                if not targets:
                    stats["unmatched"] += 1
                    continue
                img = Image.open(fp).convert("RGBA")
                for pid, obj in targets:
                    with UNITY_LOCK:
                        final_fmt = apply_texture_smart(obj, img, tex_fmt=tex_format)
                        STATE["img_cache"][pid] = img
                        STATE["tex_size_override"][pid] = (img.size[0], img.size[1], final_fmt)
                    stats["textures"] += 1
                    stats["replaced_names"].append(f"Tex:{fn}")
            elif low.endswith((".ogg", ".wav", ".mp3", ".fsb")):
                targets = by_type_name.get(("AudioClip", stem))
                if not targets:
                    stats["unmatched"] += 1
                    continue
                raw_a = open(fp, "rb").read()
                fsb_bytes, ameta = convert_audio_to_fsb5(raw_a, fn, audio_mode=audio_mode)
                for pid, obj in targets:
                    tree = obj.read_typetree()
                    res_info = tree.get("m_Resource")
                    if isinstance(res_info, dict) and res_info.get("m_Source"):
                        src_name = os.path.basename(res_info["m_Source"])
                        res_file = env.file.files.get(src_name)
                        if res_file is not None:
                            rbuf = bytearray(bytes(res_file.bytes) if hasattr(res_file, "bytes") else b"")
                            new_off = append_aligned_resource(rbuf, fsb_bytes, 32)
                            res_file.bytes = bytes(rbuf)
                            apply_audioclip_typetree(tree, tree.get("m_Name", stem), ameta, src_name.replace(".resource", ""), new_off, len(fsb_bytes))
                            tree["m_Resource"]["m_Source"] = res_info["m_Source"]
                            obj.save_typetree(tree)
                            stats["audio"] += 1
                            stats["replaced_names"].append(f"Aud:{fn}")
            elif low.endswith((".ttf", ".otf")):
                targets = by_type_name.get(("Font", stem))
                if not targets:
                    stats["unmatched"] += 1
                    continue
                raw_f = open(fp, "rb").read()
                if font_autoscale:
                    raw_f, _ = autoscale_ttf_bytes(raw_f, user_mult=1.0)
                for pid, obj in targets:
                    tr = obj.read_typetree()
                    tr["m_FontData"] = list(raw_f)
                    obj.save_typetree(tr)
                    stats["fonts"] += 1
                    stats["replaced_names"].append(f"Font:{fn}")
            elif not low.endswith((".plist", ".bak", ".apk", ".zip", ".py")):
                targets = by_type_name.get(("TextAsset", stem))
                if not targets:
                    stats["unmatched"] += 1
                    continue
                raw_t = open(fp, "rb").read()
                for pid, obj in targets:
                    tr = obj.read_typetree()
                    tr["m_Script"] = raw_t.decode("utf-8", "surrogateescape")
                    obj.save_typetree(tr)
                    stats["texts"] += 1
                    stats["replaced_names"].append(f"Txt:{fn}")
    return stats


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta id="vpMeta" name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<script>
(function(){
  var m = localStorage.getItem('sf2_view_mode') || 'desktop';
  if (m === 'desktop') {
    document.getElementById('vpMeta').setAttribute('content', 'width=1024, maximum-scale=1.0, user-scalable=no');
    document.documentElement.classList.add('desktop-mode');
  }
})();
</script>
<title>SF2 Asset Bundle Studio Pro v4.0 — by Roshan X</title>
<style>
  :root {
    --bg: #090d16; --surface: #111827; --surface-2: #161f33; --border: #243047;
    --text: #f1f5f9; --muted: #94a3b8; --accent: #38bdf8; --primary: #6366f1;
    --success: #10b981; --purple: #a855f7; --warn: #f59e0b; --danger: #ef4444;
  }
  * { box-sizing: border-box; font-family: 'Inter', system-ui, -apple-system, sans-serif; }
  body { margin: 0; background: var(--bg); color: var(--text); min-height: 100vh; display: flex; flex-direction: column; }

  header {
    background: linear-gradient(180deg, #131c2e 0%, #0f1625 100%);
    padding: 7px 12px; border-bottom: 1px solid var(--border);
    display: flex; gap: 8px; flex-wrap: wrap; align-items: center; justify-content: space-between;
    position: sticky; top: 0; z-index: 20;
  }
  header .btn { padding: 5px 9px; font-size: 11.5px; border-radius: 7px; }
  .brand { display: flex; align-items: center; gap: 10px; }
  .logo-dot {
    width: 32px; height: 32px; border-radius: 9px;
    background: linear-gradient(135deg, var(--primary), var(--accent));
    display: flex; align-items: center; justify-content: center;
    font-weight: 800; font-size: 13px; color: #fff;
    box-shadow: 0 4px 14px rgba(99, 102, 241, 0.35);
  }
  .brand h1 { font-size: 15.5px; margin: 0; letter-spacing: 0.2px; color: #fff; }
  .badge {
    font-size: 10px; font-weight: 700; padding: 3px 7px; border-radius: 999px;
    background: rgba(56, 189, 248, 0.14); color: var(--accent); border: 1px solid rgba(56, 189, 248, 0.28);
  }
  .hdr-actions { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }

  .btn {
    background: var(--success); color: #fff; border: none; padding: 7px 12px; border-radius: 8px;
    font-size: 12px; cursor: pointer; font-weight: 600; text-decoration: none;
    display: inline-flex; align-items: center; justify-content: center; gap: 5px;
    transition: opacity 0.15s, transform 0.1s;
  }
  .btn:active { transform: scale(0.97); }
  .btn.sec { background: var(--surface-2); border: 1px solid var(--border); color: #cbd5e1; }
  .btn.blue { background: var(--primary); }
  .btn.purple { background: var(--purple); }
  .btn.warn { background: var(--warn); color: #090d16; }
  .btn.danger { background: rgba(239, 68, 68, 0.16); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.45); }
  .btn.danger:hover { background: var(--danger); color: #fff; }
  .btn:disabled { opacity: 0.38; cursor: not-allowed; }

  .bar {
    padding: 9px 14px; display: flex; gap: 8px; flex-wrap: wrap;
    background: var(--surface); border-bottom: 1px solid var(--border); align-items: center;
  }
  input, select {
    background: #0b1220; color: var(--text); border: 1px solid var(--border);
    padding: 7px 10px; border-radius: 8px; font-size: 12.5px; outline: none;
  }
  input:focus, select:focus { border-color: var(--accent); }

  #status {
    font-size: 12px; color: #34d399; padding: 7px 14px;
    background: #0c1424; border-bottom: 1px solid var(--border);
    display: flex; align-items: center; gap: 8px;
  }

  .tabs {
    display: flex; background: var(--surface); border-bottom: 1px solid var(--border);
    padding: 0 10px; gap: 6px; overflow-x: auto; align-items: center;
  }
  .tab {
    padding: 10px 14px; cursor: pointer; font-size: 12.8px; font-weight: 600;
    color: var(--muted); border-bottom: 2px solid transparent; white-space: nowrap;
  }
  .tab.active { color: var(--accent); border-bottom-color: var(--accent); }
  .tab.mdl-tab { color: #fbbf24; }
  .tab.mdl-tab.active { color: #fde68a; border-bottom-color: #f59e0b; }

  .view { display: none; }
  .view.active { display: block; }

  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(156px, 1fr)); gap: 11px; padding: 14px; }
  .card {
    background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
    padding: 10px; display: flex; flex-direction: column; justify-content: space-between;
  }
  .thumb {
    height: 114px; background: #070b13; border-radius: 8px;
    display: flex; align-items: center; justify-content: center; overflow: hidden; margin-bottom: 8px;
    border: 1px solid #1b2538;
  }
  .thumb img { max-width: 100%; max-height: 100%; object-fit: contain; }
  .cname { font-size: 12px; font-weight: 600; word-break: break-all; margin-bottom: 3px; }
  .cmeta { font-size: 11px; color: var(--muted); margin-bottom: 8px; }

  .split { display: grid; grid-template-columns: 1fr; height: calc(100vh - 185px); }
  @media(min-width: 768px) { .split { grid-template-columns: 1.1fr 1fr; } }
  .list { overflow-y: auto; border-right: 1px solid var(--border); }
  .item {
    padding: 10px 14px; border-bottom: 1px solid #141c2e; cursor: pointer;
    display: flex; justify-content: space-between; align-items: center; gap: 8px;
  }
  .item:hover { background: var(--surface-2); }
  .tag {
    font-size: 10.5px; font-weight: 600; padding: 3px 7px; border-radius: 6px;
    background: rgba(99, 102, 241, 0.16); color: #a5b4fc; flex-shrink: 0;
  }
  .panel { padding: 14px; overflow-y: auto; }

  .box {
    max-width: 840px; margin: 14px auto; padding: 14px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
  }
  .sec-card {
    background: #0d1424; border: 1px solid var(--border); border-radius: 10px;
    padding: 12px; margin-top: 13px;
  }
  .sec-title {
    margin: 0 0 8px 0; font-size: 13.5px; color: var(--accent);
    display: flex; align-items: center; justify-content: space-between;
  }
  .row { display: flex; gap: 8px; margin-bottom: 9px; flex-wrap: wrap; align-items: center; }
  .lbl { font-size: 12px; width: 136px; color: var(--muted); font-weight: 500; }
  .entry-row {
    display: flex; gap: 8px; align-items: center; background: var(--surface);
    border: 1px solid var(--border); padding: 8px; border-radius: 8px; margin-bottom: 8px;
  }
  .entry-row img { width: 44px; height: 44px; object-fit: contain; background: #000; border-radius: 6px; flex-shrink: 0; }
  pre {
    font-size: 11px; white-space: pre-wrap; word-break: break-all; color: var(--muted);
    background: #070b13; padding: 10px; border-radius: 8px; border: 1px solid #1b2538;
  }
  #mdlFrameWrap {
    width: 100%; height: calc(100vh - 150px); min-height: 540px;
    background: #070a12; position: relative;
  }
  #mdlFrame { width: 100%; height: 100%; border: none; display: block; }
  #shutdownOverlay {
    display: none; position: fixed; inset: 0; background: rgba(9, 13, 22, 0.94);
    z-index: 999; align-items: center; justify-content: center; text-align: center; padding: 24px;
  }
  .shutdown-box {
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 24px; max-width: 380px; width: 100%;
  }
  html.desktop-mode body { min-width: 1024px; }
  html.desktop-mode header { flex-wrap: nowrap; padding: 10px 18px; }
  html.desktop-mode .tabs { overflow-x: visible; padding: 0 16px; }
  html.desktop-mode .box { max-width: 980px; padding: 16px 18px; }
  html.desktop-mode .split { grid-template-columns: 1.05fr 1fr; height: calc(100vh - 165px); }
  html.desktop-mode .grid { grid-template-columns: repeat(auto-fill, minmax(168px, 1fr)); }
  html.desktop-mode #mdlFrameWrap { height: calc(100vh - 128px); min-height: 620px; }
</style>
</head>
<body>

<div id="shutdownOverlay">
  <div class="shutdown-box">
    <div style="font-size:28px; margin-bottom:8px;">&#9211;</div>
    <h2 style="margin:0 0 8px 0; font-size:18px; color:#f8fafc;">Server Band Ho Gaya</h2>
    <p style="margin:0; font-size:13px; color:#94a3b8; line-height:1.5;">
      SF2 All-in-One Studio cleanly close ho gaya hai. Ab aap is tab ko band kar sakte hain.
    </p>
  </div>
</div>

<header>
  <div class="brand">
    <div class="logo-dot" style="background:linear-gradient(135deg,#0284c7,#06b6d4); box-shadow:0 4px 14px rgba(6,182,212,0.35);">UAB</div>
    <div>
      <h1>SF2 Bundle Studio <span style="color:#38bdf8; font-size:12px;">v5.1 Pro</span></h1>
      <div style="font-size:10.5px; color:#94a3b8; margin-top:1px;">by <strong style="color:#38bdf8;">Roshan X</strong> <span style="opacity:0.75;">• Universal TexDec • FSB5 Vorbis &amp; SOUNDS_JUNE</span></div>
    </div>
    <button class="badge" id="libStatusPill" style="cursor:pointer;" onclick="switchTab('libs', document.getElementById('tabBtn-libs'))">Libs: Checking...</button>
  </div>
  <div class="hdr-actions">
    <label style="display:inline-flex; align-items:center; gap:4px; font-size:11px; color:#94a3b8; background:#0f172a; border:1px solid #243047; padding:5px 8px; border-radius:7px;" title="Overwrite se pehle original bundle ka .bak backup banaye">
      <input type="checkbox" id="autoBakChk" checked style="margin:0;"> Auto .bak
    </label>
    <button class="btn warn" id="viewModeBtn" onclick="toggleViewMode()" title="Switch between PC Desktop View and Mobile View">PC View</button>
    <label class="btn sec">Open Bundle<input type="file" id="filePicker" hidden></label>
    <button class="btn blue" id="extractAllBtn" disabled onclick="extractAllBundle()">Extract All</button>
    <button class="btn purple" id="saveSdBtn" disabled onclick="saveToSdcard()">Save Bundle</button>
    <button class="btn" id="exportBtn" disabled onclick="exportBundle()">Download</button>
  </div>
</header>

<div class="bar" id="bundlePathBar">
  <select id="bundleQuickList" onchange="onQuickSelectBundle(this.value)" style="min-width:170px;">
    <option value="">SF2 Folder...</option>
  </select>
  <input type="text" id="directPath" value="" style="flex:1; min-width:180px;" placeholder="/sdcard/SF2/bundle_name">
  <button class="btn blue" onclick="loadFromPath()">Load Path</button>
  <button class="btn sec" onclick="refreshBundleList()" title="Refresh folder list">&#8635;</button>
</div>
<div id="status">Ready v5.1 Pro — Universal Texture Decoder (RGB/RGBA/RGB565/ETC1/ETC2/ASTC/DXT) + FSB5 Vorbis &amp; SOUNDS_JUNE Audio!</div>
<div id="missingLibBanner" style="display:none; padding:8px 14px; background:#1e1b11; border-bottom:1px solid #f59e0b; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; font-size:12px;">
  <span id="missingLibText" style="color:#fde68a;">Termux mein optional libraries/helper check kar sakte hain.</span>
  <div style="display:flex; gap:6px; flex-wrap:wrap;">
    <button class="btn warn" onclick="triggerOneClickTermuxInstall()">&#9889; Auto-Install Missing (1-Click)</button>
    <button class="btn sec" onclick="dismissMissingLibBanner()">Skip</button>
  </div>
</div>

<div class="tabs">
  <div class="tab active" id="tabBtn-gallery" onclick="switchTab('gallery', this)">Textures Gallery</div>
  <div class="tab" id="tabBtn-all" onclick="switchTab('all', this)">All Assets</div>
  <div class="tab" id="tabBtn-create" onclick="switchTab('create', this)">+ Create New Bundle</div>
  <div class="tab" id="tabBtn-libs" onclick="switchTab('libs', this); refreshHybridLibsAndBackups();">&#9881; Libraries &amp; Backups</div>
</div>

<div id="tab-gallery" class="view active">
  <div class="bar">
    <input type="text" id="texSearch" placeholder="Texture name search..." oninput="renderGallery()" style="flex:1;">
  </div>
  <div class="grid" id="texGrid"></div>
</div>

<div id="tab-all" class="view">
  <div class="bar">
    <input type="text" id="allSearch" placeholder="Search asset name or PathID..." oninput="renderAll()" style="flex:1;">
    <select id="typeFilter" onchange="renderAll()">
      <option value="ALL">All Types</option>
      <option value="Texture2D">Texture2D</option>
      <option value="Sprite">Sprite</option>
      <option value="Font">Font (.ttf/.otf)</option>
      <option value="TextAsset">TextAsset (XML / Model)</option>
      <option value="AudioClip">AudioClip</option>
      <option value="AssetBundle">AssetBundle</option>
    </select>
    <button class="btn" onclick="toggleQuickPanel('addAssetBox')">+ Add Asset</button>
    <button class="btn warn" onclick="toggleQuickPanel('batchRepBox')">Batch Replace</button>
    <button class="btn purple" onclick="toggleQuickPanel('mdlXmlBox'); refreshMdlXmlList();">Quick MDL XML</button>
  </div>
  <div id="addAssetBox" style="display:none; padding:10px 14px; background:#0d1424; border-bottom:1px solid #243047;">
    <div style="font-size:12px; font-weight:700; color:#34d399; margin-bottom:6px;">+ Add New Asset Directly Into Loaded Bundle</div>
    <div class="row" style="margin-bottom:0;">
      <select id="addKindSel" onchange="syncAddAssetPrefix()">
        <option value="Texture2D">Texture2D + Sprite (PNG)</option>
        <option value="TextAsset">TextAsset (XML / MDL)</option>
        <option value="AudioClip">AudioClip (.ogg / .wav / .mp3)</option>
      </select>
      <input type="text" id="addNameInp" placeholder="Asset Name" style="width:140px;">
      <input type="text" id="addPathInp" value="UI/Skills/" placeholder="Container Path (e.g. UI/Skills/my_icon)" style="flex:1; min-width:160px;">
      <select id="addFmtSel">
        <option value="RGBA32">RGBA32 / Auto</option>
        <option value="ASTC_4x4">ASTC 4x4</option>
        <option value="ASTC_6x6">ASTC 6x6</option>
      </select>
      <label class="btn blue">Pick File &amp; Add<input type="file" id="addAssetFile" hidden onchange="doAddAssetToBundle(event)"></label>
    </div>
  </div>
  <div id="batchRepBox" style="display:none; padding:10px 14px; background:#0d1424; border-bottom:1px solid #243047;">
    <div style="font-size:12px; font-weight:700; color:#fbbf24; margin-bottom:6px;">Batch Replace Matching Files from Folder (Filename Match — Zero Manual Clicks)</div>
    <div class="row" style="margin-bottom:0;">
      <input type="text" id="batchFolderInp" value="/sdcard/SF2/replace_pack" placeholder="/sdcard/SF2/my_icons_or_sounds" style="flex:1; min-width:190px;">
      <select id="batchTexFmt">
        <option value="RGBA32">Tex: RGBA32</option>
        <option value="ASTC_4x4" selected>Tex: ASTC 4x4</option>
        <option value="ASTC_6x6">Tex: ASTC 6x6</option>
      </select>
      <select id="batchAudMode">
        <option value="auto_adpcm" selected>Aud: Vorbis/ADPCM</option>
        <option value="force_adpcm_mono">Aud: ADPCM Mono</option>
        <option value="force_pcm_mono">Aud: PCM16 Mono</option>
      </select>
      <button class="btn warn" onclick="runBatchReplace()">Run Batch Replace</button>
    </div>
  </div>
  <div id="mdlXmlBox" style="display:none; padding:10px 14px; background:#120f24; border-bottom:1px solid #4c1d95;">
    <div style="font-size:12px; font-weight:700; color:#d8b4fe; margin-bottom:6px;">Quick Inject / Replace Custom Armor XML (from SF2 MDL Studio Pro -> /sdcard/SF2/)</div>
    <div class="row" style="margin-bottom:0;">
      <select id="mdlXmlSel" style="flex:1.5; min-width:170px;"><option value="">Loading /sdcard/SF2/*.xml...</option></select>
      <input type="text" id="mdlXmlNameInp" placeholder="Asset Name (auto)" style="width:140px;">
      <input type="text" id="mdlXmlPathInp" value="gamedata/models/" placeholder="gamedata/models/..." style="flex:1; min-width:140px;">
      <button class="btn purple" onclick="injectSelectedMdlXml()">Inject / Replace XML</button>
      <button class="btn sec" onclick="refreshMdlXmlList()">&#8635;</button>
    </div>
  </div>
  <div class="split">
    <div class="list" id="allList"></div>
    <div class="panel" id="detailPanel"><p style="color:#94a3b8;">Kisi bhi asset par click karke Rename, Replace, ya XML ko seedha 3D Model Editor mein kholein.</p></div>
  </div>
</div>

<div id="tab-create" class="view">
  <div class="box">
    <h3 style="margin:0 0 6px 0; font-size:16px;">Create New Unity AssetBundle (V3 Pro)</h3>
    <p style="font-size:12px; color:#94a3b8; margin:0 0 12px 0;">Direct FSB5 Vorbis (.ogg 1:1 compact size!), ASTC 4x4/6x6 textures, Atlases, XML/Models &amp; Fonts ek saath fast LZ4 mein pack karein.</p>

    <div class="row">
      <span class="lbl">Base Template:</span>
      <input type="text" id="tplPath" value="(Built-in Embedded Template)" placeholder="Khali chhodein ya custom template path dalein" style="flex:1;">
    </div>
    <div class="row">
      <span class="lbl">New Bundle Name:</span>
      <input type="text" id="newBundleName" value="music" style="flex:1;">
      <select id="newTexFmt" title="Texture Compression">
        <option value="ASTC_4x4" selected>ASTC 4x4 (Compact &amp; Smooth)</option>
        <option value="ASTC_6x6">ASTC 6x6 (Ultra Small)</option>
        <option value="RGBA32">RGBA32 (Uncompressed HD)</option>
      </select>
    </div>
    <div class="row">
      <span class="lbl" style="color:#fbbf24;">Audio Packing Mode:</span>
      <select id="newAudioMode" style="flex:1;" title="Audio Compression">
        <option value="auto_adpcm" selected>SF2 Official: FSB5 Vorbis (.ogg) -> IMA-ADPCM fallback (SOUNDS_JUNE)</option>
        <option value="auto_44k_stereo">SF2 Official: FSB5 Vorbis (.ogg) -> PCM16 44.1kHz fallback (SOUNDS)</option>
        <option value="force_adpcm_mono">Force SF2 IMA-ADPCM 44.1kHz Mono (Compact Voice/SFX)</option>
        <option value="force_pcm_mono">Force SF2 PCM16 44.1kHz Mono (Uncompressed SFX)</option>
      </select>
    </div>

    <div class="sec-card" style="border-color:#10b981;">
      <h4 class="sec-title"><span style="color:#34d399;">0A. Ultra-Fast Direct Folder Packer (Music, UI, Models — Zero Lag)</span></h4>
      <p style="font-size:11px; color:#94a3b8; margin:0 0 8px 0;"><code>music</code> folder dene par <code>gamedata/music/</code> auto-set hota hai. .ogg gaane direct FSB5 Vorbis mein pack honge (~23-26 MB for 45 tracks!).</p>
      <div class="row">
        <input type="text" id="quickFolderPath" value="/storage/emulated/0/Music/gamedata/music" style="flex:1.8; min-width:170px;" placeholder="/storage/emulated/0/Music/gamedata/music">
        <input type="text" id="quickCustomPrefix" value="" style="flex:1; min-width:120px;" placeholder="Auto Prefix (ya gamedata/music)">
      </div>
      <div class="row" style="margin-bottom:0;">
        <button class="btn" id="btnPackFolder" onclick="packFolderDirect()">Pack Folder Now</button>
      </div>
    </div>

    <div class="sec-card" style="border-color:#a855f7;">
      <h4 class="sec-title"><span style="color:#d8b4fe;">0B. MAJA_LOVE Font Auto-Scaler (.ttf / .otf)</span></h4>
      <div id="majaRefStatus" style="font-size:11px; color:#94a3b8; margin-bottom:8px;">Reference metrics loading...</div>
      <div class="row" style="margin-bottom:0;">
        <label class="btn sec">Recalibrate Ref TTF<input type="file" accept=".ttf,.otf" hidden onchange="calibrateMajaFont(event)"></label>
        <span style="font-size:11px; color:#94a3b8;">Scale:</span>
        <input type="number" id="standaloneFontMult" value="1.0" step="0.05" min="0.4" max="2.5" style="width:68px;">
        <label class="btn purple">Auto-Scale Any TTF<input type="file" accept=".ttf,.otf" hidden onchange="scaleStandaloneFont(event)"></label>
      </div>
    </div>

    <div class="sec-card">
      <h4 class="sec-title"><span>1. Standalone Images / Icons (PNG -> Texture2D + Sprite)</span></h4>
      <div class="row">
        <span class="lbl">Images Folder Path:</span>
        <input type="text" id="imgPrefix" value="UI/Skills" style="flex:1;" placeholder="e.g. UI/Skills or UI/Items">
      </div>
      <div class="row">
        <span class="lbl">Pixels To Units:</span>
        <select id="ppuVal">
          <option value="100.0" selected>100.0 (SF2 UI / PERKS Standard)</option>
          <option value="1.0">1.0 (Atlas / Legacy)</option>
        </select>
      </div>
      <div class="row">
        <label class="btn blue">Select PNG/JPG Images<input type="file" id="newImages" accept=".png,.jpg,.jpeg,*/*" multiple hidden onchange="onSelectNewImages()"></label>
        <span id="newImgCount" style="font-size:12px; color:#94a3b8;">0 images</span>
      </div>
      <div id="newImgEditor"></div>
    </div>

    <div class="sec-card">
      <h4 class="sec-title"><span>2. Magic Effect / Sprite Sheet Atlas (1 PNG -> Multi Sprites)</span></h4>
      <div class="row">
        <span class="lbl">Atlas Folder Path:</span>
        <input type="text" id="atlasPrefix" value="Textures/Effects/Magic" style="flex:1;" oninput="syncAtlasPath()">
        <select id="atlasPpu">
          <option value="1.0" selected>PPU 1.0 (Magic / Location)</option>
          <option value="100.0">PPU 100.0 (UI Atlas)</option>
        </select>
      </div>
      <div class="row">
        <label class="btn blue">Select Sheet PNG<input type="file" id="atlasPng" accept=".png,.jpg,.jpeg,*/*" hidden onchange="onSelectAtlasPng()"></label>
        <label class="btn sec">Import .plist<input type="file" id="atlasPlist" accept=".plist,.xml,*/*" hidden onchange="onImportPlist()"></label>
        <span id="atlasInfo" style="font-size:12px; color:#94a3b8;">No sheet selected</span>
      </div>
      <div class="row" id="atlasNameRow" style="display:none;">
        <span class="lbl">Atlas Name / Path:</span>
        <input type="text" id="atlasName" placeholder="PNG / Atlas Name" style="flex:1; min-width:120px;" oninput="onEditAtlasName(this.value)">
        <input type="text" id="atlasFullPath" placeholder="Full Container Path" style="flex:1.4; min-width:150px;" oninput="if(ATLAS_SHEET) ATLAS_SHEET.path=this.value.trim()">
      </div>
      <div class="row" id="atlasGridControls" style="display:none;">
        <span style="font-size:12px; color:#94a3b8;">Grid Slice:</span>
        <input type="number" id="gridCols" value="4" min="1" style="width:62px;">
        <span style="font-size:12px;">x</span>
        <input type="number" id="gridRows" value="4" min="1" style="width:62px;">
        <button class="btn sec" onclick="sliceAtlasGrid()">Auto Slice Grid</button>
        <button class="btn sec" onclick="addManualFrame()">+ Frame</button>
        <button class="btn" onclick="addAtlasToQueue()">+ Add Atlas to Queue</button>
        <button class="btn danger" onclick="clearAtlas()">Clear</button>
      </div>
      <div id="atlasPreviewWrap" style="display:none; margin-bottom:10px; background:#070b13; border:1px solid #1b2538; border-radius:8px; padding:8px; text-align:center;">
        <div style="font-size:11px; color:#94a3b8; margin-bottom:6px; display:flex; justify-content:space-between;">
          <span>Sheet Preview</span><span id="atlasPreviewMeta" style="color:#38bdf8;"></span>
        </div>
        <canvas id="atlasPreviewCanvas" style="max-width:100%; max-height:240px; border-radius:6px;"></canvas>
      </div>
      <div id="atlasFramesEditor" style="max-height:260px; overflow-y:auto;"></div>
    </div>

    <div class="sec-card">
      <h4 class="sec-title"><span>3. Audio Clips (.ogg / .wav / .mp3 / .fsb -> FSB5 Vorbis)</span></h4>
      <div class="row">
        <span class="lbl">Audio Folder Path:</span>
        <input type="text" id="audPrefix" value="gamedata/music" style="flex:1;">
        <select onchange="document.getElementById('audPrefix').value=this.value; syncEntryPaths();">
          <option value="gamedata/music" selected>Music</option>
          <option value="gamedata/sounds">Sounds</option>
        </select>
      </div>
      <div class="row">
        <label class="btn blue">Select Audio Files<input type="file" id="newAudios" accept="audio/*,.wav,.ogg,.mp3,.fsb" multiple hidden onchange="onSelectNewAudios()"></label>
        <span id="newAudCount" style="font-size:12px; color:#94a3b8;">0 audio files</span>
      </div>
      <div id="newAudEditor"></div>
    </div>

    <div class="sec-card">
      <h4 class="sec-title"><span>4. XML / .mdl / Binary Animations (TextAsset)</span></h4>
      <div class="row">
        <span class="lbl">Files Folder Path:</span>
        <input type="text" id="txtPrefix" value="gamedata/models" style="flex:1;">
        <select onchange="document.getElementById('txtPrefix').value=this.value; syncEntryPaths();">
          <option value="gamedata/models">Models (.mdl / .xml)</option>
          <option value="gamedata/animations/binary">Animations (binary)</option>
          <option value="gamedata/locations">Locations</option>
          <option value="gamedata/xml">XML</option>
        </select>
      </div>
      <div class="row">
        <label class="btn sec">Select XML / MDL / Anim Files<input type="file" id="newTexts" multiple hidden onchange="onSelectNewTexts()"></label>
        <span id="newTxtCount" style="font-size:12px; color:#94a3b8;">0 files</span>
      </div>
      <div id="newTxtEditor"></div>
    </div>

    <div class="sec-card" style="border-color:#06b6d4;">
      <h4 class="sec-title"><span style="color:#22d3ee;">4B. Animation Transformer (.bin &#8594; .bytes Auto-Converter)</span></h4>
      <p style="font-size:11px; color:#94a3b8; margin:0 0 8px 0;">
        <code>.bin</code> animation files ko automatically <code>.bytes</code> mein convert karein (Flip X/Y/Z, Scale, Reverse) aur seedha Bundle Queue mein add karein ya ZIP download karein!
      </p>
      <div class="row">
        <label class="btn blue">Select .bin / .bytes Files<input type="file" id="animTransFiles" accept=".bin,.bytes,*/*" multiple hidden onchange="onSelectAnimTransFiles()"></label>
        <span id="animTransCount" style="font-size:12px; color:#94a3b8;">0 animations</span>
      </div>
      <div class="row">
        <select id="animFlipAxis" title="Flip Axis">
          <option value="none" selected>No Flip</option>
          <option value="0">Flip X</option>
          <option value="1">Flip Y</option>
          <option value="2">Flip Z</option>
        </select>
        <span style="font-size:11.5px; color:#94a3b8;">Scale:</span>
        <input type="number" id="animScaleVal" value="1.0" step="0.1" style="width:68px;">
        <label style="display:inline-flex; align-items:center; gap:5px; font-size:12px; color:#e2e8f0; background:#0b1220; border:1px solid #243047; padding:5px 9px; border-radius:7px;">
          <input type="checkbox" id="animRevChk" style="margin:0;"> Reverse
        </label>
        <select id="animOutFmt" title="Output Extension">
          <option value=".bytes" selected>Force .bytes</option>
          <option value=".bin">Force .bin</option>
          <option value="keep">Keep Original</option>
        </select>
      </div>
      <div class="row" style="margin-bottom:0;">
        <button class="btn" onclick="transformAnimsToQueue()">+ Convert (.bytes) &amp; Add to Bundle</button>
        <button class="btn sec" onclick="transformAnimsDownloadZip()">&#11015; Process &amp; Download ZIP</button>
      </div>
    </div>

    <div class="sec-card" style="border-color:#38bdf8;">
      <h4 class="sec-title">
        <span>5. Bundle Queue (Staged Assets)</span>
        <button class="btn danger" style="padding:4px 8px; font-size:11px;" onclick="clearAllQueue()">Clear All</button>
      </h4>
      <div id="queueSummary" style="font-size:12px; color:#94a3b8; margin-bottom:8px;">Queue khali hai — assets add karein ya 3D Model Editor se "+ To Bundle" dabayein.</div>
      <div id="queueList" style="max-height:240px; overflow-y:auto;"></div>
    </div>

    <div class="row" style="margin-top:14px;">
      <button class="btn" id="btnBuildDl" onclick="buildNewBundle(false)">Build &amp; Download Bundle</button>
      <button class="btn purple" id="btnBuildSd" onclick="buildNewBundle(true)">Build &amp; Save to SF2 Folder</button>
    </div>
  </div>
</div>

<!-- v4.0 HYBRID LIBRARIES, TERMUX 1-CLICK INSTALLER & AUTO-BACKUP MANAGER -->
<div id="tab-libs" class="view">
  <div class="box">
    <div class="sec-card" style="border-color:#0ea5e9;">
      <h4 class="sec-title">
        <span style="color:#38bdf8;">1. Core Native Termux Engine (Direct ARM64 — Zero Overhead)</span>
        <button class="btn sec" style="padding:4px 8px; font-size:11px;" onclick="refreshHybridLibsAndBackups()">&#8635; Scan Now</button>
      </h4>
      <div id="apkLibsGrid" style="display:grid; grid-template-columns:repeat(auto-fill,minmax(220px,1fr)); gap:8px;"></div>
    </div>

    <div class="sec-card" style="border-color:#f59e0b;">
      <h4 class="sec-title">
        <span style="color:#fbbf24;">2. Pro Media & Texture Decoders (Native ARM64 C/C++)</span>
        <span id="termuxBridgeBadge" class="badge">Checking...</span>
      </h4>
      <p style="font-size:11.5px; color:#94a3b8; margin:0 0 8px 0;">
        Ye app seedha aapke Termux ke asli Native ARM64 Python engine par auto-run hota hai — maximum speed, zero RecursionError, full ASTC/ETC/RGB/PVRTC decoding &amp; instant audio packing!
      </p>
      <div id="termuxLibsGrid" style="display:grid; grid-template-columns:repeat(auto-fill,minmax(220px,1fr)); gap:8px; margin-bottom:10px;"></div>
      <div style="background:#070b13; border:1px solid #1e293b; border-radius:7px; padding:8px; margin-bottom:8px;">
        <div style="font-size:11px; color:#38bdf8; font-weight:700; margin-bottom:4px;">Auto-Installer Command (Sirf missing library hone par 1-Click Install chalega):</div>
        <code id="termuxCmdPreview" style="display:block; font-size:11px; color:#e2e8f0; word-break:break-all; user-select:all; line-height:1.45;">Loading command...</code>
      </div>
      <div class="row" style="margin-bottom:6px;">
        <button class="btn warn" id="btnTermuxInstallAll" onclick="triggerOneClickTermuxInstall()">&#9889; Auto-Install Missing Libraries (1-Click)</button>
        <button class="btn blue" onclick="copyAllInOneCmd()">&#128203; Copy Command</button>
        <button class="btn sec" onclick="refreshHybridLibsAndBackups(false)">&#8635; Re-Check All</button>
      </div>
      <pre id="termuxInstallLog" style="display:none; background:#070b13; color:#34d399; border:1px solid #1e293b; border-radius:7px; padding:8px; font-size:11px; max-height:160px; overflow-y:auto; white-space:pre-wrap; margin:6px 0 0 0;"></pre>
    </div>

    <div class="sec-card" style="border-color:#10b981;">
      <h4 class="sec-title">
        <span style="color:#34d399;">3. Auto Bundle &amp; Audio Backups (.bak Restore)</span>
        <button class="btn sec" style="padding:4px 8px; font-size:11px;" onclick="refreshHybridLibsAndBackups()">&#8635; Refresh</button>
      </h4>
      <p style="font-size:11.5px; color:#94a3b8; margin:0 0 8px 0;">
        Jab bhi aap kisi existing bundle (jaise <code>SOUNDS_JUNE</code>, <code>music</code>, <code>textures</code>) par Save karte hain, uska original backup <code>/sdcard/SF2/.backups/</code> mein safe ho jata hai.
      </p>
      <div id="backupsList" style="max-height:240px; overflow-y:auto;"></div>
    </div>
  </div>
</div>

<footer style="text-align:center; padding:10px 14px; font-size:11px; color:#64748b; border-top:1px solid #1e293b; margin-top:auto;">
  SF2 Asset Bundle Studio Pro v5.1 • Created by <strong style="color:#38bdf8;">Roshan X</strong> <span style="opacity:0.75;">| Universal TexDec + FSB5 Vorbis &amp; SOUNDS_JUNE + Hybrid Termux Bridge</span>
</footer>

<script>
let ITEMS = [];
let STATE_NAME = 'bundle.unity3d';
let NEW_IMGS = [];
let NEW_TXTS = [];
let NEW_AUDS = [];
let ATLAS_SHEET = null;
let ATLAS_QUEUE = [];
let MDL_LOADED = false;
let PENDING_MDL_MSG = null;

function setStatus(m) { document.getElementById('status').textContent = m; }

function switchTab(name, el) {
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  if (!el) el = document.getElementById('tabBtn-' + name);
  if (el) el.classList.add('active');
  document.getElementById('tab-' + name).classList.add('active');
  document.getElementById('bundlePathBar').style.display = (name === 'mdl') ? 'none' : 'flex';
  if (name === 'mdl' && !MDL_LOADED) {
    const fr = document.getElementById('mdlFrame');
    fr.onload = () => {
      MDL_LOADED = true;
      if (PENDING_MDL_MSG) {
        fr.contentWindow.postMessage(PENDING_MDL_MSG, '*');
        PENDING_MDL_MSG = null;
      }
    };
    fr.src = fr.dataset.src;
  }
}

window.addEventListener('message', (ev) => {
  const msg = ev.data || {};
  if (msg.type === 'SF2_ADD_MODEL_TO_BUNDLE' && msg.xml) {
    const cleanName = (msg.name || 'custom_model').replace(/\.xml$/i, '');
    const cpath = (msg.path || ('gamedata/models/' + cleanName)).trim();
    const bytes = new TextEncoder().encode(msg.xml);
    const b64 = arrayBufferToBase64(bytes.buffer);
    const exIdx = NEW_TXTS.findIndex(x => x.path === cpath || x.name === cleanName);
    const entry = { origName: cleanName + '.xml (from 3D Editor)', name: cleanName, path: cpath, b64 };
    if (exIdx >= 0) NEW_TXTS[exIdx] = entry;
    else NEW_TXTS.push(entry);
    renderNewEditors();
    renderQueue();
    switchTab('create', document.getElementById('tabBtn-create'));
    setStatus(`3D Model "${cleanName}" Bundle Queue mein add ho gaya (${cpath}) — ab Build dabayein!`);
  }
});

async function openAssetIn3DEditor(pid, name) {
  setStatus(`Opening "${name}" in 3D Model Editor...`);
  const res = await fetch('/api/raw?path_id=' + encodeURIComponent(pid));
  if (!res.ok) return setStatus('Asset XML read nahi ho paya.');
  const xmlText = await res.text();
  if (!xmlText.includes('<Scene') && !xmlText.includes('<Nodes')) {
    return setStatus('Ye TextAsset SF2 3D Model XML (<Scene>) nahi lag raha.');
  }
  const payload = { type: 'SF2_LOAD_MODEL_IN_MDL', name: name || 'BundleModel', xml: xmlText };
  switchTab('mdl', document.getElementById('tabBtn-mdl'));
  const fr = document.getElementById('mdlFrame');
  if (MDL_LOADED && fr.contentWindow) {
    fr.contentWindow.postMessage(payload, '*');
  } else {
    PENDING_MDL_MSG = payload;
  }
  setStatus(`Sent "${name}" to 3D Model Editor!`);
}

async function refreshBundleList() {
  try {
    const res = await fetch('/api/list_bundles');
    const data = await res.json();
    const sel = document.getElementById('bundleQuickList');
    const files = data.files || [];
    sel.innerHTML = '<option value="">SF2 Folder (' + files.length + ')</option>' +
      files.map(f => `<option value="${escapeAttr(f.path)}">${escapeHtml(f.name)} (${f.size})</option>`).join('');
  } catch (e) {}
}

function onQuickSelectBundle(val) {
  if (!val) return;
  document.getElementById('directPath').value = val;
  loadFromPath();
}

async function stopServer() {
  if (!confirm('SF2 All-in-One Studio server band karna hai?')) return;
  setStatus('Shutting down server...');
  try { await fetch('/api/shutdown', { method: 'POST' }); } catch (e) {}
  document.getElementById('shutdownOverlay').style.display = 'flex';
}

async function loadFromPath() {
  const p = document.getElementById('directPath').value.trim();
  if (!p) return;
  setStatus('Loading from ' + p + ' ...');
  const res = await fetch('/api/load_path?path=' + encodeURIComponent(p));
  const data = await res.json();
  if (data.error) return setStatus('Error: ' + data.error);
  onLoaded(data);
}

document.getElementById('filePicker').addEventListener('change', async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  setStatus('Uploading ' + f.name + ' ...');
  const buf = await f.arrayBuffer();
  const res = await fetch('/api/load_upload?name=' + encodeURIComponent(f.name), { method: 'POST', body: buf });
  const data = await res.json();
  if (data.error) return setStatus('Error: ' + data.error);
  onLoaded(data);
});

function onLoaded(data) {
  ITEMS = data.items || [];
  STATE_NAME = data.filename || 'bundle.unity3d';
  document.getElementById('exportBtn').disabled = false;
  document.getElementById('saveSdBtn').disabled = false;
  const exBtn = document.getElementById('extractAllBtn'); if (exBtn) exBtn.disabled = false;
  const texCount = ITEMS.filter(x => x.type === 'Texture2D').length;
  const audCount = ITEMS.filter(x => x.type === 'AudioClip').length;
  setStatus(`Loaded: ${STATE_NAME} | Objects: ${ITEMS.length} | Textures: ${texCount} | AudioClips: ${audCount}`);
  renderGallery();
  renderAll();
}

function renderGallery() {
  const q = document.getElementById('texSearch').value.toLowerCase();
  const texs = ITEMS.filter(x => x.type === 'Texture2D' && x.name.toLowerCase().includes(q));
  document.getElementById('texGrid').innerHTML = texs.map(t => `
    <div class="card">
      <div class="thumb"><img loading="lazy" src="/api/image?path_id=${encodeURIComponent(t.path_id)}&thumb=256&t=${t.ver || 1}"></div>
      <div class="cname">${escapeHtml(t.name || '(unnamed)')}</div>
      <div class="cmeta">ID: ${t.path_id}</div>
      <div style="display:flex; gap:4px;">
        <a class="btn sec" style="padding:5px 6px; font-size:11px; flex:1;" href="/api/image?path_id=${encodeURIComponent(t.path_id)}" download="${t.name || 'tex'}.png">PNG</a>
        <button class="btn blue" style="padding:5px 6px; font-size:11px; flex:1;" onclick="quickRename('${t.path_id}', '${escapeAttr(t.name)}')">Name</button>
        <label class="btn" style="padding:5px 6px; font-size:11px; flex:1;">Rep<input type="file" accept=".png,.jpg,.jpeg,*/*" hidden onchange="replaceAsset(event, '${t.path_id}')"></label>
      </div>
    </div>
  `).join('');
}

function renderAll() {
  const q = document.getElementById('allSearch').value.toLowerCase();
  const tf = document.getElementById('typeFilter').value;
  const list = ITEMS.filter(x => (tf === 'ALL' || x.type === tf) && (x.name.toLowerCase().includes(q) || x.path_id.includes(q)));
  document.getElementById('allList').innerHTML = list.slice(0, 600).map(x => `
    <div class="item" onclick="inspectObj('${x.path_id}')">
      <div style="min-width:0;">
        <div style="font-size:13px; font-weight:600; word-break:break-all;">${escapeHtml(x.name || '(unnamed)')}</div>
        <div style="font-size:11px; color:#94a3b8;">PathID: ${x.path_id}</div>
      </div>
      <span class="tag">${x.type}</span>
    </div>
  `).join('');
}

async function quickRename(pid, oldName) {
  const nn = prompt('Naya naam likhein:', oldName || '');
  if (nn === null || !nn.trim()) return;
  await doRename(pid, nn.trim(), true);
}

async function doRename(pid, newName, syncContainer) {
  setStatus('Renaming to ' + newName + ' ...');
  const res = await fetch('/api/rename?path_id=' + encodeURIComponent(pid), {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ new_name: newName, sync_container: syncContainer })
  });
  const data = await res.json();
  if (data.error) return setStatus('Rename Error: ' + data.error);
  const item = ITEMS.find(x => x.path_id === pid);
  if (item) item.name = newName;
  setStatus(data.status || 'Renamed!');
  renderGallery(); renderAll(); inspectObj(pid);
}

async function inspectObj(pid) {
  const res = await fetch('/api/inspect?path_id=' + encodeURIComponent(pid));
  const info = await res.json();
  let preview = info.has_image
    ? `<img src="/api/image?path_id=${encodeURIComponent(pid)}&t=${Date.now()}" style="max-width:100%; max-height:260px; background:#070b13; padding:6px; border-radius:8px; border:1px solid #1b2538;">`
    : `<pre>${escapeHtml(info.text || 'Binary / Metadata object')}</pre>`;

  let actions = `<div style="display:flex; gap:8px; flex-wrap:wrap; margin:8px 0;">`;
  if (info.type === 'Texture2D') {
    actions += `<a class="btn sec" href="/api/image?path_id=${encodeURIComponent(pid)}" download="${info.name || 'texture'}.png">Download PNG</a>`;
    actions += `<select id="repTexFmt" style="padding:6px 8px;font-size:12px;"><option value="RGBA32">RGBA32 (HD)</option><option value="ASTC_4x4">ASTC 4x4</option><option value="ASTC_6x6">ASTC 6x6</option></select>`;
    actions += `<label class="btn">Replace Texture<input type="file" accept=".png,.jpg,.jpeg,*/*" hidden onchange="replaceAsset(event, '${pid}')"></label>`;
    actions += `<label class="btn purple">Import .plist<input type="file" accept=".plist,.xml,*/*" hidden onchange="applyPlistToTexture(event, '${pid}')"></label>`;
    actions += `<a class="btn sec" href="/api/export_plist?path_id=${encodeURIComponent(pid)}" download="${info.name || 'texture'}.plist">Export .plist</a>`;
  } else if (info.type === 'Sprite') {
    actions += `<a class="btn sec" href="/api/image?path_id=${encodeURIComponent(pid)}" download="${info.name || 'sprite'}.png">Download Sprite PNG</a>`;
  } else if (info.type === 'Font') {
    actions += `<a class="btn sec" href="/api/raw?path_id=${encodeURIComponent(pid)}" download="${info.name || 'font'}.ttf">Download Font</a>`;
    actions += `<label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;color:#d8b4fe;background:#161f33;padding:6px 9px;border-radius:8px;border:1px solid #a855f7;"><input type="checkbox" id="fontAutoScale" checked> Auto-Scale</label>`;
    actions += `<input type="number" id="fontScaleMult" value="1.0" step="0.05" min="0.4" max="2.5" style="width:64px;padding:6px;">`;
    actions += `<label class="btn">Replace Font<input type="file" accept=".ttf,.otf" hidden onchange="replaceAsset(event, '${pid}')"></label>`;
  } else if (info.type === 'TextAsset') {
    const dlExt = (info.meta && info.meta.is_text) ? '.xml' : '.bytes';
    actions += `<a class="btn sec" href="/api/raw?path_id=${encodeURIComponent(pid)}" download="${info.name || 'asset'}${dlExt}">Download ${dlExt}</a>`;
    actions += `<label class="btn">Replace File<input type="file" hidden onchange="replaceAsset(event, '${pid}')"></label>`;
  } else if (info.type === 'AudioClip') {
    actions += `<a class="btn sec" href="/api/raw?path_id=${encodeURIComponent(pid)}" download="${info.name || 'audio'}.fsb">Download FSB5</a>`;
    actions += `<select id="repAudioMode" style="padding:6px 8px;font-size:12px;"><option value="auto_adpcm">SF2 Vorbis / IMA-ADPCM</option><option value="force_adpcm_mono">Force IMA-ADPCM Mono</option><option value="force_pcm_mono">Force PCM16 Mono</option></select>`;
    actions += `<label class="btn">Replace Audio<input type="file" accept="audio/*,.ogg,.wav,.mp3,.fsb" hidden onchange="replaceAsset(event, '${pid}')"></label>`;
  }
  if (info.type !== 'AssetBundle') {
    actions += `<button class="btn danger" onclick="deleteLoadedAsset('${pid}', '${escapeAttr(info.name || info.type)}')">Delete Asset</button>`;
  }
  actions += `</div>`;

  let extraBox = '';
  if (info.type === 'Texture2D' && info.meta) {
    const cw = info.meta.m_Width || 256, ch = info.meta.m_Height || 256;
    extraBox = `
      <div style="background:#0d1424; border:1px solid #38bdf8; padding:10px; border-radius:8px; margin:10px 0;">
        <div style="font-size:12px; font-weight:700; color:#38bdf8; margin-bottom:7px;">Quick Image Edit (In-Place — Bina Dusre App Ke)</div>
        <div class="row">
          <button class="btn sec" style="padding:5px 8px;font-size:11px;" onclick="quickEditImage('${pid}', 'flip_h')">Flip H</button>
          <button class="btn sec" style="padding:5px 8px;font-size:11px;" onclick="quickEditImage('${pid}', 'flip_v')">Flip V</button>
          <button class="btn sec" style="padding:5px 8px;font-size:11px;" onclick="quickEditImage('${pid}', 'rot90')">Rotate 90°</button>
          <span style="font-size:11px;color:#94a3b8;">Resize:</span>
          <input type="number" id="imgResW" value="${cw}" style="width:64px;padding:4px 6px;font-size:11.5px;">
          <span style="font-size:11px;">x</span>
          <input type="number" id="imgResH" value="${ch}" style="width:64px;padding:4px 6px;font-size:11.5px;">
          <button class="btn blue" style="padding:5px 8px;font-size:11px;" onclick="quickEditImage('${pid}', 'resize')">Apply</button>
        </div>
        <div class="row" style="margin-bottom:0;">
          <span style="font-size:11px;color:#94a3b8;">Tint:</span>
          <input type="color" id="imgTintCol" value="#fbbf24" style="width:36px;height:28px;padding:2px;">
          <input type="range" id="imgTintStr" min="10" max="90" value="40" style="width:85px;" oninput="document.getElementById('vTintStr').textContent=this.value+'%'">
          <span id="vTintStr" style="font-size:11px;color:#38bdf8;width:30px;">40%</span>
          <button class="btn warn" style="padding:4px 7px;font-size:11px;" onclick="document.getElementById('imgTintCol').value='#fbbf24';quickEditImage('${pid}','tint')">Gold</button>
          <button class="btn danger" style="padding:4px 7px;font-size:11px;" onclick="document.getElementById('imgTintCol').value='#ef4444';quickEditImage('${pid}','tint')">Crimson</button>
          <button class="btn blue" style="padding:4px 7px;font-size:11px;" onclick="document.getElementById('imgTintCol').value='#38bdf8';quickEditImage('${pid}','tint')">Cyber</button>
          <button class="btn purple" style="padding:4px 7px;font-size:11px;" onclick="quickEditImage('${pid}','tint')">Apply Tint</button>
        </div>
      </div>`;
  } else if (info.type === 'AudioClip' && info.meta && info.meta.audio_summary) {
    const a = info.meta.audio_summary;
    extraBox = `
      <div style="background:#0d1424; border:1px solid #f59e0b; padding:10px; border-radius:8px; margin:10px 0;">
        <div style="font-size:12px; font-weight:700; color:#fbbf24; margin-bottom:6px;">&#9654; Audio Player &amp; Inspector</div>
        <audio controls preload="none" src="/api/play_audio?path_id=${encodeURIComponent(pid)}&t=${Date.now()}" style="width:100%; height:36px; margin-bottom:8px; border-radius:6px;"></audio>
        <div style="display:flex; gap:10px; flex-wrap:wrap; font-size:12px; color:#e2e8f0;">
          <span>Codec: <b style="color:#34d399;">${escapeHtml(a.codec)}</b></span>
          <span>Duration: <b>${a.duration_sec}s</b></span>
          <span>Rate: <b>${a.frequency_hz} Hz</b></span>
          <span>Ch: <b>${a.channels}</b></span>
          <span>Size: <b>${a.size_kb} KB</b></span>
          <span>Load: <b>${escapeHtml(a.load_type)}</b></span>
        </div>
      </div>`;
  } else if (info.type === 'TextAsset' && info.meta && info.meta.is_text) {
    extraBox = `
      <div style="background:#0d1424; border:1px solid #38bdf8; padding:10px; border-radius:8px; margin:10px 0;">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
          <span style="font-size:12px; font-weight:700; color:#38bdf8;">In-App XML / Text Editor (${info.meta.byte_size || 0} B)</span>
          <button class="btn" style="padding:4px 10px; font-size:11.5px;" onclick="saveInlineTextAsset('${pid}')">&#128190; Save Text</button>
        </div>
        <textarea id="inlineTextEditor" spellcheck="false" style="width:100%; height:240px; background:#070b13; color:#e2e8f0; border:1px solid #1e293b; border-radius:6px; padding:8px; font-family:monospace; font-size:11.5px; resize:vertical;">${escapeHtml(info.meta.full_text || info.text || '')}</textarea>
      </div>`;
  }

  let renameBox = `
    <div style="background:#0d1424; border:1px solid #243047; padding:10px; border-radius:8px; margin:10px 0;">
      <div style="font-size:12px; font-weight:600; margin-bottom:6px;">Rename Asset (m_Name &amp; Container Path)</div>
      <div class="row" style="margin-bottom:0;">
        <input type="text" id="renameInput" value="${escapeAttr(info.name || '')}" style="flex:1; min-width:160px;">
        <button class="btn blue" onclick="doRename('${pid}', document.getElementById('renameInput').value.trim(), true)">Save Name</button>
      </div>
    </div>` + extraBox;

  let spriteEditor = '';
  if (info.type === 'Sprite' && info.meta && info.meta.m_Rect) {
    const r = info.meta.m_Rect, p = info.meta.m_Pivot || {x: 0.5, y: 0.5};
    spriteEditor = `
      <div style="background:#0d1424; border:1px solid #243047; padding:10px; border-radius:8px; margin:10px 0;">
        <div style="font-size:12px; font-weight:600; margin-bottom:8px;">Edit Sprite Rect &amp; Pivot</div>
        <div class="row">
          <span style="font-size:11px;">X:</span><input type="number" step="any" id="spX" value="${r.x}" style="width:72px;">
          <span style="font-size:11px;">Y:</span><input type="number" step="any" id="spY" value="${r.y}" style="width:72px;">
          <span style="font-size:11px;">W:</span><input type="number" step="any" id="spW" value="${r.width}" style="width:72px;">
          <span style="font-size:11px;">H:</span><input type="number" step="any" id="spH" value="${r.height}" style="width:72px;">
        </div>
        <div class="row" style="margin-bottom:0;">
          <span style="font-size:11px;">Pivot X:</span><input type="number" step="0.05" id="spPX" value="${p.x}" style="width:72px;">
          <span style="font-size:11px;">Pivot Y:</span><input type="number" step="0.05" id="spPY" value="${p.y}" style="width:72px;">
          <button class="btn blue" onclick="saveSpriteRect('${pid}')">Apply Rect</button>
        </div>
      </div>`;
  }

  document.getElementById('detailPanel').innerHTML = `
    <h3 style="margin:0 0 6px 0;">${escapeHtml(info.name || '(unnamed)')}</h3>
    <div style="font-size:12px; color:#94a3b8;">Type: ${info.type} | PathID: ${pid}</div>
    ${renameBox}${actions}${spriteEditor}
    <div style="margin:10px 0;">${preview}</div>
    <pre>${escapeHtml(JSON.stringify(info.meta, null, 2))}</pre>`;
}

function escapeHtml(s) { return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
function escapeAttr(s) { return String(s).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }

async function saveSpriteRect(pid) {
  const payload = {
    x: parseFloat(document.getElementById('spX').value) || 0,
    y: parseFloat(document.getElementById('spY').value) || 0,
    width: parseFloat(document.getElementById('spW').value) || 1,
    height: parseFloat(document.getElementById('spH').value) || 1,
    px: parseFloat(document.getElementById('spPX').value),
    py: parseFloat(document.getElementById('spPY').value),
  };
  setStatus('Updating Sprite Rect...');
  const res = await fetch('/api/edit_sprite?path_id=' + encodeURIComponent(pid), {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
  });
  const data = await res.json();
  setStatus(data.status || data.error || 'Done');
  inspectObj(pid);
}

async function replaceAsset(e, pid) {
  const f = e.target.files[0]; e.target.value = ''; if (!f) return;
  setStatus('Replacing with ' + f.name + ' ...');
  const buf = await f.arrayBuffer();
  const autoEl = document.getElementById('fontAutoScale');
  const multEl = document.getElementById('fontScaleMult');
  const fmtEl = document.getElementById('repTexFmt');
  const audEl = document.getElementById('repAudioMode');
  let extraQs = '';
  if (autoEl) extraQs += `&autoscale=${autoEl.checked ? 1 : 0}&scale_mult=${encodeURIComponent(multEl ? multEl.value : '1.0')}`;
  if (fmtEl) extraQs += `&tex_format=${encodeURIComponent(fmtEl.value)}`;
  if (audEl) extraQs += `&audio_mode=${encodeURIComponent(audEl.value)}`;
  const res = await fetch('/api/replace?path_id=' + encodeURIComponent(pid) + '&fname=' + encodeURIComponent(f.name) + extraQs, { method: 'POST', body: buf });
  const data = await res.json();
  if (data.error) return setStatus('Error: ' + data.error);
  const item = ITEMS.find(x => x.path_id === pid);
  if (item) item.ver = Date.now();
  setStatus(data.status || 'Replaced!');
  renderGallery(); inspectObj(pid);
}

async function applyPlistToTexture(e, pid) {
  const f = e.target.files[0]; e.target.value = ''; if (!f) return;
  setStatus('Applying .plist (' + f.name + ') to linked Sprites...');
  const res = await fetch('/api/apply_plist?path_id=' + encodeURIComponent(pid), { method: 'POST', body: await f.arrayBuffer() });
  const data = await res.json();
  setStatus(data.status || data.error || 'Sprites adjusted!');
  inspectObj(pid);
}

async function exportBundle() {
  setStatus('Compressing & packing bundle (LZ4)...');
  const res = await fetch('/api/export');
  if (!res.ok) return setStatus('Export failed');
  const blob = await res.blob();
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'edited_' + STATE_NAME; a.click();
  setStatus('Downloaded edited_' + STATE_NAME + '!');
}

async function saveToSdcard() {
  const chosen = prompt('Save filename (Workspace folder mein):', 'edited_' + STATE_NAME);
  if (!chosen || !chosen.trim()) return;
  setStatus('Saving ' + chosen.trim() + ' ...');
  const doBak = (document.getElementById('autoBakChk')?.checked !== false) ? '1' : '0';
  const res = await fetch('/api/save_sd?fname=' + encodeURIComponent(chosen.trim().replace(/^\/+/, '')) + '&backup=' + doBak);
  const data = await res.json();
  setStatus(data.status || data.error || 'Saved!');
  refreshBundleList();
}

function arrayBufferToBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let binary = ''; const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  return btoa(binary);
}

async function readFileImmediate(file) {
  const buf = await file.arrayBuffer();
  return { b64: arrayBufferToBase64(buf), previewUrl: URL.createObjectURL(new Blob([buf], { type: file.type || 'image/png' })) };
}

async function onSelectNewImages() {
  const files = Array.from(document.getElementById('newImages').files || []); if (!files.length) return;
  const ip = document.getElementById('imgPrefix').value.replace(/^\/+|\/+$/g, '');
  for (const f of files) {
    const { b64, previewUrl } = await readFileImmediate(f);
    const base = f.name.replace(/\.[^.]+$/, '');
    NEW_IMGS.push({ origName: f.name, name: base, path: (ip ? ip + '/' : '') + base, b64, previewUrl });
  }
  document.getElementById('newImages').value = '';
  renderNewEditors(); renderQueue();
  setStatus('Added ' + files.length + ' images! Total: ' + NEW_IMGS.length);
}

async function onSelectNewTexts() {
  const files = Array.from(document.getElementById('newTexts').files || []); if (!files.length) return;
  let tp = document.getElementById('txtPrefix').value.replace(/^\/+|\/+$/g, '');
  let binConverted = 0;
  for (const f of files) {
    const rawBuf = await f.arrayBuffer();
    const isBin = /\.bin$/i.test(f.name);
    const base = f.name.replace(/\.(bin|bytes|xml|mdl|txt)$/i, '').replace(/\.[^.]+$/, '');
    const outOrig = isBin ? (base + '.bytes (auto-converted from .bin)') : f.name;
    let usePrefix = tp;
    if (isBin && (tp === 'gamedata/models' || !tp)) {
      usePrefix = 'gamedata/animations/binary';
      document.getElementById('txtPrefix').value = usePrefix;
    }
    if (isBin) binConverted++;
    const b64 = arrayBufferToBase64(rawBuf);
    NEW_TXTS.push({ origName: outOrig, name: base, path: (usePrefix ? usePrefix + '/' : '') + base, b64 });
  }
  document.getElementById('newTexts').value = '';
  renderNewEditors(); renderQueue();
  const note = binConverted ? ` (${binConverted} .bin auto-converted to .bytes!)` : '';
  setStatus('Added ' + files.length + ' files' + note + ' | Total: ' + NEW_TXTS.length);
}

let ANIM_TRANS_QUEUE = [];
async function onSelectAnimTransFiles() {
  const files = Array.from(document.getElementById('animTransFiles').files || []);
  if (!files.length) return;
  ANIM_TRANS_QUEUE = [];
  for (const f of files) {
    ANIM_TRANS_QUEUE.push({ name: f.name, b64: arrayBufferToBase64(await f.arrayBuffer()) });
  }
  document.getElementById('animTransCount').textContent = ANIM_TRANS_QUEUE.length + ' animations ready';
  setStatus(ANIM_TRANS_QUEUE.length + ' animation file(s) loaded for .bytes conversion!');
}

async function _runAnimTransform(asZip) {
  if (!ANIM_TRANS_QUEUE.length) return alert('Pehle .bin / .bytes files select karein!');
  const payload = {
    files: ANIM_TRANS_QUEUE,
    flip_axis: document.getElementById('animFlipAxis').value,
    scale: parseFloat(document.getElementById('animScaleVal').value) || 1.0,
    reverse: !!document.getElementById('animRevChk').checked,
    output_format: document.getElementById('animOutFmt').value,
    as_zip: asZip,
  };
  setStatus('Transforming ' + ANIM_TRANS_QUEUE.length + ' animation(s)...');
  const res = await fetch('/api/transform_anims', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) { const e = await res.json().catch(() => ({})); return setStatus('Transform Error: ' + (e.error || res.status)); }
  return res;
}

async function transformAnimsToQueue() {
  const res = await _runAnimTransform(false);
  if (!res) return;
  const d = await res.json();
  const arr = d.files || [];
  document.getElementById('txtPrefix').value = 'gamedata/animations/binary';
  for (const it of arr) {
    NEW_TXTS.push({ origName: it.out_name + ' (transformed)', name: it.name, path: 'gamedata/animations/binary/' + it.name, b64: it.b64 });
  }
  renderNewEditors(); renderQueue();
  setStatus(`Converted & added ${arr.length} .bytes animation(s) to Bundle Queue!`);
}

async function transformAnimsDownloadZip() {
  const res = await _runAnimTransform(true);
  if (!res) return;
  const blob = await res.blob();
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'transformed_animations.zip';
  a.click();
  setStatus('Downloaded transformed_animations.zip!');
}

async function saveInlineTextAsset(pid) {
  const ta = document.getElementById('inlineTextEditor');
  if (!ta) return;
  setStatus('Saving TextAsset...');
  const res = await fetch('/api/save_text?path_id=' + encodeURIComponent(pid), {
    method: 'POST', headers: { 'Content-Type': 'text/plain; charset=utf-8' },
    body: ta.value,
  });
  const d = await res.json();
  setStatus(d.status || d.error || 'Saved!');
}

function syncEntryPaths() {
  const ip = document.getElementById('imgPrefix').value.replace(/^\/+|\/+$/g, '');
  const tp = document.getElementById('txtPrefix').value.replace(/^\/+|\/+$/g, '');
  const ap = document.getElementById('audPrefix').value.replace(/^\/+|\/+$/g, '');
  NEW_IMGS.forEach((item, idx) => { item.path = (ip ? ip + '/' : '') + item.name; const e = document.getElementById('imgPath_' + idx); if (e) e.value = item.path; });
  NEW_TXTS.forEach((item, idx) => { item.path = (tp ? tp + '/' : '') + item.name; const e = document.getElementById('txtPath_' + idx); if (e) e.value = item.path; });
  NEW_AUDS.forEach((item, idx) => { item.path = (ap ? ap + '/' : '') + item.name; const e = document.getElementById('audPath_' + idx); if (e) e.value = item.path; });
  renderQueue();
}

function updateNewImgName(idx, val) {
  NEW_IMGS[idx].name = val.trim();
  const ip = document.getElementById('imgPrefix').value.replace(/^\/+|\/+$/g, '');
  NEW_IMGS[idx].path = (ip ? ip + '/' : '') + NEW_IMGS[idx].name;
  const e = document.getElementById('imgPath_' + idx); if (e) e.value = NEW_IMGS[idx].path;
}
function updateNewTxtName(idx, val) {
  NEW_TXTS[idx].name = val.trim();
  const tp = document.getElementById('txtPrefix').value.replace(/^\/+|\/+$/g, '');
  NEW_TXTS[idx].path = (tp ? tp + '/' : '') + NEW_TXTS[idx].name;
  const e = document.getElementById('txtPath_' + idx); if (e) e.value = NEW_TXTS[idx].path;
}

function renderNewEditors() {
  document.getElementById('newImgCount').textContent = NEW_IMGS.length + ' images';
  document.getElementById('newTxtCount').textContent = NEW_TXTS.length + ' files';
  document.getElementById('newImgEditor').innerHTML = NEW_IMGS.map((it, i) => `
    <div class="entry-row"><img src="${it.previewUrl}"><div style="flex:1;min-width:0;">
      <div style="font-size:11px;color:#94a3b8;margin-bottom:4px;">File: ${escapeHtml(it.origName)}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <input type="text" value="${escapeAttr(it.name)}" style="flex:1;min-width:110px;padding:5px;" oninput="updateNewImgName(${i}, this.value)">
        <input type="text" id="imgPath_${i}" value="${escapeAttr(it.path)}" style="flex:1.3;min-width:130px;padding:5px;" oninput="NEW_IMGS[${i}].path=this.value; renderQueue();">
        <button class="btn danger" style="padding:4px 8px;" onclick="NEW_IMGS.splice(${i},1); renderNewEditors(); renderQueue();">x</button>
      </div></div></div>`).join('');
  document.getElementById('newTxtEditor').innerHTML = NEW_TXTS.map((it, i) => `
    <div class="entry-row"><div style="flex:1;min-width:0;">
      <div style="font-size:11px;color:#94a3b8;margin-bottom:4px;">File: ${escapeHtml(it.origName)}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <input type="text" value="${escapeAttr(it.name)}" style="flex:1;min-width:110px;padding:5px;" oninput="updateNewTxtName(${i}, this.value)">
        <input type="text" id="txtPath_${i}" value="${escapeAttr(it.path)}" style="flex:1.3;min-width:130px;padding:5px;" oninput="NEW_TXTS[${i}].path=this.value; renderQueue();">
        <button class="btn danger" style="padding:4px 8px;" onclick="NEW_TXTS.splice(${i},1); renderNewEditors(); renderQueue();">x</button>
      </div></div></div>`).join('');
}

function syncAtlasPath() {
  if (!ATLAS_SHEET) return;
  const prefix = document.getElementById('atlasPrefix').value.replace(/^\/+|\/+$/g, '');
  const nm = (document.getElementById('atlasName').value || ATLAS_SHEET.name || '').trim();
  ATLAS_SHEET.name = nm; ATLAS_SHEET.path = (prefix ? prefix + '/' : '') + nm;
  document.getElementById('atlasFullPath').value = ATLAS_SHEET.path;
}
function onEditAtlasName(val) {
  if (!ATLAS_SHEET) return;
  ATLAS_SHEET.name = val.trim();
  const prefix = document.getElementById('atlasPrefix').value.replace(/^\/+|\/+$/g, '');
  ATLAS_SHEET.path = (prefix ? prefix + '/' : '') + ATLAS_SHEET.name;
  document.getElementById('atlasFullPath').value = ATLAS_SHEET.path;
  document.getElementById('atlasInfo').textContent = `${ATLAS_SHEET.name || '(unnamed)'} (${ATLAS_SHEET.w}x${ATLAS_SHEET.h})`;
}
async function onSelectAtlasPng() {
  const f = (document.getElementById('atlasPng').files || [])[0]; if (!f) return;
  const { b64, previewUrl } = await readFileImmediate(f);
  const img = new Image();
  img.onload = () => {
    const base = f.name.replace(/\.[^.]+$/, '');
    const prefix = document.getElementById('atlasPrefix').value.replace(/^\/+|\/+$/g, '');
    ATLAS_SHEET = { name: base, path: (prefix ? prefix + '/' : '') + base, w: img.width, h: img.height, b64, imgObj: img, frames: [] };
    document.getElementById('atlasName').value = base;
    document.getElementById('atlasFullPath').value = ATLAS_SHEET.path;
    document.getElementById('atlasNameRow').style.display = 'flex';
    document.getElementById('atlasInfo').textContent = `${base} (${img.width}x${img.height})`;
    document.getElementById('atlasGridControls').style.display = 'flex';
    document.getElementById('atlasPreviewWrap').style.display = 'block';
    renderAtlasFrames();
  };
  img.src = previewUrl;
}
function clearAtlas() {
  ATLAS_SHEET = null;
  document.getElementById('atlasInfo').textContent = 'No sheet selected';
  document.getElementById('atlasNameRow').style.display = 'none';
  document.getElementById('atlasGridControls').style.display = 'none';
  document.getElementById('atlasPreviewWrap').style.display = 'none';
  document.getElementById('atlasFramesEditor').innerHTML = '';
}
function sliceAtlasGrid() {
  if (!ATLAS_SHEET) return;
  const cols = Math.max(1, parseInt(document.getElementById('gridCols').value) || 1);
  const rows = Math.max(1, parseInt(document.getElementById('gridRows').value) || 1);
  const fw = Math.floor(ATLAS_SHEET.w / cols), fh = Math.floor(ATLAS_SHEET.h / rows);
  ATLAS_SHEET.frames = [];
  let idx = 1;
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    ATLAS_SHEET.frames.push({ name: `${ATLAS_SHEET.name}_${idx++}`, x: c * fw, y: ATLAS_SHEET.h - (r + 1) * fh, w: fw, h: fh });
  }
  renderAtlasFrames();
}
function addManualFrame() { if (!ATLAS_SHEET) return; ATLAS_SHEET.frames.push({ name: `${ATLAS_SHEET.name}_${ATLAS_SHEET.frames.length + 1}`, x: 0, y: 0, w: 64, h: 64 }); renderAtlasFrames(); }
async function onImportPlist() {
  if (!ATLAS_SHEET) return alert('Pehle Sheet PNG select karein!');
  const f = (document.getElementById('atlasPlist').files || [])[0]; if (!f) return;
  const doc = new DOMParser().parseFromString(await f.text(), 'text/xml');
  const rootDict = doc.querySelector('plist > dict'); if (!rootDict) return;
  const children = Array.from(rootDict.children);
  let framesDict = null;
  for (let i = 0; i < children.length; i += 2) if (children[i].tagName === 'key' && children[i].textContent.trim() === 'frames') { framesDict = children[i + 1]; break; }
  if (!framesDict) return;
  const fChildren = Array.from(framesDict.children);
  const frames = [];
  for (let i = 0; i < fChildren.length; i += 2) {
    const fname = fChildren[i].textContent.trim().replace(/\.png$/i, '');
    const kv = Array.from((fChildren[i + 1] || {}).children || []);
    let rectStr = '';
    for (let j = 0; j < kv.length; j += 2) { const k = kv[j].textContent.trim(); if (k === 'frame' || k === 'textureRect') { rectStr = kv[j + 1].textContent.trim(); break; } }
    const nums = (rectStr.match(/-?\d+(\.\d+)?/g) || []).map(Number);
    if (nums.length >= 4) frames.push({ name: fname, x: nums[0], y: Math.max(0, ATLAS_SHEET.h - nums[1] - nums[3]), w: nums[2], h: nums[3] });
  }
  ATLAS_SHEET.frames = frames;
  renderAtlasFrames();
  setStatus(`Imported ${frames.length} sprite frames from ${f.name}!`);
}
function drawAtlasPreview() {
  if (!ATLAS_SHEET || !ATLAS_SHEET.imgObj) return;
  const cvs = document.getElementById('atlasPreviewCanvas');
  const img = ATLAS_SHEET.imgObj; cvs.width = img.width; cvs.height = img.height;
  const ctx = cvs.getContext('2d'); ctx.clearRect(0, 0, cvs.width, cvs.height); ctx.drawImage(img, 0, 0);
  document.getElementById('atlasPreviewMeta').textContent = `${img.width}x${img.height} • ${ATLAS_SHEET.frames.length} sprites`;
  ctx.lineWidth = Math.max(2, Math.round(Math.max(img.width, img.height) / 350));
  ATLAS_SHEET.frames.forEach(fr => { ctx.strokeStyle = '#34d399'; ctx.strokeRect(fr.x, Math.max(0, img.height - fr.y - fr.h), fr.w, fr.h); });
}
function renderAtlasFrames() {
  if (!ATLAS_SHEET) return;
  drawAtlasPreview();
  document.getElementById('atlasFramesEditor').innerHTML = ATLAS_SHEET.frames.map((fr, i) => `
    <div class="entry-row" style="padding:5px;margin-bottom:4px;">
      <input type="text" value="${escapeAttr(fr.name)}" style="flex:1.5;min-width:100px;padding:4px;" oninput="ATLAS_SHEET.frames[${i}].name=this.value">
      <input type="number" value="${fr.x}" style="width:52px;padding:4px;" oninput="ATLAS_SHEET.frames[${i}].x=parseFloat(this.value)||0;drawAtlasPreview();">
      <input type="number" value="${fr.y}" style="width:52px;padding:4px;" oninput="ATLAS_SHEET.frames[${i}].y=parseFloat(this.value)||0;drawAtlasPreview();">
      <input type="number" value="${fr.w}" style="width:52px;padding:4px;" oninput="ATLAS_SHEET.frames[${i}].w=parseFloat(this.value)||1;drawAtlasPreview();">
      <input type="number" value="${fr.h}" style="width:52px;padding:4px;" oninput="ATLAS_SHEET.frames[${i}].h=parseFloat(this.value)||1;drawAtlasPreview();">
      <button class="btn danger" style="padding:3px 7px;" onclick="ATLAS_SHEET.frames.splice(${i},1);renderAtlasFrames();">x</button>
    </div>`).join('');
}

async function onSelectNewAudios() {
  const files = Array.from(document.getElementById('newAudios').files || []); if (!files.length) return;
  const ap = document.getElementById('audPrefix').value.replace(/^\/+|\/+$/g, '');
  for (const f of files) {
    const b64 = arrayBufferToBase64(await f.arrayBuffer());
    const base = f.name.replace(/\.[^.]+$/, '');
    NEW_AUDS.push({ origName: f.name, name: base, path: (ap ? ap + '/' : '') + base, b64 });
  }
  document.getElementById('newAudios').value = '';
  renderNewAudios(); renderQueue();
  setStatus('Added ' + files.length + ' audio files! Total: ' + NEW_AUDS.length);
}
function updateNewAudName(idx, val) {
  NEW_AUDS[idx].name = val.trim();
  const ap = document.getElementById('audPrefix').value.replace(/^\/+|\/+$/g, '');
  NEW_AUDS[idx].path = (ap ? ap + '/' : '') + NEW_AUDS[idx].name;
  const e = document.getElementById('audPath_' + idx); if (e) e.value = NEW_AUDS[idx].path;
}
function renderNewAudios() {
  document.getElementById('newAudCount').textContent = NEW_AUDS.length + ' audio files';
  document.getElementById('newAudEditor').innerHTML = NEW_AUDS.map((it, i) => `
    <div class="entry-row"><div style="flex:1;min-width:0;">
      <div style="font-size:11px;color:#94a3b8;margin-bottom:4px;">Audio: ${escapeHtml(it.origName)}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <input type="text" value="${escapeAttr(it.name)}" style="flex:1;min-width:110px;padding:5px;" oninput="updateNewAudName(${i}, this.value)">
        <input type="text" id="audPath_${i}" value="${escapeAttr(it.path)}" style="flex:1.3;min-width:130px;padding:5px;" oninput="NEW_AUDS[${i}].path=this.value; renderQueue();">
        <button class="btn danger" style="padding:4px 8px;" onclick="NEW_AUDS.splice(${i},1); renderNewAudios(); renderQueue();">x</button>
      </div></div></div>`).join('');
}

function addAtlasToQueue() {
  if (!ATLAS_SHEET || !ATLAS_SHEET.frames.length) return alert('Pehle Sheet PNG aur frames banayein!');
  const aName = (document.getElementById('atlasName').value || ATLAS_SHEET.name || 'atlas').trim();
  const apref = document.getElementById('atlasPrefix').value.replace(/^\/+|\/+$/g, '');
  const aPath = (document.getElementById('atlasFullPath').value || ((apref ? apref + '/' : '') + aName)).trim();
  ATLAS_QUEUE.push({ name: aName, path: aPath, ppu: parseFloat(document.getElementById('atlasPpu').value) || 1.0, b64: ATLAS_SHEET.b64, frames: JSON.parse(JSON.stringify(ATLAS_SHEET.frames)) });
  clearAtlas(); renderQueue();
  setStatus(`Atlas "${aName}" Bundle Queue mein add ho gaya!`);
}

function clearAllQueue() {
  if (!confirm('Poora Bundle Queue clear karna hai?')) return;
  NEW_IMGS = []; NEW_TXTS = []; NEW_AUDS = []; ATLAS_QUEUE = []; clearAtlas();
  renderNewEditors(); renderNewAudios(); renderQueue();
}

function renderQueue() {
  const total = NEW_IMGS.length + ATLAS_QUEUE.length + NEW_AUDS.length + NEW_TXTS.length;
  const sumEl = document.getElementById('queueSummary'), listEl = document.getElementById('queueList');
  if (!total) { sumEl.textContent = 'Queue khali hai — assets add karein ya 3D Model Editor se "+ To Bundle" dabayein.'; listEl.innerHTML = ''; return; }
  sumEl.innerHTML = `Total Staged: <b style="color:#34d399;">${total}</b> | Images: <b>${NEW_IMGS.length}</b> • Atlases: <b>${ATLAS_QUEUE.length}</b> • Audio: <b>${NEW_AUDS.length}</b> • XML/MDL: <b>${NEW_TXTS.length}</b>`;
  const rows = [];
  NEW_IMGS.forEach((it, i) => rows.push(`<div class="entry-row" style="padding:5px 8px;margin-bottom:4px;justify-content:space-between;"><div><span class="tag" style="margin-right:6px;">PNG</span><b>${escapeHtml(it.name)}</b> <span style="font-size:11px;color:#94a3b8;">→ ${escapeHtml(it.path)}</span></div><button class="btn danger" style="padding:3px 7px;font-size:11px;" onclick="NEW_IMGS.splice(${i},1);renderNewEditors();renderQueue();">x</button></div>`));
  ATLAS_QUEUE.forEach((at, i) => rows.push(`<div class="entry-row" style="padding:5px 8px;margin-bottom:4px;justify-content:space-between;"><div><span class="tag" style="margin-right:6px;background:rgba(16,185,129,0.2);color:#34d399;">ATLAS (${at.frames.length})</span><b>${escapeHtml(at.name)}</b> <span style="font-size:11px;color:#94a3b8;">→ ${escapeHtml(at.path)}</span></div><button class="btn danger" style="padding:3px 7px;font-size:11px;" onclick="ATLAS_QUEUE.splice(${i},1);renderQueue();">x</button></div>`));
  NEW_AUDS.forEach((it, i) => rows.push(`<div class="entry-row" style="padding:5px 8px;margin-bottom:4px;justify-content:space-between;"><div><span class="tag" style="margin-right:6px;background:rgba(245,158,11,0.2);color:#fbbf24;">AUDIO</span><b>${escapeHtml(it.name)}</b> <span style="font-size:11px;color:#94a3b8;">→ ${escapeHtml(it.path)}</span></div><button class="btn danger" style="padding:3px 7px;font-size:11px;" onclick="NEW_AUDS.splice(${i},1);renderNewAudios();renderQueue();">x</button></div>`));
  NEW_TXTS.forEach((it, i) => rows.push(`<div class="entry-row" style="padding:5px 8px;margin-bottom:4px;justify-content:space-between;"><div><span class="tag" style="margin-right:6px;background:rgba(168,85,247,0.2);color:#d8b4fe;">FILE</span><b>${escapeHtml(it.name)}</b> <span style="font-size:11px;color:#94a3b8;">→ ${escapeHtml(it.path)}</span></div><button class="btn danger" style="padding:3px 7px;font-size:11px;" onclick="NEW_TXTS.splice(${i},1);renderNewEditors();renderQueue();">x</button></div>`));
  listEl.innerHTML = rows.join('');
}

async function buildNewBundle(saveDirect) {
  const allAtlases = [...ATLAS_QUEUE];
  if (ATLAS_SHEET && ATLAS_SHEET.frames.length) {
    const aName = (document.getElementById('atlasName').value || ATLAS_SHEET.name || 'atlas').trim();
    const apref = document.getElementById('atlasPrefix').value.replace(/^\/+|\/+$/g, '');
    allAtlases.push({ name: aName, path: (document.getElementById('atlasFullPath').value || ((apref ? apref + '/' : '') + aName)).trim(), ppu: parseFloat(document.getElementById('atlasPpu').value) || 1.0, b64: ATLAS_SHEET.b64, frames: ATLAS_SHEET.frames });
  }
  if (!NEW_IMGS.length && !NEW_TXTS.length && !NEW_AUDS.length && !allAtlases.length) return alert('Kam se kam 1 asset add karein!');
  const bname = document.getElementById('newBundleName').value.trim() || 'CUSTOM_BUNDLE';
  document.getElementById('btnBuildDl').disabled = true; document.getElementById('btnBuildSd').disabled = true;
  setStatus(`Packing ${NEW_IMGS.length + NEW_TXTS.length + NEW_AUDS.length + allAtlases.length} assets into "${bname}" (FSB5 Audio + ASTC/LZ4)... thoda wait karein`);
  try {
    const res = await fetch('/api/create_bundle', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        template_path: document.getElementById('tplPath').value.trim(),
        bundle_name: bname,
        tex_format: document.getElementById('newTexFmt').value,
        audio_mode: document.getElementById('newAudioMode').value,
        ppu: parseFloat(document.getElementById('ppuVal').value) || 100.0,
        save_direct: saveDirect,
        images: NEW_IMGS.map(it => ({ path: it.path.trim(), name: it.name.trim(), b64: it.b64 })),
        texts: NEW_TXTS.map(it => ({ path: it.path.trim(), name: it.name.trim(), b64: it.b64 })),
        audios: NEW_AUDS.map(it => ({ path: it.path.trim(), name: it.name.trim(), origName: it.origName, b64: it.b64 })),
        atlases: allAtlases
      })
    });
    if (!res.ok) { const err = await res.json().catch(() => ({})); return setStatus('Build Error: ' + (err.error || res.status)); }
    if (saveDirect) { const data = await res.json(); refreshBundleList(); return setStatus(data.status || 'Saved!'); }
    const blob = await res.blob();
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = bname; a.click();
    setStatus('Built & downloaded ' + bname + '!');
  } catch (err) {
    setStatus('Error: ' + err);
  } finally {
    document.getElementById('btnBuildDl').disabled = false; document.getElementById('btnBuildSd').disabled = false;
  }
}

async function loadMajaRefStatus() {
  try {
    const d = await (await fetch('/api/font_ref_info')).json();
    const el = document.getElementById('majaRefStatus');
    if (el) el.textContent = `Active Reference: ${d.source} | UPM=${d.upm} | CapRatio=${d.cap_ratio}`;
  } catch (e) {}
}
async function calibrateMajaFont(e) {
  const f = e.target.files[0]; e.target.value = ''; if (!f) return;
  const data = await (await fetch('/api/calibrate_font?fname=' + encodeURIComponent(f.name), { method: 'POST', body: await f.arrayBuffer() })).json();
  setStatus(data.status || data.error || 'Calibrated!'); loadMajaRefStatus();
}
async function scaleStandaloneFont(e) {
  const f = e.target.files[0]; e.target.value = ''; if (!f) return;
  const mult = document.getElementById('standaloneFontMult').value || '1.0';
  const res = await fetch('/api/scale_font?fname=' + encodeURIComponent(f.name) + '&scale_mult=' + encodeURIComponent(mult), { method: 'POST', body: await f.arrayBuffer() });
  if (!res.ok) return setStatus('Font Scale Error');
  const blob = await res.blob();
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = f.name.replace(/\.[^.]+$/, '') + '_MAJA_SCALED.ttf'; a.click();
  setStatus('Font Auto-Scaled! ' + (res.headers.get('X-Scale-Info') || ''));
}

async function packFolderDirect() {
  const fp = document.getElementById('quickFolderPath').value.trim();
  const bname = document.getElementById('newBundleName').value.trim() || 'CUSTOM_BUNDLE';
  const tfmt = document.getElementById('newTexFmt').value || 'ASTC_4x4';
  const amode = document.getElementById('newAudioMode').value || 'auto_adpcm';
  const cpref = document.getElementById('quickCustomPrefix').value.trim();
  if (!fp) return alert('Folder path dalein!');
  const btn = document.getElementById('btnPackFolder'); btn.disabled = true;
  setStatus(`Packing folder ${fp} into ${bname} (${tfmt} / ${amode}) ...`);
  try {
    const res = await fetch('/api/pack_folder', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ folder_path: fp, bundle_name: bname, tex_format: tfmt, audio_mode: amode, custom_prefix: cpref })
    });
    const data = await res.json();
    setStatus(data.status || data.error || 'Done!');
    refreshBundleList();
  } catch (e) { setStatus('Pack Folder Error: ' + e); }
  finally { btn.disabled = false; }
}

function syncViewModeBtn() {
  const isDesk = (localStorage.getItem('sf2_view_mode') || 'desktop') === 'desktop';
  const btn = document.getElementById('viewModeBtn');
  if (btn) {
    btn.textContent = isDesk ? 'Mobile View' : 'PC View';
    btn.className = isDesk ? 'btn sec' : 'btn warn';
  }
}
function toggleViewMode() {
  const cur = localStorage.getItem('sf2_view_mode') || 'desktop';
  localStorage.setItem('sf2_view_mode', cur === 'desktop' ? 'mobile' : 'desktop');
  location.reload();
}

function toggleQuickPanel(id) {
  ['addAssetBox', 'batchRepBox'].forEach(k => {
    const el = document.getElementById(k);
    if (!el) return;
    el.style.display = (k === id && el.style.display === 'none') ? 'block' : 'none';
  });
}

function syncAddAssetPrefix() {
  const k = document.getElementById('addKindSel').value;
  const p = document.getElementById('addPathInp');
  if (k === 'Texture2D') p.value = 'UI/Skills/';
  else if (k === 'TextAsset') p.value = 'gamedata/models/';
  else p.value = 'gamedata/music/';
}

async function extractAllBundle() {
  setStatus('Extracting all Textures, Plists, XML, Audio & Fonts to /sdcard/SF2/ ...');
  const btn = document.getElementById('extractAllBtn'); btn.disabled = true;
  try {
    const res = await fetch('/api/extract_all', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}' });
    const d = await res.json();
    setStatus(d.status || d.error || 'Extract done!');
  } catch (e) { setStatus('Extract Error: ' + e); }
  finally { btn.disabled = false; }
}

async function doAddAssetToBundle(e) {
  const f = e.target.files[0]; e.target.value = ''; if (!f) return;
  const kind = document.getElementById('addKindSel').value;
  const base = f.name.replace(/\.[^.]+$/, '');
  const aname = (document.getElementById('addNameInp').value || '').trim() || base;
  let cpath = (document.getElementById('addPathInp').value || '').trim();
  if (!cpath || cpath.endsWith('/')) cpath = (cpath || '') + aname;
  const fmt = document.getElementById('addFmtSel').value || 'RGBA32';
  setStatus(`Adding ${kind} "${aname}" into loaded bundle...`);
  const res = await fetch(`/api/add_asset?kind=${encodeURIComponent(kind)}&name=${encodeURIComponent(aname)}&path=${encodeURIComponent(cpath)}&fname=${encodeURIComponent(f.name)}&tex_format=${encodeURIComponent(fmt)}`, {
    method: 'POST', body: await f.arrayBuffer()
  });
  const d = await res.json();
  if (d.error) return setStatus('Add Asset Error: ' + d.error);
  ITEMS = d.items || ITEMS;
  renderGallery(); renderAll();
  setStatus(d.status || 'Added!');
}

async function deleteLoadedAsset(pid, name) {
  if (!confirm(`"${name}" (PathID ${pid}) ko loaded bundle se delete karna hai?`)) return;
  setStatus(`Deleting "${name}" ...`);
  const res = await fetch('/api/delete_asset?path_id=' + encodeURIComponent(pid), { method: 'POST' });
  const d = await res.json();
  if (d.error) return setStatus('Delete Error: ' + d.error);
  ITEMS = d.items || ITEMS;
  document.getElementById('detailPanel').innerHTML = '<p style="color:#34d399;">Asset deleted! Save Bundle dabakar changes save karein.</p>';
  renderGallery(); renderAll();
  setStatus(d.status || 'Deleted!');
}

async function runBatchReplace() {
  const fp = (document.getElementById('batchFolderInp').value || '').trim();
  if (!fp) return alert('Folder path dalein!');
  setStatus('Running Batch Replace from ' + fp + ' ...');
  const res = await fetch('/api/batch_replace', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      folder_path: fp,
      tex_format: document.getElementById('batchTexFmt').value,
      audio_mode: document.getElementById('batchAudMode').value,
      font_autoscale: true
    })
  });
  const d = await res.json();
  if (d.error) return setStatus('Batch Replace Error: ' + d.error);
  ITEMS.forEach(it => { it.ver = Date.now(); });
  renderGallery(); renderAll();
  setStatus(d.status || 'Batch Replace complete!');
}

async function quickEditImage(pid, op) {
  const payload = {
    op,
    tex_format: document.getElementById('repTexFmt')?.value || 'RGBA32',
    width: parseInt(document.getElementById('imgResW')?.value) || 0,
    height: parseInt(document.getElementById('imgResH')?.value) || 0,
    color: document.getElementById('imgTintCol')?.value || '#fbbf24',
    strength: (parseFloat(document.getElementById('imgTintStr')?.value) || 40) / 100.0,
  };
  setStatus(`Applying ${op} to texture...`);
  const res = await fetch('/api/edit_image?path_id=' + encodeURIComponent(pid), {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
  });
  const d = await res.json();
  if (d.error) return setStatus('Image Edit Error: ' + d.error);
  const item = ITEMS.find(x => x.path_id === pid);
  if (item) item.ver = Date.now();
  setStatus(d.status || 'Image edited!');
  renderGallery(); inspectObj(pid);
}

syncViewModeBtn();
refreshBundleList();
loadMajaRefStatus();
</script>

<script>

// ==============================================================================
// v4.2 FULLY AUTOMATIC HYBRID TERMUX BRIDGE, AUTO-INSTALL & BACKUPS
// ==============================================================================
let LAST_HYBRID_STATUS = null;
let AUTO_BOOT_DONE = false;

async function refreshHybridLibsAndBackups(showBannerIfNeeded = false) {
  try {
    const [rLib, rBak] = await Promise.all([fetch('/api/hybrid_status'), fetch('/api/backups')]);
    const st = await rLib.json();
    const bk = await rBak.json();
    LAST_HYBRID_STATUS = st;

    const pill = document.getElementById('libStatusPill');
    const missCount = (st.missing || []).length;
    if (pill) {
      if (st.termux_connected && st.termux_installing) {
        pill.textContent = `Auto-Installing ${st.termux_current || 'Libs'}...`;
        pill.style.borderColor = 'rgba(56,189,248,0.75)';
        pill.style.color = '#38bdf8';
        setTimeout(() => refreshHybridLibsAndBackups(false), 2500);
      } else if (st.termux_connected && missCount === 0) {
        pill.textContent = 'All Ready • Native Termux';
        pill.style.borderColor = 'rgba(16,185,129,0.75)';
        pill.style.color = '#34d399';
      } else if (st.termux_connected) {
        pill.textContent = `Connected • ${missCount} Missing`;
        pill.style.borderColor = 'rgba(245,158,11,0.65)';
        pill.style.color = '#fbbf24';
      } else {
        pill.textContent = 'APK Ready • Auto Bridge';
        pill.style.borderColor = 'rgba(56,189,248,0.55)';
        pill.style.color = '#38bdf8';
      }
    }

    const apkGrid = document.getElementById('apkLibsGrid');
    if (apkGrid) {
      apkGrid.innerHTML = (st.apk_libs || []).map(x => `
        <div style="background:#0b1220; border:1px solid ${x.ok ? '#14532d' : '#7f1d1d'}; border-radius:8px; padding:8px 10px;">
          <div style="display:flex; justify-content:space-between; font-size:12px; font-weight:700;">
            <span>${escapeHtml(x.label)}</span>
            <span style="color:${x.ok ? '#34d399' : '#f87171'};">${x.ok ? 'OK' : 'Missing'}</span>
          </div>
          <div style="font-size:10.5px; color:#94a3b8; margin-top:3px;">${escapeHtml(x.desc)}</div>
        </div>`).join('');
    }

    const tBadge = document.getElementById('termuxBridgeBadge');
    if (tBadge) {
      tBadge.textContent = st.termux_connected
        ? (missCount === 0 ? 'Native Engine • All Ready' : `Auto-Connected • ${missCount} Missing`)
        : 'Termux Helper: Standby';
      tBadge.style.color = st.termux_connected ? (missCount === 0 ? '#34d399' : '#fbbf24') : '#94a3b8';
    }

    const tGrid = document.getElementById('termuxLibsGrid');
    if (tGrid) {
      tGrid.innerHTML = (st.termux_items || []).map(x => `
        <div style="background:#0b1220; border:1px solid ${x.installed ? '#14532d' : '#78350f'}; border-radius:8px; padding:8px 10px;">
          <div style="display:flex; justify-content:space-between; font-size:12px; font-weight:700;">
            <span>${escapeHtml(x.label)}</span>
            <span style="color:${x.installed ? '#34d399' : '#fbbf24'};">${x.installed ? 'Installed' : 'Missing'}</span>
          </div>
          <div style="font-size:10.5px; color:#94a3b8; margin-top:3px;">${escapeHtml(x.desc)}</div>
        </div>`).join('');
    }

    const cmdBox = document.getElementById('termuxCmdPreview');
    if (cmdBox && st.allinone_cmd) cmdBox.textContent = st.allinone_cmd;

    // Smart Banner: ONLY show if something is genuinely missing or one-time Termux setup is needed!
    // If Termux is auto-connected & all libraries are installed -> ZERO popups / banners!
    const banner = document.getElementById('missingLibBanner');
    if (banner) {
      if (st.termux_connected && missCount === 0) {
        banner.style.display = 'none';
      } else if (showBannerIfNeeded && !sessionStorage.getItem('sf2_skip_lib_prompt')) {
        if (st.termux_connected && missCount > 0) {
          const mNames = (st.termux_items || []).filter(x => !x.installed).map(x => x.label).join(', ');
          document.getElementById('missingLibText').textContent =
            `Termux Connected! Sirf ye missing hain: ${mNames}. Kya 1-Click auto-install karein?`;
          banner.style.display = 'flex';
        } else if (!st.termux_connected) {
          document.getElementById('missingLibText').textContent =
            `Termux Auto-Bridge ke liye ek baar setup/permission allow karein (uske baad har baar auto-start hoga):`;
          banner.style.display = 'flex';
        }
      }
    }

    const bList = document.getElementById('backupsList');
    if (bList) {
      const arr = bk.backups || [];
      if (!arr.length) {
        bList.innerHTML = '<div style="font-size:11.5px; color:#64748b;">Abhi koi .bak backup nahi hai — Save Bundle dabane par original bundle auto-backup ho jayega.</div>';
      } else {
        bList.innerHTML = arr.map(b => `
          <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; padding:6px 8px; background:#0b1220; border:1px solid #1e293b; border-radius:7px; margin-bottom:5px;">
            <div style="min-width:0;">
              <div style="font-size:12px; font-weight:700; color:#e2e8f0; overflow:hidden; text-overflow:ellipsis;">${escapeHtml(b.file)}</div>
              <div style="font-size:10.5px; color:#94a3b8;">Original: ${escapeHtml(b.orig_name)} • ${escapeHtml(b.size)}</div>
            </div>
            <button class="btn warn" style="padding:4px 9px; font-size:11px;" onclick="restoreBackupFile('${escapeHtml(b.file)}')">Restore</button>
          </div>`).join('');
      }
    }
    return st;
  } catch (e) {
    return null;
  }
}

async function autoBootstrapTermuxBridge() {
  if (AUTO_BOOT_DONE) return;
  AUTO_BOOT_DONE = true;
  let st = await refreshHybridLibsAndBackups(false);
  if (st && st.termux_connected) {
    // Already running! Only show banner if a library is actually missing
    if ((st.missing || []).length > 0) await refreshHybridLibsAndBackups(true);
    return;
  }
  // Not connected yet -> silently auto-start Termux Helper in background if permission is granted!
  if (window.AndroidTermux && typeof window.AndroidTermux.autoStartHelper === 'function') {
    const started = window.AndroidTermux.autoStartHelper();
    if (started) {
      const pill = document.getElementById('libStatusPill');
      if (pill) pill.textContent = 'Starting Helper...';
      for (let i = 0; i < 6; i++) {
        await new Promise(r => setTimeout(r, 900));
        st = await refreshHybridLibsAndBackups(false);
        if (st && st.termux_connected) {
          if ((st.missing || []).length === 0) {
            setStatus('Termux Helper auto-connected! Saari libraries ready hain.');
          } else {
            await refreshHybridLibsAndBackups(true);
          }
          return;
        }
      }
    }
  }
  // Could not auto-start (permission not granted or allow-external-apps not enabled yet) -> show clean 1-time prompt
  await refreshHybridLibsAndBackups(true);
}

// Callback triggered by MainActivity right after user taps "Allow" on Termux permission dialog!
window.onTermuxPermResult = async function(granted) {
  if (granted) {
    setStatus('Termux permission mil gayi! Helper auto-start ho raha hai...');
    AUTO_BOOT_DONE = false;
    await autoBootstrapTermuxBridge();
  }
};

function dismissMissingLibBanner() {
  sessionStorage.setItem('sf2_skip_lib_prompt', '1');
  const b = document.getElementById('missingLibBanner');
  if (b) b.style.display = 'none';
}

async function triggerOneClickTermuxInstall() {
  dismissMissingLibBanner();
  switchTab('libs', document.getElementById('tabBtn-libs'));
  const logEl = document.getElementById('termuxInstallLog');
  if (logEl) { logEl.style.display = 'block'; logEl.textContent = 'Checking Termux Bridge...\n'; }
  const pkgs = (LAST_HYBRID_STATUS && LAST_HYBRID_STATUS.missing) ? LAST_HYBRID_STATUS.missing : ['ffmpeg'];
  const res = await fetch('/api/termux_install', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ packages: pkgs }),
  });
  const data = await res.json();
  if (data.via === 'helper') {
    setStatus('Termux Helper ke zariye missing libraries install ho rahi hain...');
    pollTermuxInstallLogs();
  } else {
    runAllInOneInTermux();
  }
}

function startTermuxHelperOneClick() {
  const cmd = (LAST_HYBRID_STATUS && LAST_HYBRID_STATUS.helper_start_cmd) || 'python /sdcard/SF2/.sf2_bundle_studio/sf2_termux_helper.py';
  if (window.AndroidTermux && typeof window.AndroidTermux.autoStartHelper === 'function') {
    const ok = window.AndroidTermux.autoStartHelper();
    if (ok) {
      setStatus('Termux Helper background mein start ho raha hai...');
      setTimeout(() => refreshHybridLibsAndBackups(false), 2000);
      setTimeout(() => refreshHybridLibsAndBackups(false), 4500);
      return;
    }
    window.AndroidTermux.runCommand(cmd);
  } else {
    copyTextSafe(cmd);
    setStatus('Helper command copied! Termux mein paste karke chalayein.');
  }
  setTimeout(() => refreshHybridLibsAndBackups(false), 3000);
}

function runAllInOneInTermux() {
  dismissMissingLibBanner();
  switchTab('libs', document.getElementById('tabBtn-libs'));
  const logEl = document.getElementById('termuxInstallLog');
  // If Helper is already connected and some libs are missing -> install straight inside the app!
  if (LAST_HYBRID_STATUS && LAST_HYBRID_STATUS.termux_connected && (LAST_HYBRID_STATUS.missing || []).length) {
    triggerOneClickTermuxInstall();
    return;
  }
  const cmd = (LAST_HYBRID_STATUS && LAST_HYBRID_STATUS.allinone_cmd)
    || "python /sdcard/SF2/.sf2_bundle_studio/sf2_termux_helper.py";
  if (window.AndroidTermux && typeof window.AndroidTermux.runCommand === 'function') {
    const res = window.AndroidTermux.runCommand(cmd);
    if (logEl) {
      logEl.style.display = 'block';
      if (res === 'PERM_REQUESTED') {
        logEl.textContent = 'Termux permission popup par "Allow" dabayein — uske baad command auto-run ho jayegi!';
      } else if (res === 'OK') {
        logEl.textContent = `Termux mein command seedha chala di gayi hai!\n$ ${cmd}\n\nThodi der mein auto-connect ho jayega...`;
      } else {
        logEl.textContent = `Ek baar Termux kholkar ye copied command paste karke Enter dabayein (uske baad har baar 100% auto chalega):\n$ ${cmd}`;
      }
    }
    setStatus(res === 'OK' ? 'Termux mein command auto-run ho gayi!' : (res === 'PERM_REQUESTED' ? 'Termux permission Allow karein...' : 'Command copied! Ek baar Termux mein paste karein.'));
  } else {
    copyTextSafe(cmd);
    if (logEl) { logEl.style.display = 'block'; logEl.textContent = `Command copied! Termux mein paste karein:\n$ ${cmd}`; }
    setStatus('Command copied! Termux mein paste karke chalayein.');
  }
  setTimeout(() => refreshHybridLibsAndBackups(false), 4000);
  setTimeout(() => refreshHybridLibsAndBackups(false), 9000);
}

function copyAllInOneCmd() {
  const cmd = (LAST_HYBRID_STATUS && LAST_HYBRID_STATUS.allinone_cmd)
    || "python /sdcard/SF2/.sf2_bundle_studio/sf2_termux_helper.py";
  copyTextSafe(cmd);
  const logEl = document.getElementById('termuxInstallLog');
  if (logEl) { logEl.style.display = 'block'; logEl.textContent = `Copied! Termux mein paste karein:\n$ ${cmd}`; }
  setStatus('One-Shot Termux command copied! Termux mein paste karke Enter dabayein.');
}

function copyTermuxInstallCmd() {
  const cmd = (LAST_HYBRID_STATUS && LAST_HYBRID_STATUS.install_cmd) || 'pkg install -y ffmpeg';
  copyTextSafe(cmd);
  setStatus('Copied: ' + cmd);
}

function copyTextSafe(txt) {
  if (window.AndroidTermux && typeof window.AndroidTermux.copyText === 'function') {
    window.AndroidTermux.copyText(txt);
  } else if (navigator.clipboard) {
    navigator.clipboard.writeText(txt).catch(() => {});
  }
}

async function pollTermuxInstallLogs() {
  const logEl = document.getElementById('termuxInstallLog');
  for (let i = 0; i < 160; i++) {
    await new Promise(r => setTimeout(r, 1200));
    try {
      const r = await fetch('/api/termux_install_status');
      const d = await r.json();
      if (logEl) {
        logEl.textContent = (d.logs || []).join('\n') || 'Installing...';
        logEl.scrollTop = logEl.scrollHeight;
      }
      if (!d.running && d.done) {
        setStatus('Saari missing Termux libraries install ho gayi hain!');
        await refreshHybridLibsAndBackups(false);
        return;
      }
    } catch (e) { break; }
  }
}

async function restoreBackupFile(bakName) {
  if (!confirm(`Kya aap "${bakName}" ko original file par restore karna chahte hain?`)) return;
  const res = await fetch('/api/restore_backup', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ file: bakName }),
  });
  const d = await res.json();
  setStatus(d.status || d.error || 'Restored!');
  refreshBundleList();
}

async function refreshMdlXmlList() {
  const sel = document.getElementById('mdlXmlSel');
  if (!sel) return;
  const res = await fetch('/api/list_mdl_xmls');
  const d = await res.json();
  const files = d.files || [];
  if (!files.length) {
    sel.innerHTML = '<option value="">/sdcard/SF2/ mein koi .xml nahi mila</option>';
    return;
  }
  sel.innerHTML = files.map(f => `<option value="${escapeHtml(f.path)}" data-stem="${escapeHtml(f.stem)}">${escapeHtml(f.name)} (${escapeHtml(f.size)})</option>`).join('');
  sel.onchange = () => {
    const opt = sel.options[sel.selectedIndex];
    const st = opt?.dataset?.stem || '';
    if (st) {
      document.getElementById('mdlXmlNameInp').value = st;
      document.getElementById('mdlXmlPathInp').value = 'gamedata/models/' + st;
    }
  };
  sel.onchange();
}

async function injectSelectedMdlXml() {
  const sel = document.getElementById('mdlXmlSel');
  if (!sel || !sel.value) return setStatus('Pehle koi .xml file chunein!');
  const res = await fetch('/api/inject_mdl_xml', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      xml_path: sel.value,
      asset_name: document.getElementById('mdlXmlNameInp')?.value || '',
      container_path: document.getElementById('mdlXmlPathInp')?.value || '',
    }),
  });
  const d = await res.json();
  if (d.items) { ITEMS = d.items; renderAll(); renderGallery(); }
  setStatus(d.status || d.error || 'Done!');
}

setTimeout(() => autoBootstrapTermuxBridge(), 450);

</script>
<script>
(function(){
  function resetVpZoom(){
    var vp = document.getElementById('vpMeta');
    if(!vp) return;
    var isDesk = document.documentElement.classList.contains('desktop-mode');
    vp.setAttribute('content', isDesk ? 'width=1024, maximum-scale=1.0, user-scalable=no' : 'width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no');
  }
  document.addEventListener('focusout', function(e){
    if(e.target && (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.tagName === 'SELECT')){
      setTimeout(resetVpZoom, 60);
    }
  });
})();
</script>
</body>
</html>
"""




def _create_auto_backup(target_path: str):
    """Automatically backs up existing bundle (including SOUNDS_JUNE / music / textures) before overwrite."""
    try:
        if not target_path or not os.path.isfile(target_path):
            return None
        bdir = os.path.join(BASE_DIR, ".backups")
        os.makedirs(bdir, exist_ok=True)
        base = os.path.basename(target_path)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        bak_path = os.path.join(bdir, f"{base}.{ts}.bak")
        shutil.copy2(target_path, bak_path)
        # Keep latest 20 backups per bundle so storage stays clean
        same = sorted(
            [os.path.join(bdir, f) for f in os.listdir(bdir) if f.startswith(base + ".") and f.endswith(".bak")]
        )
        for old_f in same[:-20]:
            try:
                os.remove(old_f)
            except Exception:
                pass
        return bak_path
    except Exception:
        return None


def _list_backups():
    bdir = os.path.join(BASE_DIR, ".backups")
    out = []
    if os.path.isdir(bdir):
        for fn in sorted(os.listdir(bdir), reverse=True):
            fp = os.path.join(bdir, fn)
            if not os.path.isfile(fp) or not fn.endswith(".bak"):
                continue
            sz = os.path.getsize(fp)
            sz_str = f"{sz / (1024*1024):.2f} MB" if sz >= 1024 * 1024 else f"{sz / 1024:.1f} KB"
            # Original filename before .YYYYMMDD_HHMMSS.bak
            parts = fn[:-4].rsplit(".", 1)
            orig_name = parts[0] if len(parts) == 2 else fn[:-4]
            out.append({"file": fn, "orig_name": orig_name, "size": sz_str, "path": fp})
    return out


NATIVE_LIB_SPECS = [
    {"id": "UnityPy", "label": "UnityPy (Native)", "kind": "module", "check": "UnityPy", "termux_pkg": None, "pip": "UnityPy", "group": "core", "desc": "AssetBundle Reader, Creator & LZ4 Packer"},
    {"id": "pillow", "label": "Pillow (PNG/RGB)", "kind": "module", "check": "PIL", "termux_pkg": "python-pillow", "pip": "pillow", "group": "core", "desc": "RGB24 / RGBA32 / RGB565 / PNG Engine"},
    {"id": "fonttools", "label": "fontTools", "kind": "module", "check": "fontTools", "termux_pkg": None, "pip": "fonttools", "group": "core", "desc": "MAJA_LOVE Font Auto-Scaler"},
    {"id": "lz4", "label": "lz4 (Native C)", "kind": "module", "check": "lz4", "termux_pkg": None, "pip": "lz4", "group": "core", "desc": "High-Speed Native LZ4 Bundle Compression"},
    {"id": "ffmpeg", "label": "FFmpeg", "kind": "binary", "check": "ffmpeg", "termux_pkg": "ffmpeg", "pip": None, "group": "pro", "desc": "MP3 / M4A / FLAC / AAC / WAV Audio Decoder"},
    {"id": "texture2ddecoder", "label": "texture2ddecoder", "kind": "module", "check": "texture2ddecoder", "termux_pkg": None, "pip": "texture2ddecoder", "group": "pro", "desc": "ASTC / ETC1 / ETC2 / BC1-7 / PVRTC / Crunch"},
    {"id": "astc_encoder", "label": "astc-encoder-py", "kind": "module", "check": "astc_encoder", "termux_pkg": None, "pip": "astc-encoder-py", "group": "pro", "desc": "Fast Native ASTC 4x4 / 6x6 / 8x8 Encoder"},
]

NATIVE_INST_LOCK = threading.Lock()
NATIVE_INST_STATE = {"running": False, "done": True, "current": "", "logs": [], "error": ""}


def _check_native_spec(sp):
    importlib.invalidate_caches()
    if sp["kind"] == "binary":
        return shutil.which(sp["check"]) is not None
    try:
        spec = importlib.util.find_spec(sp["check"])
        return spec is not None
    except ValueError:
        return False
    except Exception:
        return False


def _native_inst_log(msg):
    txt = str(msg).rstrip("\r\n")
    if not txt:
        return
    print(txt, flush=True)
    with NATIVE_INST_LOCK:
        NATIVE_INST_STATE["logs"].append(txt)
        if len(NATIVE_INST_STATE["logs"]) > 240:
            NATIVE_INST_STATE["logs"] = NATIVE_INST_STATE["logs"][-240:]


def _native_install_worker(pkg_ids=None):
    with NATIVE_INST_LOCK:
        if NATIVE_INST_STATE["running"]:
            return
        NATIVE_INST_STATE["running"] = True
        NATIVE_INST_STATE["done"] = False
        NATIVE_INST_STATE["error"] = ""
        NATIVE_INST_STATE["logs"] = []
    try:
        wanted = [sp for sp in NATIVE_LIB_SPECS if (not pkg_ids or sp["id"] in pkg_ids)]
        for sp in wanted:
            if _check_native_spec(sp):
                _native_inst_log(f"[OK] {sp['label']} pehle se installed hai.")
                continue
            with NATIVE_INST_LOCK:
                NATIVE_INST_STATE["current"] = sp["label"]
            cmds = []
            if sp["termux_pkg"] and shutil.which("pkg"):
                cmds.append(["pkg", "install", "-y", sp["termux_pkg"]])
            if sp["pip"]:
                cmds.append([sys.executable, "-m", "pip", "install", "--prefer-binary", sp["pip"]])
            for cmd in cmds:
                _native_inst_log(f"$ {' '.join(cmd)}")
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
                for line in proc.stdout:
                    _native_inst_log(line)
                proc.wait()
                if proc.returncode == 0 and _check_native_spec(sp):
                    _native_inst_log(f"[INSTALLED] {sp['label']}")
                    break
                else:
                    _native_inst_log(f"[WARN] Step finished with exit code {proc.returncode} for {sp['label']}")
        reload_runtime_modules()
        _native_inst_log("[DONE] Runtime modules reloaded!")
    except Exception as e:
        with NATIVE_INST_LOCK:
            NATIVE_INST_STATE["error"] = str(e)
        _native_inst_log(f"[ERROR] {e}")
    finally:
        with NATIVE_INST_LOCK:
            NATIVE_INST_STATE["running"] = False
            NATIVE_INST_STATE["done"] = True
            NATIVE_INST_STATE["current"] = ""


def _get_hybrid_status():
    core_libs = []
    pro_libs = []
    missing = []
    install_steps = []

    for sp in NATIVE_LIB_SPECS:
        ok = _check_native_spec(sp)
        item = {
            "id": sp["id"], "label": sp["label"], "ok": ok, "installed": ok,
            "desc": sp["desc"], "termux_pkg": sp["termux_pkg"], "pip": sp["pip"],
        }
        if sp["group"] == "core":
            core_libs.append(item)
        else:
            pro_libs.append(item)
        if not ok:
            missing.append(sp["id"])
            if sp["termux_pkg"] and not sp["pip"]:
                install_steps.append(f"pkg install -y {sp['termux_pkg']}")
            elif sp["pip"]:
                install_steps.append(f"pip install --prefer-binary {sp['pip']}")

    core_libs.append({
        "id": "fsb5_audio", "label": "FSB5 Vorbis + SOUNDS_JUNE", "ok": True, "installed": True,
        "desc": "169 Vorbis Profiles + IMA-ADPCM + PCM16 + Universal WAV",
    })

    install_cmd = "; ".join(install_steps) if install_steps else "echo 'All native Termux libraries are installed!'"
    with NATIVE_INST_LOCK:
        is_inst = NATIVE_INST_STATE["running"]
        cur_inst = NATIVE_INST_STATE["current"]

    return {
        "mode": "native_termux_v5",
        "apk_libs": core_libs,
        "termux_connected": True,
        "termux_installing": is_inst,
        "termux_current": cur_inst,
        "termux_items": pro_libs,
        "missing": missing,
        "install_cmd": install_cmd,
        "allinone_cmd": install_cmd,
    }



# ==============================================================================
# v5.1 SF2 ANIMATION TRANSFORMER (.bin -> .bytes) & FSB5 AUDIO PLAYER DECODER
# ==============================================================================
def transform_sf2_anim_bytes(raw_bytes: bytes, flip_axis: str = "none", scale: float = 1.0, reverse: bool = False) -> bytes:
    """Exact port of SF2 Animation Transformer (.bin / .bytes): Flip X/Y/Z, Scale, Reverse."""
    if len(raw_bytes) < 4:
        return raw_bytes
    off = 0
    block_count = struct.unpack_from("<i", raw_bytes, off)[0]
    off += 4
    if block_count <= 0 or block_count > 100000:
        return raw_bytes
    frames = []
    for _ in range(block_count):
        if off + 5 > len(raw_bytes):
            return raw_bytes
        padding = raw_bytes[off]
        off += 1
        set_count = struct.unpack_from("<i", raw_bytes, off)[0]
        off += 4
        if set_count < 0 or off + set_count * 12 > len(raw_bytes):
            return raw_bytes
        pts = list(struct.unpack_from(f"<{set_count * 3}f", raw_bytes, off))
        off += set_count * 12
        frames.append((padding, set_count, pts))

    if reverse:
        frames.reverse()

    do_scale = abs(float(scale) - 1.0) > 1e-6
    fx = -1.0 if str(flip_axis) == "0" else 1.0
    fy = -1.0 if str(flip_axis) == "1" else 1.0
    fz = -1.0 if str(flip_axis) == "2" else 1.0
    do_flip = (fx < 0 or fy < 0 or fz < 0)

    out = bytearray()
    out.extend(struct.pack("<i", block_count))
    for padding, set_count, pts in frames:
        out.append(padding)
        out.extend(struct.pack("<i", set_count))
        if do_scale or do_flip:
            s = float(scale)
            sx, sy, sz = s * fx, s * fy, s * fz
            for i in range(0, len(pts), 3):
                pts[i] *= sx
                pts[i + 1] *= sy
                pts[i + 2] *= sz
        out.extend(struct.pack(f"<{set_count * 3}f", *pts))
    return bytes(out)


def _decode_fmod_imaadpcm_to_pcm16(adpcm_data: bytes, channels: int) -> bytes:
    """Pure-Python FMOD FSB5 IMA-ADPCM (mode=7, 36 bytes/ch/64 samples) -> 16-bit PCM."""
    if channels <= 0:
        channels = 1
    blk_stride = 36 * channels
    num_blocks = len(adpcm_data) // blk_stride
    if num_blocks <= 0:
        return b""
    out_samples = []
    for b in range(num_blocks):
        base = b * blk_stride
        preds = []
        sidxs = []
        for ch in range(channels):
            p0, si, _ = struct.unpack_from("<hBB", adpcm_data, base + ch * 4)
            preds.append(p0)
            sidxs.append(max(0, min(88, si)))
        data_off = base + 4 * channels
        ch_out = [[0] * 64 for _ in range(channels)]
        for ch in range(channels):
            pred = preds[ch]
            si = sidxs[ch]
            c_arr = ch_out[ch]
            for j in range(8):
                word_off = data_off + (j * channels + ch) * 4
                for bi in range(4):
                    byte_v = adpcm_data[word_off + bi]
                    for ni in range(2):
                        nib = (byte_v & 0x0F) if ni == 0 else ((byte_v >> 4) & 0x0F)
                        step = IMA_STEP_TABLE[si]
                        diff = step >> 3
                        if nib & 1: diff += step >> 2
                        if nib & 2: diff += step >> 1
                        if nib & 4: diff += step
                        if nib & 8:
                            pred -= diff
                        else:
                            pred += diff
                        if pred > 32767: pred = 32767
                        elif pred < -32768: pred = -32768
                        si += IMA_INDEX_TABLE[nib]
                        if si < 0: si = 0
                        elif si > 88: si = 88
                        c_arr[j * 8 + bi * 2 + ni] = pred
        for k in range(64):
            for ch in range(channels):
                out_samples.append(ch_out[ch][k])
    return struct.pack(f"<{len(out_samples)}h", *out_samples)


def decode_fsb5_to_wav(raw_bytes: bytes) -> bytes:
    """Converts SF2 AudioClip raw bytes (FSB5 PCM16, FSB5 IMA-ADPCM, FSB5 Vorbis, WAV, OGG) into playable WAV."""
    if not raw_bytes:
        raise ValueError("Empty audio data")
    if raw_bytes[:4] == b"RIFF":
        return raw_bytes

    if raw_bytes[:4] == b"FSB5" and len(raw_bytes) >= 68:
        try:
            ver, num_s, sh_sz, name_sz, data_sz, mode = struct.unpack_from("<IIIIII", raw_bytes, 4)
            hdr_sz = 60 if ver == 1 else 64
            data_off = hdr_sz + sh_sz + name_sz
            meta = parse_fsb5_header(raw_bytes)
            ch = int(meta.get("channels") or 1)
            freq = int(meta.get("frequency") or 44100)
            payload = raw_bytes[data_off : data_off + data_sz]
            if mode == 2:  # PCM16
                buf = io.BytesIO()
                with wave.open(buf, "wb") as wf:
                    wf.setnchannels(ch); wf.setsampwidth(2); wf.setframerate(freq)
                    wf.writeframes(payload[: (len(payload) // (2 * ch)) * (2 * ch)])
                return buf.getvalue()
            elif mode == 7:  # FMOD IMA-ADPCM (SOUNDS_JUNE)
                pcm = _decode_fmod_imaadpcm_to_pcm16(payload, ch)
                if pcm:
                    buf = io.BytesIO()
                    with wave.open(buf, "wb") as wf:
                        wf.setnchannels(ch); wf.setsampwidth(2); wf.setframerate(freq)
                        wf.writeframes(pcm)
                    return buf.getvalue()
        except Exception:
            pass

    # Fallback: Native Termux FFmpeg (handles FSB5 Vorbis, OGG, MP3, etc.)
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        with tempfile.TemporaryDirectory() as td:
            in_p = os.path.join(td, "in.fsb")
            out_p = os.path.join(td, "out.wav")
            with open(in_p, "wb") as f:
                f.write(raw_bytes)
            res = subprocess.run(
                [ffmpeg_bin, "-y", "-i", in_p, "-acodec", "pcm_s16le", out_p],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
            if res.returncode == 0 and os.path.isfile(out_p) and os.path.getsize(out_p) > 44:
                return open(out_p, "rb").read()
    raise RuntimeError("Audio preview decode nahi ho paya (FSB5 Vorbis ke liye Termux mein ffmpeg ya vgmstream chahiye)")


def handle_get(handler, parsed, qs):
    if parsed.path == "/api/list_bundles":
        files_out = []
        if os.path.isdir(BASE_DIR):
            for fn in sorted(os.listdir(BASE_DIR)):
                fp = os.path.join(BASE_DIR, fn)
                if not os.path.isfile(fp):
                    continue
                low = fn.lower()
                if low.endswith((".py", ".txt", ".apk", ".json", ".plist", ".xml")) or low == "template.bundle":
                    continue
                sz = os.path.getsize(fp)
                sz_str = f"{sz / (1024*1024):.2f} MB" if sz >= 1024 * 1024 else f"{sz / 1024:.1f} KB"
                files_out.append({"name": fn, "path": fp, "size": sz_str})
        handler.send_json({"files": files_out})

    elif parsed.path == "/api/load_path":
        if UnityPy is None:
            reload_runtime_modules()
        if UnityPy is None:
            return handler.send_json({"error": f"UnityPy load nahi hua: {UNITYPY_IMPORT_ERROR or 'missing dependency'}"}, 500)
        raw_p = qs.get("path", [""])[0]
        p = resolve_bundle_path(raw_p)
        if not os.path.isfile(p):
            return handler.send_json({"error": f"File not found: {raw_p}"}, 404)
        env = UnityPy.load(p)
        handler.send_json(index_env(env, os.path.basename(p), p))

    elif parsed.path == "/api/inspect":
        pid = qs.get("path_id", [""])[0]
        obj = STATE["obj_map"].get(pid)
        if not obj:
            return handler.send_json({"error": "Object not found"}, 404)
        tname = obj.type.name
        meta, text_preview, name = {}, "", ""
        try:
            tree = obj.read_typetree()
            name = tree.get("m_Name", "")
            if tname == "Texture2D":
                meta = {k: tree.get(k) for k in ("m_Width", "m_Height", "m_TextureFormat", "m_MipCount", "m_CompleteImageSize", "m_StreamData")}
                if pid in STATE["tex_size_override"]:
                    ov_t = STATE["tex_size_override"][pid]
                    meta["m_Width"], meta["m_Height"] = ov_t[0], ov_t[1]
                    meta["m_TextureFormat"] = ov_t[2] if len(ov_t) > 2 else 4
            elif tname == "Sprite":
                ov = STATE["sprite_override"].get(pid)
                meta = {
                    "m_Rect": ov["m_Rect"] if ov and "m_Rect" in ov else tree.get("m_Rect"),
                    "m_Pivot": ov["m_Pivot"] if ov and "m_Pivot" in ov else tree.get("m_Pivot"),
                    "m_PixelsToUnits": tree.get("m_PixelsToUnits"),
                    "texture": tree.get("m_RD", {}).get("texture"),
                }
            elif tname == "Font":
                fdata = tree.get("m_FontData", b"")
                meta = {
                    "m_FontSize": tree.get("m_FontSize"),
                    "m_LineSpacing": tree.get("m_LineSpacing"),
                    "m_FontNames": tree.get("m_FontNames"),
                    "m_FontData_bytes": len(fdata) if hasattr(fdata, "__len__") else 0,
                }
            elif tname == "AudioClip":
                meta = {k: tree.get(k) for k in ("m_Channels", "m_Frequency", "m_BitsPerSample", "m_Length", "m_LoadType", "m_CompressionFormat", "m_PreloadAudioData", "m_Resource")}
                cf = int(tree.get("m_CompressionFormat", -1) or -1)
                codec_lbl = {0: "PCM16", 1: "Vorbis", 2: "IMA-ADPCM"}.get(cf, f"Fmt-{cf}")
                raw_a = _read_audioclip_raw(tree)
                if raw_a[:4] == b"FSB5":
                    try:
                        finfo = parse_fsb5_header(raw_a)
                        codec_lbl = finfo.get("codec_tag", codec_lbl)
                    except Exception:
                        pass
                res_sz = int((tree.get("m_Resource") or {}).get("m_Size", len(raw_a)) or len(raw_a))
                meta["audio_summary"] = {
                    "codec": codec_lbl,
                    "duration_sec": round(float(tree.get("m_Length", 0) or 0), 2),
                    "frequency_hz": int(tree.get("m_Frequency", 0) or 0),
                    "channels": int(tree.get("m_Channels", 0) or 0),
                    "size_kb": round(res_sz / 1024.0, 1),
                    "load_type": {0: "DecompressOnLoad", 1: "CompressedInMemory", 2: "Streaming"}.get(int(tree.get("m_LoadType", 0) or 0), str(tree.get("m_LoadType"))),
                }
            elif tname == "TextAsset":
                sc = tree.get("m_Script", "")
                if isinstance(sc, str):
                    raw_b = sc.encode("utf-8", "surrogateescape")
                    if all(32 <= b < 127 or b in (9, 10, 13) for b in raw_b[:200]):
                        text_preview = sc[:1500]
                        meta["is_text"] = True
                        meta["full_text"] = sc[:524288]
                        meta["byte_size"] = len(raw_b)
                    else:
                        meta["is_text"] = False
                        meta["byte_size"] = len(raw_b)
                        text_preview = f"<Binary TextAsset (.bytes): {len(raw_b)} bytes>\nHex: {raw_b[:96].hex(' ')}"
                else:
                    raw_b = bytes(sc)
                    meta["is_text"] = False
                    meta["byte_size"] = len(raw_b)
                    text_preview = f"<Binary TextAsset (.bytes): {len(raw_b)} bytes>\nHex: {raw_b[:96].hex(' ')}"
            elif tname == "AssetBundle":
                meta = {
                    "m_AssetBundleName": tree.get("m_AssetBundleName"),
                    "m_PreloadTable_count": len(tree.get("m_PreloadTable", [])),
                    "m_Container_count": len(tree.get("m_Container", [])),
                    "sample_paths": [c[0] for c in tree.get("m_Container", [])[:25]],
                }
        except Exception as e:
            meta = {"error": str(e)}
        handler.send_json({
            "path_id": pid, "type": tname, "name": name,
            "has_image": tname in ("Texture2D", "Sprite"),
            "text": text_preview, "meta": meta,
        })

    elif parsed.path == "/api/font_ref_info":
        handler.send_json(load_maja_ref())

    elif parsed.path == "/api/image":
        pid = qs.get("path_id", [""])[0]
        thumb_sz = int(qs.get("thumb", ["0"])[0] or 0)
        obj = STATE["obj_map"].get(pid)
        try:
            img = decode_object_image(obj)
            if thumb_sz > 0 and (img.width > thumb_sz or img.height > thumb_sz):
                img = img.copy()
                img.thumbnail((thumb_sz, thumb_sz))
            buf = io.BytesIO()
            img.save(buf, format="PNG", compress_level=1 if thumb_sz > 0 else 6)
            img_bytes = buf.getvalue()
            handler.send_response(200)
            handler.send_header("Content-Type", "image/png")
            handler.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            handler.send_header("Content-Length", str(len(img_bytes)))
            handler.end_headers()
            handler.wfile.write(img_bytes)
        except Exception as e:
            svg_bytes = make_placeholder_svg("Preview Error", str(e)[:45])
            handler.send_response(200)
            handler.send_header("Content-Type", "image/svg+xml")
            handler.send_header("Content-Length", str(len(svg_bytes)))
            handler.end_headers()
            handler.wfile.write(svg_bytes)

    elif parsed.path == "/api/export_plist":
        pid = qs.get("path_id", [""])[0]
        tex_obj = STATE["obj_map"].get(pid)
        if not tex_obj or tex_obj.type.name != "Texture2D":
            return handler.send_json({"error": "Texture2D not found"}, 404)
        tdata = tex_obj.read()
        if pid in STATE["tex_size_override"]:
            tw, th = STATE["tex_size_override"][pid][0], STATE["tex_size_override"][pid][1]
        else:
            tw = int(getattr(tdata, "m_Width", 0) or 0)
            th = int(getattr(tdata, "m_Height", 0) or 0)
        tname = getattr(tdata, "m_Name", "atlas") or "atlas"
        target_pid = int(pid)
        frames_out = {}
        for obj in STATE["env"].objects:
            if obj.type.name == "Sprite":
                stree = obj.read_typetree()
                if stree.get("m_RD", {}).get("texture", {}).get("m_PathID") == target_pid:
                    sname = stree.get("m_Name", f"sprite_{obj.path_id}")
                    ov = STATE["sprite_override"].get(str(obj.path_id))
                    r = ov["m_Rect"] if ov and "m_Rect" in ov else stree.get("m_Rect", {})
                    rx, ry = int(round(float(r.get("x", 0)))), int(round(float(r.get("y", 0))))
                    rw, rh = int(round(float(r.get("width", 0)))), int(round(float(r.get("height", 0))))
                    py = max(0, th - ry - rh)
                    frames_out[f"{sname}.png"] = {
                        "frame": f"{{{{{rx},{py}}},{{{rw},{rh}}}}}",
                        "offset": "{0,0}",
                        "rotated": False,
                        "sourceColorRect": f"{{{{0,0}},{{{rw},{rh}}}}}",
                        "sourceSize": f"{{{rw},{rh}}}",
                    }
        plist_bytes = plistlib.dumps({
            "frames": frames_out,
            "metadata": {"format": 2, "realTextureFileName": f"{tname}.png", "size": f"{{{tw},{th}}}", "textureFileName": f"{tname}.png"},
        })
        handler.send_response(200)
        handler.send_header("Content-Type", "application/xml")
        handler.send_header("Content-Length", str(len(plist_bytes)))
        handler.end_headers()
        handler.wfile.write(plist_bytes)

    elif parsed.path == "/api/raw":
        pid = qs.get("path_id", [""])[0]
        obj = STATE["obj_map"].get(pid)
        try:
            raw_bytes = b""
            if obj.type.name == "TextAsset":
                sc = obj.read_typetree().get("m_Script", "")
                raw_bytes = sc.encode("utf-8", "surrogateescape") if isinstance(sc, str) else bytes(sc)
            elif obj.type.name == "Font":
                raw_bytes = bytes(obj.read_typetree().get("m_FontData", b""))
            elif obj.type.name == "AudioClip":
                tree = obj.read_typetree()
                res_info = tree.get("m_Resource") or {}
                src_name = os.path.basename(res_info.get("m_Source", "")) if isinstance(res_info, dict) else ""
                if src_name and STATE["env"] and src_name in STATE["env"].file.files:
                    rf = STATE["env"].file.files[src_name]
                    rb = bytes(rf.bytes) if hasattr(rf, "bytes") else bytes(rf.save())
                    off = int(res_info.get("m_Offset", 0) or 0)
                    sz = int(res_info.get("m_Size", 0) or 0)
                    if sz > 0:
                        raw_bytes = rb[off:off + sz]
                if not raw_bytes:
                    data = obj.read()
                    if getattr(data, "m_AudioData", None):
                        raw_bytes = bytes(data.m_AudioData)
            handler.send_response(200)
            handler.send_header("Content-Type", "application/octet-stream")
            handler.send_header("Content-Length", str(len(raw_bytes)))
            handler.end_headers()
            handler.wfile.write(raw_bytes)
        except Exception:
            handler.send_response(404)
            handler.end_headers()

    elif parsed.path == "/api/play_audio":
        pid = qs.get("path_id", [""])[0]
        obj = STATE["obj_map"].get(pid)
        if not obj or obj.type.name != "AudioClip":
            return handler.send_json({"error": "AudioClip not found"}, 404)
        try:
            tree = obj.read_typetree()
            raw_a = _read_audioclip_raw(tree)
            if not raw_a:
                data = obj.read()
                if getattr(data, "m_AudioData", None):
                    raw_a = bytes(data.m_AudioData)
            wav_b = decode_fsb5_to_wav(raw_a)
            handler.send_response(200)
            handler.send_header("Content-Type", "audio/wav")
            handler.send_header("Content-Length", str(len(wav_b)))
            handler.send_header("Accept-Ranges", "bytes")
            handler.end_headers()
            handler.wfile.write(wav_b)
        except Exception as e:
            handler.send_json({"error": str(e)}, 422)

    elif parsed.path == "/api/export":
        env = STATE["env"]
        if not env:
            return handler.send_json({"error": "No bundle loaded"}, 400)
        packed = env.file.save(packer="lz4")
        handler.send_response(200)
        handler.send_header("Content-Type", "application/octet-stream")
        handler.send_header("Content-Length", str(len(packed)))
        handler.end_headers()
        handler.wfile.write(packed)

    elif parsed.path == "/api/save_sd":
        env = STATE["env"]
        if not env:
            return handler.send_json({"error": "No bundle loaded"}, 400)
        fname_save = qs.get("fname", [""])[0].strip()
        do_bak = qs.get("backup", ["1"])[0] != "0"
        out_path = os.path.join(BASE_DIR, os.path.basename(fname_save)) if fname_save else qs.get("out_path", [os.path.join(BASE_DIR, "edited_bundle.unity3d")])[0]
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        bak_path = _create_auto_backup(out_path) if do_bak else None
        packed = env.file.save(packer="lz4")
        with open(out_path, "wb") as f:
            f.write(packed)
        bak_note = f" | Backup: {os.path.basename(bak_path)}" if bak_path else ""
        handler.send_json({"status": f"Saved ({len(packed):,} bytes) to {out_path}{bak_note}", "backup": bak_path or ""})

    elif parsed.path == "/api/hybrid_status":
        handler.send_json(_get_hybrid_status())

    elif parsed.path == "/api/backups":
        handler.send_json({"backups": _list_backups()})

    elif parsed.path == "/api/list_mdl_xmls":
        xmls = []
        if os.path.isdir(BASE_DIR):
            for fn in sorted(os.listdir(BASE_DIR)):
                fp = os.path.join(BASE_DIR, fn)
                if os.path.isfile(fp) and fn.lower().endswith((".xml", ".mdl")):
                    sz = os.path.getsize(fp)
                    xmls.append({"name": fn, "stem": os.path.splitext(fn)[0], "path": fp, "size": f"{sz/1024:.1f} KB"})
        handler.send_json({"files": xmls})

    elif parsed.path == "/api/termux_install_status":
        with NATIVE_INST_LOCK:
            handler.send_json({
                "running": NATIVE_INST_STATE["running"],
                "done": NATIVE_INST_STATE["done"],
                "current": NATIVE_INST_STATE["current"],
                "error": NATIVE_INST_STATE["error"],
                "logs": list(NATIVE_INST_STATE["logs"]),
            })
    else:
        return False
    return True


def handle_post(handler, parsed, qs, body):
    if parsed.path == "/api/load_upload":
        if UnityPy is None:
            reload_runtime_modules()
        if UnityPy is None:
            return handler.send_json({"error": f"UnityPy load nahi hua: {UNITYPY_IMPORT_ERROR or 'missing dependency'}"}, 500)
        fname = qs.get("name", ["bundle.unity3d"])[0]
        env = UnityPy.load(body)
        handler.send_json(index_env(env, fname))

    elif parsed.path == "/api/rename":
        pid = qs.get("path_id", [""])[0]
        obj = STATE["obj_map"].get(pid)
        if not obj:
            return handler.send_json({"error": "Object not found"}, 404)
        req = json.loads(body.decode("utf-8"))
        new_name = str(req.get("new_name", "")).strip()
        if not new_name:
            return handler.send_json({"error": "Empty name"}, 400)
        if obj.type.name == "Texture2D":
            data = obj.read()
            data.m_Name = new_name
            data.save()
        else:
            tree = obj.read_typetree()
            tree["m_Name"] = new_name
            if obj.type.name == "AssetBundle":
                tree["m_AssetBundleName"] = new_name
            obj.save_typetree(tree)

        if req.get("sync_container") and STATE["env"]:
            for ab in STATE["env"].objects:
                if ab.type.name == "AssetBundle":
                    ab_tree = ab.read_typetree()
                    changed = False
                    target_pid = int(pid)
                    container = list(ab_tree.get("m_Container", []))
                    for i, entry in enumerate(container):
                        if entry[1].get("asset", {}).get("m_PathID") == target_pid:
                            old_path = entry[0]
                            new_path = f"{old_path.rsplit('/', 1)[0]}/{new_name}" if "/" in old_path else new_name
                            container[i] = (new_path, entry[1])
                            changed = True
                    if changed:
                        ab_tree["m_Container"] = container
                        ab.save_typetree(ab_tree)
                    break
        handler.send_json({"status": f"Renamed to '{new_name}'!"})

    elif parsed.path == "/api/edit_sprite":
        pid = qs.get("path_id", [""])[0]
        obj = STATE["obj_map"].get(pid)
        if not obj or obj.type.name != "Sprite":
            return handler.send_json({"error": "Sprite not found"}, 404)
        req = json.loads(body.decode("utf-8"))
        x, y, w, h = float(req["x"]), float(req["y"]), float(req["width"]), float(req["height"])
        px, py = float(req.get("px", 0.5)), float(req.get("py", 0.5))
        stree = obj.read_typetree()
        ppu = float(stree.get("m_PixelsToUnits", 1.0)) or 1.0
        vbytes, hw, hh = build_quad_vertex_data(w, h, ppu)
        stree["m_Rect"] = {"x": x, "y": y, "width": w, "height": h}
        stree["m_Pivot"] = {"x": px, "y": py}
        rd = stree["m_RD"]
        rd["textureRect"] = {"x": x, "y": y, "width": w, "height": h}
        rd["uvTransform"] = {"x": ppu, "y": x + w * 0.5, "z": ppu, "w": y + h * 0.5}
        if rd.get("m_SubMeshes"):
            rd["m_SubMeshes"][0]["localAABB"] = {"m_Center": {"x": 0.0, "y": 0.0, "z": 0.0}, "m_Extent": {"x": hw, "y": hh, "z": 0.0}}
        if "m_VertexData" in rd:
            rd["m_VertexData"]["m_VertexCount"] = 4
            rd["m_VertexData"]["m_DataSize"] = vbytes
        obj.save_typetree(stree)
        STATE["sprite_override"][pid] = {"m_Rect": {"x": x, "y": y, "width": w, "height": h}, "m_Pivot": {"x": px, "y": py}}
        handler.send_json({"status": "Sprite Rect & UV updated!"})

    elif parsed.path == "/api/apply_plist":
        pid = qs.get("path_id", [""])[0]
        tex_obj = STATE["obj_map"].get(pid)
        if not tex_obj or tex_obj.type.name != "Texture2D":
            return handler.send_json({"error": "Texture2D not found"}, 404)
        with UNITY_LOCK:
            tdata = tex_obj.read()
            tname_low = (getattr(tdata, "m_Name", "") or "").strip().lower()
            if pid in STATE["tex_size_override"]:
                tw, th = STATE["tex_size_override"][pid][0], STATE["tex_size_override"][pid][1]
            else:
                tw, th = int(getattr(tdata, "m_Width", 0) or 0), int(getattr(tdata, "m_Height", 0) or 0)
            if tw <= 0 or th <= 0:
                return handler.send_json({"error": "Invalid Texture size"}, 400)
            frames = parse_plist_frames(body, tw, th)
            if not frames:
                return handler.send_json({"error": "No valid frames found in .plist"}, 400)

            def _norm_key(s):
                s = re.sub(r"\.(png|jpg|jpeg)$", "", s.strip().lower()).rsplit("/", 1)[-1]
                if tname_low and (s.startswith(tname_low + ".") or s.startswith(tname_low + "_")):
                    s = s[len(tname_low) + 1:]
                return re.sub(r"[^a-z0-9]+", "", s)

            frame_by_exact, frame_by_short, frame_by_norm = {}, {}, {}
            for fr in frames:
                nm = fr["name"].lower()
                frame_by_exact[nm] = fr
                frame_by_short[nm.rsplit(".", 1)[-1].rsplit("/", 1)[-1]] = fr
                frame_by_norm[_norm_key(nm)] = fr

            target_pid = int(pid)
            updated = total_linked = 0
            unmatched = []
            for obj in STATE["env"].objects:
                if obj.type.name != "Sprite":
                    continue
                stree = obj.read_typetree()
                if stree.get("m_RD", {}).get("texture", {}).get("m_PathID") != target_pid:
                    continue
                total_linked += 1
                sname = (stree.get("m_Name") or "").strip()
                sl = sname.lower()
                fr = frame_by_exact.get(sl) or frame_by_short.get(sl.rsplit(".", 1)[-1].rsplit("/", 1)[-1]) or frame_by_norm.get(_norm_key(sname))
                if not fr:
                    unmatched.append(sname)
                    continue
                ppu = float(stree.get("m_PixelsToUnits", 100.0)) or 100.0
                piv = stree.get("m_Pivot") or {"x": 0.5, "y": 0.5}
                px, py = float(piv.get("x", 0.5)), float(piv.get("y", 0.5))
                apply_sprite_rect_meta(stree, sname, fr["x"], fr["y"], fr["w"], fr["h"], target_pid, ppu=ppu, px=px, py=py)
                obj.save_typetree(stree)
                STATE["sprite_override"][str(obj.path_id)] = {
                    "m_Rect": {"x": float(fr["x"]), "y": float(fr["y"]), "width": float(fr["w"]), "height": float(fr["h"])},
                    "m_Pivot": {"x": px, "y": py},
                }
                updated += 1
        msg = f"Smart Plist Applied! Updated {updated} / {total_linked} Sprites ({tw}x{th})."
        if unmatched:
            msg += " Unmatched: " + ", ".join(unmatched[:5])
        handler.send_json({"status": msg, "updated": updated, "total": total_linked})

    elif parsed.path == "/api/replace":
        pid = qs.get("path_id", [""])[0]
        obj = STATE["obj_map"].get(pid)
        if not obj:
            return handler.send_json({"error": "Object not found"}, 404)
        tname = obj.type.name
        extra_msg = ""
        if tname == "Texture2D":
            img = Image.open(io.BytesIO(body)).convert("RGBA")
            tfmt = qs.get("tex_format", ["RGBA32"])[0]
            with UNITY_LOCK:
                final_fmt = apply_texture_smart(obj, img, tex_fmt=tfmt)
                STATE["img_cache"][pid] = img
                STATE["tex_size_override"][pid] = (img.size[0], img.size[1], final_fmt)
            extra_msg = f" ({img.size[0]}x{img.size[1]}, fmt={final_fmt})"
        elif tname == "Font":
            font_data = body
            if qs.get("autoscale", ["1"])[0] == "1":
                mult = float(qs.get("scale_mult", ["1.0"])[0] or 1.0)
                font_data, sinfo = autoscale_ttf_bytes(body, user_mult=mult)
                extra_msg = f" (Auto-scaled {sinfo['scale']}x: UPM {sinfo['old_upm']}->{sinfo['new_upm']})"
            tree = obj.read_typetree()
            tree["m_FontData"] = list(font_data)
            obj.save_typetree(tree)
        elif tname == "TextAsset":
            tree = obj.read_typetree()
            tree["m_Script"] = body.decode("utf-8", "surrogateescape")
            obj.save_typetree(tree)
        elif tname == "AudioClip":
            fname_a = qs.get("fname", ["clip.ogg"])[0]
            amode = qs.get("audio_mode", ["auto_adpcm"])[0]
            fsb_bytes, ameta = convert_audio_to_fsb5(body, fname_a, audio_mode=amode)
            tree = obj.read_typetree()
            tree["m_LoadType"] = 0
            tree["m_Channels"] = int(ameta["channels"])
            tree["m_Frequency"] = int(ameta["frequency"])
            tree["m_BitsPerSample"] = int(ameta["bits_per_sample"])
            tree["m_Length"] = float(ameta["length"])
            tree["m_IsTrackerFormat"] = False
            tree["m_Ambisonic"] = False
            tree["m_SubsoundIndex"] = 0
            tree["m_PreloadAudioData"] = bool(ameta.get("compression_format") == 1)
            tree["m_LoadInBackground"] = False
            tree["m_Legacy3D"] = True
            tree["m_CompressionFormat"] = int(ameta["compression_format"])
            res_info = tree.get("m_Resource")
            if isinstance(res_info, dict) and res_info.get("m_Source"):
                src_name = os.path.basename(res_info["m_Source"])
                res_file = STATE["env"].file.files.get(src_name)
                if res_file is not None:
                    rbuf = bytearray(bytes(res_file.bytes) if hasattr(res_file, "bytes") else b"")
                    new_offset = append_aligned_resource(rbuf, fsb_bytes, 32)
                    res_file.bytes = bytes(rbuf)
                    res_info["m_Offset"] = new_offset
                    res_info["m_Size"] = len(fsb_bytes)
                    obj.save_typetree(tree)
                    extra_msg = f" ({ameta.get('codec_tag', 'FSB5')} {ameta['frequency']}Hz, {len(fsb_bytes)/1024:.1f} KB)"
        handler.send_json({"status": f"{tname} replaced successfully!{extra_msg}"})

    elif parsed.path == "/api/extract_all":
        req = json.loads(body.decode("utf-8")) if body else {}
        out_dir, counts = extract_all_assets_to_folder(req.get("out_dir") or None)
        handler.send_json({
            "out_dir": out_dir,
            "counts": counts,
            "status": f"Extracted to {out_dir} | Tex:{counts['textures']}, Plist:{counts['plists']}, Txt:{counts['texts']}, Aud:{counts['audio']}, Font:{counts['fonts']}",
        })

    elif parsed.path == "/api/batch_replace":
        req = json.loads(body.decode("utf-8"))
        st = batch_replace_from_folder(
            req.get("folder_path", ""),
            tex_format=req.get("tex_format", "RGBA32"),
            audio_mode=req.get("audio_mode", "auto_adpcm"),
            font_autoscale=bool(req.get("font_autoscale", True)),
        )
        tot = st["textures"] + st["texts"] + st["audio"] + st["fonts"]
        handler.send_json({
            "stats": st,
            "status": f"Batch Replace Done! Matched: {tot} (Tex:{st['textures']}, Aud:{st['audio']}, Txt:{st['texts']}, Font:{st['fonts']}) | Unmatched: {st['unmatched']}",
        })

    elif parsed.path == "/api/add_asset":
        kind = qs.get("kind", ["Texture2D"])[0]
        aname = qs.get("name", ["new_asset"])[0].strip() or "new_asset"
        cpath = qs.get("path", [aname])[0].strip() or aname
        orig_fn = qs.get("fname", [""])[0]
        tfmt = qs.get("tex_format", ["RGBA32"])[0]
        amode = qs.get("audio_mode", ["auto_adpcm"])[0]
        ppu = float(qs.get("ppu", ["100.0"])[0] or 100.0)
        pids, new_items = add_asset_to_loaded_bundle(kind, aname, cpath, body, orig_filename=orig_fn, tex_format=tfmt, audio_mode=amode, ppu=ppu)
        handler.send_json({"status": f"Added {kind} '{aname}' (PathIDs: {pids}) -> {cpath}", "items": new_items})

    elif parsed.path == "/api/delete_asset":
        pid = qs.get("path_id", [""])[0]
        tname, new_items = delete_asset_from_loaded_bundle(pid)
        handler.send_json({"status": f"Deleted {tname} (PathID {pid}) from loaded bundle!", "items": new_items})

    elif parsed.path == "/api/edit_image":
        pid = qs.get("path_id", [""])[0]
        req = json.loads(body.decode("utf-8"))
        w, h, final_fmt = edit_loaded_texture_image(pid, req.get("op", ""), req)
        handler.send_json({"status": f"Image updated ({req.get('op')}) -> {w}x{h}, fmt={final_fmt}!"})

    elif parsed.path == "/api/calibrate_font":
        fname = qs.get("fname", ["MAJA_LOVE.ttf"])[0]
        m = measure_ttf_bytes(body)
        m["source"] = fname
        with open(MAJA_REF_FILE, "w", encoding="utf-8") as f:
            json.dump(m, f, indent=2)
        handler.send_json({"status": f"MAJA_LOVE Reference calibrated from {fname}! (UPM={m['upm']}, CapRatio={m['cap_ratio']:.3f})"})

    elif parsed.path == "/api/scale_font":
        mult = float(qs.get("scale_mult", ["1.0"])[0] or 1.0)
        scaled_bytes, sinfo = autoscale_ttf_bytes(body, user_mult=mult)
        handler.send_response(200)
        handler.send_header("Content-Type", "application/octet-stream")
        handler.send_header("X-Scale-Info", f"Scale {sinfo['scale']}x | UPM {sinfo['old_upm']}->{sinfo['new_upm']}")
        handler.send_header("Content-Length", str(len(scaled_bytes)))
        handler.end_headers()
        handler.wfile.write(scaled_bytes)

    elif parsed.path == "/api/pack_folder":
        req = json.loads(body.decode("utf-8"))
        out_f, sz, cnts, man_f = pack_folder_fast(
            req["folder_path"],
            req.get("bundle_name", "CUSTOM_BUNDLE"),
            tex_fmt=req.get("tex_format", "ASTC_4x4"),
            audio_mode=req.get("audio_mode", "auto_adpcm"),
            custom_prefix=req.get("custom_prefix", ""),
        )
        mb = sz / (1024 * 1024)
        handler.send_json({
            "status": f"Packed {os.path.basename(out_f)} ({mb:.2f} MB) | Tex:{cnts['tex']} Spr:{cnts['spr']} Aud:{cnts['aud']} (Vorbis:{cnts['vorbis']}, PCM:{cnts['pcm']}) Files:{cnts['txt']}"
        })

    elif parsed.path == "/api/create_bundle":
        if UnityPy is None:
            reload_runtime_modules()
        if UnityPy is None:
            return handler.send_json({"error": f"UnityPy load nahi hua: {UNITYPY_IMPORT_ERROR}"}, 500)
        req = json.loads(body.decode("utf-8"))
        raw_tpl = req["template_path"]
        tpl_path = resolve_bundle_path(raw_tpl)
        bname = req["bundle_name"]
        tex_fmt = req.get("tex_format", "ASTC_4x4")
        audio_mode = req.get("audio_mode", "auto_adpcm")
        ppu = float(req.get("ppu", 100.0)) or 100.0
        save_direct = bool(req.get("save_direct", False))
        img_entries = req.get("images", [])
        txt_entries = req.get("texts", [])
        aud_entries = req.get("audios", [])
        atlas_list = list(req.get("atlases") or [])
        if req.get("atlas"):
            atlas_list.append(req["atlas"])

        if os.path.isfile(tpl_path):
            env = UnityPy.load(tpl_path)
        elif EMBEDDED_TEMPLATE_B64:
            env = UnityPy.load(zlib.decompress(base64.b64decode(EMBEDDED_TEMPLATE_B64)))
        else:
            return handler.send_json({"error": f"Template not found: {raw_tpl}"}, 404)
        sf = next(f for f in env.file.files.values() if hasattr(f, "objects"))
        env.file.files = {sf.name: sf}

        ab_obj = next(o for o in sf.objects.values() if o.type.name == "AssetBundle")
        tpl_tex = next((o for o in sf.objects.values() if o.type.name == "Texture2D"), None)
        tpl_spr = next((o for o in sf.objects.values() if o.type.name == "Sprite"), None)
        tpl_txt = next((o for o in sf.objects.values() if o.type.name == "TextAsset"), None)
        tpl_aud = next((o for o in sf.objects.values() if o.type.name == "AudioClip"), None)

        base_spr_tree = tpl_spr.read_typetree() if tpl_spr else None
        base_txt_tree = tpl_txt.read_typetree() if tpl_txt else None
        base_aud_tree = tpl_aud.read_typetree() if tpl_aud else None

        def clone_obj(tpl_o, pid):
            cloned = copy.copy(tpl_o)
            cloned.path_id = pid
            sf.objects[pid] = cloned
            return cloned

        new_cab = "CAB-" + uuid.uuid4().hex
        ress_buf = bytearray()
        res_audio_buf = bytearray()
        existing_pids = set(sf.objects.keys())
        keep_ids = {ab_obj.path_id}
        preload, container = [], []
        next_pid = max(existing_pids) + 1 if existing_pids else 2
        vorb_cnt = pcm_cnt = 0

        for item in img_entries:
            img = Image.open(io.BytesIO(base64.b64decode(item["b64"]))).convert("RGBA")
            w, h = img.size
            tex_pid, spr_pid = next_pid, next_pid + 1
            next_pid += 2
            tex_obj, spr_obj = clone_obj(tpl_tex, tex_pid), clone_obj(tpl_spr, spr_pid)
            aname = item["name"]
            apply_texture_smart(tex_obj, img, tex_fmt=tex_fmt, new_name=aname, stream_buf=ress_buf, cab_name=new_cab)
            stree = copy.deepcopy(base_spr_tree)
            apply_sprite_meta(stree, aname, w, h, tex_pid, ppu=ppu)
            spr_obj.save_typetree(stree)
            idx = len(preload)
            preload.extend([{"m_FileID": 0, "m_PathID": spr_pid}, {"m_FileID": 0, "m_PathID": tex_pid}])
            container.append([item["path"], {"preloadIndex": idx, "preloadSize": 2, "asset": {"m_FileID": 0, "m_PathID": tex_pid}}])
            container.append([item["path"], {"preloadIndex": idx, "preloadSize": 2, "asset": {"m_FileID": 0, "m_PathID": spr_pid}}])
            keep_ids.update((tex_pid, spr_pid))

        for titem in txt_entries:
            txt_pid = next_pid
            next_pid += 1
            txt_obj = clone_obj(tpl_txt, txt_pid)
            raw_t = base64.b64decode(titem["b64"])
            ttree = copy.deepcopy(base_txt_tree)
            ttree["m_Name"] = titem["name"]
            ttree["m_Script"] = raw_t.decode("utf-8", "surrogateescape")
            txt_obj.save_typetree(ttree)
            idx = len(preload)
            preload.append({"m_FileID": 0, "m_PathID": txt_pid})
            container.append([titem["path"], {"preloadIndex": idx, "preloadSize": 1, "asset": {"m_FileID": 0, "m_PathID": txt_pid}}])
            keep_ids.add(txt_pid)

        for atlas_req in atlas_list:
            if not atlas_req or not atlas_req.get("frames"):
                continue
            a_img = Image.open(io.BytesIO(base64.b64decode(atlas_req["b64"]))).convert("RGBA")
            a_name, a_path = atlas_req["name"], atlas_req["path"]
            a_ppu = float(atlas_req.get("ppu", 1.0)) or 1.0
            a_frames = atlas_req["frames"]
            tex_pid = next_pid
            next_pid += 1
            tex_obj = clone_obj(tpl_tex, tex_pid)
            apply_texture_smart(tex_obj, a_img, tex_fmt=tex_fmt, new_name=a_name, stream_buf=ress_buf, cab_name=new_cab)
            keep_ids.add(tex_pid)
            idx = len(preload)
            psize = 1 + len(a_frames)
            preload.append({"m_FileID": 0, "m_PathID": tex_pid})
            container.append([a_path, {"preloadIndex": idx, "preloadSize": psize, "asset": {"m_FileID": 0, "m_PathID": tex_pid}}])
            for fr in a_frames:
                spr_pid = next_pid
                next_pid += 1
                spr_obj = clone_obj(tpl_spr, spr_pid)
                stree = copy.deepcopy(base_spr_tree)
                apply_sprite_rect_meta(stree, fr["name"], float(fr.get("x", 0)), float(fr.get("y", 0)), float(fr.get("w", 1)), float(fr.get("h", 1)), tex_pid, ppu=a_ppu)
                spr_obj.save_typetree(stree)
                preload.append({"m_FileID": 0, "m_PathID": spr_pid})
                container.append([a_path, {"preloadIndex": idx, "preloadSize": psize, "asset": {"m_FileID": 0, "m_PathID": spr_pid}}])
                keep_ids.add(spr_pid)

        for aitem in aud_entries:
            aud_pid = next_pid
            next_pid += 1
            aud_obj = clone_obj(tpl_aud, aud_pid)
            raw_a = base64.b64decode(aitem["b64"])
            fsb_bytes, ameta = convert_audio_to_fsb5(raw_a, aitem.get("origName", "clip.ogg"), audio_mode=audio_mode)
            if ameta.get("compression_format") == 1:
                vorb_cnt += 1
            else:
                pcm_cnt += 1
            a_off = append_aligned_resource(res_audio_buf, fsb_bytes, 32)
            atree = copy.deepcopy(base_aud_tree)
            apply_audioclip_typetree(atree, aitem["name"], ameta, new_cab, a_off, len(fsb_bytes))
            aud_obj.save_typetree(atree)
            idx = len(preload)
            preload.append({"m_FileID": 0, "m_PathID": aud_pid})
            container.append([aitem["path"], {"preloadIndex": idx, "preloadSize": 1, "asset": {"m_FileID": 0, "m_PathID": aud_pid}}])
            keep_ids.add(aud_pid)

        ab_tree = ab_obj.read_typetree()
        ab_tree["m_Name"] = bname
        ab_tree["m_AssetBundleName"] = bname
        ab_tree["m_PreloadTable"] = preload
        ab_tree["m_Container"] = container
        ab_obj.save_typetree(ab_tree)

        for pid in list(sf.objects.keys()):
            if pid not in keep_ids:
                del sf.objects[pid]

        sf.name = new_cab
        new_files = {new_cab: sf}
        if len(ress_buf) > 0:
            new_files[f"{new_cab}.resS"] = RawStreamFile(bytes(ress_buf))
        if len(res_audio_buf) > 0:
            new_files[f"{new_cab}.resource"] = RawStreamFile(bytes(res_audio_buf))
        env.file.files = new_files
        packed = env.file.save(packer="lz4")
        mb = len(packed) / (1024 * 1024)
        aud_note = f" | Audio(Vorbis:{vorb_cnt}, PCM:{pcm_cnt})" if aud_entries else ""
        print(f"[CreateBundle] Done! {bname} -> {mb:.2f} MB{aud_note}")

        if save_direct:
            out_file = os.path.join(BASE_DIR, os.path.basename(bname))
            os.makedirs(BASE_DIR, exist_ok=True)
            bak_p = _create_auto_backup(out_file)
            with open(out_file, "wb") as f:
                f.write(packed)
            bak_note = f" | Backup: {os.path.basename(bak_p)}" if bak_p else ""
            return handler.send_json({"status": f"Saved {out_file} ({mb:.2f} MB){aud_note}{bak_note}!"})

        handler.send_response(200)
        handler.send_header("Content-Type", "application/octet-stream")
        handler.send_header("Content-Length", str(len(packed)))
        handler.end_headers()
        handler.wfile.write(packed)
    elif parsed.path == "/api/restore_backup":
        req = json.loads(body.decode("utf-8") or "{}")
        bak_file = os.path.basename(req.get("file", ""))
        bdir = os.path.join(BASE_DIR, ".backups")
        src_p = os.path.join(bdir, bak_file)
        if not bak_file or not os.path.isfile(src_p):
            return handler.send_json({"error": "Backup file nahi mili"}, 404)
        parts = bak_file[:-4].rsplit(".", 1)
        orig_name = parts[0] if len(parts) == 2 else bak_file[:-4]
        dst_p = os.path.join(BASE_DIR, orig_name)
        shutil.copy2(src_p, dst_p)
        handler.send_json({"status": f"Restored backup -> {dst_p}"})

    elif parsed.path == "/api/inject_mdl_xml":
        if not STATE.get("env"):
            return handler.send_json({"error": "Pehle koi Bundle load karein (e.g. models bundle)"}, 400)
        req = json.loads(body.decode("utf-8") or "{}")
        xml_path = req.get("xml_path", "")
        if not xml_path or not os.path.isfile(xml_path):
            return handler.send_json({"error": f"XML file nahi mili: {xml_path}"}, 404)
        raw_x = open(xml_path, "rb").read()
        stem = req.get("asset_name", "").strip() or os.path.splitext(os.path.basename(xml_path))[0]
        cpath = req.get("container_path", "").strip() or f"gamedata/models/{stem}"
        # Check if an asset with matching name already exists -> replace it; else add new TextAsset!
        replaced_pid = None
        with UNITY_LOCK:
            for it in STATE["items"]:
                if it["type"] == "TextAsset" and (it["name"].lower() == stem.lower() or os.path.basename(it["path"]).lower() == stem.lower()):
                    obj = STATE["obj_map"].get(it["path_id"])
                    if obj:
                        tree = obj.read_typetree()
                        tree["m_Script"] = raw_x.decode("utf-8", "surrogateescape")
                        obj.save_typetree(tree)
                        replaced_pid = it["path_id"]
                        break
        if replaced_pid:
            handler.send_json({"status": f"Replaced TextAsset '{stem}' (PathID {replaced_pid})! Save Bundle dabakar save karein.", "items": STATE["items"]})
        else:
            pids, new_items = add_asset_to_loaded_bundle("TextAsset", stem, cpath, raw_x, orig_filename=os.path.basename(xml_path))
            handler.send_json({"status": f"Added new MDL XML '{stem}' -> {cpath} ({len(raw_x):,} B)! Save Bundle dabakar save karein.", "items": new_items})

    elif parsed.path == "/api/termux_install":
        req = json.loads(body.decode("utf-8") or "{}")
        pkgs = req.get("packages") or []
        threading.Thread(target=_native_install_worker, args=(pkgs,), daemon=True).start()
        handler.send_json({"via": "helper", "ok": True, "started": True})

    elif parsed.path == "/api/save_text":
        pid = qs.get("path_id", [""])[0]
        obj = STATE["obj_map"].get(pid)
        if not obj or obj.type.name != "TextAsset":
            return handler.send_json({"error": "TextAsset not found"}, 404)
        with UNITY_LOCK:
            tree = obj.read_typetree()
            tree["m_Script"] = body.decode("utf-8", "surrogateescape")
            obj.save_typetree(tree)
        handler.send_json({"status": f"Saved TextAsset ({len(body):,} bytes)! Ab Save Bundle dabayein."})

    elif parsed.path == "/api/transform_anims":
        import zipfile as _zf
        req = json.loads(body.decode("utf-8") or "{}")
        files = req.get("files") or []
        if not files:
            return handler.send_json({"error": "Koi .bin/.bytes file select nahi hui"}, 400)
        axis = str(req.get("flip_axis", "none"))
        scale = float(req.get("scale", 1.0))
        rev = bool(req.get("reverse", False))
        out_fmt = str(req.get("output_format", ".bytes"))
        as_zip = bool(req.get("as_zip", True))
        if as_zip:
            zbuf = io.BytesIO()
            with _zf.ZipFile(zbuf, "w", compression=_zf.ZIP_DEFLATED) as zout:
                for it in files:
                    raw = base64.b64decode(it["b64"])
                    out_b = transform_sf2_anim_bytes(raw, flip_axis=axis, scale=scale, reverse=rev)
                    orig_n = it.get("name", "anim.bin")
                    base_n = re.sub(r"\.(bin|bytes)$", "", orig_n, flags=re.I)
                    ext_m = re.search(r"\.(bin|bytes)$", orig_n, flags=re.I)
                    ext = (ext_m.group(0) if ext_m else ".bin") if out_fmt == "keep" else out_fmt
                    zout.writestr(base_n + ext, out_b)
            zbytes = zbuf.getvalue()
            handler.send_response(200)
            handler.send_header("Content-Type", "application/zip")
            handler.send_header("Content-Disposition", 'attachment; filename="transformed_animations.zip"')
            handler.send_header("Content-Length", str(len(zbytes)))
            handler.end_headers()
            handler.wfile.write(zbytes)
            return
        results = []
        for it in files:
            raw = base64.b64decode(it["b64"])
            out_b = transform_sf2_anim_bytes(raw, flip_axis=axis, scale=scale, reverse=rev)
            orig_n = it.get("name", "anim.bin")
            base_n = re.sub(r"\.(bin|bytes)$", "", orig_n, flags=re.I)
            ext_m = re.search(r"\.(bin|bytes)$", orig_n, flags=re.I)
            ext = (ext_m.group(0) if ext_m else ".bin") if out_fmt == "keep" else out_fmt
            results.append({"name": base_n, "out_name": base_n + ext, "b64": base64.b64encode(out_b).decode("ascii")})
        handler.send_json({"files": results})

    else:
        return False
    return True
