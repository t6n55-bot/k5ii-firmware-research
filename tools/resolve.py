"""Call/dispatch resolver for the K-5 II FR ROM. Breaks the "reached via calls we
can't see" wall: PC-relative short calls, function-pointer tables, and C++ vtables.
Read-only. Run from tools/ (uses k5ii.rom symlink). Runtime = fileoffset + 0x10000000.

Subcommands:
  rcall  <addr>...       short-call + ldi:32 + data-word references to addr
  table  <addr>          fn-pointer table containing addr (bounds) + who loads its base
  vtdump <vtaddr> [n]    dump a C++ vtable's slots (header + [adjustor][fnptr] entries)
  vtof   <func>...       which vtable(s)+slot contain func (resolves virtual-call targets)
  vtfind [min_slots]     locate C++ vtables across rodata

vtable layout (established): header [offset-to-top@+0][rtti@+4], then 8-byte entries
[adjustor@+8+8k][fnptr@+0xC+8k]; a virtual call `call @(vptr,#0xC+8k)` hits slot k.
"""
import sys
from pathlib import Path
BASE=0x10000000
b=Path('k5ii.rom').read_bytes(); SZ=len(b)
def wd(a):
    o=a-BASE
    return int.from_bytes(b[o:o+4],'big') if 0<=o<=SZ-4 else None
def sx(v,n): return v-(1<<n) if v&(1<<(n-1)) else v
CODE_HI=0x10700000  # functions live below rodata/tables
def is_code(v): return v is not None and BASE<=v<CODE_HI and (v&1)==0
def is_adj(v):  # vtable adjustor: low16==0, high16 small signed
    return v is not None and (v&0xFFFF)==0 and abs(sx((v>>16)&0xFFFF,16))<=0x2000

def rcall(targets):
    tset=set(targets); rel={t:[] for t in targets}
    for p in range(0,SZ-1,2):
        w=(b[p]<<8)|b[p+1]
        if w>>12==0xd:
            tgt=BASE+p+2+2*sx(w&0x7ff,11)
            if tgt in tset: rel[tgt].append((BASE+p,':d' if w&0x800 else ''))
    for t in targets:
        print(f"=== 0x{t:08x} ===")
        print(f"  short calls: {len(rel[t])}")
        for a,d in rel[t]: print(f"    0x{a:08x} call{d}")
        nd=t.to_bytes(4,'big'); i=0; ldi=[]; word=[]
        while True:
            i=b.find(nd,i)
            if i<0: break
            if i>=2 and b[i-2]==0x9f and (b[i-1]&0xf0)==0x80: ldi.append(BASE+i)
            elif i%2==0: word.append(BASE+i)
            i+=1
        print(f"  ldi:32 refs: {len(ldi)}  " + " ".join(f"0x{a:08x}" for a in ldi[:12]))
        print(f"  data words:  {len(word)}  " + " ".join(f"0x{a:08x}" for a in word[:12]))

def table(addr):
    # addr appears as a 4-byte word; find contiguous run of code pointers around it
    nd=addr.to_bytes(4,'big'); i=0
    while True:
        i=b.find(nd,i)
        if i<0: break
        if i%4==0 and not (i>=2 and b[i-2]==0x9f and (b[i-1]&0xf0)==0x80):
            lo=i
            while lo-4>=0 and is_code(wd(BASE+lo-4)): lo-=4
            hi=i
            while hi+4<=SZ and is_code(wd(BASE+hi)): hi+=4
            n=(hi-lo)//4
            if n>=3:
                print(f"  table 0x{BASE+lo:08x}..0x{BASE+hi:08x}  ({n} code ptrs); addr at slot {(i-lo)//4}")
                # who loads the table base?
                base=BASE+lo; bb=base.to_bytes(4,'big'); j=0; refs=[]
                while True:
                    j=b.find(bb,j)
                    if j<0: break
                    tg='ldi:32' if (j>=2 and b[j-2]==0x9f and (b[j-1]&0xf0)==0x80) else 'word'
                    refs.append((BASE+j,tg)); j+=1
                print(f"    base referrers: " + " ".join(f"0x{a:08x}({t})" for a,t in refs[:12]))
        i+=1

def vtdump(vt,n=64):
    print(f"vtable 0x{vt:08x}: offset-to-top=0x{wd(vt)&0xffffffff:08x} rtti=0x{wd(vt+4)&0xffffffff:08x}")
    k=0
    while k<n:
        adj=wd(vt+8+8*k); fn=wd(vt+0xC+8*k)
        if not is_code(fn): break
        off=0xC+8*k
        print(f"  slot[{k}] @+0x{off:02x}  fn=0x{fn:08x}  adj={sx((adj>>16)&0xffff,16) if adj is not None else '?'}")
        k+=1
    print(f"  ({k} slots)")

def vtof(funcs):
    for f in funcs:
        nd=f.to_bytes(4,'big'); i=0; hits=[]
        while True:
            i=b.find(nd,i)
            if i<0: break
            a=BASE+i
            # a fnptr slot sits at vt+0xC+8k, i.e. preceded 4 bytes earlier by an adjustor
            if i%4==0 and is_adj(wd(a-4)):
                # walk back to vtable base: entries are 8 bytes; header is 8 bytes
                vtb=a-0xC
                while vtb-8>=BASE and is_code(wd(vtb-8+0xC)) and is_adj(wd(vtb-8+8)):
                    vtb-=8
                slot=(a-(vtb+0xC))//8
                hits.append((a,vtb,slot))
            i+=1
        print(f"=== 0x{f:08x} : {len(hits)} vtable slot(s) ===")
        for a,vtb,slot in hits:
            print(f"    vt 0x{vtb:08x} slot[{slot}] (call @(vptr,#0x{0xC+8*slot:x}))  fnptr@0x{a:08x}")

def vtfind(minslots=4):
    p=0x10790000-BASE; end=0x107f0000-BASE; found=0
    while p<end:
        # candidate vtable start: header [off-to-top][rtti] then [adj][fn]...
        if is_adj(wd(BASE+p+8)) and is_code(wd(BASE+p+0xC)):
            k=0
            while is_code(wd(BASE+p+0xC+8*k)) and is_adj(wd(BASE+p+8+8*k)): k+=1
            if k>=minslots:
                print(f"  vt 0x{BASE+p:08x}  {k} slots  first=0x{wd(BASE+p+0xC):08x}")
                found+=1; p+=8*k+8; continue
        p+=4
    print(f"({found} vtables)")

if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='rcall': rcall([int(x,0) for x in sys.argv[2:]])
    elif cmd=='table': table(int(sys.argv[2],0))
    elif cmd=='vtdump': vtdump(int(sys.argv[2],0), int(sys.argv[3]) if len(sys.argv)>3 else 64)
    elif cmd=='vtof': vtof([int(x,0) for x in sys.argv[2:]])
    elif cmd=='vtfind': vtfind(int(sys.argv[2]) if len(sys.argv)>2 else 4)
    else: print("unknown:",cmd)
