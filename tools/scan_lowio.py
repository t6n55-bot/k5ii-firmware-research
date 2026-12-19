"""Map the FR internal on-chip I/O space (low absolute addresses) the firmware
uses. Heuristic: an ldi:32 (6-byte form) loading a SMALL value (<0x10000) is
almost always an on-chip peripheral base address (compiler would use ldi:8/20
for a real small constant). Tally by exact value; show example sites.
Read-only. Run from tools/ (uses k5ii.rom symlink). Runtime=fileoffset+0x10000000."""
from pathlib import Path
import collections
BASE=0x10000000
b=Path('k5ii.rom').read_bytes()
vals=collections.Counter(); sites=collections.defaultdict(list)
p=0; n=len(b)
while p<n-6:
    if b[p]==0x9f and (b[p+1]&0xf0)==0x80:      # ldi:32 #imm,rN
        imm=int.from_bytes(b[p+2:p+6],'big')
        if 0 < imm < 0x10000:
            vals[imm]+=1
            if len(sites[imm])<4: sites[imm].append(BASE+p)
        p+=6; continue
    p+=2
print("=== low on-chip I/O base candidates (ldi:32 loading value <0x10000), by frequency ===")
print("   value    count  example sites")
for v,c in vals.most_common(60):
    ex=" ".join(f"{a:#x}" for a in sites[v])
    print(f"  {v:#08x}  {c:5d}  {ex}")
print()
print(f"distinct small-value ldi:32 targets: {len(vals)}")
