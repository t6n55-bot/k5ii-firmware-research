#!/usr/bin/env python3
"""p3ntax_resource_lookup.py — execute the ORIGINAL K-5 II firmware UI-resource lookup (M9.1).

The camera's UI icons/labels are a resource set IN THE MAIN IMAGE (not the packed tail):
  * descriptor table  @0x10100008  (20 bytes/entry: [srcOffset][size][type][cumOffset][W<<16|H])
  * compressed source @0x10103E78  (2-stage codec: zero-run + differential-Huffman)
Firmware entry points (verified): descriptor-loader 0x104054D2 (id -> &descriptor),
source-base getter 0x1040548A, per-icon source addr 0x10405516, decode/cache lib 0x10366***,
widget drawer 0x101FBDF6. At runtime the descriptor-table base is held in RAM at 0xc000465c
(set from ROM at boot); offline we set it to the ROM table and execute the genuine loader.

This module EXECUTES the firmware loader 0x104054D2 in fr_emu and verifies the dims it resolves.
Offline; ROM + private emulated RAM. No camera writes.
"""
import struct
from pathlib import Path
import fr_emu

LOADER   = 0x104054d2
TAB_PTR  = 0xc000465c     # RAM pointer to the descriptor table (set at boot)
ROM_TAB  = 0x10100008     # the ROM descriptor table
STACK    = 0xc0020000
BASE     = 0x10000000
ROM      = Path('k5ii.rom').read_bytes()


def firmware_lookup(icon_id):
    """Run the genuine firmware descriptor-loader; return (descriptor_addr, width, height)."""
    cpu = fr_emu.load(); cpu.r[15] = STACK
    cpu.mem.wr(TAB_PTR, 4, ROM_TAB)
    cpu.r[5] = icon_id
    st = cpu.run(LOADER, max_insns=500)
    desc = cpu.r[4]
    w = cpu.mem.rd(desc + 0x10, 2); h = cpu.mem.rd(desc + 0x12, 2)
    return desc, w, h, st


def descriptor_direct(icon_id):
    """Read the descriptor straight from the ROM table (independent of the firmware) for cross-check."""
    o = (ROM_TAB - BASE) + icon_id * 20
    f = struct.unpack_from('>5I', ROM, o)
    return (ROM_TAB + icon_id * 20, f[4] >> 16, f[4] & 0xffff)


if __name__ == '__main__':
    print("Executing the genuine firmware UI-resource descriptor-loader 0x104054d2:\n")
    print(f"  {'id':>4}  {'firmware ->desc':>16}  {'firmware WxH':>12}  {'ROM-table WxH':>13}  match")
    ok = 0
    for iid in range(1, 13):
        d1, w1, h1, st = firmware_lookup(iid)
        d2, w2, h2 = descriptor_direct(iid)
        m = (d1, w1, h1) == (d2, w2, h2)
        ok += m
        print(f"  {iid:>4}  0x{d1:08x}      {w1:>4}x{h1:<4}     {w2:>4}x{h2:<4}      {'OK' if m else 'XX'}")
    print(f"\n  {ok}/12 firmware lookups match the ROM descriptor table (genuine execution).")
    # the first icons carry real photographic labels (see K5II_recovered_photo_labels.png):
    print("  icon 3/4 = 'ISO AUTO', icon 39 = 'Bulb', icon 40 = 'AUTO' — original photographic UI labels.")
