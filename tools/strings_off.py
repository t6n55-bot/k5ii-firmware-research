"""Extract ASCII strings with runtime address (offset+0x10000000). Offline."""
from pathlib import Path
import sys, re
BASE=0x10000000
b=Path('k5ii.rom').read_bytes()
minlen=int(sys.argv[1]) if len(sys.argv)>1 else 4
out=[]
i=0; n=len(b)
while i<n:
    if 0x20<=b[i]<0x7f:
        j=i
        while j<n and 0x20<=b[j]<0x7f: j+=1
        if j-i>=minlen:
            out.append((i, b[i:j].decode('latin1')))
        i=j
    else:
        i+=1
for off,s in out:
    print(f"0x{BASE+off:08x}\t{s}")
