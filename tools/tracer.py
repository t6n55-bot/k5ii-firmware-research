"""Low on-chip I/O access tracer for the FR core. Tracks register immediate
values (ldi:32/20/8, mov, addn/add #k) and reports every memory access whose
base register holds a small (<0x10000) on-chip I/O address, with the computed
absolute address and R/W/RMW class. Handles load/store (incl. r13-indexed) and
the bit/logic-to-memory RMW family (AND/OR/ANDH/ORH/BANDL/BORL/EOR...) that the
branch fr_subset leaves UNKNOWN. Read-only. Run from tools/. Args: start end"""
import sys, re
sys.path.insert(0,'.')
from fr_subset import decode
from pathlib import Path
BASE=0x10000000
b=Path('k5ii.rom').read_bytes()
start=int(sys.argv[1],0); end=int(sys.argv[2],0)

# bit/logic-to-memory RMW opcodes (high byte); memory operand is @Ri (low nibble)
RMW={0x80:'BANDL',0x81:'BANDH',0x84:'AND',0x85:'ANDH',0x86:'ANDB',
     0x88:'BTSTL',0x89:'BTSTH',0x90:'BORL',0x91:'BORH',0x94:'OR',0x95:'ORH',
     0x96:'ORB',0x98:'BEORL',0x99:'BEORH',0x9c:'EOR',0x9d:'EORH',0x9e:'EORB'}

def classify(w):
    """return (cls, base_reg, uses_r13) or None. cls in R/W/RMW."""
    h=w>>8; i=w&15; j=(w>>4)&15
    if h in (0,1,2):          return ('R', j, True)   # ld* @(r13,rj),ri
    if h in (4,5,6):          return ('R', j, False)  # ld* @rj,ri
    if h in (0x10,0x11,0x12): return ('W', j, True)   # st* ri,@(r13,rj)
    if h in (0x14,0x15,0x16): return ('W', j, False)  # st* ri,@rj
    if h in RMW:              return ('RMW', i, False)# op {#u4|rj},@ri
    return None

regval={}
p=start-BASE
while p < end-BASE:
    n,t=decode(b,p); a=BASE+p; w=int.from_bytes(b[p:p+2],'big')
    m=re.match(r'ldi:(?:32|20|8) #(0x[0-9a-f]+),r(\d+)',t)
    if m: regval[int(m.group(2))]=int(m.group(1),16)
    elif t.startswith('mov r'):
        mm=re.match(r'mov r(\d+),r(\d+)',t)
        if mm and int(mm.group(1)) in regval: regval[int(mm.group(2))]=regval[int(mm.group(1))]
        elif mm: regval.pop(int(mm.group(2)),None)
    else:
        ma=re.match(r'add[n]? #(-?\d+),r(\d+)',t)
        if ma and int(ma.group(2)) in regval: regval[int(ma.group(2))]+=int(ma.group(1))
    c=classify(w)
    if c:
        cls,base,r13=c
        if base in regval:
            addr=regval[base] + (regval.get(13,0) if r13 else 0)
            if addr < 0x10000:
                mn=RMW.get(w>>8, t.split()[0])
                idx = f"+r13(0x{regval.get(13,0):x})" if r13 else ""
                clean = t if 'UNKNOWN' not in t else ''
                print(f"0x{a:08x}: {cls:3s} @0x{addr:04x}  base=r{base}(0x{regval[base]:x}){idx}  [{mn}] {clean}")
    p+=n
