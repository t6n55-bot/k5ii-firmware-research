#!/usr/bin/env python3
"""p3ntax_icon_codec.py — the K-5 II UI icon codec, both stages, in Python (M33).

Stage 1 (firmware routine 0x10405382, EXECUTED in M32 runs): zero-run expansion — a 0x00 byte is followed by a run length of
zero bytes, any other byte is a literal.  Stage 2 (the hardware unit at 0x40090000, programmed by task 15 through the driver
0x10694e48; RECONSTRUCTED here, verified against the five battery icons' manifest bit counts and icon 0x1A3's PNG): a
JPEG-DC-style category code over pixel deltas in raster order.  The unit's registers carry the code table (+0x18.., 16-bit
left-aligned codes, index 1.. = symbol 0..) and the code lengths (+0x38..); symbol k is followed by k extra bits; the value is the
delta to the previous pixel (first bit 1 = positive, else value - (2^k - 1)); pixel = (previous + delta) & 0xff, previous starts at 0.
Icon tables (ROM 0x101b4f58): codes 0,0x8000,0x8800,0x9000,0xa000,0xb000,0xc000,0xd000,0xe000 / lengths 1,5,5,4,4,4,4,4,3.
Descriptor table ROM 0x10100008 (+id*20: +0 source offset, +4 stage-1 output size, +0x10 width, +0x12 height), source base 0x10103e78 (M9.1).
Usage: python3 p3ntax_icon_codec.py <icon id hex> [out.png]"""
import sys, struct, zlib, pathlib
HERE = pathlib.Path(__file__).resolve().parent
ICON_CODES = [0x0000, 0x8000, 0x8800, 0x9000, 0xa000, 0xb000, 0xc000, 0xd000, 0xe000]; ICON_LENS = [1, 5, 5, 4, 4, 4, 4, 4, 3]
DESC_TABLE = 0x10100008; SRC_BASE = 0x10103e78


def stage1(rd, src, out_n):
    """zero-run expansion from address src (rd(addr) -> byte) until out_n bytes; returns (bytes, consumed)"""
    out = bytearray(); p = src
    while len(out) < out_n:
        b = rd(p)
        if b == 0: out += bytes(rd(p + 1)); p += 2
        else: out.append(b); p += 1
    return bytes(out), p - src


def stage2(data, n_out, codes=ICON_CODES, lens=ICON_LENS):
    """category/delta Huffman decode of n_out pixels from the byte string data; returns (pixels, consumed_bits)"""
    pairs = [(c >> (16 - l), l, i) for i, (c, l) in enumerate(zip(codes, lens)) if l]
    nbits = len(data) * 8; pos = 0; out = bytearray(); prev = 0
    def peek(n):
        v = 0
        for i in range(n):
            bi = pos + i; byte = data[bi >> 3] if (bi >> 3) < len(data) else 0xff
            v = (v << 1) | ((byte >> (7 - (bi & 7))) & 1)
        return v
    while len(out) < n_out:
        if pos > nbits + 64: raise ValueError('stage 2: ran past the end of the stream')
        v = peek(16); s = None
        for c, l, i in pairs:
            if v >> (16 - l) == c: s = (i, l)
        if s is None: raise ValueError(f'stage 2: no code at bit {pos}')
        k, l = s; pos += l
        if k == 0: d = 0
        else:
            raw = peek(k); pos += k
            d = raw if raw >> (k - 1) else raw - ((1 << k) - 1)
        prev = (prev + d) & 0xff; out.append(prev)
    return bytes(out), pos


def decode_icon(rom, icon_id):
    def rd(a): return rom[a - 0x10000000]
    d = DESC_TABLE + icon_id * 20
    off, size = struct.unpack('>II', rom[d - 0x10000000:d - 0x10000000 + 8]); w, h = struct.unpack('>HH', rom[d - 0x10000000 + 16:d - 0x10000000 + 20])
    src = SRC_BASE + off
    # the descriptor's size field is the stage-1 output length (icon 0x1A3: 492 = the manifest's intermediate_bytes)
    inter, used = stage1(rd, src, size)
    px, bits = stage2(inter, w * h)
    return {'id': icon_id, 'w': w, 'h': h, 'src': src, 'stored': size, 'pixels': px, 'bits': bits}


# M37: the UI font atlas — descriptor words after the glyph-code tables at 0x101f3400 (ROM source 0x101f341c, stage-1 output length
# 0x101f3424 = 0x10aa2, pixel count 0x101f3420 = 437 760 = 190 cells of 48x48); the unit decodes it with control bit 7 set and the
# levels 0/1/2 (outline / transparent / body) reach the glyph blit 0x1020190a as 0x00 / 0x7f / 0xff (scaled, RECONSTRUCTED).
ATLAS_CODES = [0x0000, 0x8000, 0xc000, 0xe000, 0xe800, 0xf000, 0xf800, 0xfc00, 0xfe00]; ATLAS_LENS = [1, 2, 3, 5, 5, 5, 6, 7, 7]
ATLAS_DESC = 0x101f341c; ATLAS_CELL = 48; ATLAS_CELLS = 190


def decode_atlas(rom):
    """decode the UI font atlas from ROM: returns {'levels': bytes (0/1/2 per pixel, 190 cells of 48x48 packed one after another), 'bits', 'src', 'stage1_len', 'count'}; cell index = ASCII code - 13 for the Latin block (' ' = 19, 'A' = 52)"""
    def rd(a): return rom[a - 0x10000000]
    src, count, n1 = struct.unpack('>III', rom[ATLAS_DESC - 0x10000000:ATLAS_DESC - 0x10000000 + 12])
    inter, used = stage1(rd, src, n1)
    px, bits = stage2(inter, count, codes=ATLAS_CODES, lens=ATLAS_LENS)
    return {'levels': px, 'bits': bits, 'src': src, 'stage1_len': n1, 'count': count, 'rom_used': used}


def atlas_cell(levels, k):
    """the 48x48 cell k of decode_atlas()['levels'] as rows of level values"""
    c = levels[k * ATLAS_CELL * ATLAS_CELL:(k + 1) * ATLAS_CELL * ATLAS_CELL]
    return [c[y * ATLAS_CELL:(y + 1) * ATLAS_CELL] for y in range(ATLAS_CELL)]


def write_atlas_png(levels, path, cols=19, lut=(0, 128, 255)):
    """render the atlas cells in a grid (level 0 = outline, 1 = background, 2 = body mapped through lut)"""
    cells = len(levels) // (ATLAS_CELL * ATLAS_CELL); rows = (cells + cols - 1) // cols; W = cols * (ATLAS_CELL + 1); H = rows * (ATLAS_CELL + 1)
    img = bytearray(b'\x40' * (W * H))
    for k in range(cells):
        cx = (k % cols) * (ATLAS_CELL + 1); cy = (k // cols) * (ATLAS_CELL + 1); cell = atlas_cell(levels, k)
        for y in range(ATLAS_CELL): img[(cy + y) * W + cx:(cy + y) * W + cx + ATLAS_CELL] = bytes(lut[min(v, 2)] for v in cell[y])
    write_gray_png(bytes(img), W, H, path)


def write_gray_png(px, w, h, path):
    raw = b''.join(b'\x00' + bytes(px[y * w:(y + 1) * w]) for y in range(h))
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 0, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


if __name__ == '__main__':
    rom = open(HERE / 'k5ii.rom', 'rb').read(); icon = int(sys.argv[1], 16)
    r = decode_icon(rom, icon); print({k: (v if k != 'pixels' else f'{len(v)} bytes, {len(set(v))} indexes') for k, v in r.items()})
    if len(sys.argv) > 2: write_gray_png(r['pixels'], r['w'], r['h'], sys.argv[2]); print('wrote', sys.argv[2])
