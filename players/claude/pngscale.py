"""Stdlib-only PNG reader and nearest-neighbour upscaler (resize only: no drawing or marking, RULES.md section 7).

Reads 8-bit non-interlaced PNGs (grey, RGB, palette, grey+alpha, RGBA), returns RGB rows, and writes an RGB PNG
scaled by an integer factor.
"""
import struct
import zlib

PNG_SIG = b"\x89PNG\r\n\x1a\n"


class PngError(ValueError):
    pass


def _chunks(data: bytes):
    if data[:8] != PNG_SIG:
        raise PngError("not a PNG")
    pos = 8
    while pos + 8 <= len(data):
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        yield ctype, body
        pos += 12 + length
        if ctype == b"IEND":
            return


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def read_rgb(data: bytes) -> tuple[int, int, list[bytes]]:
    """(width, height, rows of RGB bytes) of a PNG file's bytes."""
    width = height = None
    depth = ctype = interlace = None
    palette = b""
    idat = []
    for kind, body in _chunks(data):
        if kind == b"IHDR":
            width, height, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = body
        elif kind == b"IDAT":
            idat.append(body)
    if width is None:
        raise PngError("no IHDR")
    if depth != 8 or interlace != 0:
        raise PngError(f"unsupported PNG (depth {depth}, interlace {interlace})")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if channels is None:
        raise PngError(f"unsupported colour type {ctype}")
    raw = zlib.decompress(b"".join(idat))
    stride = width * channels
    bpp = channels
    rows = []
    prev = bytearray(stride)
    pos = 0
    for _ in range(height):
        f = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        if f == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif f == 4:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                up_left = prev[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + _paeth(left, prev[i], up_left)) & 0xFF
        elif f != 0:
            raise PngError(f"bad filter {f}")
        rows.append(bytes(line))
        prev = line
    if ctype == 2:
        rgb_rows = rows
    elif ctype == 6:
        rgb_rows = [bytes(b for i in range(0, stride, 4) for b in r[i:i + 3]) for r in rows]
    elif ctype == 0:
        rgb_rows = [bytes(v for g in r for v in (g, g, g)) for r in rows]
    elif ctype == 4:
        rgb_rows = [bytes(v for i in range(0, stride, 2) for v in (r[i], r[i], r[i])) for r in rows]
    else:  # palette
        rgb_rows = [b"".join(palette[3 * p:3 * p + 3] for p in r) for r in rows]
    return width, height, rgb_rows


def _chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def write_rgb(width: int, height: int, rows: list[bytes], level: int = 6) -> bytes:
    raw = b"".join(b"\x00" + r for r in rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return PNG_SIG + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, level)) + _chunk(b"IEND", b"")


def upscale(data: bytes, factor: int) -> bytes:
    """The PNG scaled up by an integer factor with nearest-neighbour sampling (pixels repeated, nothing added)."""
    width, height, rows = read_rgb(data)
    if factor == 1:
        return write_rgb(width, height, rows)
    out = []
    for r in rows:
        wide = b"".join(r[i:i + 3] * factor for i in range(0, len(r), 3))
        out.extend([wide] * factor)
    return write_rgb(width * factor, height * factor, out)
