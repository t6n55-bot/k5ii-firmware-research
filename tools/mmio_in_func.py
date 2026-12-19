"""Track ldi:32 register loads and report subsequent ld/st through those regs,
so we see which MMIO addresses a function reads/writes. Heuristic: follows a
register's immediate value until it's overwritten. Args: start end"""
import sys
sys.path.insert(0,'.')
from fr_subset import decode
from pathlib import Path
import re
BASE=0x10000000
b=Path('k5ii.rom').read_bytes()
start=int(sys.argv[1],0); end=int(sys.argv[2],0)
regval={}  # reg -> immediate
p=start-BASE
while p<end-BASE:
    n,t=decode(b,p)
    a=BASE+p
    # ldi:32 #imm,rN
    m=re.match(r'ldi:32 #(0x[0-9a-f]+),r(\d+)',t)
    if m:
        regval[int(m.group(2))]=int(m.group(1),16)
    else:
        # ldi:20/ldi:8 also set regs (clear tracking - not MMIO base typically)
        m2=re.match(r'ldi:(?:20|8) #(0x[0-9a-f]+),r(\d+)',t)
        if m2: regval[int(m2.group(2))]=int(m2.group(1),16)
        # ld/st through @rN or @(rN,...) or @(r13,rN)
        for mm in re.finditer(r'@r(\d+)\b',t):
            reg=int(mm.group(1))
            if reg in regval and (regval[reg]>>24) in (0x40,):
                print(f"0x{a:08x}: {t:32s} ; @r{reg}=0x{regval[reg]:08x}")
        # addn #k,rN adjusts a tracked reg (register+offset addressing base)
        ma=re.match(r'addn #(\d+),r(\d+)',t)
        if ma and int(ma.group(2)) in regval:
            regval[int(ma.group(2))]+=int(ma.group(1))
    p+=n
