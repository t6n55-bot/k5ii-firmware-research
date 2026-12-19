#!/usr/bin/env python3
"""p3ntax_atlas_static.py — M20: STATIC extraction engine for the K-5 II 1.04 firmware atlas.

Everything here is derived from the ROM bytes alone (evidence class STATIC).  Nothing is executed.
The engine is deliberately conservative: a function is only accepted when a linear walk from its
entry decodes cleanly to a return/jump with every forward branch satisfied, and every edge/reference
records the instruction that produced it so the builder can keep provenance.

Products (all plain dicts/lists, consumed by build_p3ntax_atlas.py):
  functions        entry -> {end, size, status, indicators, prologue, callers, ...}
  call_edges       direct `call` / `call:d`, tail jumps, and indirect `call @ri` sites (with the vtable
                   slot offset when the `ldi:8 #off,r13 ; ld @(r13,rX),rY ; call @rY` idiom is visible)
  data_refs        every `ldi:32` immediate inside a function body, classified (code/string/rom/ram/io/pool)
  io_refs          DMOV direct-address I/O accesses (dir8/9/10)
  vtables          C++ vtables ([offset-to-top][rtti] + 8-byte [adjustor][fn] slots), slots validated
  fnptr_tables     runs of >=4 aligned code pointers outside vtables
  strings          address -> text (from evidence/all_strings.txt) + their referencing functions
  syscall_table    the kernel's {entry, function-code} pairs (0x100fe0f4..0x100fe27c) with uITRON names
  syscall_wrappers functions that load a kernel entry into r12 and execute `int #0x40`
  vector_table     the 256 vectors at TBR 0x10001c00 (TBR is loaded by the start-up code at 0x100f24d0)
  init_routines    the 40 start-up initialisation routines (0x100fe27c..0x100fe31c)
  kernel_config    the static task definitions / hooks in the kernel configuration block
  pool_table       the 8 RTOS memory pools (0x106f14f8)
  static_rows      .data image records {0,0,obj,installer,self} (static module instances)
  service_sites    registry register/lookup call sites with the literal service id where visible
  script_commands  the service-script command table (inline strings at 0x1079f6b8)
  autorun_commands the AUTORUN `$` command table (0x1079e73c / names 0x1079e7d0)
  regions          fixed ROM regions established by the start-up code and by the walks

Offline only.  Read-only on the ROM.
"""
import struct, collections, hashlib, json, sys, time
from pathlib import Path
import fr_subset

BASE = 0x10000000
ROM_SIZE = 0xac0000
ROM_SHA256 = "c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c"
MAIN_END = 0x10a00000             # main FR application image (checksummed 0x0..0xa00000)
CODE_LO = 0x10000100

# --- fixed ROM structures (STATIC; established from the start-up code 0x100f242a.. and the kernel) ----
VECTOR_TABLE   = 0x10001c00       # TBR (mov r0,dr0 at 0x100f24d6)
DATA_IMAGE     = (0x1000ac08, 0x1000fb60, 0xc0004590)     # copied by 0x100f248c.. (0x4f58 bytes)
BSS_CLEAR      = (0xc00094e8, 0xc00778d0)                  # cleared by 0x100f2462..
INIT_STACK     = 0x6a010800
SYSCALL_TABLE  = (0x100fe0f4, 0x100fe27c)
INIT_LIST      = (0x100fe27c, 0x100fe31c)
KERNEL_CONFIG  = (0x100fdf08, 0x100fe0f4)
POOL_TABLE     = 0x106f14f8
SCRIPT_CMDS    = 0x1079f6b8
AUTORUN_PTRS   = (0x1079e73c, 25)
AUTORUN_NAMES  = (0x1079e7d0, 9)
KERNEL_LO, KERNEL_HI = 0x100f0000, 0x100ff000
REG_REGISTER   = (0x101f3daa, 0x101f3eaa)   # (obj, id)
REG_LOOKUP     = (0x101f3f7a,)              # (reg, id)
REG_CREATE     = (0x101f3f0e,)
NONCODE = [(0x10000000, 0x10000100, 'header'), (VECTOR_TABLE, VECTOR_TABLE + 0x400, 'vector table'),
           (DATA_IMAGE[0], DATA_IMAGE[1], '.data image'), (KERNEL_CONFIG[0], INIT_LIST[1], 'kernel config + init list'),
           (SYSCALL_TABLE[0], SYSCALL_TABLE[1], 'syscall table'), (POOL_TABLE, POOL_TABLE + 0x80, 'pool table')]

# uITRON 4.0 standard function codes (negative).  Codes not listed are vendor/implementation specific.
UITRON_FC = {-0x05: 'cre_tsk', -0x06: 'del_tsk', -0x07: 'act_tsk', -0x08: 'can_act', -0x09: 'sta_tsk', -0x0a: 'ext_tsk',
             -0x0b: 'exd_tsk', -0x0c: 'ter_tsk', -0x0d: 'chg_pri', -0x0e: 'get_pri', -0x0f: 'ref_tsk', -0x10: 'ref_tst',
             -0x11: 'slp_tsk', -0x12: 'tslp_tsk', -0x13: 'wup_tsk', -0x14: 'can_wup', -0x15: 'rel_wai', -0x16: 'sus_tsk',
             -0x17: 'rsm_tsk', -0x18: 'frsm_tsk', -0x19: 'dly_tsk', -0x1b: 'def_tex', -0x1c: 'ras_tex', -0x1d: 'dis_tex',
             -0x1e: 'ena_tex', -0x1f: 'sns_tex', -0x20: 'ref_tex', -0x21: 'cre_sem', -0x22: 'del_sem', -0x23: 'sig_sem',
             -0x25: 'wai_sem', -0x26: 'pol_sem', -0x27: 'twai_sem', -0x28: 'ref_sem', -0x29: 'cre_flg', -0x2a: 'del_flg',
             -0x2b: 'set_flg', -0x2c: 'clr_flg', -0x2d: 'wai_flg', -0x2e: 'pol_flg', -0x2f: 'twai_flg', -0x30: 'ref_flg',
             -0x31: 'cre_dtq', -0x32: 'del_dtq', -0x35: 'snd_dtq', -0x36: 'psnd_dtq', -0x37: 'ipsnd_dtq', -0x38: 'tsnd_dtq',
             -0x39: 'rcv_dtq', -0x3a: 'prcv_dtq', -0x3b: 'trcv_dtq', -0x3c: 'ref_dtq', -0x3d: 'cre_mbx', -0x3e: 'del_mbx',
             -0x3f: 'snd_mbx', -0x41: 'rcv_mbx', -0x42: 'prcv_mbx', -0x43: 'trcv_mbx', -0x44: 'ref_mbx', -0x45: 'cre_mpf',
             -0x46: 'del_mpf', -0x47: 'rel_mpf', -0x49: 'get_mpf', -0x4a: 'pget_mpf', -0x4b: 'tget_mpf', -0x4c: 'ref_mpf',
             -0x4d: 'set_tim', -0x4e: 'get_tim', -0x4f: 'isig_tim', -0x51: 'cre_cyc', -0x52: 'del_cyc', -0x53: 'sta_cyc',
             -0x54: 'stp_cyc', -0x55: 'ref_cyc', -0x56: 'cre_alm', -0x57: 'del_alm', -0x58: 'sta_alm', -0x59: 'stp_alm',
             -0x5a: 'ref_alm', -0x5d: 'rot_rdq', -0x5e: 'get_tid', -0x5f: 'loc_cpu', -0x60: 'unl_cpu', -0x61: 'dis_dsp',
             -0x62: 'ena_dsp', -0x63: 'sns_ctx', -0x64: 'sns_loc', -0x65: 'sns_dsp', -0x66: 'sns_dpn', -0x67: 'ref_sys',
             -0x69: 'def_inh', -0x6a: 'cre_isr', -0x6b: 'del_isr', -0x6c: 'ref_isr', -0x6d: 'dis_int', -0x6e: 'ena_int',
             -0x6f: 'chg_ilm', -0x70: 'get_ilm', -0x71: 'def_svc', -0x72: 'def_exc', -0x7d: 'cre_mtx', -0x7e: 'del_mtx',
             -0x7f: 'unl_mtx', -0x80: 'loc_mtx', -0x81: 'ploc_mtx', -0x82: 'tloc_mtx', -0x83: 'ref_mtx',
             -0xc1: 'acre_tsk', -0xc2: 'acre_sem', -0xc3: 'acre_flg', -0xc4: 'acre_dtq', -0xc5: 'acre_mbx', -0xc6: 'acre_mtx',
             -0xc7: 'acre_mbf', -0xc8: 'acre_por', -0xc9: 'acre_mpf', -0xca: 'acre_mpl', -0xcb: 'acre_cyc', -0xcc: 'acre_alm',
             -0xcd: 'acre_isr'}
# entries confirmed by the M19 executed syscall model (kernel entry in r12 at the int #0x40 gate)
M19_KERNEL = {0x100f98e8: 'acre_flg', 0x100f9f8c: 'cre_flg', 0x100fad28: 'set_flg', 0x100f9f20: 'clr_flg', 0x100fc2c4: 'wai_flg (twai_flg)',
              0x100fd83c: 'pget_mpl', 0x100faa14: 'rel_mpl', 0x100f9a10: 'acre_mpl'}

def sx(v, n): return v - (1 << n) if v & (1 << (n - 1)) else v
def s32(v): return v - (1 << 32) if v & 0x80000000 else v


class Rom:
    def __init__(self, path):
        self.path = str(path); self.b = Path(path).read_bytes(); self.size = len(self.b)
        self.sha256 = hashlib.sha256(self.b).hexdigest()
    def wd(self, a):
        o = a - BASE
        return struct.unpack_from('>I', self.b, o)[0] if 0 <= o <= self.size - 4 else None
    def hw(self, a):
        o = a - BASE
        return struct.unpack_from('>H', self.b, o)[0] if 0 <= o <= self.size - 2 else None
    def byte(self, a):
        o = a - BASE
        return self.b[o] if 0 <= o < self.size else None
    def in_rom(self, a): return BASE <= a < BASE + self.size
    def cstr(self, a, maxlen=256):
        o = a - BASE
        if not (0 <= o < self.size): return None
        e = self.b.find(b'\0', o, o + maxlen)
        if e < 0: return None
        try: return self.b[o:e].decode('ascii')
        except UnicodeDecodeError: return None


# --- decoder -----------------------------------------------------------------------------------------
class Insn:
    __slots__ = ('pc', 'n', 'text', 'kind', 'target', 'reg', 'imm', 'delayed', 'w')
    def __init__(self, pc, n, text, kind, target=None, reg=None, imm=None, delayed=False, w=0):
        self.pc, self.n, self.text, self.kind, self.target, self.reg, self.imm, self.delayed, self.w = pc, n, text, kind, target, reg, imm, delayed, w

def decode_at(rom, pc):
    """fr_subset decoding + structural classification used by the walker.
    kinds: ret reti call callr jmpr bcc bra bno int ldi32 ldi20 ldi8 dmov unknown other"""
    o = pc - BASE
    n, t = fr_subset.decode(rom.b, o)
    w = (rom.b[o] << 8) | rom.b[o + 1]; h = w >> 8; i = w & 15; j = (w >> 4) & 15
    if 'UNKNOWN' in t or 'UNDECODED' in t: return Insn(pc, n, t, 'unknown', w=w)
    if w in (0x9720, 0x9f20): return Insn(pc, n, t, 'ret', delayed=(w == 0x9f20), w=w)
    if w == 0x9730: return Insn(pc, n, t, 'reti', w=w)
    if w >> 12 == 0xd: return Insn(pc, n, t, 'call', target=(pc + 2 + 2 * sx(w & 0x7ff, 11)) & 0xffffffff, delayed=bool(w & 0x800), w=w)
    if w & 0xfff0 in (0x9710, 0x9f10): return Insn(pc, n, t, 'callr', reg=i, delayed=(h == 0x9f), w=w)
    if w & 0xfff0 in (0x9700, 0x9f00): return Insn(pc, n, t, 'jmpr', reg=i, delayed=(h == 0x9f), w=w)
    if w >> 12 in (0xe, 0xf):
        cc = (w >> 8) & 15; tgt = (pc + 2 + 2 * sx(w & 255, 8)) & 0xffffffff
        kind = 'bra' if cc == 0 else ('bno' if cc == 1 else 'bcc')
        return Insn(pc, n, t, kind, target=tgt, delayed=(w >> 12 == 0xf), w=w)
    if h == 0x1f: return Insn(pc, n, t, 'int', imm=w & 0xff, w=w)
    if w & 0xfff0 == 0x9f80: return Insn(pc, n, t, 'ldi32', reg=i, imm=struct.unpack_from('>I', rom.b, o + 2)[0], w=w)
    if h == 0x9b: return Insn(pc, n, t, 'ldi20', reg=i, imm=(j << 16) | struct.unpack_from('>H', rom.b, o + 2)[0], w=w)
    if w >> 12 == 0xc: return Insn(pc, n, t, 'ldi8', reg=i, imm=(w >> 4) & 0xff, w=w)
    if t.startswith('dmov'):
        d8 = w & 0xff; sz = 4 if h in (0x08, 0x18, 0x0c, 0x1c, 0x0b, 0x1b) else (2 if h in (0x09, 0x19, 0x0d, 0x1d) else 1)
        return Insn(pc, n, t, 'dmov', imm=d8 * sz, reg=sz, delayed=(h >= 0x18 or h in (0x0b,)), w=w)   # reg = size, delayed = write-ish flag
    return Insn(pc, n, t, 'other', w=w)

def writes_reg(ins, reg):
    """Does this instruction write general register `reg`?  Conservative: unknown forms are assumed to write it."""
    w = ins.w; h = w >> 8; i = w & 15
    if ins.kind in ('call', 'callr', 'jmpr', 'bcc', 'bra', 'bno', 'ret', 'reti', 'int', 'dmov'): return reg == 13 and ins.kind == 'dmov' and h in (0x08, 0x09, 0x0a)
    if ins.kind in ('ldi32', 'ldi20', 'ldi8'): return i == reg
    if h in (0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17): return False                 # stores
    if (w >> 12) in (3, 5, 7): return False                                                # st/sth/stb @(r14,disp)
    if h in (0x84, 0x85, 0x86, 0x94, 0x95, 0x96, 0x9c, 0x9d, 0x9e, 0x80, 0x81, 0x90, 0x91, 0x98, 0x99, 0x88, 0x89): return False   # memory RMW / bit test
    if h in (0xa8, 0xa9, 0xaa): return False                                                  # cmp
    if w in (0x9fa0, 0x9f90) or h in (0x8e, 0x8f) or h == 0xa3 or h == 0x0f: return reg in (14, 15)   # nop / leave / stm / addsp / enter
    if h in (0x8c, 0x8d):                                                                     # ldm: pops into the listed registers
        start = 0 if h == 0x8c else 8; return any(start + k == reg for k in range(8) if w & (1 << k))
    if w & 0xfff0 in (0x0700, 0x0780): return i == reg and w & 0xfff0 == 0x0700               # ld @r15+,ri (0x0780 = rs)
    return i == reg                                                                           # loads, mov, ALU, ext, shifts, dr moves
PROLOGUE_WORDS = {0x1781, 0x1790}                     # st rp,@-r15 / st ps,@-r15
def is_prologue(ins):
    w = ins.w
    return (w in PROLOGUE_WORDS or (w >> 8) == 0x0f or (w >> 8) in (0x8e, 0x8f) or (w & 0xfff0) == 0x1700
            or ((w >> 8) == 0xa3 and (w & 0x80)))          # enter / stm / st ri,@-r15 / addsp negative


# --- function walker ---------------------------------------------------------------------------------
MAX_FN_INSNS = 25000
MAX_FN_SPAN = 0x20000

def walk_function(rom, entry, code_hi=MAIN_END):
    """Linear walk from entry.  Returns a dict (status 'ok' or a failure reason) with the body facts.
    A function ends at a ret / unconditional jump / `jmp @ri` once no forward branch target is pending.
    Switch tables (`ldi:32 #table` ... `jmp @ri`) extend the pending range with the table's code pointers."""
    pc = entry; max_fwd = entry; insns = 0; calls = []; icalls = []; tails = []; ldis = []; ints = []; dmovs = []
    recent = collections.deque(maxlen=12); prologue = False; first = True; back_branches = 0; end = None; reason = 'ok'
    ldi8_r13 = None     # last `ldi:8 #imm,r13` (vtable slot offset idiom)
    pending_vslot = {}  # reg -> slot offset when `ld @(r13,rX),rY` followed an ldi:8 #off,r13
    while True:
        if insns >= MAX_FN_INSNS: reason = 'runaway'; break
        if pc - entry > MAX_FN_SPAN or pc >= code_hi or pc < CODE_LO: reason = 'span'; break
        ins = decode_at(rom, pc)
        if ins.kind == 'unknown': reason = f'unknown-opcode@0x{pc:08x}'; break
        insns += 1
        if first:
            prologue = is_prologue(ins); first = False
        elif insns <= 3 and not prologue:
            prologue = is_prologue(ins)
        nxt = pc + ins.n
        w = ins.w
        if ins.kind == 'ldi8' and ins.reg == 13: ldi8_r13 = ins.imm
        elif (w >> 8) == 0x00 and ((w >> 4) & 15) == 13 and ldi8_r13 is not None:     # ld @(r13,rj),ri  with rj... (encoding ld @(r13,rj): h=0, j=src reg)
            pass
        if (w >> 8) == 0x00 and ldi8_r13 is not None:                                   # ld @(r13,rj),ri -> ri may hold a vtable fn
            pending_vslot[w & 15] = ldi8_r13
        if ins.kind == 'ldi32':
            ldis.append((pc, ins.imm, ins.reg)); pending_vslot.pop(ins.reg, None)
        elif ins.kind == 'dmov': dmovs.append((pc, ins.imm, ins.reg, bool(ins.delayed)))
        elif ins.kind == 'int': ints.append((pc, ins.imm))
        elif ins.kind == 'call':
            calls.append((pc, ins.target, ins.delayed))
        elif ins.kind == 'callr':
            # resolve: register loaded by a recent ldi:32 (direct), or an indexed function-pointer load.  Any other
            # instruction that writes the register in between invalidates the ldi:32 (M21 audit: 263 mis-resolutions)
            tgt = None; how = 'unknown'; slot = None
            for r in reversed(recent):
                if r.kind == 'ldi32' and r.reg == ins.reg: tgt = r.imm; how = 'ldi32'; break
                if writes_reg(r, ins.reg): break
            if tgt is None and ins.reg in pending_vslot: how = 'vslot'; slot = pending_vslot[ins.reg]
            icalls.append((pc, ins.reg, how, tgt, slot, ins.delayed))
        elif ins.kind in ('bcc', 'bra', 'bno'):
            t = ins.target
            if t > pc:
                if t - entry <= MAX_FN_SPAN: max_fwd = max(max_fwd, t)
            elif t < entry: back_branches += 1
            if ins.kind == 'bra':
                after = nxt + (decode_at(rom, nxt).n if ins.delayed else 0)
                if after > max_fwd:
                    end = after; break
        elif ins.kind == 'ret' or ins.kind == 'reti':
            after = nxt + (decode_at(rom, nxt).n if ins.delayed else 0)
            if after > max_fwd: end = after; break
        elif ins.kind == 'jmpr':
            after = nxt + (decode_at(rom, nxt).n if ins.delayed else 0)
            # `ldi:32 #X,rN ; jmp @rN` is this compiler's long branch: X inside the function is a local label
            # (forward -> pending target; backward -> loop), X elsewhere (or at a prologue) is a tail call.
            # `ldi:32 #table` + `ld @(r13,rX)` + `jmp @rX` is a switch: the table's code pointers are pending targets.
            jumped = False
            for r in reversed(recent):
                if r.kind == 'ldi32' and r.reg == ins.reg and CODE_LO <= r.imm < code_hi and not (r.imm & 1):
                    X = r.imm
                    if entry <= X < entry + MAX_FN_SPAN and not is_prologue(decode_at(rom, X)):
                        if X > pc: max_fwd = max(max_fwd, X)
                    else: tails.append((pc, X))
                    jumped = True; break
                if r.kind in ('ldi8', 'ldi20') and r.reg == ins.reg: break
            if not jumped:
                for r in reversed(recent):
                    if r.kind == 'ldi32' and rom.in_rom(r.imm):
                        k = 0
                        while k < 512:
                            v = rom.wd(r.imm + 4 * k)
                            if v is None or not (entry < v < entry + MAX_FN_SPAN) or v & 1: break
                            max_fwd = max(max_fwd, v); k += 1
                        if k: break
            if after > max_fwd: end = after; break
        recent.append(ins)
        pc = nxt
    return {'entry': entry, 'end': end, 'status': reason, 'insns': insns, 'prologue': prologue, 'calls': calls, 'icalls': icalls,
            'tails': tails, 'ldis': ldis, 'ints': ints, 'dmovs': dmovs, 'back_branches': back_branches}


def in_noncode(a):
    return any(lo <= a < hi for lo, hi, _ in NONCODE)


class StaticAtlas:
    def __init__(self, rom_path, strings_path=None, extra_seeds=(), executed_pcs=(), verbose=True):
        self.rom = Rom(rom_path); self.verbose = verbose
        self.strings = self._load_strings(strings_path) if strings_path else {}
        self.extra_seeds = set(extra_seeds); self.executed_pcs = set(executed_pcs)
        self.functions = {}; self.failed = {}
        self.log = []
    def say(self, *a):
        msg = ' '.join(str(x) for x in a); self.log.append(msg)
        if self.verbose: print(msg, file=sys.stderr)

    # ---- inputs ------------------------------------------------------------------------------------
    @staticmethod
    def _load_strings(path):
        out = {}
        for line in Path(path).read_text(errors='replace').splitlines():
            if '\t' not in line: continue
            a, s = line.split('\t', 1)
            try: out[int(a, 16)] = s
            except ValueError: pass
        return out

    # ---- fixed tables ------------------------------------------------------------------------------
    def syscall_table(self):
        rom = self.rom; out = []; a = SYSCALL_TABLE[0]
        while a < SYSCALL_TABLE[1]:
            fn, fc = rom.wd(a), s32(rom.wd(a + 4))
            out.append({'table_addr': a, 'entry': fn, 'fc': fc, 'uitron_name': UITRON_FC.get(fc), 'm19_name': M19_KERNEL.get(fn)}); a += 8
        return out
    def init_routines(self):
        return [{'index': k, 'entry': self.rom.wd(INIT_LIST[0] + 4 * k), 'list_addr': INIT_LIST[0] + 4 * k} for k in range((INIT_LIST[1] - INIT_LIST[0]) // 4)]
    def vector_table(self):
        out = []
        for n in range(256):
            a = VECTOR_TABLE + 0x3fc - 4 * n; out.append({'vector': n, 'addr': a, 'target': self.rom.wd(a)})
        return out
    def kernel_config(self):
        """The two static task definitions visible in the kernel configuration block and the hooks
        around them.  Field roles are INFERRED from layout (entry, attr, stack size, stack base)."""
        rom = self.rom; recs = []
        for a in range(KERNEL_CONFIG[0], KERNEL_CONFIG[1], 4):
            v = rom.wd(a)
            if v is not None and CODE_LO <= v < MAIN_END and not in_noncode(v):
                nxt = [rom.wd(a + 4 * k) for k in range(1, 7)]
                recs.append({'addr': a, 'code_ptr': v, 'following': nxt})
        return recs
    def pool_table(self):
        return [{'index': k, 'addr': POOL_TABLE + 16 * k, 'attr': self.rom.wd(POOL_TABLE + 16 * k), 'size': self.rom.wd(POOL_TABLE + 16 * k + 4),
                 'base': self.rom.wd(POOL_TABLE + 16 * k + 8), 'blksz': self.rom.wd(POOL_TABLE + 16 * k + 12)} for k in range(8)]
    def script_commands(self):
        """Inline, NUL-terminated, 4-byte-aligned command strings starting at SCRIPT_CMDS."""
        out = []; a = SCRIPT_CMDS; idx = 0
        while True:
            s = self.rom.cstr(a, 64)
            if not s or not all(32 <= ord(c) < 127 for c in s) or any(c in s for c in '.\\:%'): break
            out.append({'index': idx, 'addr': a, 'name': s}); idx += 1
            a = (a + len(s) + 1 + 3) & ~3
            if idx > 200: break
        return out
    def autorun_commands(self):
        out = []
        for k in range(AUTORUN_PTRS[1]):
            name = self.rom.b[AUTORUN_NAMES[0] - BASE + AUTORUN_NAMES[1] * k: AUTORUN_NAMES[0] - BASE + AUTORUN_NAMES[1] * (k + 1)].split(b'\0')[0].decode('ascii', 'replace')
            out.append({'index': k, 'name': name, 'handler': self.rom.wd(AUTORUN_PTRS[0] + 4 * k), 'ptr_addr': AUTORUN_PTRS[0] + 4 * k})
        return out
    def static_rows(self):
        """.data image records {0,0,obj,installer,self}: static module/object instances (M16/M17 rows)."""
        rom = self.rom; lo, hi, ram = DATA_IMAGE; out = []
        for a in range(lo, hi - 16, 4):
            w = [rom.wd(a + 4 * k) for k in range(5)]
            ramaddr = ram + (a - lo)
            if w[0] == 0 and w[1] == 0 and 0xc0000000 <= w[2] < 0xc1000000 and CODE_LO <= w[3] < MAIN_END and w[4] == ramaddr:
                out.append({'row_ram': ramaddr, 'row_rom': a, 'obj': w[2], 'installer': w[3]})
        return out

    # ---- function discovery -----------------------------------------------------------------------
    def seeds(self):
        rom = self.rom; s = {}
        def add(a, ind):
            if a is None or a & 1 or not (CODE_LO <= a < MAIN_END) or in_noncode(a): return
            s.setdefault(a, set()).add(ind)
        for v in self.vector_table(): add(v['target'], 'vector')
        for r in self.init_routines(): add(r['entry'], 'init-list')
        for r in self.syscall_table(): add(r['entry'], 'syscall-table')
        for r in self.kernel_config(): add(r['code_ptr'], 'kernel-config')
        for r in self.autorun_commands(): add(r['handler'], 'autorun-table')
        for r in self.static_rows(): add(r['installer'], 'static-row')
        for a in self.extra_seeds: add(a, 'curated')
        for a in self.executed_pcs: add(a, 'executed')
        # blind call-target census: a target with >= 3 distinct short-call sites is a strong seed
        cnt = collections.Counter(); b = rom.b
        for p in range(0, min(rom.size, MAIN_END - BASE) - 1, 2):
            w = (b[p] << 8) | b[p + 1]
            if w >> 12 == 0xd:
                t = p + 2 + 2 * sx(w & 0x7ff, 11)
                if 0x100 <= t < MAIN_END - BASE: cnt[t + BASE] += 1
        self.blind_calls = cnt
        for t, c in cnt.items():
            if c >= 3: add(t, 'call>=3')
        # blind ldi:32 census: `ldi:32 #fn,r12 ; call @r12` is this compiler's dominant call idiom, and vtables /
        # callback tables are installed with ldi:32 too.  Weak on its own (data can contain 9f8x bytes), so the walk
        # validation and the classifier decide.
        lcnt = collections.Counter(); p = 0; lim = min(rom.size, MAIN_END - BASE) - 6
        while p < lim:
            if b[p] == 0x9f and (b[p + 1] & 0xf0) == 0x80:
                v = struct.unpack_from('>I', b, p + 2)[0]
                if CODE_LO <= v < MAIN_END and not (v & 1): lcnt[v] += 1
                p += 6
            else: p += 2
        self.blind_ldi32 = lcnt
        for t, c in lcnt.items(): add(t, 'ldi32')
        return s

    def discover(self):
        """Closure: walk seeds; direct call targets, resolved `ldi:32`+`call @r` targets, tail jumps and
        vtable/function-pointer table entries found later become new seeds.  Conservative: a target is
        only accepted when its own walk is clean."""
        t0 = time.time(); seeds = self.seeds(); self.say(f"seeds: {len(seeds)}")
        queue = collections.deque(seeds.items()); indicators = {a: set(i) for a, i in seeds.items()}
        done = set(); fns = {}; failed = {}
        while queue:
            a, ind = queue.popleft()
            indicators.setdefault(a, set()).update(ind)
            if a in done: continue
            done.add(a)
            r = walk_function(self.rom, a)
            if r['status'] != 'ok': failed[a] = r['status']; continue
            fns[a] = r
            for pc, t, d in r['calls']:
                if CODE_LO <= t < MAIN_END and not in_noncode(t) and not (t & 1): queue.append((t, {'called'}))
            for pc, reg, how, t, slot, d in r['icalls']:
                if how == 'ldi32' and t and CODE_LO <= t < MAIN_END and not in_noncode(t) and not (t & 1): queue.append((t, {'ldi32-call'}))
            for pc, t in r['tails']: queue.append((t, {'tail-jump'}))
        self.say(f"walked {len(done)} entries: {len(fns)} ok, {len(failed)} failed in {time.time()-t0:.1f}s")
        # second wave: vtables and fn-pointer tables (validated against the current function set), then re-walk new ones
        self.functions = fns; self.failed = failed; self.indicators = indicators; self.vtables = []
        vts = self.find_vtables(); tabs = self.find_fnptr_tables()
        new = collections.deque()
        for vt in vts:
            for sl in vt['slots']:
                t = sl['fn']
                if t and t not in fns and t not in failed: new.append((t, {'vtable-slot'}))
                indicators.setdefault(t, set()).add('vtable-slot')
        for tb in tabs:
            for t in tb['entries']:
                if t not in fns and t not in failed: new.append((t, {'fnptr-table'}))
                indicators.setdefault(t, set()).add('fnptr-table')
        # ldi:32 code immediates inside bodies (function pointers passed around / callbacks)
        for a, r in list(fns.items()):
            for pc, imm, reg in r['ldis']:
                if CODE_LO <= imm < MAIN_END and not in_noncode(imm) and not (imm & 1) and imm not in fns and imm not in failed:
                    # only accept if the target starts with a prologue (a bare ldi:32 is a weak indicator)
                    if is_prologue(decode_at(self.rom, imm)): new.append((imm, {'ldi32-prologue'}))
        n2 = 0
        while new:
            a, ind = new.popleft(); indicators.setdefault(a, set()).update(ind)
            if a in fns or a in failed: continue
            r = walk_function(self.rom, a)
            if r['status'] != 'ok': failed[a] = r['status']; continue
            fns[a] = r; n2 += 1
            for pc, t, d in r['calls']:
                if CODE_LO <= t < MAIN_END and not in_noncode(t) and not (t & 1) and t not in fns and t not in failed: new.append((t, {'called'}))
            for pc, t in r['tails']:
                if t not in fns and t not in failed: new.append((t, {'tail-jump'}))
        self.say(f"second wave added {n2} functions (vtables {len(vts)}, fnptr tables {len(tabs)})")
        # phase 2: inside the code blocks established so far, every blind short-call target and ldi:32 code
        # immediate is tried (the walk validates); outside them nothing new is accepted.
        self._finish(final=False)
        code_blocks = set(self.code_blocks); n3 = 0; tried = set(fns) | set(failed)
        extra = [t for t, c in self.blind_calls.items() if ((t - BASE) >> 16) in code_blocks] + \
                [t for t, c in self.blind_ldi32.items() if ((t - BASE) >> 16) in code_blocks]
        for t in extra:
            if t in tried or t & 1 or in_noncode(t): continue
            tried.add(t); r = walk_function(self.rom, t)
            if r['status'] != 'ok': failed[t] = r['status']; continue
            fns[t] = r; n3 += 1; indicators.setdefault(t, set()).add('call' if t in self.blind_calls else 'ldi32')
        self.say(f"phase 2 (code-block sweep) added {n3}")
        self.vtables = self.find_vtables(); self.fnptr_tables = self.find_fnptr_tables()
        for vt in self.vtables:
            for sl in vt['slots']: indicators.setdefault(sl['fn'], set()).add('vtable-slot')
        for tb in self.fnptr_tables:
            for t in tb['entries']: indicators.setdefault(t, set()).add('fnptr-table')
        self._gap_sweep()
        self._finish(final=True)
        self.say(f"functions: {len(self.functions)} (failed {len(self.failed)}) total {time.time()-t0:.1f}s")
        return self.functions

    def _gap_sweep(self):
        """Padding-aligned gaps between accepted functions inside code banks: try a walk at the gap start.
        Accepted gap functions are CANDIDATE only (single indicator 'gap-sweep')."""
        ents = sorted(self.functions); added = 0
        for a, nxt in zip(ents, ents[1:]):
            end = self.functions[a]['end']
            if nxt - end < 4 or nxt - end > 0x4000 or nxt - a > 0x20000: continue
            p = end
            # skip alignment padding (0x0000 / 0x9fa0 nop)
            while p < nxt and self.rom.hw(p) in (0, 0x9fa0): p += 2
            if p >= nxt or (p & 1): continue
            if not is_prologue(decode_at(self.rom, p)): continue
            if p in self.functions or p in self.failed: continue
            r = walk_function(self.rom, p)
            if r['status'] == 'ok' and r['end'] <= nxt:
                self.functions[p] = r; self.indicators.setdefault(p, set()).add('gap-sweep'); added += 1
        self.say(f"gap sweep added {added}")

    def _finish(self, final=True):
        fns = self.functions
        callers = collections.defaultdict(set)
        for a, r in fns.items():
            for pc, t, d in r['calls']:
                if t in fns: callers[t].add(a)
            for pc, reg, how, t, slot, d in r['icalls']:
                if how == 'ldi32' and t in fns: callers[t].add(a)
            for pc, t in r['tails']:
                if t in fns: callers[t].add(a)
        self.callers = callers
        # classification
        strong = {'vector', 'init-list', 'syscall-table', 'kernel-config', 'autorun-table', 'static-row', 'curated', 'executed'}
        for a, r in fns.items():
            ind = self.indicators.get(a, set()); nc = len(callers.get(a, ()))
            r['indicators'] = sorted(ind); r['n_callers'] = nc
            if a in self.executed_pcs or 'curated' in ind: cls = 'CONFIRMED'
            elif ind & strong or nc >= 2 or (nc == 1 and r['prologue']) or ('vtable-slot' in ind and r['prologue']) or ('fnptr-table' in ind and r['prologue']) \
                 or ('ldi32' in ind and r['prologue'] and self.blind_ldi32.get(a, 0) >= 2): cls = 'PROBABLE'
            else: cls = 'CANDIDATE'
            r['class'] = cls
        # code blocks = 64 KB blocks holding >= 20 PROBABLE functions (rodata blocks produce only weak candidates)
        blocks = collections.Counter((a - BASE) >> 16 for a, r in fns.items() if r['class'] == 'PROBABLE')
        self.code_blocks = sorted(b for b, c in blocks.items() if c >= 20)
        if not final: return
        # rejections: (1) candidates outside code blocks (data misdecodes); (2) candidates that start inside the
        # body of a PROBABLE/CONFIRMED function (mid-function addresses reached by spurious references)
        cb = set(self.code_blocks); rejected = {}
        keep = {'vtable-slot', 'fnptr-table', 'executed', 'curated', 'vector', 'init-list', 'syscall-table', 'kernel-config', 'autorun-table', 'static-row'}
        for a, r in list(fns.items()):
            if r['class'] == 'CANDIDATE' and ((a - BASE) >> 16) not in cb and not (set(r['indicators']) & keep):
                rejected[a] = 'data-block'; del fns[a]
        import bisect
        ents = sorted(fns)
        spans = [(a, fns[a]['end']) for a in ents]; starts = [x for x, _ in spans]
        for a in ents:
            r = fns[a]
            if r['class'] != 'CANDIDATE' or r['prologue'] or (set(r['indicators']) & keep): continue
            k = bisect.bisect_left(starts, a) - 1
            if k >= 0 and spans[k][0] < a < spans[k][1] and spans[k][0] in fns:
                rejected[a] = 'inside-function'; del fns[a]
        self.rejected = rejected
        # vtables / tables: drop slots whose function was rejected (truncate at the first missing slot)
        for vt in self.vtables:
            k = 0
            while k < len(vt['slots']) and vt['slots'][k]['fn'] in fns: k += 1
            vt['slots'] = vt['slots'][:k]; vt['n_slots'] = k
        self.vtables = [vt for vt in self.vtables if vt['n_slots'] >= 2]
        for tb in self.fnptr_tables:
            tb['entries'] = [e for e in tb['entries'] if e in fns]; tb['n'] = len(tb['entries'])
        self.fnptr_tables = [tb for tb in self.fnptr_tables if tb['n'] >= 4]
        # non-overlapping sizes: a walk that runs past the next accepted entry is cut there (flagged)
        ents = sorted(fns)
        for a, nxt in zip(ents, ents[1:] + [None]):
            r = fns[a]; r['walk_end'] = r['end']
            if nxt is not None and r['end'] > nxt: r['end'] = nxt; r['overlap'] = True
            else: r['overlap'] = False
            r['size'] = r['end'] - a
        for a in ents: fns[a]['signature'] = self.signature(a)
        # recompute callers over the final set
        callers = collections.defaultdict(set)
        for a, r in fns.items():
            for pc, t, d in r['calls']:
                if t in fns: callers[t].add(a)
            for pc, reg, how, t, slot, d in r['icalls']:
                if how == 'ldi32' and t in fns: callers[t].add(a)
            for pc, t in r['tails']:
                if t in fns: callers[t].add(a)
        self.callers = callers
        for a, r in fns.items(): r['n_callers'] = len(callers.get(a, ()))
        self.say(f"rejected {len(rejected)} ({collections.Counter(rejected.values())})")

    def signature(self, entry, max_insns=32):
        """Cross-version matching aid: opcode words with immediates/displacements masked, first N insns."""
        h = hashlib.sha1(); pc = entry; r = self.functions.get(entry)
        for _ in range(max_insns):
            if r and pc >= r['end']: break
            ins = decode_at(self.rom, pc)
            if ins.kind == 'unknown': break
            w = ins.w
            if ins.kind in ('ldi32', 'ldi20', 'ldi8'): w &= 0xff0f
            elif ins.kind in ('call', 'bcc', 'bra', 'bno'): w &= 0xf000
            elif ins.kind == 'dmov': w &= 0xff00
            h.update(struct.pack('>H', w)); pc += ins.n
        return h.hexdigest()[:16]

    # ---- tables ---------------------------------------------------------------------------------------
    def _is_adj(self, v): return v is not None and (v & 0xffff) == 0 and abs(sx((v >> 16) & 0xffff, 16)) <= 0x2000
    def _accept(self, a, indicator):
        """on-demand validation of a referenced address (vtable slot / table entry): walk it, accept if clean."""
        fns = self.functions
        if a in fns: self.indicators.setdefault(a, set()).add(indicator); return True
        if a is None or a & 1 or not (CODE_LO <= a < MAIN_END) or in_noncode(a) or a in self.failed: return False
        r = walk_function(self.rom, a)
        if r['status'] != 'ok': self.failed[a] = r['status']; return False
        fns[a] = r; self.indicators.setdefault(a, set()).add(indicator); return True
    def find_vtables(self, lo=0x106f0000, hi=0x10800000, min_slots=2):
        """[offset-to-top][rtti] header then 8-byte [adjustor][fn] entries; every fn must walk cleanly (validated on demand)."""
        rom = self.rom; fns = self.functions; out = []; p = lo
        while p < hi - 16:
            top = rom.wd(p); rtti = rom.wd(p + 4)
            # a vtable is ESTABLISHED by slots whose functions were discovered independently (>= 2 of the first 4
            # slots); only then are the remaining slot functions validated on demand (handlers reached only
            # through virtual dispatch, e.g. the Development-menu key handler 0x1061152a).
            if (top == 0 or (top & 0xffff) == 0 and abs(sx((top >> 16) & 0xffff, 16)) <= 0x200) and (rtti == 0 or rom.in_rom(rtti)) \
               and self._is_adj(rom.wd(p + 8)) and sum(1 for k in range(4) if self._is_adj(rom.wd(p + 8 + 8 * k)) and rom.wd(p + 0xc + 8 * k) in fns) >= 2:
                k = 0; slots = []
                while True:
                    adj = rom.wd(p + 8 + 8 * k); fn = rom.wd(p + 0xc + 8 * k)
                    if not self._is_adj(adj) or not self._accept(fn, 'vtable-slot'): break
                    slots.append({'slot': k, 'offset': 0xc + 8 * k, 'fn': fn, 'adjustor': sx((adj >> 16) & 0xffff, 16)}); k += 1
                if k >= min_slots:
                    out.append({'addr': p, 'offset_to_top': s32(top) >> 16 if top else 0, 'rtti': rtti, 'n_slots': k, 'slots': slots})
                    p += 8 + 8 * k; continue
            p += 4
        return out
    def find_fnptr_tables(self, lo=0x106f0000, hi=0x10800000, min_len=4):
        rom = self.rom; fns = self.functions; out = []; p = lo
        vt_ranges = [(v['addr'], v['addr'] + 8 + 8 * v['n_slots']) for v in getattr(self, 'vtables', [])] if hasattr(self, 'vtables') else []
        def in_vt(a): return any(l <= a < h for l, h in vt_ranges)
        while p < hi - 4:
            if rom.wd(p) in fns and not in_vt(p):
                q = p; ents = []
                while not in_vt(q) and (rom.wd(q) in fns or (len(ents) >= 3 and self._accept(rom.wd(q), 'fnptr-table'))): ents.append(rom.wd(q)); q += 4
                if len(ents) >= min_len: out.append({'addr': p, 'n': len(ents), 'entries': ents})
                p = q
            else: p += 4
        return out

    # ---- derived facts over bodies ------------------------------------------------------------------
    def classify_ref(self, v):
        if v in self.functions: return 'code'
        if v in self.strings: return 'string'
        if CODE_LO <= v < MAIN_END: return 'rom'
        if 0x10a00000 <= v < 0x10ac0000: return 'rom2'
        if 0xc0000000 <= v < 0xc1000000: return 'ram'
        if v < 0x1000 or 0x40000000 <= v < 0x60000000: return 'io'
        if 0x6a000000 <= v < 0x6a100000: return 'sram'
        if 0x80000000 <= v < 0xa0000000 or 0xe0000000 <= v < 0xf0000000: return 'pool'
        if v < 0x10000: return 'small'
        return 'other'
    def data_refs(self):
        out = []
        for a, r in self.functions.items():
            for pc, imm, reg in r['ldis']:
                if pc < r['end']: out.append({'site': pc, 'fn': a, 'value': imm, 'reg': reg, 'class': self.classify_ref(imm)})
        return out
    def io_refs(self):
        out = []
        for a, r in self.functions.items():
            for pc, addr, sz, wr in r['dmovs']:
                if pc < r['end']: out.append({'site': pc, 'fn': a, 'addr': addr, 'size': sz, 'write': wr})
        return out
    def syscall_wrappers(self):
        """functions whose body loads a kernel entry into r12 and executes int #0x40 (the firmware wrappers)."""
        out = []; table = {r['entry']: r for r in self.syscall_table()}
        for a, r in self.functions.items():
            if not r['ints']: continue
            ks = [imm for pc, imm, reg in r['ldis'] if reg == 12 and KERNEL_LO <= imm < KERNEL_HI]
            for k in ks:
                t = table.get(k, {})
                out.append({'wrapper': a, 'kernel_entry': k, 'fc': t.get('fc'), 'uitron_name': t.get('uitron_name'), 'm19_name': M19_KERNEL.get(k),
                            'int_sites': [pc for pc, imm in r['ints'] if imm == 0x40]})
        return out
    def service_sites(self):
        """call sites of the registry register/lookup/create helpers with the literal id (r5) when visible."""
        out = []; kinds = {}
        for t in REG_REGISTER: kinds[t] = 'register'
        for t in REG_LOOKUP: kinds[t] = 'lookup'
        for t in REG_CREATE: kinds[t] = 'create'
        for a, r in self.functions.items():
            # walk the body again to pair ldi:32 helper loads with the following call @r and the r5 literal
            pc = a; recent = collections.deque(maxlen=14)
            while pc < r['end']:
                ins = decode_at(self.rom, pc)
                if ins.kind == 'unknown': break
                if ins.kind == 'callr':
                    helper = None
                    for x in reversed(recent):
                        if x.kind == 'ldi32' and x.reg == ins.reg: helper = x.imm; break
                        if x.kind in ('ldi8', 'ldi20') and x.reg == ins.reg: break
                    if helper in kinds:
                        sid = None
                        for x in reversed(recent):
                            if x.kind in ('ldi8', 'ldi20', 'ldi32') and x.reg == 5: sid = x.imm; break
                            if x.kind == 'callr' or x.kind == 'call': break
                        # the delay slot may hold the r5 load
                        if sid is None and ins.delayed:
                            d = decode_at(self.rom, pc + ins.n)
                            if d.kind in ('ldi8', 'ldi20', 'ldi32') and d.reg == 5: sid = d.imm
                        out.append({'site': pc, 'fn': a, 'kind': kinds[helper], 'helper': helper, 'service_id': sid})
                recent.append(ins); pc += ins.n
        return out
    def string_refs(self):
        out = collections.defaultdict(list)
        for a, r in self.functions.items():
            for pc, imm, reg in r['ldis']:
                if imm in self.strings and pc < r['end']: out[imm].append((pc, a))
        return out

    # ---- export ----------------------------------------------------------------------------------------
    def regions(self):
        rom = self.rom
        regs = [{'lo': 0x10000000, 'hi': 0x10000100, 'name': 'ROM header (model id 0x14, version 0x1c, copyright 0x24)', 'kind': 'header'},
                {'lo': VECTOR_TABLE, 'hi': VECTOR_TABLE + 0x400, 'name': 'interrupt/exception vector table (TBR)', 'kind': 'vectors'},
                {'lo': DATA_IMAGE[0], 'hi': DATA_IMAGE[1], 'name': '.data initial image (copied to 0xc0004590 by start-up code)', 'kind': 'data-image'},
                {'lo': KERNEL_LO, 'hi': KERNEL_HI, 'name': 'RTOS kernel + C start-up (crt0 0x100f242a)', 'kind': 'kernel'},
                {'lo': KERNEL_CONFIG[0], 'hi': INIT_LIST[1], 'name': 'kernel configuration block + initialisation-routine list', 'kind': 'kernel-config'},
                {'lo': SYSCALL_TABLE[0], 'hi': SYSCALL_TABLE[1], 'name': 'kernel service-call table {entry, function code}', 'kind': 'syscall-table'},
                {'lo': POOL_TABLE, 'hi': POOL_TABLE + 0x80, 'name': 'RTOS memory-pool table (8 pools)', 'kind': 'pool-table'},
                {'lo': 0x10a00000, 'hi': 0x10a80000, 'name': 'second firmware region (own header; compressed/binary)', 'kind': 'region2'},
                {'lo': 0x10a80000, 'hi': 0x10ac0000, 'name': 'packed tail (DSP firmware, high entropy)', 'kind': 'packed-tail'}]
        # code banks from the function hull (64 KB blocks)
        if getattr(self, 'code_blocks', None):
            runs = []; start = prev = None
            for blk in self.code_blocks:
                if prev is None or blk != prev + 1:
                    if start is not None: runs.append((start, prev))
                    start = blk
                prev = blk
            runs.append((start, prev))
            for s, e in runs:
                lo = min(a for a in self.functions if (a - BASE) >> 16 >= s); hi = max(self.functions[a]['end'] for a in self.functions if (a - BASE) >> 16 <= e)
                regs.append({'lo': lo, 'hi': hi, 'name': f'code bank (functions {sum(1 for a in self.functions if lo <= a < hi)})', 'kind': 'code'})
        return regs

    def export(self):
        fns = {}
        for a, r in self.functions.items():
            fns[a] = {k: r[k] for k in ('end', 'walk_end', 'size', 'insns', 'prologue', 'class', 'indicators', 'n_callers', 'signature', 'back_branches', 'overlap')}
        edges = []
        for a, r in self.functions.items():
            end = r['end']
            for pc, t, d in r['calls']:
                if pc >= end: continue
                edges.append({'site': pc, 'from': a, 'to': t, 'kind': 'direct', 'delayed': d, 'resolved': t in self.functions})
            for pc, reg, how, t, slot, d in r['icalls']:
                if pc >= end: continue
                # `ldi:8 #disp,r13 ; ld @(r13,rX),rY ; call @rY`: an indexed load of a function pointer (vtable slot or
                # callback field).  `slot_offset` is the r13 displacement only — the base register may already point
                # into the vtable (e.g. the boot task adds the adjustor offset first), so it is NOT the slot index.
                kind = 'indirect-ldi32' if how == 'ldi32' else ('indirect-indexed' if how == 'vslot' else 'indirect')
                edges.append({'site': pc, 'from': a, 'to': t if how == 'ldi32' else None, 'kind': kind,
                              'reg': reg, 'slot_offset': slot, 'delayed': d, 'resolved': (how == 'ldi32' and t in self.functions)})
            for pc, t in r['tails']:
                if pc < end: edges.append({'site': pc, 'from': a, 'to': t, 'kind': 'tail-jump', 'delayed': False, 'resolved': t in self.functions})
        return {'rom': {'path': self.rom.path, 'sha256': self.rom.sha256, 'size': self.rom.size},
                'functions': fns, 'failed': self.failed, 'rejected': getattr(self, 'rejected', {}), 'code_blocks': self.code_blocks, 'call_edges': edges, 'data_refs': self.data_refs(), 'io_refs': self.io_refs(),
                'vtables': self.vtables, 'fnptr_tables': self.fnptr_tables, 'syscall_table': self.syscall_table(),
                'syscall_wrappers': self.syscall_wrappers(), 'vector_table': self.vector_table(), 'init_routines': self.init_routines(),
                'kernel_config': self.kernel_config(), 'pool_table': self.pool_table(), 'static_rows': self.static_rows(),
                'service_sites': self.service_sites(), 'script_commands': self.script_commands(), 'autorun_commands': self.autorun_commands(),
                'regions': self.regions(), 'string_refs': {hex(k): v for k, v in self.string_refs().items()}, 'strings': self.strings, 'log': self.log}


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--rom', default='k5ii.rom'); ap.add_argument('--strings', default='../evidence/all_strings.txt')
    ap.add_argument('--out', default=None); a = ap.parse_args()
    S = StaticAtlas(a.rom, a.strings if Path(a.strings).exists() else None)
    S.discover()
    ex = S.export()
    cls = collections.Counter(f['class'] for f in ex['functions'].values())
    print(json.dumps({'functions': len(ex['functions']), 'classes': cls, 'failed': len(ex['failed']), 'edges': len(ex['call_edges']),
                      'vtables': len(ex['vtables']), 'fnptr_tables': len(ex['fnptr_tables']), 'service_sites': len(ex['service_sites']),
                      'wrappers': len(ex['syscall_wrappers']), 'script_commands': len(ex['script_commands']), 'static_rows': len(ex['static_rows'])}, indent=1, default=str))
    if a.out:
        def conv(o):
            if isinstance(o, dict): return {str(k): conv(v) for k, v in o.items()}
            if isinstance(o, (list, tuple, set)): return [conv(x) for x in o]
            return o
        json.dump(conv(ex), open(a.out, 'w'))
