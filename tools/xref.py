"""Find 32-bit big-endian references to a target runtime address in the image
(covers ldi:32 #imm and raw pointer words). Offline."""
from pathlib import Path
import sys
BASE=0x10000000
b=Path('k5ii.rom').read_bytes()
targets=[int(x,0) for x in sys.argv[1:]]
for tgt in targets:
    needle=tgt.to_bytes(4,'big')
    print(f"=== refs to 0x{tgt:08x} ===")
    start=0
    while True:
        i=b.find(needle,start)
        if i<0: break
        # classify: preceded by ldi:32 opcode 9f 8c/8d/8e etc (9f 8x)?
        ctx=''
        if i>=2 and b[i-2]==0x9f and (b[i-1]&0xf0)==0x80:
            ctx=f'ldi:32 -> r{b[i-1]&0xf}'
        print(f"  0x{BASE+i:08x}  {ctx}")
        start=i+1
