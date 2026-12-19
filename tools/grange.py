"""Print strings whose runtime addr is in [lo,hi], optional regex filter. Args: lo hi [regex]"""
import sys,re
lo=int(sys.argv[1],0); hi=int(sys.argv[2],0)
rx=re.compile(sys.argv[3],re.I) if len(sys.argv)>3 else None
EV="<project>/interfaces-branch/evidence/all_strings.txt"
for line in open(EV,encoding='latin1'):
    a,_,s=line.rstrip("\n").partition("\t")
    try: v=int(a,16)
    except: continue
    if lo<=v<=hi and (rx is None or rx.search(s)):
        print(line.rstrip("\n"))
