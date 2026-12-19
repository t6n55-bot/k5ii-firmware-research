"""Find FR PC-relative call/call:d sites that target given runtime addresses.
call encoding: top nibble 0xd; :d if bit 0x800; disp = signed(w&0x7ff)*2 from pc+2.
Also reports 32-bit-immediate ldi:32 refs. Offline."""
from pathlib import Path
import sys
BASE=0x10000000
b=Path('k5ii.rom').read_bytes()
def sx(v,n): return v-(1<<n) if v&(1<<(n-1)) else v
targets=[int(x,0) for x in sys.argv[1:]]
tset=set(targets)
# relative calls
relhits={t:[] for t in targets}
for p in range(0,len(b)-1,2):
    w=(b[p]<<8)|b[p+1]
    if w>>12==0xd:
        tgt=BASE+p+2+2*sx(w&0x7ff,11)
        if tgt in tset:
            relhits[tgt].append((BASE+p,':d' if w&0x800 else ''))
# 32-bit immediate refs
for t in targets:
    print(f"=== 0x{t:08x} ===")
    print(f"  relative calls: {len(relhits[t])}")
    for a,d in relhits[t]:
        print(f"    0x{a:08x}  call{d}")
    needle=t.to_bytes(4,'big');start=0;imm=[]
    while True:
        i=b.find(needle,start)
        if i<0:break
        tag=''
        if i>=2 and b[i-2]==0x9f and (b[i-1]&0xf0)==0x80: tag='ldi:32'
        imm.append((BASE+i,tag));start=i+1
    print(f"  32-bit immediates/words: {len(imm)}")
    for a,tag in imm[:20]:
        print(f"    0x{a:08x}  {tag}")
