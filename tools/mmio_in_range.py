"""Tally ldi:32 immediates that look like MMIO/SDRAM addresses, but only for
ldi:32 sites whose runtime address is within [lo,hi]. Args: lo hi
Prints per-64KB-block counts with example sites+values. Offline heuristic."""
import sys,collections
from pathlib import Path
BASE=0x10000000
b=Path('k5ii.rom').read_bytes()
lo=int(sys.argv[1],0)-BASE; hi=int(sys.argv[2],0)-BASE
buckets=collections.Counter(); examples=collections.defaultdict(list)
p=lo
while p<hi-6:
    if b[p]==0x9f and (b[p+1]&0xf0)==0x80:
        imm=int.from_bytes(b[p+2:p+6],'big'); h=imm>>28
        if h==4 or h==0xc or h==0xd:
            blk=imm&0xFFFF0000; buckets[blk]+=1
            if len(examples[blk])<6: examples[blk].append((BASE+p,imm))
        p+=6; continue
    p+=2
for blk,c in sorted(buckets.items()):
    exs=" ".join(f"{a:#x}->{v:#010x}" for a,v in examples[blk])
    print(f"{blk:#010x}  count={c:4d}  eg: {exs}")
