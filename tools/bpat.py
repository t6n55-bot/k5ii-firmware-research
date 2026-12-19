"""Byte-pattern search over k5ii.rom. Offline, read-only.
Usage:
  bpat.py hex <hexbytes>            find literal byte sequence (spaces optional)
  bpat.py vid <hex16>              find little-endian 16-bit word (e.g. vid 0x0A17)
  bpat.py devdesc                  scan for USB device descriptor headers (12 01)
  bpat.py cfgdesc                  scan for USB config descriptor headers (09 02)
Reports runtime addr (offset+0x10000000) and context bytes.
"""
import sys
from pathlib import Path
BASE=0x10000000
b=Path('k5ii.rom').read_bytes()

def find_all(needle):
    out=[]; start=0
    while True:
        i=b.find(needle,start)
        if i<0: break
        out.append(i); start=i+1
    return out

def hexdump(off,n=24,back=0):
    s=off-back; e=off+n
    return b[s:e].hex(' ')

cmd=sys.argv[1]
if cmd=='hex':
    needle=bytes.fromhex(sys.argv[2].replace(' ',''))
    hits=find_all(needle)
    print(f"pattern {needle.hex(' ')}: {len(hits)} hits")
    for i in hits[:200]:
        print(f"  0x{BASE+i:08x}  {hexdump(i,32)}")
elif cmd=='vid':
    v=int(sys.argv[2],0)
    needle=v.to_bytes(2,'little')
    hits=find_all(needle)
    print(f"LE16 {v:#06x} = bytes {needle.hex(' ')}: {len(hits)} hits (showing up to 60)")
    for i in hits[:60]:
        print(f"  0x{BASE+i:08x}  ctx: {hexdump(i,20,8)}")
elif cmd=='devdesc':
    # device descriptor: bLength=0x12, bDescriptorType=0x01, bcdUSB (0x0200 or 0x0110)
    hits=find_all(bytes([0x12,0x01]))
    print(f"'12 01' candidates: {len(hits)}")
    for i in hits:
        ctx=b[i:i+18]
        bcd=int.from_bytes(ctx[2:4],'little')
        if bcd in (0x0200,0x0110,0x0100,0x0210,0x0201):
            vid=int.from_bytes(ctx[8:10],'little')
            pid=int.from_bytes(ctx[10:12],'little')
            print(f"  0x{BASE+i:08x} bcdUSB={bcd:#06x} class={ctx[4]:#04x} VID={vid:#06x} PID={pid:#06x} bcdDev={int.from_bytes(ctx[12:14],'little'):#06x}")
            print(f"     raw: {ctx.hex(' ')}")
elif cmd=='cfgdesc':
    hits=find_all(bytes([0x09,0x02]))
    print(f"'09 02' candidates: {len(hits)}")
    for i in hits:
        ctx=b[i:i+9]
        total=int.from_bytes(ctx[2:4],'little')
        nif=ctx[4]
        if 0<total<2048 and 0<nif<8:
            print(f"  0x{BASE+i:08x} wTotalLength={total} bNumIf={nif} bConfVal={ctx[5]} attr={ctx[7]:#04x} maxpow={ctx[8]}")
            print(f"     raw: {b[i:i+total if total<64 else i+64].hex(' ')}")
