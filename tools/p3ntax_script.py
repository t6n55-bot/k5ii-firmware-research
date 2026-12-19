#!/usr/bin/env python3
"""p3ntax_script.py — M19: the ORIGINAL service-script path, end to end, on the full display + registry stack.

FIRMWARE (EXECUTED): SHOW mode 1 opens the service-command screen 0xc006c090 (open routine 0x1060f4d8, ctor
0x1060f300); its onOpen 0x1060f56e calls the script reader 0x1060f75a, which names the card file from the ROM
header (`C:\\%08d.%03d` with *(0x10000014)=77680 and *(0x10000010)=536 -> `C:\\00077680.536`), opens/stats/reads
it through the firmware's own file-system object (class 0x106c0ddc: mutex, drive table, 12-byte file handles),
splits CR-terminated lines (0x10616c34), extracts `[TOKEN]`s and runs each through the strcmp cascade
0x1060f9aa (`OPEN_DEBUG_MENU` -> req[0x23]=1 at 0x1061005a); on success it raises the screen's RTOS event flag
(0x101f4e18).  The screen's task body 0x1060f704 (vtable 0x1079f630 slot 5) waits on the flag, runs the
executor 0x10610068(ctx, req) whose req[0x23] branch (0x1061111a) calls the Development-menu open routine
0x106114f8, stores the returned screen at ctx+0xac (0x1060f750) and sets ctx+0x7c; the next dispatched event
makes the service handler 0x1060f50a return *(ctx+0xac) and the session switches to the Development menu
(onClose/onOpen by the session loop, M15), which the firmware renders into VRAM (M16/M17).

HOST BOUNDARIES (all listed in BOUNDARIES below; nothing else is substituted):
  * RTOS flags — the firmware's own wrappers (0x101f4e18 set / 0x101f4e30 clr / 0x101f4e50 wai / 0x101f4efc
    cre) are executed; only the `int #0x40` kernel gate is modelled (the kernel entry travels in r12).
  * The SD card — a host "virtual card" object is registered as service 0xb0 (the mounted card's volume/media
    service, which in the camera the card-mount module 0x104a5018 registers from descriptor 0x1077fdc4 after
    the SD host controller has identified a card).  Every vtable slot of that object is a trap: slots the
    firmware calls are implemented from the contracts visible at the firmware call sites (FS layer
    0x106c0f3a/0x106c0ff2/0x106c1070/0x106c14ee), unimplemented slots stop the run (no silent stub).
  * The task scheduler — the RTOS is not running; the host calls the screen's task body once, exactly as the
    kernel would after the flag is set, and the body stops (BLOCK) when it waits a second time.
"""
import os, struct, time, json, hashlib, functools
import fr_emu, p3ntax_menu_show as M, p3ntax_ui_runtime as R, p3ntax_lcd as L
import p3ntax_vcard as V

MODE_SERVICE   = 1
SVC_OBJ        = 0xc006c090      # service-command screen (static instance)
SVC_OPEN       = 0x1060f4d8
SVC_CTOR       = 0x1060f300
SVC_VT         = 0x1079f630      # slot0 handler 0x1060f50a, slot1 onOpen 0x1060f56e, slot5 task body 0x1060f704
SVC_ONOPEN     = 0x1060f56e
SVC_HANDLER    = 0x1060f50a
SVC_TASK       = 0x1060f704
SCRIPT_READER  = 0x1060f75a
LINE_READER    = 0x10616c34
CASCADE        = 0x1060f9aa
STRCMP         = 0x106ee506
SET_OPEN_DEBUG = 0x1061005a      # stb 1 -> req[0x23]
EXECUTOR       = 0x10610068
EXEC_BRANCH    = 0x1061111a      # ldub req[0x23]; call 0x106114f8
EXEC_STORE     = 0x1060f750      # st r4,@(0xac,ctx) in the task body
EXEC_DONE      = 0x1060f758      # stb 1,@(0x7c,ctx)
FLAG_SET       = 0x101f4e18
FLAG_WAIT      = 0x101f4e50
FLAG_CLR       = 0x101f4e30
FILE_PATH_FMT  = 0x1079f698      # "C:\%08d.%03d"
ROMHDR_A       = 0x10000014      # %08d
ROMHDR_B       = 0x10000010      # %03d
FS_STAT        = 0x106c14ee      # fs helper: drive->+0x78 (stat path -> info)
FS_OPEN        = 0x106c0f3a      # fs vtable +0x28
FS_CLOSE       = 0x106c0ff2      # fs vtable +0x30
FS_READ        = 0x106c1070      # fs vtable +0x38
STORAGE_SINGLETON = 0x106c1d00   # 0xc006e328 (class vt 0x107c8680); +0x10 = file-system object
STORAGE_INIT   = 0x106c1d32      # slot1: drive table, FS object, wiring (needs service 0xb0)
FILEMGR_SINGLETON = 0x1058f00e   # 0xc005e58c (vt 0x1079424c); +0x10 = file-system object (copied by init)
FILEMGR_INIT   = 0x1058f040
FILEMGR_COPY_PC = 0x1058f110     # st r0,@(0x10,r8): the instruction that copies the FS object
FILEMGR_START  = 0x1058f182      # slot3 'start': starts every storage sub-module (volume registers FAT disk callbacks 0x106de7bc)
FILEMGR_MOUNT  = 0x1058f99e      # the manager's card-mount method: FS mount 0x106c18d4(fs, "C") then opens the KB folder
FS_MOUNT       = 0x106c18d4
FAT_REGISTER   = 0x106de7bc
DRIVE_NAME     = 0xc000692c      # .data pointer -> "C" (0x1079432c)
DRIVE_C_STR    = 0x106f1bb0      # ROM "C" used by the card module's mount call (0x104b38a8..0x104b38b6)
FAT_MOUNT      = 0x106dd602      # FAT library mount("C:") called by the volume mount 0x106bf2ba
MEDIA_ID       = 0xb0
REGISTER       = 0x101f3daa      # (obj, id) -> registry 0x101f3f40(reg, id, obj)
KERNEL = {0x100f98e8: 'acre_flg', 0x100f9f8c: 'cre_flg', 0x100fad28: 'set_flg', 0x100f9f20: 'clr_flg', 0x100fc2c4: 'wai_flg',
          0x100fd83c: 'pget_mpl', 0x100faa14: 'rel_mpl', 0x100f9a10: 'cre_mpl'}
# memory pools: the firmware's pool table 0x106f14f8 (8 x {attr, size, base, blksz}) is created by the pool manager
# ctor 0x101f53b0 (cre_mpl per entry); the C++ helpers 0x101f55f0/0x101f5610 use table index 4 = 0x80300000 (4 MB)
POOL_TABLE     = 0x106f14f8
POOL_ALLOC     = 0x101f55f0      # firmware helper: 0x101f5282() -> 0x101f52b4(mgr, size, 4) -> pget_mpl
POOL_FREE      = 0x101f5610
TRAP_BASE      = V.TRAP_BASE

BOUNDARIES = dict(L.BOUNDARIES)
BOUNDARIES.update({
    "RTOS flags": "RECONSTRUCTED: int #0x40 gate for acre_flg/cre_flg/set_flg/clr_flg/wai_flg (kernel entries 0x100f98e8/0x100f9f8c/0x100fad28/0x100f9f20/0x100fc2c4, uITRON semantics: OR-wait when mode bit0 set); an unsatisfied wait on the scheduled task's flag or on a flag executed code has set stops the run (BLOCK); an unsatisfied wait on any other flag is answered without a pattern as in M14/M16 (recorded as foreign-ack); other syscalls return 0 as in M14",
    "RTOS memory pool": "RECONSTRUCTED: cre_mpl 0x100f9a10 records the firmware's pool table (0x106f14f8: pool 4 = 0x80300000, 4 MB); pget_mpl 0x100fd83c bump-allocates inside that pool's declared range; rel_mpl 0x100faa14 is a no-op; the physical mapping of the 0x80000000 window is UNKNOWN (it is where the firmware's own table puts its working buffers, including the display surfaces)",
    "SD card": "RECONSTRUCTED: host media-service object registered as id 0xb0 (what the card-mount module 0x104a5018 registers after the SD host controller identifies a card); it serves ready/present/read-sector from a host-built FAT16 image (p3ntax_vcard.py); every other slot traps; the firmware's FS object, FAT volume driver and FAT library run unchanged",
    "card insertion": "RECONSTRUCTED: the host calls the file manager's start (0x1058f182) and mount (0x1058f99e) methods, which the camera's boot sequence / card-detect handler would call",
    "task scheduler": "RECONSTRUCTED: the host invokes the service screen's task body 0x1060f704 once after onOpen (the kernel would wake it on the flag); it stops at its second wait",
    "file manager init": "see ScriptRuntime.steps: 0x1058f040 is attempted; if it does not halt, the host performs only its FS-object copy (0x1058f110) and records that",
})


class RTOSModel:
    """The `int #0x40` gate model for the event-flag and memory-pool syscalls (the firmware wrappers run
    unchanged; the kernel entry travels in r12).  `strict_flags`: flags whose unsatisfied wait must BLOCK (the
    host scheduler's own task); any other unsatisfied wait on a flag never set by executed code is answered as
    in M14/M16 (a non-executed task would set it) and recorded in `foreign_acks`."""
    def __init__(self, h=None):
        self.h = h
        self.flags, self.next_id, self.log, self.blocked, self.other = {}, 1, [], None, []
        self.set_by_exec, self.foreign_acks, self.strict_flags, self.pool = set(), [], set(), []
        self.pools, self.next_mpl = {}, 1                 # id -> {base, size, cursor} from the firmware's cre_mpl packets
    def alloc(self, n, mplid=None):
        n = max((n + 0xf) & ~0xf, 0x10)
        pl = self.pools.get(mplid)
        if pl is None:                                    # unknown pool id: host heap (recorded)
            p = self.h.heap[0]; self.h.heap[0] += n; return p
        if pl['cursor'] + n > pl['base'] + pl['size']: return 0
        p = pl['cursor']; pl['cursor'] += n; return p     # flags set by executed firmware vs. waits acknowledged on its behalf
    def __call__(self, cpu):
        k, r4, r5, r6, r7 = cpu.r[12], cpu.r[4], cpu.r[5], cpu.r[6], cpu.r[7]
        name = KERNEL.get(k)
        if name == 'acre_flg':
            fid = self.next_id; self.next_id += 1; self.flags[fid] = cpu.mem.rd(r4 + 4, 4)
            self.log.append(('acre_flg', fid, self.flags[fid], cpu.pc)); return fid
        if name == 'cre_flg':
            self.flags[r4] = cpu.mem.rd(r5 + 4, 4); self.log.append(('cre_flg', r4, self.flags[r4], cpu.pc)); return 0
        if name == 'set_flg':
            self.flags[r4] = self.flags.get(r4, 0) | r5; self.set_by_exec.add(r4); self.log.append(('set_flg', r4, r5, cpu.pc)); return 0
        if name == 'clr_flg':
            self.flags[r4] = self.flags.get(r4, 0) & r5; self.log.append(('clr_flg', r4, r5, cpu.pc)); return 0
        if name == 'wai_flg':
            cur = self.flags.get(r4, 0)
            ok = (cur & r5) != 0 if (r6 & 1) else (cur & r5) == r5
            if ok:
                self.log.append(('wai_flg', r4, r5, cpu.pc, 'ok')); cpu.mem.wr(r7, 4, cur); return 0
            if r4 not in self.set_by_exec and r4 not in self.strict_flags:
                # producer is a task that is not executing here (e.g. the display task answering a notify):
                # M14/M16 behaviour — the wait returns 0 without a pattern ("foreign task acknowledged")
                self.log.append(('wai_flg', r4, r5, cpu.pc, 'foreign-ack')); self.foreign_acks.append((r4, cpu.rp)); return 0
            self.log.append(('wai_flg', r4, r5, cpu.pc, 'BLOCK'))
            self.blocked = {'flag': r4, 'pattern': r5, 'current': cur, 'pc': cpu.pc}; return fr_emu.BLOCK
        if name == 'cre_mpl':                  # (&packet{attr, size, base, blksz}) -> id: the firmware's own pool table
            size, base = cpu.mem.rd(r4 + 4, 4), cpu.mem.rd(r4 + 8, 4)
            mid = self.next_mpl; self.next_mpl += 1; self.pools[mid] = {'base': base, 'size': size, 'cursor': base}
            self.pool.append(('cre_mpl', mid, size, base, cpu.rp)); return mid
        if name == 'pget_mpl':                 # (mplid, size, &blk): bump allocation inside that pool's firmware-declared range
            p = self.alloc(r5, r4); cpu.mem.wr(r6, 4, p); self.pool.append(('pget_mpl', r4, r5, p, cpu.rp)); return 0 if p else -1
        if name == 'rel_mpl':
            self.pool.append(('rel_mpl', r4, r5, cpu.rp)); return 0
        self.other.append((k, cpu.pc)); return 0


RTOSFlags = RTOSModel


from p3ntax_vcard import VirtualCard, CardTrap, build_fat16_image


def script_file_name(rom):
    a = struct.unpack('>I', rom[ROMHDR_A - 0x10000000:ROMHDR_A - 0x10000000 + 4])[0]
    b = struct.unpack('>I', rom[ROMHDR_B - 0x10000000:ROMHDR_B - 0x10000000 + 4])[0]
    return f"{a:08d}.{b:03d}"


class ScriptRuntime:
    """Display + registry + virtual card + storage init, then the UI session in SHOW mode 1."""
    def __init__(self, card_dir, run_filemgr_init=True):
        self.card_dir = card_dir; self.flags = RTOSModel(); self.steps = []; self.lcd = None; self.card = None
        self.fs = None; self.mgr = None
        def step(label, entry, r4=0, r5=0, limit=3_000_000):
            t = time.time()
            try:
                st, n, ret = self.h.call(entry, r4=r4, r5=r5, max_insns=limit); err = None
            except CardTrap as e:
                st, n, ret, err = 'card-trap', self.h.cpu.icount, 0, str(e)
            rec = {'step': label, 'entry': entry, 'status': st, 'insns': n, 'ret': ret, 'pc': self.h.cpu.pc, 'secs': round(time.time() - t, 2), 'error': err}
            self.steps.append(rec); return rec
        def prepare(h):
            self.h = h; self.flags.h = h
            h.cpu.stub_int = self.flags                       # replaces M14's constant-0 gate
            self.lcd = L.LCD(h)
            if not self.lcd.bring_up(): raise RuntimeError("display bring-up failed: " + str(self.lcd.log[-1]))
            for o, s in self.lcd.surfaces.items():
                for d in s['descriptors']:
                    if d['base'] > 0x1000 and d['base'] not in self.lcd.planes: self.lcd.add_plane(d['base'])
            self.card = VirtualCard(h, self.card_dir)
            r = step("register virtual card as service 0xb0 (firmware wrapper)", REGISTER, self.card.obj, MEDIA_ID)
            r['found'] = h.call(0x101f3f7a, L.REG, MEDIA_ID)[2]
            r = step("file-manager singleton 0x1058f00e()", FILEMGR_SINGLETON); self.mgr = r['ret']
            if run_filemgr_init:
                # the manager init runs the storage singleton's init (0x106c1d32: drive table, FS object, wiring,
                # needs service 0xb0) itself and copies the FS object at 0x1058f110
                n0 = len(h.calls)
                r = step("file-manager init 0x1058f040(mgr) [runs storage init 0x106c1d32 inside]", FILEMGR_INIT, self.mgr)
                r['storage_init_called'] = [pc for pc, t in h.calls[n0:] if t == STORAGE_INIT]
                r['copied_by_firmware'] = any(pc == FILEMGR_COPY_PC for pc, a, s, v in h.writes if a == self.mgr + 0x10)
            n0 = len(h.calls)
            r = step("file-manager start 0x1058f182(mgr) [storage 'start' phase: FAT disk callbacks registered]", FILEMGR_START, self.mgr)
            r['fat_register_calls'] = [pc for pc, t in h.calls[n0:] if t == FAT_REGISTER]
            self.fs = h.rd(self.mgr + 0x10)
            self.storage_fs = h.rd(0xc006e328 + 0x10)
            if self.fs != self.storage_fs or not self.fs:
                if self.storage_fs:
                    h.wr(self.mgr + 0x10, 4, self.storage_fs); self.fs = self.storage_fs
                    self.steps.append({'step': 'HOST: mgr+0x10 = fs (the copy 0x1058f110 would do)', 'status': 'host-write'})
                else:
                    self.steps.append({'step': 'no FS object: storage init did not complete', 'status': 'missing'})
            # card inserted: the FS mount of drive C (what the card module's insert handler 0x104b38ae calls with
            # *(0x1058f00e()+0x10) and the ROM string "C" at 0x106f1bb0); the FAT volume + FAT library then read
            # the card through the media service
            n0 = len(h.calls); c0 = len(self.card.calls)
            r = step("card inserted -> FS mount 0x106c18d4(fs, 'C') [as the card module 0x104b38ae does]", FS_MOUNT, self.fs, DRIVE_C_STR)
            r['mgr_plus8_is_fs'] = (h.rd(self.mgr + 8) == self.fs)
            r['fat_lib_mount_calls'] = [pc for pc, t in h.calls[n0:] if t == FAT_MOUNT]
            r['drive_C_object'] = h.rd(h.rd(self.fs + 0x14)) if self.fs and h.rd(self.fs + 0x14) else None
            r['fs_status'] = h.rd(self.fs + 0x20) if self.fs else None
            r['card_slots'] = sorted(set((c['iface'], c['slot']) for c in self.card.calls[c0:]))
            r['sector_reads'] = len(self.card.reads)
        self.rt = R.UIRuntime(mode=MODE_SERVICE, prepare=prepare)
    # ---- the path ----
    def open(self):
        """SHOW mode 1: service screen onOpen -> script reader (card traps) -> flag set."""
        h = self.h; c0 = len(self.card.calls); n0 = len(h.calls); w0 = len(h.writes)
        try:
            r = self.rt.open(); err = None
        except CardTrap as e:
            r = {'status': 'card-trap', 'error': str(e), 'insns': h.cpu.icount}; err = str(e)
        r['card_calls'] = self.card.calls[c0:]
        r['reader_called'] = [pc for pc, t in h.calls[n0:] if t == SCRIPT_READER]
        r['cascade_calls'] = [pc for pc, t in h.calls[n0:] if t == CASCADE]
        r['strcmp_calls'] = sum(1 for pc, t in h.calls[n0:] if t == STRCMP)
        r['line_reader_calls'] = sum(1 for pc, t in h.calls[n0:] if t == LINE_READER)
        r['req_writes'] = [(pc, a - (SVC_OBJ + 0x7d), v) for pc, a, s, v in h.writes[w0:] if SVC_OBJ + 0x7d <= a < SVC_OBJ + 0xaa and s == 1 and v]
        r['flag_set_calls'] = [pc for pc, t in h.calls[n0:] if t == FLAG_SET]
        r['flag_log'] = [x for x in self.flags.log if x[0] in ('set_flg', 'wai_flg', 'clr_flg')][-6:]
        r['active_screen'] = self.rt.active_screen
        return r
    def run_task(self, limit=8_000_000):
        """Host scheduler step: the screen's task body 0x1060f704(ctx) runs until it blocks on its second wait."""
        h = self.h; n0 = len(h.calls); w0 = len(h.writes); h.snaps.clear()
        self.task_flag = h.rd(SVC_OBJ + 0x74); self.flags.strict_flags.add(self.task_flag)   # the scheduler's own flag
        probes = {EXEC_BRANCH: 'exec-branch', EXEC_STORE: 'exec-store', EXEC_DONE: 'exec-done', EXECUTOR: 'executor-entry', M.DEV_OPEN: 'dev-open'}
        st, n, ret = h.call(SVC_TASK, r4=SVC_OBJ, probes=probes, max_insns=limit)
        snaps = [(pc, tag, regs[4], regs[5]) for pc, tag, regs, rp in h.snaps]
        return {'status': st, 'insns': n, 'blocked': self.flags.blocked, 'log': h.cpu.log[-1:] if st == 'stop' else [],
                'executor_entries': [s for s in snaps if s[1] == 'executor-entry'], 'branch_hits': [s for s in snaps if s[1] == 'exec-branch'],
                'dev_open_calls': [pc for pc, t in h.calls[n0:] if t == M.DEV_OPEN],
                'stored_child': h.rd(SVC_OBJ + 0xac), 'child_writers': [pc for pc, a, s, v in h.writes[w0:] if a == SVC_OBJ + 0xac],
                'done_flag': h.rd(SVC_OBJ + 0x7c, 1), 'done_writers': [pc for pc, a, s, v in h.writes[w0:] if a == SVC_OBJ + 0x7c],
                'wait_log': [x for x in self.flags.log if x[0] in ('wai_flg', 'clr_flg')][-4:]}
    def frame(self, name):
        base = self.h.rd(self.rt.sess + 0xac)
        if base not in self.lcd.planes: self.lcd.add_plane(base)
        return self.lcd.capture(base, name)


POOL_MAIN_BASE = 0xc0980000      # firmware pool table entry 1 (id 2 under the model): the DRAM heap the display surfaces come from
M16_OSD_OFFSET = 0x19c800        # M16/M18 "VRAM 0x19c800" = this surface's offset inside that pool block (NULL block then)


def run_path(card_dir, mode=MODE_SERVICE, with_down=True):
    """The whole path on one runtime; returns the runtime and a dict of EXECUTED results."""
    sr = ScriptRuntime(card_dir); sr.rt.mode = mode; h = sr.h
    out = {'steps': sr.steps, 'card': None, 'show': None, 'task': None, 'event': None, 'frames': {}, 'pools': {k: dict(v) for k, v in sr.flags.pools.items()}}
    out['show'] = sr.open()
    info0, px0 = sr.frame("service_screen"); out['frames']['service_screen'] = (info0, px0)
    out['task'] = sr.run_task()
    ev = sr.rt.idle(); out['event'] = {k: v for k, v in ev.items() if k in ('event', 'status', 'insns', 'handler_return', 'onClose', 'onOpen', 'dst', 'src', 'active_writers')}
    sr.lcd.reset_plane_stats() if False else None
    info1, px1 = sr.frame("devmenu_via_script"); out['frames']['devmenu_via_script'] = (info1, px1)
    if with_down:
        base = h.rd(sr.rt.sess + 0xac); sr.lcd.planes[base]['writes'] = 0; sr.lcd.planes[base]['pcs'].clear()
        ev2 = sr.rt.press("DOWN"); out['down'] = {k: v for k, v in ev2.items() if k in ('status', 'insns', 'handler_return', 'dst', 'after')}
        info2, px2 = sr.frame("devmenu_via_script_down"); out['frames']['devmenu_via_script_down'] = (info2, px2)
    out['osd_register'] = sr.lcd.plane_registers('B')['osd']
    out['draw_surface'] = h.rd(sr.rt.sess + 0xac)
    out['card'] = sr.card.summary()
    out['flags'] = {'task_flag': getattr(sr, 'task_flag', None), 'foreign_acks': len(sr.flags.foreign_acks), 'blocked': sr.flags.blocked, 'other_syscalls': len(sr.flags.other)}
    return sr, out


def evidence_run(card_dir=None, prefix="lcd_script_", trace_path="script_path_trace.txt", state_path="script_path_state.json"):
    import json
    here = os.path.dirname(os.path.abspath(__file__))
    card_dir = card_dir or os.path.join(here, "virtual_card")
    t0 = time.time(); sr, out = run_path(card_dir)
    lines = ["P3NTAX M19 — service-script path OPEN_DEBUG_MENU, executed by the ORIGINAL firmware on the full stack (offline, private RAM)",
             f"card dir: {card_dir}  script file: {script_file_name(sr.h.cpu.rom_bytes)}  content: {open(os.path.join(card_dir, script_file_name(sr.h.cpu.rom_bytes)), 'rb').read()!r}", ""]
    lines.append("== host boundaries =="); lines += [f"  {k}: {v}" for k, v in BOUNDARIES.items()]
    lines.append(""); lines.append("== preparation (firmware steps) ==")
    for st in sr.steps: lines.append("  " + json.dumps({k: (hex(v) if isinstance(v, int) and k in ('entry', 'ret', 'pc', 'fs', 'drive_C_object') else v) for k, v in st.items()}, default=str))
    sh = out['show']
    lines += ["", "== SHOW mode 1 (service-command screen) ==",
              f"  status={sh['status']} insns={sh['insns']} opened_flag={sh.get('opened_flag')} active_screen={sh['active_screen']:#x}",
              f"  reader 0x1060f75a called from {[hex(p) for p in sh['reader_called']]}; line reader calls={sh['line_reader_calls']}; cascade 0x1060f9aa from {[hex(p) for p in sh['cascade_calls']]}; strcmp calls={sh['strcmp_calls']}",
              f"  req writes (pc, index, value): {[(hex(pc), i, v) for pc, i, v in sh['req_writes']]}",
              f"  flag set (0x101f4e18) from {[hex(p) for p in sh['flag_set_calls']]}; flag log tail: {sh['flag_log']}",
              f"  card slots during SHOW: {sorted(set((c['iface'], hex(c['slot'])) for c in sh['card_calls']))}; sector reads: {[(c['args'][1], c['args'][2]) for c in sh['card_calls'] if c['slot'] == 0x48]}"]
    tk = out['task']
    lines += ["", "== task body 0x1060f704 (host scheduler step) ==",
              f"  status={tk['status']} insns={tk['insns']} blocked={tk['blocked']} log={tk['log']}",
              f"  executor entries (pc, tag, ctx, req): {[(hex(a), b, hex(c), hex(d)) for a, b, c, d in tk['executor_entries']]}",
              f"  req[0x23] branch hits: {[(hex(a), b) for a, b, c, d in tk['branch_hits']]}; DEV_OPEN 0x106114f8 called from {[hex(p) for p in tk['dev_open_calls']]}",
              f"  stored child ctx+0xac = {tk['stored_child']:#x} by {[hex(p) for p in tk['child_writers']]}; done flag ctx+0x7c = {tk['done_flag']} by {[hex(p) for p in tk['done_writers']]}",
              f"  wait log tail: {tk['wait_log']}"]
    ev = out['event']
    lines += ["", "== next event (idle) ==",
              f"  status={ev['status']} handler_return={ev['handler_return']:#x} src={ev['src']:#x} dst={ev['dst']:#x}",
              f"  onClose: {[(hex(x['pc']), hex(x['object']), hex(x['fn'])) for x in ev['onClose']]}  onOpen: {[(hex(x['pc']), hex(x['object']), hex(x['fn'])) for x in ev['onOpen']]}",
              f"  session+0x50 writers: {[hex(p) for p in ev['active_writers']]}"]
    ref = {}
    for name in ("lcd_devmenu1_initial.raw", "lcd_devmenu1_down.raw"):
        pth = os.path.join(here, name)
        if os.path.exists(pth): ref[name] = hashlib.sha256(open(pth, 'rb').read()).hexdigest()
    lines += ["", "== frames =="]
    state_frames = {}
    for name, (info, px) in out['frames'].items():
        ok, why = L.LCD.verify_frame(info)
        L.LCD.write_raw(px, os.path.join(here, prefix + name + ".raw"))
        try: sr.lcd.write_colour_png(px, os.path.join(here, prefix + name + ".png"), over_black=True)
        except RuntimeError: L.LCD.write_indexmap_png(px, os.path.join(here, prefix + name + ".png"))
        lines.append(f"  {name}: base={info['base']:#x} writes={info['firmware_writes']} nonzero={info['nonzero']} values={info['distinct_values']} sha256={info['sha256'][:16]}.. verified={ok} {why}")
        state_frames[name] = {k: v for k, v in info.items()}
    lines += ["", "== provenance ==",
              f"  M16 initial frame sha256 {ref.get('lcd_devmenu1_initial.raw', '?')[:16]}.. == devmenu_via_script: {ref.get('lcd_devmenu1_initial.raw') == out['frames']['devmenu_via_script'][0]['sha256']}",
              f"  M16 down frame sha256 {ref.get('lcd_devmenu1_down.raw', '?')[:16]}.. == devmenu_via_script_down: {ref.get('lcd_devmenu1_down.raw') == out['frames'].get('devmenu_via_script_down', ({},))[0].get('sha256')}",
              f"  draw surface session+0xac = {out['draw_surface']:#x}; LCD block B OSD register = {out['osd_register']}",
              f"  = main pool {POOL_MAIN_BASE:#x} + {out['draw_surface'] - POOL_MAIN_BASE:#x}  (M16/M18 reported {M16_OSD_OFFSET:#x}: the same surface, then relative to a NULL pool block)",
              "  pools (firmware table 0x106f14f8 via cre_mpl): " + ", ".join("%s: base %#x size %#x used %#x" % (k, v['base'], v['size'], v['cursor'] - v['base']) for k, v in out['pools'].items()),
              f"  card: {out['card']}", f"  flags: {out['flags']}", f"  total {time.time() - t0:.1f}s"]
    open(os.path.join(here, trace_path), 'w').write("\n".join(lines) + "\n")
    def j(o):
        if isinstance(o, dict): return {str(k): j(v) for k, v in o.items()}
        if isinstance(o, (list, tuple, set)): return [j(x) for x in o]
        if isinstance(o, bytes): return o.hex()
        return o
    state = {'boundaries': BOUNDARIES, 'steps': sr.steps, 'show': {k: v for k, v in out['show'].items() if k != 'card_calls'}, 'task': out['task'], 'event': out['event'],
             'down': out.get('down'), 'frames': state_frames, 'reference_sha256': ref, 'draw_surface': out['draw_surface'], 'osd_register': out['osd_register'],
             'pools': out['pools'], 'card': out['card'], 'flags': out['flags']}
    json.dump(j(state), open(os.path.join(here, state_path), 'w'), indent=1, default=str)
    print("\n".join(lines))
    return sr, out


def demo(card_dir, verbose=True):
    sr = ScriptRuntime(card_dir)
    for s in sr.steps: print("  prep:", s)
    r = sr.open(); print("SHOW mode 1:", {k: v for k, v in r.items() if k in ('status', 'insns', 'card_calls', 'reader_called', 'cascade_calls', 'strcmp_calls', 'line_reader_calls', 'req_writes', 'flag_set_calls', 'flag_log', 'active_screen', 'error', 'opened_flag')})
    t = sr.run_task(); print("task:", t)
    e = sr.rt.idle(); print("idle event -> handler_return", hex(e['handler_return'] or 0), "onClose", e['onClose'], "onOpen", e['onOpen'], "active", hex(e['dst'] or 0), "status", e['status'])
    info, px = sr.frame("script_devmenu"); print("frame:", {k: info[k] for k in ('firmware_writes', 'nonzero', 'distinct_values', 'sha256')}, L.LCD.verify_frame(info))
    return sr


if __name__ == "__main__":
    import sys
    if "--demo" in sys.argv: demo(os.path.join(os.path.dirname(os.path.abspath(__file__)), "virtual_card"))
    else: evidence_run()
