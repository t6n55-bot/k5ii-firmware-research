"""Find ldi:32 sites loading a given 32-bit immediate (call/pointer xrefs).
The call idiom here is `ldi:32 #target,rN; call @rN`. Read-only. Run from tools/.
Args: target [target...]"""
import sys
from pathlib import Path
BASE=0x10000000
b=Path('k5ii.rom').read_bytes(); n=len(b)
targets=[int(x,0) for x in sys.argv[1:]]
for tgt in targets:
    tb=tgt.to_bytes(4,'big'); sites=[]
    p=0
    while p<n-6:
        if b[p]==0x9f and (b[p+1]&0xf0)==0x80 and b[p+2:p+6]==tb:
            reg=b[p+1]&0xf; sites.append((BASE+p,reg)); p+=6; continue
        p+=2
    print(f"\n=== xref to 0x{tgt:08x} : {len(sites)} ldi:32 sites ===")
    for a,r in sites: print(f"  0x{a:08x} -> r{r}")
