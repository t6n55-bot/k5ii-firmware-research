"""Linear FR-subset disassembly of a runtime range. Args: start end"""
import sys
sys.path.insert(0,'.')
from fr_subset import decode
from pathlib import Path
BASE=0x10000000
b=Path('k5ii.rom').read_bytes()
start=int(sys.argv[1],0); end=int(sys.argv[2],0)
p=start-BASE
while p < end-BASE:
    n,t=decode(b,p)
    raw=b[p:p+n].hex()
    print(f"0x{BASE+p:08x}: {raw:<14} {t}")
    p+=n
