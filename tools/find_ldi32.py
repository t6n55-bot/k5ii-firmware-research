"""Find ldi:32 sites loading a given absolute value (any target reg). Args: values..."""
from pathlib import Path
import sys
BASE=0x10000000
b=Path('k5ii.rom').read_bytes()
vals=[int(x,0) for x in sys.argv[1:]]
n=len(b); 
for tv in vals:
    print(f"=== ldi:32 #0x{tv:08x} sites ===")
    p=0; hits=0
    while p<n-6:
        if b[p]==0x9f and (b[p+1]&0xf0)==0x80:
            imm=int.from_bytes(b[p+2:p+6],'big')
            if imm==tv:
                print(f"  0x{BASE+p:08x}  -> r{b[p+1]&0xf}")
                hits+=1
            p+=6; continue
        p+=2
    print(f"  ({hits} sites)")
