#!/usr/bin/env python3
"""P3NTAX Firmware Workbench  —  offline firmware-modification ANALYSIS environment (M2, +M4ph5).

Model a proposed byte-level change to the decoded K-5 II firmware and REPORT its consequences —
region, code-vs-data (with explicit data-region annotations), instruction boundaries (code),
monotonicity (for known coefficient LUTs), references, and integrity impact. It does NOT emit an
installable image and NEVER writes to the camera. Analysis only.

CLI:
    python3 p3ntax_workbench.py find   PENTAX
    python3 p3ntax_workbench.py model  0x775ad0 PENTAX P3NTAX
    python3 p3ntax_workbench.py model  0x7bc006 0x0090 0x00e0     # a coefficient LUT edit
    python3 p3ntax_workbench.py test                              # regression tests
"""
import sys, struct
sys.path.insert(0, '.')
from fr_subset import decode

BASE = 0x10000000
MAIN_END = 0xa00000
PROTECTED = [
    (0x0, 0x100, "update header / model-id / version / compat metadata"),
    (0xa00000, 0xa00100, "2nd-image header metadata"),
]
# M4-ph5 Task B: explicit DATA-region annotations (verified coefficient tables etc.).
# kind: 'lut-monotonic' = a table that should stay monotonic; 'coeff' = coefficient data; 'string'.
# Offsets are FILE offsets (runtime - BASE).
DATA_REGIONS = [
    (0x7bbfe0, 0x7bc004, "DF convolution kernel (u16)", "coeff", 2),
    (0x7bc004, 0x7bc026, "DF strength->intensity LUT (17xu16, 0x80..0x200, monotonic; Task A)",
     "lut-monotonic", 2),
    (0x7bc026, 0x7bc080, "DF Q8 3x3 color matrices (u16)", "coeff", 2),
]

def be32(b, p): return struct.unpack_from('>I', b, p)[0]
def be16(b, p): return struct.unpack_from('>H', b, p)[0]

class Workbench:
    def __init__(self, rom_path):
        self.d = open(rom_path, 'rb').read()

    def region(self, off):
        if off < 0x100:    return "HEADER (metadata)"
        if off < 0xa00000: return "main image (code/data)"
        if off < 0xa00100: return "2nd-image header (metadata)"
        if off < 0xa80000: return "2nd image (FR code)"
        return "tail (packed DSP firmware)"

    def protected(self, off, n):
        for a, b, why in PROTECTED:
            if off < b and off + n > a:
                return why
        return None

    def data_region(self, off):
        for a, b, label, kind, w in DATA_REGIONS:
            if a <= off < b:
                return {"start": a, "end": b, "label": label, "kind": kind, "width": w}
        return None

    def is_string(self, off):
        p = off
        while p < len(self.d) and self.d[p] and 0x20 <= self.d[p] < 0x7f:
            p += 1
        return p > off and p < len(self.d) and self.d[p] == 0

    def refs_to(self, runtime_addr, limit=64):
        b, hits, i = self.d, [], 0
        while i < len(b) - 6:
            if b[i] == 0x9f and (b[i+1] & 0xf0) == 0x80 and \
               int.from_bytes(b[i+2:i+6], 'big') == runtime_addr:
                hits.append(BASE + i)
                if len(hits) >= limit: break
                i += 6; continue
            i += 1
        return hits

    def disasm_cover(self, off, back=0x18, fwd=0x18):
        p = off - back; out = []; boundary_ok = False
        while p < off + fwd:
            try: n, txt = decode(self.d, p)
            except Exception: n, txt = 2, "<bad>"
            if p == off: boundary_ok = True
            out.append((BASE + p, self.d[p:p+n].hex(), txt, p == off))
            p += n if n else 2
        return out, boundary_ok

    def boot_checksum_residual(self, patched):
        s = 0
        for p in range(0, MAIN_END, 4):
            s = (s + be32(patched, p)) & 0xffffffff
        return s

    def table_monotonic(self, data, start, end, width):
        vals = [be16(data, p) if width == 2 else data[p] for p in range(start, end, width)]
        broken = [i for i in range(1, len(vals)) if vals[i] < vals[i-1]]
        return vals, broken

    def find(self, needle):
        out, i = [], 0
        while True:
            j = self.d.find(needle, i)
            if j < 0: break
            out.append(j); i = j + 1
        return out

    def analyze_patch(self, off, old, new):
        d = self.d
        r = {"off": off, "rt": BASE + off, "old": old, "new": new, "region": self.region(off),
             "old_matches": d[off:off+len(old)] == old,
             "len_old": len(old), "len_new": len(new), "same_length": len(old) == len(new),
             "protected": self.protected(off, len(old)), "refs": self.refs_to(BASE + off)}
        dr = self.data_region(off)
        r["data_region"] = dr
        # classification
        if dr:
            r["class"] = f"DATA: {dr['label']}"
            r["code_impact"] = "none — annotated data region (not executable code)"
            r["boundary_ok"] = True
        elif self.is_string(off):
            r["class"] = "string/data resource"
            r["code_impact"] = "none — NUL-terminated string/data resource"
            r["boundary_ok"] = True
        else:
            r["class"] = "executable code"
            dis, ok = self.disasm_cover(off); r["disasm"] = dis; r["boundary_ok"] = ok
            r["code_impact"] = ("patch lands on an instruction boundary" if ok
                                else "WARNING: patch would split an instruction")
        # monotonicity (M4-ph5 Task B): for a known-monotonic LUT, check the edit doesn't break it
        if dr and dr["kind"] == "lut-monotonic" and r["same_length"] and r["old_matches"]:
            patched = bytearray(d); patched[off:off+len(new)] = new
            _, broken = self.table_monotonic(patched, dr["start"], dr["end"], dr["width"])
            r["monotonic_ok"] = (len(broken) == 0)
            r["monotonic_note"] = ("stays monotonic" if not broken else
                                   f"**BREAKS monotonicity** at table index(es) {broken} — the "
                                   f"strength->intensity LUT must be non-decreasing; a break makes a "
                                   f"higher strength map to a LOWER intensity (likely unintended)")
        # integrity
        if r["same_length"] and r["old_matches"]:
            patched = bytearray(d); patched[off:off+len(new)] = new
            r["ck_before"] = self.boot_checksum_residual(d)
            r["ck_after"] = self.boot_checksum_residual(bytes(patched))
            r["ck_delta"] = (r["ck_after"] - r["ck_before"]) & 0xffffffff
        return r

    def report_text(self, r):
        L = [f"=== P3NTAX Workbench — patch analysis @ 0x{r['off']:07x} (rt 0x{r['rt']:08x}) ==="]
        L.append(f"  region        : {r['region']}")
        L.append(f"  old bytes     : {r['old']!r}  ({r['len_old']} B)  "
                 f"{'[matches firmware]' if r['old_matches'] else '[DOES NOT MATCH — abort]'}")
        L.append(f"  new bytes     : {r['new']!r}  ({r['len_new']} B)")
        L.append(f"  length        : {'unchanged — no shift' if r['same_length'] else 'CHANGED — would shift; refused'}")
        if r['protected']:
            L.append(f"  PROTECTED     : ** {r['protected']} ** — refusing to model (user rule)")
        L.append(f"  classification: {r['class']}")
        L.append(f"  code impact   : {r['code_impact']}")
        if 'monotonic_ok' in r:
            L.append(f"  LUT monotonic : {'✅ ' if r['monotonic_ok'] else '❌ '}{r['monotonic_note']}")
        L.append(f"  references    : {len(r['refs'])} ldi:32 pointer(s)"
                 + (" -> " + ", ".join(hex(x) for x in r['refs']) if r['refs'] else " (none — table read via base-relative access)"))
        if 'ck_before' in r:
            L.append(f"  integrity     : main sum-to-zero residual 0x{r['ck_before']:08x} -> "
                     f"0x{r['ck_after']:08x} (delta 0x{r['ck_delta']:08x})"
                     + ("" if r['ck_after'] == 0 else " => boot checksum BREAKS; needs rebalance (NOT done)"))
        if r.get('disasm'):
            L.append("  disasm (patch byte marked *):")
            for rt, hx, txt, here in r['disasm']:
                L.append(f"     {'*' if here else ' '} 0x{rt:08x}: {hx:<12} {txt}")
        return "\n".join(L)

def _pb(s):
    return bytes.fromhex(s[2:]) if s.startswith('0x') else s.encode()

# ---- M4-ph5 Task B: regression tests (prior PENTAX + video-ISO cases) ----
def run_tests():
    wb = Workbench('k5ii.rom'); ok = True
    def check(name, cond):
        nonlocal ok
        print(f"  [{'PASS' if cond else 'FAIL'}] {name}"); ok = ok and cond
    # 1. PENTAX branding (EXIF Make) — string data, 1 ref, integrity delta
    r = wb.analyze_patch(0x775ad0, b'PENTAX', b'P3NTAX')
    check("PENTAX@0x775ad0 old matches", r['old_matches'])
    check("PENTAX classified string/data", r['class'] == "string/data resource")
    check("PENTAX has 1 ref (EXIF writer)", len(r['refs']) == 1)
    check("PENTAX breaks checksum (delta!=0)", r['ck_after'] != 0)
    # 2. video-ISO gate branch — code, instruction boundary
    r = wb.analyze_patch(0x679d2e, b'\xe2\x49', b'\x8b\x44')
    check("gate@0x679d2e old matches", r['old_matches'])
    check("gate classified code", r['class'] == "executable code")
    check("gate on instruction boundary", r['boundary_ok'])
    # 3. video-ISO clamp shift — code, identity keeps checksum 0
    r = wb.analyze_patch(0x679d06, b'\xb4\xd0', b'\xb4\xd0')
    check("clamp@0x679d06 identity checksum stays 0", r['ck_after'] == 0)
    # 4. DF strength LUT — data region, monotonicity.
    # idx1 sits between idx0=0x80 and idx2=0xa0, so a valid monotonic edit stays in [0x80,0xa0].
    r = wb.analyze_patch(0x7bc006, b'\x00\x90', b'\x00\x98')    # 0x98 in [0x80,0xa0] -> OK
    check("LUT@0x7bc006 classified DATA", r['class'].startswith("DATA"))
    check("LUT 0x0090->0x0098 stays monotonic", r.get('monotonic_ok') is True)
    r2 = wb.analyze_patch(0x7bc006, b'\x00\x90', b'\x00\xe0')   # 0xe0 > idx2 0xa0 -> breaks
    check("LUT 0x0090->0x00e0 BREAKS monotonicity", r2.get('monotonic_ok') is False)
    print("RESULT:", "ALL PASS" if ok else "FAILURES")
    return ok

def main():
    if len(sys.argv) >= 2 and sys.argv[1] == 'test':
        return 0 if run_tests() else 1
    if len(sys.argv) < 3:
        print(__doc__); return 1
    wb = Workbench('k5ii.rom'); cmd = sys.argv[1]
    if cmd == 'find':
        for off in wb.find(sys.argv[2].encode()):
            tag = wb.protected(off, len(sys.argv[2])) or (wb.data_region(off) or {}).get('label') \
                  or ("string" if wb.is_string(off) else "code/data")
            print(f"0x{off:07x} [{wb.region(off):26}] {tag}")
    elif cmd == 'model':
        off = int(sys.argv[2], 0)
        print(wb.report_text(wb.analyze_patch(off, _pb(sys.argv[3]), _pb(sys.argv[4]))))
    else:
        print(__doc__); return 1

if __name__ == '__main__':
    sys.exit(main() or 0)
