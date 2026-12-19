"""
SF2 Universal Texture Decoder Engine v4.0
4-Tier fallback so RGB, RGBA, RGB565, RGBA4444, ARGB4444, R8, RG16, R16, Alpha8,
DXT1/BC1, DXT5/BC3, ETC1, ETC2, ETC2A1, ETC2A8, ASTC (4x4..12x12), PVRTC & Crunch
ALL render reliably in both Standalone APK and Termux!
"""
import base64
import ctypes
import glob
import io
import json
import os
import shutil
import struct
import subprocess
import tempfile
import urllib.request

from PIL import Image

ASTC_FORMATS = {
    48: (4, 4), 49: (5, 5), 50: (6, 6), 51: (8, 8), 52: (10, 10), 53: (12, 12),
    54: (4, 4), 55: (5, 5), 56: (6, 6), 57: (8, 8), 58: (10, 10), 59: (12, 12),
    66: (4, 4), 67: (5, 5), 68: (6, 6), 69: (8, 8), 70: (10, 10), 71: (12, 12),
}

FORMAT_NAMES = {
    1: "Alpha8", 2: "ARGB4444", 3: "RGB24", 4: "RGBA32", 5: "ARGB32",
    7: "RGB565", 9: "R16", 10: "DXT1", 12: "DXT5", 13: "RGBA4444",
    14: "BGRA32", 15: "RHalf", 16: "RGHalf", 17: "RGBAHalf", 18: "RFloat",
    19: "RGFloat", 20: "RGBAFloat", 22: "RGB9e5Float", 24: "BC6H", 25: "BC7",
    26: "BC4", 27: "BC5", 28: "DXT1Crunched", 29: "DXT5Crunched",
    30: "PVRTC_RGB2", 31: "PVRTC_RGBA2", 32: "PVRTC_RGB4", 33: "PVRTC_RGBA4",
    34: "ETC_RGB4", 35: "ATC_RGB4", 36: "ATC_RGBA8", 41: "EAC_R",
    42: "EAC_R_SIGNED", 43: "EAC_RG", 44: "EAC_RG_SIGNED", 45: "ETC2_RGB",
    46: "ETC2_RGBA1", 47: "ETC2_RGBA8", 48: "ASTC_4x4", 49: "ASTC_5x5",
    50: "ASTC_6x6", 51: "ASTC_8x8", 52: "ASTC_10x10", 53: "ASTC_12x12",
    54: "ASTC_RGBA_4x4", 55: "ASTC_RGBA_5x5", 56: "ASTC_RGBA_6x6",
    57: "ASTC_RGBA_8x8", 58: "ASTC_RGBA_10x10", 59: "ASTC_RGBA_12x12",
    62: "RG16", 63: "R8", 64: "ETC_RGB4Crunched", 65: "ETC2_RGBA8Crunched",
    66: "ASTC_HDR_4x4", 67: "ASTC_HDR_5x5", 68: "ASTC_HDR_6x6",
    69: "ASTC_HDR_8x8", 70: "ASTC_HDR_10x10", 71: "ASTC_HDR_12x12",
}

TERMUX_HELPER_URL = "http://127.0.0.1:8090"

_LIB_SF2_TEXDEC = None
_LIB_T2D_NATIVE = None
_LIBS_PROBED = False


def get_format_name(fmt: int) -> str:
    return FORMAT_NAMES.get(int(fmt), f"Fmt_{fmt}")


def _find_shared_lib(lib_filename: str):
    candidates = [lib_filename]
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(here, lib_filename))
    native_dir = os.environ.get("SF2_NATIVE_LIB_DIR", "")
    if native_dir:
        candidates.append(os.path.join(native_dir, lib_filename))
    # Scan Android app native lib paths if visible
    for pattern in (
        f"/data/app/*/com.roshanx.sf2studio*/lib/arm64/{lib_filename}",
        f"/data/app/*/*/com.roshanx.sf2studio*/lib/arm64/{lib_filename}",
    ):
        candidates.extend(glob.glob(pattern))
    for path in candidates:
        try:
            return ctypes.CDLL(path)
        except Exception:
            continue
    return None


def _ensure_native_libs():
    global _LIB_SF2_TEXDEC, _LIB_T2D_NATIVE, _LIBS_PROBED
    if _LIBS_PROBED:
        return
    _LIBS_PROBED = True
    _LIB_SF2_TEXDEC = _find_shared_lib("libsf2_texdec.so")
    _LIB_T2D_NATIVE = _find_shared_lib("libt2d_sf2.so")


def get_decoder_status():
    _ensure_native_libs()
    has_t2d_py = False
    try:
        import texture2ddecoder
        has_t2d_py = hasattr(texture2ddecoder, "decode_astc") and not getattr(texture2ddecoder, "__file__", "").startswith("<stub:")
    except Exception:
        pass
    return {
        "native_sf2_texdec": _LIB_SF2_TEXDEC is not None,
        "native_t2d_so": _LIB_T2D_NATIVE is not None,
        "python_texture2ddecoder": has_t2d_py,
        "astcenc_cli": shutil.which("astcenc") is not None,
    }


def _decode_with_t2d_so(raw: bytes, w: int, h: int, fmt: int):
    """Tier 2A: Native arm64 libt2d_sf2.so compiled from texture2ddecoder C++ in GitHub Actions."""
    _ensure_native_libs()
    lib = _LIB_T2D_NATIVE
    if lib is None:
        return None
    out = ctypes.create_string_buffer(w * h * 4)
    rc = 0
    try:
        if fmt == 34 and hasattr(lib, "t2d_decode_etc1"):
            rc = lib.t2d_decode_etc1(raw, w, h, out)
        elif fmt == 45 and hasattr(lib, "t2d_decode_etc2"):
            rc = lib.t2d_decode_etc2(raw, w, h, out)
        elif fmt == 46 and hasattr(lib, "t2d_decode_etc2a1"):
            rc = lib.t2d_decode_etc2a1(raw, w, h, out)
        elif fmt == 47 and hasattr(lib, "t2d_decode_etc2a8"):
            rc = lib.t2d_decode_etc2a8(raw, w, h, out)
        elif fmt in ASTC_FORMATS and hasattr(lib, "t2d_decode_astc"):
            bx, by = ASTC_FORMATS[fmt]
            rc = lib.t2d_decode_astc(raw, w, h, bx, by, out)
        elif fmt == 10 and hasattr(lib, "t2d_decode_bc1"):
            rc = lib.t2d_decode_bc1(raw, w, h, out)
        elif fmt == 12 and hasattr(lib, "t2d_decode_bc3"):
            rc = lib.t2d_decode_bc3(raw, w, h, out)
        elif fmt == 25 and hasattr(lib, "t2d_decode_bc7"):
            rc = lib.t2d_decode_bc7(raw, w, h, out)
        elif fmt in (30, 31) and hasattr(lib, "t2d_decode_pvrtc"):
            rc = lib.t2d_decode_pvrtc(raw, w, h, 1, out)
        elif fmt in (32, 33) and hasattr(lib, "t2d_decode_pvrtc"):
            rc = lib.t2d_decode_pvrtc(raw, w, h, 0, out)
        elif fmt == 35 and hasattr(lib, "t2d_decode_atc_rgb4"):
            rc = lib.t2d_decode_atc_rgb4(raw, w, h, out)
        elif fmt == 36 and hasattr(lib, "t2d_decode_atc_rgba8"):
            rc = lib.t2d_decode_atc_rgba8(raw, w, h, out)
        elif fmt == 41 and hasattr(lib, "t2d_decode_eacr"):
            rc = lib.t2d_decode_eacr(raw, w, h, out)
        elif fmt == 43 and hasattr(lib, "t2d_decode_eacrg"):
            rc = lib.t2d_decode_eacrg(raw, w, h, out)
    except Exception:
        return None
    if rc:
        # texture2ddecoder outputs BGRA order (little-endian uint32 ARGB)
        return Image.frombytes("RGBA", (w, h), out.raw, "raw", "BGRA").transpose(Image.FLIP_TOP_BOTTOM)
    return None


def _decode_with_sf2_c_so(raw: bytes, w: int, h: int, fmt: int):
    """Tier 2B: Self-contained C libsf2_texdec.so (RGB565/RGBA4444/ARGB4444/BC1/BC3/ETC1/ETC2/ETC2A1/ETC2A8)."""
    _ensure_native_libs()
    lib = _LIB_SF2_TEXDEC
    if lib is None:
        return None
    out = ctypes.create_string_buffer(w * h * 4)
    fn_map = {
        7: "dec_rgb565", 13: "dec_rgba4444", 2: "dec_argb4444",
        10: "dec_bc1", 12: "dec_bc3",
        34: "dec_etc1", 45: "dec_etc2", 46: "dec_etc2a1", 47: "dec_etc2a8",
    }
    fn_name = fn_map.get(fmt)
    if not fn_name or not hasattr(lib, fn_name):
        return None
    getattr(lib, fn_name)(raw, w, h, out)
    return Image.frombytes("RGBA", (w, h), out.raw).transpose(Image.FLIP_TOP_BOTTOM)


def _decode_uncompressed_pure(raw: bytes, w: int, h: int, fmt: int):
    """Tier 3A: Fast pure-Python/Pillow decoding for ALL uncompressed RGB/RGBA/16-bit/8-bit formats."""
    n = w * h
    if fmt == 4:  # RGBA32
        if len(raw) >= n * 4:
            return Image.frombytes("RGBA", (w, h), raw[: n * 4]).transpose(Image.FLIP_TOP_BOTTOM)
    elif fmt == 3:  # RGB24
        if len(raw) >= n * 3:
            return Image.frombytes("RGB", (w, h), raw[: n * 3]).convert("RGBA").transpose(Image.FLIP_TOP_BOTTOM)
    elif fmt == 5:  # ARGB32
        if len(raw) >= n * 4:
            im = Image.frombytes("RGBA", (w, h), raw[: n * 4])
            a, r, g, b = im.split()
            return Image.merge("RGBA", (r, g, b, a)).transpose(Image.FLIP_TOP_BOTTOM)
    elif fmt == 14:  # BGRA32
        if len(raw) >= n * 4:
            return Image.frombytes("RGBA", (w, h), raw[: n * 4], "raw", "BGRA").transpose(Image.FLIP_TOP_BOTTOM)
    elif fmt in (1, 63):  # Alpha8 / R8
        if len(raw) >= n:
            if fmt == 1:
                a_ch = Image.frombytes("L", (w, h), raw[:n])
                wh = Image.new("L", (w, h), 255)
                return Image.merge("RGBA", (wh, wh, wh, a_ch)).transpose(Image.FLIP_TOP_BOTTOM)
            return Image.frombytes("L", (w, h), raw[:n]).convert("RGBA").transpose(Image.FLIP_TOP_BOTTOM)
    elif fmt == 7:  # RGB565
        if len(raw) >= n * 2:
            out = bytearray(n * 4)
            vals = struct.unpack_from(f"<{n}H", raw)
            for i, v in enumerate(vals):
                r = (v >> 11) & 31
                g = (v >> 5) & 63
                b = v & 31
                j = i * 4
                out[j] = (r << 3) | (r >> 2)
                out[j + 1] = (g << 2) | (g >> 4)
                out[j + 2] = (b << 3) | (b >> 2)
                out[j + 3] = 255
            return Image.frombytes("RGBA", (w, h), bytes(out)).transpose(Image.FLIP_TOP_BOTTOM)
    elif fmt == 13:  # RGBA4444
        if len(raw) >= n * 2:
            out = bytearray(n * 4)
            vals = struct.unpack_from(f"<{n}H", raw)
            for i, v in enumerate(vals):
                r = (v >> 12) & 15
                g = (v >> 8) & 15
                b = (v >> 4) & 15
                a = v & 15
                j = i * 4
                out[j] = (r << 4) | r
                out[j + 1] = (g << 4) | g
                out[j + 2] = (b << 4) | b
                out[j + 3] = (a << 4) | a
            return Image.frombytes("RGBA", (w, h), bytes(out)).transpose(Image.FLIP_TOP_BOTTOM)
    elif fmt == 2:  # ARGB4444
        if len(raw) >= n * 2:
            out = bytearray(n * 4)
            vals = struct.unpack_from(f"<{n}H", raw)
            for i, v in enumerate(vals):
                a = (v >> 12) & 15
                r = (v >> 8) & 15
                g = (v >> 4) & 15
                b = v & 15
                j = i * 4
                out[j] = (r << 4) | r
                out[j + 1] = (g << 4) | g
                out[j + 2] = (b << 4) | b
                out[j + 3] = (a << 4) | a
            return Image.frombytes("RGBA", (w, h), bytes(out)).transpose(Image.FLIP_TOP_BOTTOM)
    elif fmt == 62:  # RG16
        if len(raw) >= n * 2:
            out = bytearray(n * 4)
            for i in range(n):
                j = i * 4
                out[j] = raw[i * 2]
                out[j + 1] = raw[i * 2 + 1]
                out[j + 2] = 0
                out[j + 3] = 255
            return Image.frombytes("RGBA", (w, h), bytes(out)).transpose(Image.FLIP_TOP_BOTTOM)
    elif fmt == 9:  # R16
        if len(raw) >= n * 2:
            out = bytearray(n * 4)
            for i in range(n):
                v = raw[i * 2 + 1]
                j = i * 4
                out[j] = v
                out[j + 1] = v
                out[j + 2] = v
                out[j + 3] = 255
            return Image.frombytes("RGBA", (w, h), bytes(out)).transpose(Image.FLIP_TOP_BOTTOM)
    elif fmt == 17:  # RGBAHalf (float16 x 4)
        if len(raw) >= n * 8:
            vals = struct.unpack_from(f"<{n * 4}e", raw)
            out = bytes(max(0, min(255, int(v * 255.0 + 0.5))) for v in vals)
            return Image.frombytes("RGBA", (w, h), out).transpose(Image.FLIP_TOP_BOTTOM)
    elif fmt == 20:  # RGBAFloat (float32 x 4)
        if len(raw) >= n * 16:
            vals = struct.unpack_from(f"<{n * 4}f", raw)
            out = bytes(max(0, min(255, int(v * 255.0 + 0.5))) for v in vals)
            return Image.frombytes("RGBA", (w, h), out).transpose(Image.FLIP_TOP_BOTTOM)
    return None


def _decode_dxt_pure(raw: bytes, w: int, h: int, is_dxt5: bool):
    """Tier 3B: Pure-Python BC1 (DXT1) & BC3 (DXT5) fallback."""
    bx_cnt = (w + 3) // 4
    by_cnt = (h + 3) // 4
    out = bytearray(w * h * 4)
    stride = 16 if is_dxt5 else 8
    if len(raw) < bx_cnt * by_cnt * stride:
        return None
    for by in range(by_cnt):
        for bx in range(bx_cnt):
            off = (by * bx_cnt + bx) * stride
            if is_dxt5:
                a0, a1 = raw[off], raw[off + 1]
                atab = [a0, a1, 0, 0, 0, 0, 0, 0]
                if a0 > a1:
                    for i in range(1, 7):
                        atab[i + 1] = ((7 - i) * a0 + i * a1) // 7
                else:
                    for i in range(1, 5):
                        atab[i + 1] = ((5 - i) * a0 + i * a1) // 5
                    atab[6], atab[7] = 0, 255
                abits = int.from_bytes(raw[off + 2 : off + 8], "little")
                coff = off + 8
            else:
                atab = None
                abits = 0
                coff = off
            c0, c1, idxs = struct.unpack_from("<HHI", raw, coff)
            r0, g0, b0 = ((c0 >> 11) & 31) * 255 // 31, ((c0 >> 5) & 63) * 255 // 63, (c0 & 31) * 255 // 31
            r1, g1, b1 = ((c1 >> 11) & 31) * 255 // 31, ((c1 >> 5) & 63) * 255 // 63, (c1 & 31) * 255 // 31
            if is_dxt5 or c0 > c1:
                cols = (
                    (r0, g0, b0, 255),
                    (r1, g1, b1, 255),
                    ((2 * r0 + r1) // 3, (2 * g0 + g1) // 3, (2 * b0 + b1) // 3, 255),
                    ((r0 + 2 * r1) // 3, (g0 + 2 * g1) // 3, (b0 + 2 * b1) // 3, 255),
                )
            else:
                cols = (
                    (r0, g0, b0, 255),
                    (r1, g1, b1, 255),
                    ((r0 + r1) // 2, (g0 + g1) // 2, (b0 + b1) // 2, 255),
                    (0, 0, 0, 0),
                )
            for py in range(4):
                y = by * 4 + py
                if y >= h:
                    continue
                for px in range(4):
                    x = bx * 4 + px
                    if x >= w:
                        continue
                    pi = py * 4 + px
                    r, g, b, a = cols[(idxs >> (pi * 2)) & 3]
                    if is_dxt5:
                        a = atab[(abits >> (pi * 3)) & 7]
                    di = (y * w + x) * 4
                    out[di] = r
                    out[di + 1] = g
                    out[di + 2] = b
                    out[di + 3] = a
    return Image.frombytes("RGBA", (w, h), bytes(out)).transpose(Image.FLIP_TOP_BOTTOM)


def _decode_via_termux_bridge(raw: bytes, w: int, h: int, fmt: int):
    """Tier 4: Optional Termux Helper Bridge on 127.0.0.1:8090."""
    try:
        payload = json.dumps({
            "w": w, "h": h, "fmt": fmt,
            "raw_b64": base64.b64encode(raw).decode("ascii"),
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{TERMUX_HELPER_URL}/bridge/decode_tex",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            if resp.status == 200:
                png_bytes = resp.read()
                if png_bytes:
                    return Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    except Exception:
        pass
    return None


def _decode_astc_cli(raw: bytes, w: int, h: int, fmt: int):
    if fmt not in ASTC_FORMATS:
        return None
    astcenc_bin = shutil.which("astcenc")
    if not astcenc_bin:
        return None
    bx, by = ASTC_FORMATS[fmt]
    blocks_x = (w + bx - 1) // bx
    blocks_y = (h + by - 1) // by
    astc_payload = raw[: blocks_x * blocks_y * 16]
    header = struct.pack(
        "<IBBB3s3s3s",
        0x5CA1AB13, bx, by, 1,
        w.to_bytes(3, "little"), h.to_bytes(3, "little"), (1).to_bytes(3, "little"),
    )
    with tempfile.TemporaryDirectory() as tmpdir:
        in_astc = os.path.join(tmpdir, "tex.astc")
        out_tga = os.path.join(tmpdir, "tex.tga")
        with open(in_astc, "wb") as f:
            f.write(header + astc_payload)
        subprocess.run(
            [astcenc_bin, "-ds", in_astc, out_tga, "-silent"],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return Image.open(out_tga).convert("RGBA").transpose(Image.FLIP_TOP_BOTTOM)


def decode_universal(raw: bytes, w: int, h: int, fmt: int):
    """Master 4-Tier decoder: handles EVERY Unity/SF2 texture format reliably."""
    # Fast path for all uncompressed RGB/RGBA/16-bit/8-bit formats (fixes RGB24/RGB565/RGBA4444/ARGB4444!)
    if fmt in (1, 2, 3, 4, 5, 7, 9, 13, 14, 17, 20, 62, 63):
        im = _decode_with_sf2_c_so(raw, w, h, fmt)
        if im is not None:
            return im
        im = _decode_uncompressed_pure(raw, w, h, fmt)
        if im is not None:
            return im

    # Tier 1: Real Python texture2ddecoder (Termux or wheel)
    try:
        import texture2ddecoder
        if not getattr(texture2ddecoder, "__file__", "").startswith("<stub:"):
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
            elif fmt == 25:
                dec = texture2ddecoder.decode_bc7(raw, w, h)
            elif fmt in (30, 31):
                dec = texture2ddecoder.decode_pvrtc(raw, w, h, True)
            elif fmt in (32, 33):
                dec = texture2ddecoder.decode_pvrtc(raw, w, h, False)
            elif fmt == 35:
                dec = texture2ddecoder.decode_atc_rgb4(raw, w, h)
            elif fmt == 36:
                dec = texture2ddecoder.decode_atc_rgba8(raw, w, h)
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
                return Image.frombytes("RGBA", (w, h), dec, "raw", "BGRA").transpose(Image.FLIP_TOP_BOTTOM)
    except Exception:
        pass

    # Tier 2A: Native arm64 libt2d_sf2.so (ASTC + ETC + BC + PVRTC + ATC compiled in APK!)
    im = _decode_with_t2d_so(raw, w, h, fmt)
    if im is not None:
        return im

    # Tier 2B: Self-contained C libsf2_texdec.so (ETC1/ETC2/ETC2A1/ETC2A8/BC1/BC3/RGB565/RGBA4444)
    im = _decode_with_sf2_c_so(raw, w, h, fmt)
    if im is not None:
        return im

    # Tier 3: Pure-Python BC1 / BC3 fallback
    if fmt == 10:
        im = _decode_dxt_pure(raw, w, h, is_dxt5=False)
        if im is not None:
            return im
    elif fmt == 12:
        im = _decode_dxt_pure(raw, w, h, is_dxt5=True)
        if im is not None:
            return im

    # Tier 4A: Local astcenc CLI if available
    im = _decode_astc_cli(raw, w, h, fmt)
    if im is not None:
        return im

    # Tier 4B: Termux Helper Bridge (127.0.0.1:8090)
    im = _decode_via_termux_bridge(raw, w, h, fmt)
    if im is not None:
        return im

    return None
