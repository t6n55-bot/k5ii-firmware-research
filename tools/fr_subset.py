"""Conservative FR30 subset listing; unknown words remain explicit.
Instruction encodings checked against GNU cpu/fr30.cpu. Not an FR80 disassembler.
Linear listing requires a known instruction boundary; it is not code discovery.
"""
from pathlib import Path
import sys

BASE = 0x10000000
def sx(v, n): return v - (1 << n) if v & (1 << (n-1)) else v

def decode(b, p):
    w=int.from_bytes(b[p:p+2], 'big'); h=w>>8; i=w&15; j=(w>>4)&15
    pc=BASE+p; n=2; t=f'.word 0x{w:04x} ; UNKNOWN'
    if w&0xfff0==0x9f80:
        n=6;t=f'ldi:32 #0x{int.from_bytes(b[p+2:p+6],"big"):08x},r{i}'
    elif h==0x9b:
        n=4;t=f'ldi:20 #0x{(j<<16)|int.from_bytes(b[p+2:p+4],"big"):x},r{i}'
    elif w>>12==0xc:t=f'ldi:8 #0x{(w>>4)&255:x},r{i}'
    elif w>>12==0xd:t=f'call{":d" if w&0x800 else ""} 0x{pc+2+2*sx(w&0x7ff,11):08x}'
    elif w>>12 in (0xe,0xf):
        cc=['ra','no','eq','ne','c','nc','n','p','v','nv','lt','ge','le','gt','ls','hi'][(w>>8)&15]
        t=f'b{cc}{":d" if w>>12==15 else ""} 0x{pc+2+2*sx(w&255,8):08x}'
    elif h in (0xaf,0xab,0xbf,0xbb):
        op={0xaf:"mul",0xab:"mulu",0xbf:"mulh",0xbb:"muluh"}[h];t=f"{op} r{j},r{i}"
    elif h==0x1f:t=f'int #0x{w&255:02x}'
    elif h==0x8b:t=f'mov r{j},r{i}'
    elif h in (0,1,2,4,5,6):
        op=['ld','lduh','ldub'][h%4];a=f'@(r13,r{j})' if h<4 else f'@r{j}';t=f'{op} {a},r{i}'
    elif h in (0x10,0x11,0x12,0x14,0x15,0x16):
        op=['st','sth','stb'][h%4];a=f'@(r13,r{j})' if h<0x14 else f'@r{j}';t=f'{op} r{i},{a}'
    elif h in (3,0x13):t=f'ld @(r15,{j*4}),r{i}' if h==3 else f'st r{i},@(r15,{j*4})'
    elif w>>12 in (2,3,4,5,6,7):
        top=w>>12;scale={2:4,3:4,4:2,5:2,6:1,7:1}[top];d=sx((w>>4)&255,8)*scale
        op={2:'ld',3:'st',4:'lduh',5:'sth',6:'ldub',7:'stb'}[top]
        t=f'{op} @(r14,{d}),r{i}' if top%2==0 else f'{op} r{i},@(r14,{d})'
    elif w in (0x9720,0x9f20,0x9fa0,0x9f90):t={0x9720:'ret',0x9f20:'ret:d',0x9fa0:'nop',0x9f90:'leave'}[w]
    elif w&0xfff0 in (0x9700,0x9f00,0x9710,0x9f10):
        t=('call' if w&0x10 else 'jmp')+(':d' if h==0x9f else '')+f' @r{i}'
    elif w&0xfff0 in (0x1700,0x0700,0x1780,0x0780):
        reg=f'dr{i}' if w&0x80 else f'r{i}';t=f'st {reg},@-r15' if h==0x17 else f'ld @r15+,{reg}'
    elif h in (0x8c,0x8d,0x8e,0x8f):
        load=h<0x8e;start=0 if h in (0x8c,0x8e) else 8
        regs=[start+k if load else start+7-k for k in range(8) if w&(1<<k)]
        t=('ldm' if load else 'stm')+f' ({",".join("r"+str(x) for x in regs)})'
    elif h in (0xa0,0xa1,0xa2,0xa4,0xa5,0xa6,0xa7,0xa8,0xa9,0xaa,0xac,0xad,0xae,0xb0,0xb1,0xb2,0xb4,0xb5,0xb6,0xb8,0xb9,0xba,0x82,0x92,0x9a):
        op={0xa0:'addn',0xa1:'addn2',0xa2:'addn',0xa4:'add',0xa5:'add2',0xa6:'add',0xa7:'addc',0xa8:'cmp',0xa9:'cmp2',0xaa:'cmp',0xac:'sub',0xad:'subc',0xae:'subn',0xb0:'lsr',0xb1:'lsr2',0xb2:'lsr',0xb4:'lsl',0xb5:'lsl2',0xb6:'lsl',0xb8:'asr',0xb9:'asr2',0xba:'asr',0x82:'and',0x92:'or',0x9a:'eor'}[h]
        rr=h in (0xa2,0xa6,0xa7,0xaa,0xac,0xad,0xae,0xb2,0xb6,0xba,0x82,0x92,0x9a)
        arg=f'r{j}' if rr else f'#{j-16 if h in (0xa1,0xa5,0xa9) else j}'
        t=f'{op} {arg},r{i}'
    elif w&0xffc0==0x9780:t=f'{["extsb","extub","extsh","extuh"][j-8]} r{i}'
    elif h in (0x84,0x85,0x86,0x94,0x95,0x96,0x9c,0x9d,0x9e):
        op={0x84:'and',0x85:'andh',0x86:'andb',0x94:'or',0x95:'orh',0x96:'orb',0x9c:'eor',0x9d:'eorh',0x9e:'eorb'}[h];t=f'{op} r{j},@r{i}'
    elif h in (0x08,0x18,0x0c,0x1c,0x0b,0x1b,0x09,0x19,0x0d,0x1d,0x0a,0x1a,0x0e,0x1e):
        d8=w&0xff;sz={0x08:4,0x18:4,0x0c:4,0x1c:4,0x0b:4,0x1b:4,0x09:2,0x19:2,0x0d:2,0x1d:2}.get(h,1);dire=d8*sz
        suf={4:'',2:'h',1:'b'}[sz]
        form={0x08:'@0x{d:x},r13',0x18:'r13,@0x{d:x}',0x0c:'@0x{d:x},@r13+',0x1c:'@r13+,@0x{d:x}',0x0b:'@0x{d:x},@-r15',0x1b:'@r15+,@0x{d:x}',
              0x09:'@0x{d:x},r13',0x19:'r13,@0x{d:x}',0x0d:'@0x{d:x},@r13+',0x1d:'@r13+,@0x{d:x}',0x0a:'@0x{d:x},r13',0x1a:'r13,@0x{d:x}',0x0e:'@0x{d:x},@r13+',0x1e:'@r13+,@0x{d:x}'}[h]
        t=f'dmov{suf} '+form.format(d=dire)
    elif h==0x87:t=f'stilm #0x{w&0x1f:x}'
    elif h in (0x83,0x93):t=('andccr' if h==0x83 else 'orccr')+f' #0x{w&0xff:02x}'
    elif w&0xfff0==0x0710:t=f'mov ps,r{i}'
    elif w&0xfff0==0x1710:t=f'mov r{i},ps'
    elif w==0x0790:t='ld @r15+,ps'
    elif w==0x1790:t='st ps,@-r15'
    elif w==0x9730:t='reti'
    elif w==0x9f30:t='inte'
    elif w&0xfff0==0x9740:t=f'div0s r{i}'
    elif w&0xfff0==0x9750:t=f'div0u r{i}'
    elif w&0xfff0==0x9760:t=f'div1 r{i}'
    elif w&0xfff0==0x9770:t=f'div2 r{i}'
    elif w==0x9f60:t='div3'
    elif w==0x9f70:t='div4s'
    elif h in (0x80,0x81,0x90,0x91,0x98,0x99,0x88,0x89):
        op={0x80:'bandl',0x81:'bandh',0x90:'borl',0x91:'borh',0x98:'beorl',0x99:'beorh',0x88:'btstl',0x89:'btsth'}[h];t=f'{op} #{j},@r{i}'
    elif h in (0xbc,0xbd):t=('ldres' if h==0xbc else 'stres')+f' @r{i}+,#{j}'
    elif h==0x0f:t=f'enter #{(w&255)*4}'
    elif h==0xa3:t=f'addsp #{sx(w&255,8)*4}'
    elif h in (0xb3,0xb7):t=f'mov r{i},dr{j}' if h==0xb3 else f'mov dr{j},r{i}'
    elif w&0xffc0==0x9fc0:n=4;t=f'.long 0x{int.from_bytes(b[p:p+4],"big"):08x} ; COPROCESSOR UNDECODED'
    return n,t

def listing(b,start,end):
    p=start-BASE if start>=BASE else start;end=end-BASE if end>=BASE else end
    while p<end:
        n,t=decode(b,p)
        yield f'{BASE+p:08x}  {b[p:p+n].hex(" "):17} {t}'
        p+=n

if __name__=='__main__':
    b=Path(sys.argv[1]).read_bytes()
    print('\n'.join(listing(b,int(sys.argv[2],0),int(sys.argv[3],0))))
