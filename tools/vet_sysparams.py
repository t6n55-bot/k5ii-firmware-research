#!/usr/bin/env python3
"""Catalog-wide SYSPARAM 'is it actually wired?' vetter.

For every SYSPARAM the parser accepts, find the AE-object field offset it writes,
then classify the field:
  LIVE  = some code OUTSIDE the SYSPARAM parser/dump machinery READS it
          (ld/ldub/lduh @(r13,rX)) -> can gate real behaviour.
  dead  = only the parser (write) and the dump/serialize (read-back) touch it
          -> vestigial; setting it does nothing.
A write elsewhere (setter / different-object offset collision) does NOT count as LIVE.

Heuristic, with known false-negative: a field read via precomputed pointer arithmetic
(base already += offset) instead of a direct `ldi #off,r13` won't be seen. Treat 'dead'
as strong evidence, not proof. Validated against 4 hand-traced results
(SVD_1EV_UP/+0x126 LIVE, LIVEVIEW_TEMPERATURE_FREE/+0x179 LIVE,
 CIS_READOUT_UPSIDEDOWN/+0x172 dead, ENABLE_SUPER_HIGH_ISO_NR/+0x129 dead)."""
import sys
from pathlib import Path

BASE = 0x10000000
b = Path('k5ii.rom').read_bytes()

STRCMP = 0x106ee506
NAME_LO, NAME_HI = 0x10780100, 0x10780780      # param-name string block
PARSER_LO, PARSER_HI = 0x104a5c00, 0x104a7c00  # SYSPARAM parser + dump/serialize (exclusion)

def off(a): return a - BASE
def rd32(p): return int.from_bytes(b[p:p+4], 'big')

def cstr(a):
    p = off(a); e = b.find(b'\x00', p)
    return b[p:e].decode('latin1', 'replace')

def ldi32_sites():
    """yield (addr, reg, imm) for every `9f 8R IIIIIIII`."""
    i = 0
    while i < len(b) - 6:
        if b[i] == 0x9f and (b[i+1] & 0xf0) == 0x80:
            yield (BASE+i, b[i+1] & 0x0f, int.from_bytes(b[i+2:i+6], 'big'))
            i += 6; continue
        i += 1

def ldi20_r13_sites():
    """every `9b 0d HH LL` -> (addr, imm) loading #imm into r13."""
    res = []; i = 0
    while i < len(b) - 4:
        if b[i] == 0x9b and b[i+1] == 0x0d:
            res.append((BASE+i, (b[i+2] << 8) | b[i+3]))
        i += 1
    return res

def following_access(addr):
    """Look at the next ~10 bytes after a `ldi #off,r13` for the first r13-indexed
    load/store. Return 'read' / 'write' / None."""
    p = off(addr) + 4
    for q in range(p, p+10, 2):
        f = b[q]
        if f in (0x00, 0x01, 0x02): return 'read'    # ld/lduh/ldub @(r13,rX),rY
        if f in (0x10, 0x11, 0x12): return 'write'   # st/sth/stb @(r13,rX)
    return None

# --- 1. find param handlers: ldi:32 of a name string, with strcmp call close after ---
params = []  # (handler_addr, name)
sites = list(ldi32_sites())
strcmp_calls = {a for a, r, imm in sites if imm == STRCMP}
for a, r, imm in sites:
    if NAME_LO <= imm < NAME_HI:
        # require a strcmp ldi:32 within the next 16 bytes (the compare setup)
        if any(a < c <= a+16 for c in strcmp_calls):
            params.append((a, cstr(imm)))
params.sort()

# --- 2. assign field offsets: r13 immediates between this handler and the next ---
r13 = ldi20_r13_sites()
param_offsets = []
for idx, (a, name) in enumerate(params):
    nxt = params[idx+1][0] if idx+1 < len(params) else a + 0x80
    offs = sorted({imm for (sa, imm) in r13 if a <= sa < nxt and 0x100 <= imm <= 0x200})
    param_offsets.append((name, offs, a))

# --- 3. global consumer map per offset ---
def classify(o):
    reads = []; writes = []
    for (sa, imm) in r13:
        if imm != o: continue
        if PARSER_LO <= sa < PARSER_HI: continue   # skip parser + dump
        acc = following_access(sa)
        if acc == 'read':  reads.append(sa)
        elif acc == 'write': writes.append(sa)
    return reads, writes

# --- 4. report ---
rows = []
for name, offs, ha in param_offsets:
    best = 'dead'; ev = []
    for o in offs:
        reads, writes = classify(o)
        if reads:
            best = 'LIVE'; ev.append(f"+0x{o:x} read@{','.join(hex(x) for x in reads[:3])}")
        elif writes:
            if best != 'LIVE': best = 'write?'
            ev.append(f"+0x{o:x} write@{hex(writes[0])}")
        else:
            ev.append(f"+0x{o:x} none")
    rows.append((best, name, offs, ev, ha))

order = {'LIVE': 0, 'write?': 1, 'dead': 2}
rows.sort(key=lambda r: (order[r[0]], r[1]))
print(f"{'VERDICT':7} {'PARAM':30} FIELDS / EVIDENCE")
print('-'*100)
for best, name, offs, ev, ha in rows:
    print(f"{best:7} {name:30} {'; '.join(ev)}")
n_live = sum(1 for r in rows if r[0] == 'LIVE')
n_w = sum(1 for r in rows if r[0] == 'write?')
print('-'*100)
print(f"{len(rows)} params | LIVE(read consumer): {n_live} | write-only: {n_w} | dead: {len(rows)-n_live-n_w}")
