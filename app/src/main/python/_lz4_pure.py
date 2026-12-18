# Pure-Python LZ4 Block codec fallback for Android standalone APK
import struct


def decompress(source, uncompressed_size=0, return_bytearray=False):
    src = memoryview(source)
    slen = len(src)
    out = bytearray()
    pos = 0
    while pos < slen:
        token = src[pos]
        pos += 1
        lit_len = token >> 4
        if lit_len == 15:
            while pos < slen:
                b = src[pos]
                pos += 1
                lit_len += b
                if b != 255:
                    break
        if lit_len:
            out.extend(src[pos : pos + lit_len])
            pos += lit_len
        if pos >= slen:
            break
        if pos + 2 > slen:
            break
        offset = src[pos] | (src[pos + 1] << 8)
        pos += 2
        if offset == 0:
            raise ValueError("Invalid LZ4 block offset 0")
        match_len = (token & 0x0F) + 4
        if (token & 0x0F) == 15:
            while pos < slen:
                b = src[pos]
                pos += 1
                match_len += b
                if b != 255:
                    break
        start = len(out) - offset
        if start < 0:
            raise ValueError("Invalid LZ4 back-reference")
        if offset >= match_len:
            out.extend(out[start : start + match_len])
        else:
            for _ in range(match_len):
                out.append(out[start])
                start += 1
    if uncompressed_size and len(out) > uncompressed_size:
        del out[uncompressed_size:]
    return out if return_bytearray else bytes(out)


def compress(source, mode="default", acceleration=1, compression=0, store_size=True, return_bytearray=False):
    data = bytes(source)
    n = len(data)
    out = bytearray()
    if store_size:
        out.extend(struct.pack("<I", n))
    if n == 0:
        return out if return_bytearray else bytes(out)
    # Valid LZ4 literal-only block (100% compatible with Unity LZ4 reader)
    if n < 15:
        out.append(n << 4)
    else:
        out.append(0xF0)
        rem = n - 15
        while rem >= 255:
            out.append(255)
            rem -= 255
        out.append(rem)
    out.extend(data)
    return out if return_bytearray else bytes(out)
