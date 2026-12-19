#!/usr/bin/env python3
"""fr_emu.py — minimal Fujitsu FR (FR30/FR80-subset) interpreter for OFFLINE execution of small,
self-contained K-5 II firmware routines (M6). Reuses the fr_subset encoding knowledge.

No off-the-shelf FR execution emulator exists (QEMU/Unicorn: no FR target; Ghidra: disasm only).
This executes the instruction subset our leaf routines need, with tracing, register/memory
inspection, breakpoints, deterministic execution, and an instruction-count limit.

NOT a full FR80 core: coprocessor ops, `int` syscalls, and anything touching real MMIO/RTOS are
unsupported (they raise). Intended for pure arithmetic / table-lookup routines. Big-endian.
"""
from pathlib import Path

BASE = 0x10000000
MASK = 0xffffffff
BLOCK = object()   # M19: returned by a stub_int callable when the modelled syscall would block the task
def u32(x): return x & MASK
def s32(x): x &= MASK; return x - (1 << 32) if x & 0x80000000 else x
def sx(v, n): return v - (1 << n) if v & (1 << (n-1)) else v

class Mem:
    """ROM-backed, with a sparse write overlay (RAM). Big-endian words.
    M33 (opt-in, ALIAS_80): the 0x80000000.. window is the uncached alias of the RAM the CPU otherwise addresses at
    0xc0000000.. (the firmware reads hardware-written buffers — decoded icons, the glyph atlas — through 0x81xxxxxx while the
    display controller is given the physical address and the CPU draws at 0xc1xxxxxx; EXECUTED evidence in M33 run _m33b).
    With the alias on, both views share the overlay (a + 0x40000000)."""
    ALIAS_80 = False
    def __init__(self, rom, trace=None):
        self.rom = rom; self.ov = {}; self.trace = trace; self.cpu = None
    def _rb(self, a):
        if self.ALIAS_80 and 0x80000000 <= a < 0x90000000: a += 0x40000000
        if a in self.ov: return self.ov[a]
        off = a - BASE
        if 0 <= off < len(self.rom): return self.rom[off]
        return 0
    def rd(self, a, sz):
        v = 0
        for k in range(sz): v = (v << 8) | self._rb(a + k)   # big-endian
        if self.trace: self.trace('r', a, sz, v)
        return v
    def wr(self, a, sz, val):
        val &= (1 << (8*sz)) - 1
        b = a + 0x40000000 if (self.ALIAS_80 and 0x80000000 <= a < 0x90000000) else a
        for k in range(sz): self.ov[b + k] = (val >> (8*(sz-1-k))) & 0xff
        if self.trace: self.trace('w', a, sz, val)
        if self.cpu is not None: self.cpu._on_write(a, sz, val)

class CPU:
    def __init__(self, rom, trace_insn=False, trace_mem=False):
        self.r = [0]*16; self.rp = 0; self.md = 0        # md = multiply result (64-bit)
        self.N = self.Z = self.V = self.C = 0
        self.ps_extra = 0      # M20: PS bits other than the CCR flags (ILM/S/I); kept for mov ps / andccr / orccr / stilm
        self.ilm_log = []      # M20: (pc, value) for stilm / andccr / orccr (boot code)
        self.tbr = 0; self.ssp = 0; self.usp = 0   # M20: dedicated registers dr0 (TBR), dr2 (SSP), dr3 (USP)
        self.pc = 0; self.halt_addr = None; self.icount = 0
        self.stubs = {}        # {addr: return_value} — calls to these return immediately (RTOS stubs)
        self.stub_hits = []
        self.stub_int = None   # if set (int or callable), `int #k` returns it in r4 and continues
        self.int_hits = []
        self.trace_insn = trace_insn
        self.log = []
        # --- M7-ph2 Task B: framebuffer regions, write tracing, watchpoints, OOB detection ---
        self.fb = None          # (lo, hi) destination framebuffer bounds
        self.fb_writes = []     # writes inside the framebuffer: (addr, sz, val, pc)
        self.fb_overrun = []    # writes in the 16-byte guard band outside fb (over/underrun)
        self.watchpoints = set()# addrs that break execution on write
        self.wp_hit = None
        self.mem = Mem(rom, (lambda *a: self._mt(*a)) if trace_mem else None)
        self.mem.cpu = self
    def _mt(self, op, a, sz, v): self.log.append(f"    mem {op}{sz} [0x{a:08x}] = 0x{v:0{sz*2}x}")
    def set_framebuffer(self, lo, size, fill=0):
        self.fb = (lo, lo + size)
        for a in range(lo, lo + size): self.mem.ov[a] = fill   # start empty/known
    def _on_write(self, a, sz, val):
        if self.fb is not None:
            lo, hi = self.fb
            if lo <= a < hi: self.fb_writes.append((a, sz, val, self.pc))
            elif lo - 16 <= a < lo or hi <= a < hi + 16:
                self.fb_overrun.append((a, sz, val, self.pc))
        if self.watchpoints and a in self.watchpoints:
            self.wp_hit = (a, self.pc)
    # flag helpers
    def _setlogic(self, res):
        res = u32(res); self.Z = int(res == 0); self.N = res >> 31
    def _setsub(self, a, b):
        a = u32(a); b = u32(b); res = u32(a - b)
        self.Z = int(res == 0); self.N = res >> 31
        self.C = int(a < b)   # borrow
        self.V = int(((a ^ b) & (a ^ res)) >> 31 & 1)
        return res
    def _setadd(self, a, b):
        a = u32(a); b = u32(b); res = u32(a + b)
        self.Z = int(res == 0); self.N = res >> 31
        self.C = int((a + b) > MASK)
        self.V = int((~(a ^ b) & (a ^ res)) >> 31 & 1)
        return res
    def cond(self, cc):
        N,Z,V,C = self.N,self.Z,self.V,self.C
        return [1,0, Z, 1-Z, C, 1-C, N, 1-N, V, 1-V, N^V, 1-(N^V),
                Z|(N^V), 1-(Z|(N^V)), C|Z, 1-(C|Z)][cc]

    def run(self, entry, max_insns=200000, breakpoints=()):
        self.pc = entry; self.rp = 0xDEAD0000; self.halt_addr = self.rp
        bps = set(breakpoints)
        while self.icount < max_insns:
            if self.pc == self.halt_addr: return 'halt'
            if self.pc in bps: return f'bp@0x{self.pc:08x}'
            nxt = self.step()
            if nxt == 'STOP': return 'stop'
            self.icount += 1
            if self.wp_hit is not None: return f'watchpoint@0x{self.wp_hit[0]:08x}'
        return 'limit'

    def _branch(self, target, delayed):
        """Execute delay slot (if delayed) then set pc=target."""
        if delayed:
            self.pc += self._cur_n          # move past the branch to the delay-slot insn
            self.step(delay=True); self.icount += 1
        self.pc = target

    def step(self, delay=False):
        b = self.mem; p = self.pc
        w = (b._rb(p) << 8) | b._rb(p+1); h = w >> 8; i = w & 15; j = (w >> 4) & 15
        n = 2; self._cur_n = 2
        def ext(k): return b.rd(p+2, k)
        if self.trace_insn and not delay:
            from fr_subset import decode
            try: _, txt = decode(self.rom_bytes, p - BASE)
            except Exception: txt = '?'
            self.log.append(f"0x{p:08x}: {txt:<28} " + " ".join(f"r{k}=0x{self.r[k]:x}" for k in (0,1,4,5) ))
        adv = True   # advance pc by n at end unless a branch handled it

        if w & 0xfff0 == 0x9f80:                      # ldi:32 #imm,ri
            n = 6; self.r[i] = u32(ext(4))
        elif h == 0x9b:                               # ldi:20 #imm,ri
            n = 4; self.r[i] = u32((j << 16) | b.rd(p+2, 2))
        elif w >> 12 == 0xc:                          # ldi:8 #u8,ri
            self.r[i] = (w >> 4) & 0xff
        elif h in (0, 1, 2, 4, 5, 6):                 # loads
            sz = {0:4,1:2,2:1}[h % 4]
            addr = (self.r[13] + self.r[j]) if h < 4 else self.r[j]
            v = b.rd(u32(addr), sz)
            if h % 4 == 0: v = s32(v) & MASK
            self.r[i] = u32(v)
        elif h in (0x10, 0x11, 0x12, 0x14, 0x15, 0x16):   # stores
            sz = {0:4,1:2,2:1}[h % 4]
            addr = (self.r[13] + self.r[j]) if h < 0x14 else self.r[j]
            b.wr(u32(addr), sz, self.r[i])
        elif w >> 12 in (2,3,4,5,6,7):                # @(r14,disp) frame access
            top = w >> 12; scale = {2:4,3:4,4:2,5:2,6:1,7:1}[top]; d = sx((w>>4)&255,8)*scale
            sz = {2:4,3:4,4:2,5:2,6:1,7:1}[top]; addr = u32(self.r[14] + d)
            if top % 2 == 0:
                v = b.rd(addr, sz); self.r[i] = u32(s32(v) if top == 2 else v)
            else:
                b.wr(addr, sz, self.r[i])
        elif h == 3:   self.r[i] = b.rd(u32(self.r[15] + j*4), 4)        # ld @(r15,n),ri
        elif h == 0x13: b.wr(u32(self.r[15] + j*4), 4, self.r[i])        # st ri,@(r15,n)
        elif w & 0xfff0 in (0x1700, 0x0700, 0x1780, 0x0780):            # st/ld @-r15 / @r15+
            dreg = bool(w & 0x80)   # 0x1781 = `st rp,@-r15` / 0x0781 = `ld @r15+,rp` (4-byte RP save)
            if h == 0x17:      # st ri/rp,@-r15  (push, 4 bytes)
                self.r[15] = u32(self.r[15]-4)
                b.wr(self.r[15], 4, self.rp if dreg else self.r[i])
            else:              # ld @r15+,ri/rp  (pop, 4 bytes)
                v = b.rd(self.r[15], 4); self.r[15] = u32(self.r[15]+4)
                if dreg: self.rp = v
                else: self.r[i] = v
        elif h in (0x8c, 0x8d, 0x8e, 0x8f):                              # ldm0/ldm1 / stm0/stm1
            start = 0 if h in (0x8c, 0x8e) else 8
            if h in (0x8c, 0x8d):                                       # LDM: bit k -> R(start+k); pop ascending
                regs = sorted(start + k for k in range(8) if w & (1 << k))
                for rr in regs:
                    self.r[rr] = b.rd(self.r[15], 4); self.r[15] = u32(self.r[15] + 4)
            else:                                                       # STM: bit k -> R(start+7-k) (reversed vs LDM)
                regs = sorted(start + (7 - k) for k in range(8) if w & (1 << k))
                for rr in reversed(regs):                               # push so lowest reg lands at lowest addr
                    self.r[15] = u32(self.r[15] - 4); b.wr(self.r[15], 4, self.r[rr])
        elif h == 0x8b: self.r[i] = self.r[j]                            # mov rj,ri
        elif h == 0xb7 and j in (4, 5): self.r[i] = u32(self.md >> 32) if j == 4 else u32(self.md)   # mov dr4(MDH)/dr5(MDL),ri
        elif h == 0xb3 and j in (4, 5):                                              # mov ri,dr4/dr5
            if j == 4: self.md = (self.md & MASK) | (u32(self.r[i]) << 32)
            else:      self.md = (self.md & (MASK << 32)) | u32(self.r[i])
        elif (w & 0xfff0) == 0x9740:                 # div0s ri  (M16 ISA gap: FR step division; MDH:MDL = self.md)
            a = s32(self.md & MASK); bb = s32(self.r[i])
            self._div = {'signed': True, 'absb': abs(bb) & MASK, 'negq': (a < 0) != (bb < 0), 'negr': a < 0}
            self.md = abs(a) & MASK                  # |dividend| in MDL, MDH = 0 (exact result after div1 x32 + div4s)
        elif (w & 0xfff0) == 0x9750:                 # div0u ri
            self._div = {'signed': False}; self.md &= MASK
        elif (w & 0xfff0) == 0x9760:                 # div1 ri: one restoring step of the 64-bit {MDH,MDL} / divisor
            d = getattr(self, '_div', {'signed': False})
            bb = d['absb'] if d.get('signed') else u32(self.r[i])
            self.md = (self.md << 1) & 0xffffffffffffffff
            hi = self.md >> 32
            if bb and hi >= bb: self.md = ((hi - bb) << 32) | (self.md & MASK) | 1
        elif (w & 0xfff0) == 0x9770 or w == 0x9f60: pass   # div2 / div3: remainder/quotient fix-ups folded into div0s/div4s
        elif w == 0x9f70:                            # div4s: apply the signs recorded at div0s
            d = getattr(self, '_div', None)
            if d and d.get('signed'):
                q = self.md & MASK; r_ = self.md >> 32
                if d['negq']: q = u32(-q)
                if d['negr']: r_ = u32(-r_)
                self.md = (r_ << 32) | q
        elif h in (0xab, 0xaf, 0xbb, 0xbf):                              # mulu/mul/muluh/mulh rj,ri -> md
            a, bb = self.r[i], self.r[j]
            if   h == 0xab: self.md = (a * bb) & 0xffffffffffffffff            # mulu 32x32 unsigned
            elif h == 0xaf: self.md = (s32(a) * s32(bb)) & 0xffffffffffffffff  # mul  32x32 signed
            elif h == 0xbb: self.md = ((a & 0xffff) * (bb & 0xffff)) & MASK    # muluh 16x16 unsigned
            else:           self.md = (sx(a & 0xffff,16) * sx(bb & 0xffff,16)) & MASK  # mulh 16x16 signed
        elif h == 0xa4: self.r[i] = self._setadd(self.r[i], j)           # add #u4,ri (sets flags)
        elif h == 0xa5: self.r[i] = self._setadd(self.r[i], (j-16) & MASK)  # add2 #s4 (sets flags)
        elif h == 0xa0: self.r[i] = u32(self.r[i] + j)                   # addn #u4 (no flags)
        elif h == 0xa1: self.r[i] = u32(self.r[i] + (j-16))             # addn2 #s4
        elif h == 0xa2: self.r[i] = u32(self.r[i] + self.r[j])           # addn rj,ri
        elif h == 0xa6: self.r[i] = self._setadd(self.r[i], self.r[j])   # add rj,ri
        elif h == 0xa7: self.r[i] = self._setadd(self.r[i], self.r[j]+self.C)  # addc
        elif h == 0xac: self.r[i] = self._setsub(self.r[i], self.r[j])   # sub rj,ri
        elif h == 0xad: self.r[i] = self._setsub(self.r[i], u32(self.r[j] + self.C))  # subc rj,ri (M26: first met at 0x105eb4c0 in the controller's startup path)
        elif h == 0xae: self.r[i] = u32(self.r[i] - self.r[j])           # subn
        elif h == 0xa8: self._setsub(self.r[i], j)                       # cmp #u4,ri
        elif h == 0xa9: self._setsub(self.r[i], (j-16) & MASK)           # cmp2 #s4,ri
        elif h == 0xaa: self._setsub(self.r[i], self.r[j])              # cmp rj,ri
        elif h == 0x82: self.r[i] = u32(self.r[i] & self.r[j]); self._setlogic(self.r[i])
        elif h == 0x92: self.r[i] = u32(self.r[i] | self.r[j]); self._setlogic(self.r[i])
        elif h == 0x9a: self.r[i] = u32(self.r[i] ^ self.r[j]); self._setlogic(self.r[i])
        elif h in (0x80, 0x81, 0x90, 0x91, 0x98, 0x99):   # bandl/bandh/borl/borh/beorl/beorh #u4,@ri (M14 ISA gap)
            a = u32(self.r[i]); v = b.rd(a, 1); m = j if (h & 1) == 0 else (j << 4)
            if h in (0x80, 0x81): v &= (m | (0xf0 if h == 0x80 else 0x0f))
            elif h in (0x90, 0x91): v |= m
            else: v ^= m
            b.wr(a, 1, v & 0xff)
        elif h in (0x88, 0x89):                          # btstl/btsth #u4,@ri -> Z
            v = b.rd(u32(self.r[i]), 1); m = j if h == 0x88 else (j << 4)
            self.Z = int((v & m) == 0); self.N = 0
        elif h == 0xb4: self.r[i] = u32(self.r[i] << j); self._setlogic(self.r[i])         # lsl #u4
        elif h == 0xb5: self.r[i] = u32(self.r[i] << (j+16)); self._setlogic(self.r[i])    # lsl2
        elif h == 0xb6: self.r[i] = u32(self.r[i] << (self.r[j]&31)); self._setlogic(self.r[i])
        elif h == 0xb0: self.r[i] = u32(self.r[i]) >> j; self._setlogic(self.r[i])          # lsr
        elif h == 0xb1: self.r[i] = u32(self.r[i]) >> (j+16); self._setlogic(self.r[i])     # lsr2
        elif h == 0xb2: self.r[i] = u32(self.r[i]) >> (self.r[j]&31); self._setlogic(self.r[i])
        elif h == 0xb8: self.r[i] = u32(s32(self.r[i]) >> j); self._setlogic(self.r[i])     # asr
        elif h == 0xb9: self.r[i] = u32(s32(self.r[i]) >> (j+16)); self._setlogic(self.r[i])
        elif h == 0xba: self.r[i] = u32(s32(self.r[i]) >> (self.r[j]&31)); self._setlogic(self.r[i])
        elif h in (0x84, 0x85, 0x86, 0x94, 0x95, 0x96, 0x9c, 0x9d, 0x9e):   # M20: and/or/eor Rj,@Ri (word/half/byte memory RMW)
            sz = {4: 4, 5: 2, 6: 1, 0xc: 4, 0xd: 2, 0xe: 1}[h & 0xf]; a = u32(self.r[i]); v = b.rd(a, sz); m = self.r[j] & ((1 << (8*sz)) - 1)
            res = (v & m) if h in (0x84, 0x85, 0x86) else ((v | m) if h in (0x94, 0x95, 0x96) else (v ^ m))
            b.wr(a, sz, res); self._setlogic(res if sz == 4 else res)
        elif h in (0x08, 0x18, 0x0c, 0x1c, 0x0b, 0x1b, 0x09, 0x19, 0x0d, 0x1d, 0x0a, 0x1a, 0x0e, 0x1e):   # M20: DMOV direct-address family
            d8 = w & 0xff
            if h in (0x08, 0x18, 0x0c, 0x1c, 0x0b, 0x1b):   sz, dire = 4, d8 * 4     # dir10
            elif h in (0x09, 0x19, 0x0d, 0x1d):            sz, dire = 2, d8 * 2     # dir9
            else:                                          sz, dire = 1, d8         # dir8
            if h in (0x08, 0x09, 0x0a):      self.r[13] = b.rd(dire, sz)                           # dmov @dir,r13
            elif h in (0x18, 0x19, 0x1a):    b.wr(dire, sz, self.r[13])                            # dmov r13,@dir
            elif h in (0x0c, 0x0d, 0x0e):    b.wr(u32(self.r[13]), sz, b.rd(dire, sz)); self.r[13] = u32(self.r[13] + sz)   # dmov @dir,@r13+
            elif h in (0x1c, 0x1d, 0x1e):    b.wr(dire, sz, b.rd(u32(self.r[13]), sz)); self.r[13] = u32(self.r[13] + sz)   # dmov @r13+,@dir
            elif h == 0x0b:                  self.r[15] = u32(self.r[15] - 4); b.wr(self.r[15], 4, b.rd(dire, 4))           # dmov @dir10,@-r15
            else:                            b.wr(dire, 4, b.rd(self.r[15], 4)); self.r[15] = u32(self.r[15] + 4)           # dmov @r15+,@dir10
        elif h == 0x87: self.ps_extra = (self.ps_extra & ~0x1f0000) | ((w & 0x1f) << 16); self.ilm_log.append((p, 'stilm', w & 0x1f))   # M20: stilm #u5
        elif h in (0x83, 0x93):                                            # M20: andccr / orccr #u8 (CCR = S I N Z V C low bits)
            ccr = (self.ps_extra & 0x30) | (self.N << 3) | (self.Z << 2) | (self.V << 1) | self.C
            ccr = (ccr & (w & 0xff)) if h == 0x83 else (ccr | (w & 0xff))
            self.N, self.Z, self.V, self.C = (ccr >> 3) & 1, (ccr >> 2) & 1, (ccr >> 1) & 1, ccr & 1
            self.ps_extra = (self.ps_extra & ~0x30) | (ccr & 0x30); self.ilm_log.append((p, 'andccr' if h == 0x83 else 'orccr', w & 0xff))
        elif w & 0xfff0 == 0x0710: self.r[i] = u32(self.ps_extra | (self.N << 3) | (self.Z << 2) | (self.V << 1) | self.C)   # M20: mov ps,ri
        elif w & 0xfff0 == 0x1710:                                          # M20: mov ri,ps
            v = self.r[i]; self.N, self.Z, self.V, self.C = (v >> 3) & 1, (v >> 2) & 1, (v >> 1) & 1, v & 1; self.ps_extra = v & ~0xf
        elif w == 0x0790:                                                    # M20: ld @r15+,ps
            v = b.rd(self.r[15], 4); self.r[15] = u32(self.r[15] + 4)
            self.N, self.Z, self.V, self.C = (v >> 3) & 1, (v >> 2) & 1, (v >> 1) & 1, v & 1; self.ps_extra = v & ~0xf
        elif w == 0x1790:                                                    # M20: st ps,@-r15
            self.r[15] = u32(self.r[15] - 4); b.wr(self.r[15], 4, u32(self.ps_extra | (self.N << 3) | (self.Z << 2) | (self.V << 1) | self.C))
        elif h == 0xb3 and j in (0, 1, 2, 3):                               # M20: mov ri,dr0/dr1/dr2/dr3 (TBR/RP/SSP/USP)
            setattr(self, {0: 'tbr', 1: 'rp', 2: 'ssp', 3: 'usp'}[j], self.r[i])
        elif h == 0xb7 and j in (0, 1, 2, 3):                               # M20: mov dr0/dr1/dr2/dr3,ri
            self.r[i] = getattr(self, {0: 'tbr', 1: 'rp', 2: 'ssp', 3: 'usp'}[j])
        elif w == 0x9730:                                                    # M20: reti — leaving an interrupt handler ends the run
            self.log.append(f"0x{p:08x}: reti"); return 'STOP'
        elif w & 0xffc0 == 0x9780:                                       # ext sb/ub/sh/uh
            kind = j - 8; v = self.r[i]
            self.r[i] = {0:s32(sx(v&0xff,8)), 1:v&0xff, 2:s32(sx(v&0xffff,16)), 3:v&0xffff}[kind] & MASK
        elif w in (0x9720, 0x9f20):                                      # ret / ret:d
            if w == 0x9f20: self.pc += 2; self.step(delay=True); self.icount += 1
            self.pc = self.rp; adv = False
        elif w & 0xfff0 in (0x9700, 0x9f10) or w & 0xfff0 in (0x9710, 0x9f00):  # call/jmp @ri
            is_call = bool(w & 0x10); delayed = (h == 0x9f)
            tgt = self.r[i]
            self._cur_n = n
            if is_call and tgt in self.stubs:                           # RTOS stub: return immediately
                if delayed: self.pc += 2; self.step(delay=True); self.icount += 1
                self.stub_hits.append((u32(tgt), self.pc))
                sv = self.stubs[tgt]                                     # int, or callable(cpu)->int
                self.r[4] = u32(sv(self) if callable(sv) else sv)       # callable = compute from live regs
                if delayed: adv = False; self.pc = u32(p + 4)           # past branch + delay slot
            else:
                if is_call: self.rp = u32(p + (4 if delayed else n))   # delayed: past branch + delay slot
                if delayed: self.pc += 2; self.step(delay=True); self.icount += 1
                self.pc = u32(tgt); adv = False
        elif w >> 12 == 0xd:                                             # call rel (d / d:d)
            delayed = bool(w & 0x800); tgt = u32(p + 2 + 2*sx(w & 0x7ff, 11))
            self.rp = u32(p + (4 if delayed else 2))   # delayed: past branch + delay slot
            self._cur_n = 2
            if delayed: self.pc += 2; self.step(delay=True); self.icount += 1
            self.pc = tgt; adv = False
        elif w >> 12 in (0xe, 0xf):                                      # b<cc> / b<cc>:d
            cc = (w >> 8) & 15; delayed = (w >> 12 == 0xf); tgt = u32(p + 2 + 2*sx(w & 255, 8))
            self._cur_n = 2
            if self.cond(cc):
                if delayed: self.pc += 2; self.step(delay=True); self.icount += 1
                self.pc = tgt; adv = False
            else:
                if delayed: n = 2  # delay slot of untaken :d branch still executes? FR: yes for taken only on some; keep simple: skip
        elif h == 0x0f:                                                 # enter #n : set up frame
            nbytes = (w & 0xff) * 4
            self.r[15] = u32(self.r[15] - 4); b.wr(self.r[15], 4, self.r[14])
            self.r[14] = self.r[15]; self.r[15] = u32(self.r[15] - (nbytes - 4))
        elif h == 0xa3: self.r[15] = u32(self.r[15] + sx(w & 255, 8)*4) # addsp
        elif w == 0x9f90:                                               # leave : tear down frame
            self.r[15] = self.r[14]; self.r[14] = b.rd(self.r[15], 4); self.r[15] = u32(self.r[15] + 4)
        elif w == 0x9fa0:
            pass                                    # nop
        elif h == 0x1f:
            if self.stub_int is not None:          # OPT-IN RTOS-syscall stub (default off): return + continue
                sv = self.stub_int
                rv = sv(self) if callable(sv) else sv
                self.int_hits.append((w & 0xff, p))
                if rv is BLOCK:                     # M19: the modelled syscall would block (e.g. wai_flg unsatisfied)
                    self.log.append(f"0x{p:08x}: int #{w & 0xff:#x} BLOCK (r12={self.r[12]:#x})"); return 'STOP'
                self.r[4] = u32(rv)
                n = 2                               # skip the int; the following nop executes normally
            else:
                return 'STOP'   # int / syscall — unsupported (RTOS not modelled)
        else:
            self.log.append(f"0x{p:08x}: UNSUPPORTED 0x{w:04x}"); return 'STOP'

        if adv: self.pc = u32(self.pc + n)
        return None

def load():
    rom = Path('k5ii.rom').read_bytes()
    cpu = CPU(rom); cpu.rom_bytes = rom
    return cpu
