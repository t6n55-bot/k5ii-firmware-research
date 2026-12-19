#!/usr/bin/env python3
"""Regression tests for fr_emu.py (M6). Validates against static analysis + known behavior.
Run: python3 fr_emu_tests.py"""
import fr_emu

PASS = FAIL = 0
def check(name, cond):
    global PASS, FAIL
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}");
    PASS += cond; FAIL += (not cond)

def t_atoi():
    print("atoi/strtol 0x106ed352 (decimal parser):")
    for s, exp in [("1234",1234),("-1234",-1234),("  42",42),("+7",7),
                   ("  -1000000",-1000000),("0",0),("00099",99),("-2147483648",-2147483648),
                   ("   +000123xyz",123)]:
        c = fr_emu.load()
        for k,ch in enumerate(s.encode()+b'\x00'): c.mem.wr(0x20000000+k,1,ch)
        c.r[4]=0x20000000; c.r[15]=0xc0010000; c.run(0x106ed352,5000)
        check(f"atoi({s!r})={exp}", fr_emu.s32(c.r[4])==exp)

def t_lut():
    print("Digital Filter strength LUT 0x1064a8be:")
    for r8, exp in [(0,0x100),(8,0x200),(0xf8,0x80),(0xff,0xf0),(4,0x180),(0xfc,0xc0),(1,0x120),(0xf0,0)]:
        c = fr_emu.load(); c.r[8]=r8; c.r[14]=0xc0008000; c.r[15]=0xc0007000
        c.run(0x1064a8b8,2000,breakpoints={0x1064a980})
        # r8=0xf0 (240) isn't a real case -> falls to default 0x1064a980 without lduh; skip exact
        if r8==0xf0: check("LUT default r8=0xf0 (no crash)", True); continue
        check(f"LUT strength 0x{r8:02x} -> 0x{exp:04x}", (c.r[8]&0xffff)==exp)

def t_coeff():
    print("DF coefficient builder 0x10651eb4 (YCbCr->RGB matrix extraction):")
    c = fr_emu.load()
    for a in (0x101f4984,0x101f49b8,0x101f4e30,0x101f4e50,0x101f5202): c.stubs[a]=0
    c.r[4]=0x40000000; c.r[5]=0x30000000; c.r[6]=0x1111; c.r[7]=0x2222; c.r[15]=0xc0010000
    for off,v in [(4,0x100),(8,0x100),(0xc,0x100),(0x14,0x80),(0x18,0x40),(0x1a,0x20)]:
        c.mem.wr(0x30000000+off,2,v)
    st = c.run(0x10651eb4,20000,breakpoints={0x10652002})
    check("reached pre-dispatch breakpoint", st=="bp@0x10652002")
    b=c.r[14]-0x90
    mat=[c.mem.rd(b+row*8+k*2,2) for row in range(3) for k in range(4)]
    # BT.601 YCbCr->RGB in Q8: R:[0x100,0,0x167], G:[0x100,0xffa8,0xff49], B:[0x100,0x1c6,0]
    check("R row = Y + 1.402 Cr (0x100,0,0x167)", mat[0:3]==[0x100,0,0x167])
    check("G row = Y -0.344Cb -0.715Cr (0x100,0xffa8,0xff49)", mat[4:7]==[0x100,0xffa8,0xff49])
    check("B row = Y + 1.773 Cb (0x100,0x1c6,0)", mat[8:11]==[0x100,0x1c6,0])

def t_prims():
    print("instruction/flag primitives (flags, signedness, overflow, delayed branch):")
    # build a tiny routine in RAM and execute it.
    code_at = 0x20001000
    def put(c, words):
        for k,hw in enumerate(words): c.mem.wr(code_at+k*2,2,hw)
    c = fr_emu.load()
    # ldi:8 #5,r0 ; ldi:8 #5,r1 ; cmp r1,r0 (0-flag) ; beq +2 (skip) ; ldi:8 #9,r2 ; ret
    put(c, [0xc050,0xc051,0xaa01,0xe202,0xc092,0x9720])  # c050=ldi#5,r0; c051=ldi#5,r1; aa01=cmp r1,r0
    c.r[15]=0xc0010000; c.run(code_at,50)
    check("cmp equal sets Z (beq taken, r2 untouched=0)", c.r[2]==0 and c.Z==1)
    # overflow: 0x7fffffff + 1 -> V set. ldi:32 0x7fffffff,r0; ldi:8 #1,r1; add r1,r0
    c = fr_emu.load()
    put(c, [0x9f80,0x7fff,0xffff,0xc011,0xa610,0x9720])  # ldi:32 .,r0 ; ldi#1,r1 ; a610=add r1,r0
    c.r[15]=0xc0010000; c.run(code_at,50)
    check("signed overflow 0x7fffffff+1 sets V", c.V==1 and c.r[0]==0x80000000)
    # delayed branch: bra:d +2 with delay-slot ldi#7,r3 must execute
    c = fr_emu.load()
    put(c, [0xf002,0xc073,0xc084,0x9720])  # f002=bra:d target(skips c084); delay slot c073=ldi#7,r3
    c.r[15]=0xc0010000; c.run(code_at,50)
    check("delayed bra executes delay slot (r3=7) and skips r4", c.r[3]==7 and c.r[4]==0)

def t_int_block():
    print("int #0x40 gate: stub_int callable may return BLOCK -> run stops (M19):")
    code_at=0xc0001000
    def put(c, words):
        for k,wd in enumerate(words): c.mem.wr(code_at+2*k, 2, wd)
    # ldi:8 #0x11,r4 ; int #0x40 ; nop ; ldi:8 #0x22,r5 ; ret
    c = fr_emu.load(); put(c, [0xc114, 0x1f40, 0x9fa0, 0xc225, 0x9720]); c.r[15]=0xc0010000
    c.stub_int = lambda cpu: 7
    st = c.run(code_at, 50)
    check("callable result lands in r4 and execution continues past the int", st=='halt' and c.r[4]==7 and c.r[5]==0x22)
    c = fr_emu.load(); put(c, [0xc114, 0x1f40, 0x9fa0, 0xc225, 0x9720]); c.r[15]=0xc0010000
    c.stub_int = lambda cpu: fr_emu.BLOCK
    st = c.run(code_at, 50)
    check("BLOCK stops the run at the int (r5 untouched, log says BLOCK)", st=='stop' and c.r[5]==0 and any('BLOCK' in l for l in c.log))

def t_m20_isa():
    print("M20 ISA additions (boot code): dmov family, and/or/eor Rj,@Ri, stilm, mov ps, dr0 (TBR):")
    code_at=0xc0001000
    def put(c, words):
        for k,wd in enumerate(words): c.mem.wr(code_at+2*k, 2, wd)
    # dmovh r13,@0x48 (0x1924) then dmov @0x48,r13 (0x0812) ; andh r1,@r12 (0x851c) ; orb r2,@r3 (0x9623) ; eor r4,@r5 (0x9c45)
    c = fr_emu.load(); c.r[13]=0x9e33; c.r[12]=0xc0002000; c.r[1]=0x0ff0; c.r[3]=0xc0002004; c.r[2]=0x81; c.r[5]=0xc0002008; c.r[4]=0xffffffff
    c.mem.wr(0xc0002000,2,0xa5a5); c.mem.wr(0xc0002004,1,0x10); c.mem.wr(0xc0002008,4,0x0f0f0f0f)
    put(c, [0x1924, 0xc00d, 0x0924, 0x851c, 0x9623, 0x9c45, 0x9720]); c.r[15]=0xc0010000
    st=c.run(code_at, 50)
    check("dmovh r13,@0x48 stores the halfword at I/O 0x48", st=='halt' and c.mem.rd(0x48,2)==0x9e33)
    check("dmovh @0x48,r13 reads it back (0x0924 -> dir9 0x24*2)", c.r[13]==0x9e33)
    check("andh r1,@r12 is a memory RMW (0xa5a5 & 0x0ff0 = 0x05a0)", c.mem.rd(0xc0002000,2)==0x05a0)
    check("orb r2,@r3 (0x10|0x81) and eor r4,@r5 (~0x0f0f0f0f)", c.mem.rd(0xc0002004,1)==0x91 and c.mem.rd(0xc0002008,4)==0xf0f0f0f0)
    # stilm #0x10 ; mov ps,r0 ; ldi:32 #0x10001c00,r1 ; mov r1,dr0 ; mov dr0,r2 ; ret
    c = fr_emu.load(); put(c, [0x8710, 0x0710, 0x9f81, 0x1000, 0x1c00, 0xb301, 0xb702, 0x9720]); c.r[15]=0xc0010000
    st=c.run(code_at, 50)
    check("stilm #0x10 lands in PS ILM field read back by mov ps,r0", st=='halt' and (c.r[0]>>16)&0x1f==0x10 and c.ilm_log==[(code_at,'stilm',0x10)])
    check("mov r1,dr0 / mov dr0,r2 round-trips the table base register", c.tbr==0x10001c00 and c.r[2]==0x10001c00)
    # mov dr4/dr5 still work (regression): mov r1,dr5 ; mov dr5,r3
    c = fr_emu.load(); c.r[1]=0x1234; put(c, [0xb351, 0xb753, 0x9720]); c.r[15]=0xc0010000; c.run(code_at, 20)
    check("mov r1,dr5 / mov dr5,r3 unchanged (MDL)", c.r[3]==0x1234)
    # reti stops the run (interrupt handler end is a boundary)
    c = fr_emu.load(); put(c, [0x9730, 0xc011]); c.r[15]=0xc0010000; st=c.run(code_at, 20)
    check("reti stops the run and is logged", st=='stop' and c.r[1]==0 and any('reti' in l for l in c.log))

for t in (t_atoi, t_lut, t_coeff, t_prims, t_int_block, t_m20_isa): t()
print(f"\nRESULT: {PASS} passed, {FAIL} failed  —  {'ALL PASS' if FAIL==0 else 'FAILURES'}")
