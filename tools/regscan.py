"""Scan ldi:32 immediates that look like MMIO register addresses and tally by 64KB block.
MMIO candidate = ldi:32 loading a value in 0x40000000-0x4FFFFFFF or 0xC0000000-0xDFFFFFFF
(display regs were 0x400400C8/0x400408C8). Offline heuristic."""
from pathlib import Path
import collections
BASE=0x10000000
b=Path('k5ii.rom').read_bytes()
buckets=collections.Counter()
examples=collections.defaultdict(list)
n=len(b); p=0
while p<n-6:
    # ldi:32  9f 8x  <imm32>
    if b[p]==0x9f and (b[p+1]&0xf0)==0x80:
        imm=int.from_bytes(b[p+2:p+6],'big')
        hi=imm>>28
        if hi==4 or hi==0xc or hi==0xd:
            blk=imm & 0xFFFF0000
            buckets[blk]+=1
            if len(examples[blk])<3:
                examples[blk].append((BASE+p,imm))
        p+=6; continue
    p+=2
for blk,c in sorted(buckets.items()):
    exs=" ".join(f"{a:#x}->{v:#010x}" for a,v in examples[blk])
    print(f"{blk:#010x}  count={c:5d}  eg: {exs}")
