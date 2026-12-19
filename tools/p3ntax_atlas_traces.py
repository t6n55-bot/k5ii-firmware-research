#!/usr/bin/env python3
"""p3ntax_atlas_traces.py — M20: EXECUTED evidence collection for the firmware atlas.

Runs ORIGINAL firmware code in fr_emu through the existing M14–M19 harnesses and records, per trace:
executed instruction addresses (coverage), call edges (site -> target, counts), `int #0x40` kernel entries
with their packets, service registrations (id, object, registering code), RTOS objects created, the
order in which module initialisers were called, and the exact point where execution stopped and why.

Traces (each written to atlas_traces/<name>.json):
  crt0         the start-up code's BSS clear + .data copy (0x100f2462..0x100f24c8), compared with the
               ROM image the M17 host restore uses
  boot         the kernel's initialisation hook 0x100f24e0 (40 init routines) followed by the static
               boot task 0x10481cf8 from the kernel configuration block — the firmware's OWN module
               initialisation order (replaces the RECONSTRUCTED order of p3ntax_lcd.CHAIN)
  ui_devmenu   M16 path: display bring-up (host order), SHOW mode 3, DOWN
  script_path  M19 path: storage + virtual card + SHOW mode 1 + task + Development menu

Host boundaries are those of the harnesses (see p3ntax_menu_show / p3ntax_lcd / p3ntax_script BOUNDARIES)
plus the ones listed in each trace's 'boundaries'.  Nothing in a trace is synthesised: every PC and edge
comes from the emulator's instruction stream.  Offline only.
"""
import json, struct, time, collections, sys, os
from pathlib import Path
import fr_emu, p3ntax_menu_show as M, p3ntax_ui_runtime as R, p3ntax_lcd as L, p3ntax_script as S

OUT_DIR = Path(__file__).resolve().parent / 'atlas_traces'
BASE = 0x10000000
INIT_HOOK = 0x100f24e0        # kernel initialisation hook: runs the 40 init routines (0x100fe27c..) then 0x10481cf6
BOOT_TASK = 0x10481cf8        # static task definition at 0x100fdf48 (entry, attr 0x10000, stack 0x1000 @ 0x6a014720)
BOOT_MGR_GETTER = 0x10482170  # boot task: obj = 0x10482170(); obj->vt[slot1](obj,0); vt[slot2]; vt[slot4]; then int #0x40 (0x100f9356)
REG_REGISTER_IMPL = 0x101f3f40   # (reg, id, obj)
ACRE = {0x100f9c28: 'acre_tsk', 0x100f9b88: 'acre_sem', 0x100f98e8: 'acre_flg', 0x100f9968: 'acre_mbx', 0x100f9ae8: 'acre_mtx',
        0x100f97c8: 'acre_alm', 0x100f9840: 'acre_cyc', 0x100f9a10: 'acre_mpl'}
# functions whose first call marks a boot phase (names are analyst-assigned, addresses are the firmware's)
LANDMARKS = {0x104821a8: 'console init (UART)', 0x1067d4c4: 'hal factory init (ids 0x11..0x93)', 0x10683122: 'module init ids 0..0x10',
             0x10681a1a: 'module init ids 0xa7..0xae', 0x10685c6a: 'module init ids 0xc3..0xc7', 0x10686654: 'module init id 0xe7',
             0x106844dc: 'module init ids 0x9b..0xa6', 0x106804fe: 'module init ids 0x95..0x9a', 0x10680dc6: 'module init id 0xb5',
             0x1068262c: 'module init id 0xbf', 0x10698272: 'driver init ids 0xcb..0xe1', 0x1061e242: 'module init ids 0xe5,0xe6',
             0x1061c8a4: 'module init id 0xe3', 0x10699d10: 'LCD module init id 0xb8', 0x1069f2d8: 'LCD driver init ids 0xb1..0xb3,0xe2',
             0x10621852: 'display state init id 0xe8', 0x104b00d2: 'holder getter 0xc005ccb0', 0x1048efd8: 'holder getter 0xc005c284',
             0x10518f58: 'holder getter 0xc005e164', 0x1061b592: 'holder getter 0xc006c644', 0x104a8b4c: 'display slot1 (service lookups)',
             0x104a8c44: 'display slot2 (LCD bring-up + surfaces)', 0x1058f040: 'file manager init', 0x1058f182: 'file manager start',
             0x1058f99e: 'file manager mount (KB store)', 0x104b3880: 'card insert handler', 0x106c18d4: 'FS mount(fs, drive)',
             0x1060c428: 'screen manager open', 0x1060c45a: 'screen manager create session', 0x1060c212: 'SHOW', 0x101f5794: 'task create wrapper A',
             0x101f57e8: 'task create wrapper B', 0x101f536e: 'pool manager ctor A', 0x101f53b0: 'pool manager ctor B', 0x104a9486: 'display notify',
             0x1049de88: 'mode-2 screen service (NULL in M18)', 0x105e3b6e: 'command layer exit receiver registration'}


class TraceRecorder:
    """Attach to a Harness: executed PCs, call edges with counts, landmark call order."""
    def __init__(self, h):
        self.h = h; self.pcs = set(); self.edges = collections.Counter(); self.landmarks = []; self.n = 0
        cpu = h.cpu; orig = cpu.step; self._last_lm = None
        def step(delay=False):
            p = cpu.pc; self.pcs.add(p); self.n += 1
            if p in LANDMARKS and self._last_lm != p:          # landmark = ENTRY of the function (call, jump or fall-through)
                self.landmarks.append((len(self.landmarks), cpu.rp, p, LANDMARKS[p], self.n)); self._last_lm = p
            elif p not in LANDMARKS: self._last_lm = None
            w = (cpu.mem._rb(p) << 8) | cpu.mem._rb(p + 1)
            if not delay:
                t = None
                if (w & 0xfff0) in (0x9f10, 0x9710): t = cpu.r[w & 0xf]
                elif (w >> 12) == 0xd: t = (p + 2 + 2 * fr_emu.sx(w & 0x7ff, 11)) & 0xffffffff
                if t is not None: self.edges[(p, t)] += 1
            return orig(delay)
        cpu.step = step
    def export(self):
        return {'executed_pcs': sorted(self.pcs), 'n_executed_pcs': len(self.pcs),
                'edges': [[p, t, c] for (p, t), c in sorted(self.edges.items())], 'n_edges': len(self.edges),
                'landmarks': [{'seq': s, 'site': p, 'target': t, 'name': n, 'insn_index': k} for s, p, t, n, k in self.landmarks]}   # site = return address (rp) at entry


class BootRTOS(S.RTOSModel):
    """M19 RTOS model + recording of every object-creation packet; acre_* calls get distinct ids per class."""
    def __init__(self, h=None):
        super().__init__(h); self.packets = []; self.ids = collections.Counter(); self.calls = collections.Counter()
    def __call__(self, cpu):
        k = cpu.r[12]; self.calls[k] += 1
        if k in ACRE and k != 0x100f9a10 and k != 0x100f98e8:        # pools and flags keep the M19 model (ids matter there)
            name = ACRE[k]; self.ids[name] += 1; fid = self.ids[name]
            pk = [cpu.mem.rd(cpu.r[4] + 4 * i, 4) for i in range(8)]
            rec = {'kind': name, 'id': fid, 'pc': cpu.pc, 'caller': cpu.rp, 'packet_addr': cpu.r[4], 'packet': pk}
            if name == 'acre_tsk' and 0xc0000000 <= pk[1] < 0xc1000000:          # exinf = the C++ task object (vtable at +0x10, read after boot)
                rec['obj'] = pk[1]
            self.packets.append(rec)
            return fid
        if k == 0x100f98e8:                                              # acre_flg: record packet too
            pk = [cpu.mem.rd(cpu.r[4] + 4 * i, 4) for i in range(4)]
            r = super().__call__(cpu); self.packets.append({'kind': 'acre_flg', 'id': r, 'pc': cpu.pc, 'caller': cpu.rp, 'packet_addr': cpu.r[4], 'packet': pk}); return r
        return super().__call__(cpu)


def _hex(o):
    if isinstance(o, dict): return {str(k): _hex(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)): return [_hex(x) for x in o]
    if isinstance(o, (bytes, bytearray)): return {'bytes': len(o), 'sha256': __import__('hashlib').sha256(o).hexdigest()}
    return o


def run_more(cpu, max_insns):
    """Continue execution WITHOUT resetting rp/halt_addr (fr_emu.CPU.run does), so a long task can be run in
    budgeted chunks; returns 'halt' | 'stop' | 'limit'."""
    end = cpu.icount + max_insns
    while cpu.icount < end:
        if cpu.pc == cpu.halt_addr: return 'halt'
        if cpu.step() == 'STOP': return 'stop'
        cpu.icount += 1
    return 'limit'


def trace_crt0():
    """EXECUTED: the start-up code's BSS clear (0x100f2462) and .data copy (0x100f248c..0x100f24c8).
    Stops at the breakpoint 0x100f24c8 (stack/TBR set-up + jump into the kernel start 0x100fb28c)."""
    h = M.Harness(rtos_model=False); rec = TraceRecorder(h); cpu = h.cpu
    # poison the targets so the clear/copy is observable
    for a in range(0xc00094e8, 0xc00094e8 + 0x40, 4): h.wr(a, 4, 0xdeadbeef)
    t = time.time(); cpu.icount = 0; cpu.pc = 0x100f2462; cpu.r[15] = 0xc0020000
    st = cpu.run(0x100f2462, max_insns=6_000_000, breakpoints={0x100f24c8})
    secs = time.time() - t
    rom = cpu.mem.rom; lo, hi, ram = 0x1000ac08, 0x1000fb60, 0xc0004590
    copied = bytes(h.rd(ram + i, 1) for i in range(hi - lo)); image = rom[lo - BASE:hi - BASE]
    cleared = all(h.rd(a, 4) == 0 for a in range(0xc00094e8, 0xc00094e8 + 0x40, 4))
    host = M.Harness(rtos_model=False); L.restore_data_image(host)
    host_img = bytes(host.rd(ram + i, 1) for i in range(hi - lo))
    out = {'name': 'crt0', 'status': st, 'insns': cpu.icount, 'secs': round(secs, 1), 'stop_pc': cpu.pc,
           'data_copy_matches_rom_image': copied == image, 'data_copy_matches_m17_host_restore': copied == host_img,
           'bss_sample_cleared': cleared, 'copy_bytes': hi - lo, 'bss_bytes': 0xc00778d0 - 0xc00094e8,
           'boundaries': {'board init': 'the seven board-init calls before 0x100f2462 are NOT executed here (I/O)', 'kernel start': 'not entered (breakpoint before the jump)'},
           **rec.export()}
    return out


def trace_boot(limit_chunks=12, chunk=2_000_000, prewrite=None, name='boot'):
    """EXECUTED: kernel init hook (40 init routines) then the static boot task, until it spins (a chunk adds
    almost no new PCs) or the chunk budget is exhausted.  Records services, RTOS objects, landmark order."""
    h = M.Harness(); rtos = BootRTOS(h); h.cpu.stub_int = rtos; lcd = L.LCD(h); L.restore_data_image(h)
    h.cpu.stubs.pop(M.DISPLAY_NOTIFY, None)            # the firmware's notify path runs genuinely (M16)
    for a, v in (prewrite or {}).items(): h.wr(a, 4, v)  # RECONSTRUCTED hardware state (listed in boundaries)
    rec = TraceRecorder(h); cpu = h.cpu
    services = []; probe = {REG_REGISTER_IMPL: 'register'}
    orig = cpu.step
    WRAPPERS = (0x101f3daa, 0x101f3eaa)                 # register_service(obj, id) -> 0x101f3f40(reg, id, obj)
    def st(delay=False):
        if cpu.pc in WRAPPERS: services.append({'id': cpu.r[5], 'obj': cpu.r[4], 'caller': cpu.rp, 'insn_index': rec.n, 'via': cpu.pc})
        elif cpu.pc == REG_REGISTER_IMPL and not (0x101f3daa <= cpu.rp < 0x101f3f40):   # direct use of the implementation
            services.append({'id': cpu.r[5], 'obj': cpu.r[6], 'caller': cpu.rp, 'insn_index': rec.n, 'via': cpu.pc})
        return orig(delay)
    cpu.step = st
    t0 = time.time()
    s1, n1, _ = h.call(INIT_HOOK, max_insns=20_000_000)
    phase1 = {'status': s1, 'insns': n1, 'stop_pc': cpu.pc, 'services': len(services), 'objreg_pushes': sum(1 for (p, t), c in rec.edges.items() if t == 0x106f0b6a for _ in range(c)),
              'secs': round(time.time() - t0, 1), 'packets': len(rtos.packets)}
    # boot manager singleton + boot task
    s2, n2, mgr = h.call(BOOT_MGR_GETTER, max_insns=100_000)
    vt = h.rd(mgr) if mgr else None
    cpu.r[4] = 0; cpu.r[15] = M.STACK; cpu.icount = 0; cpu.pc = BOOT_TASK; cpu.rp = 0xDEAD0000; cpu.halt_addr = cpu.rp
    status = None; chunks = []; pcs_before = len(rec.pcs); t1 = time.time()
    for k in range(limit_chunks):
        cpu.icount = 0
        status = run_more(cpu, chunk)
        new = len(rec.pcs) - pcs_before; pcs_before = len(rec.pcs)
        chunks.append({'chunk': k, 'status': status, 'new_pcs': new, 'pc': cpu.pc, 'services': len(services), 'tasks': rtos.ids['acre_tsk']})
        if status != 'limit': break
        if new < 8: status = 'spin'; break
    stop = {'status': status, 'pc': cpu.pc, 'rp': cpu.rp, 'regs': [cpu.r[i] for i in range(16)], 'log_tail': cpu.log[-4:]}
    for p in rtos.packets:                                   # task objects: id @+0, vtable @+0x10 (trampoline 0x101f5944 calls slot1 = *(vt+0x14))
        if p['kind'] == 'acre_tsk' and p.get('obj'):
            vt = h.rd(p['obj'] + 0x10); p['obj_vtable_final'] = vt; p['obj_task_id'] = h.rd(p['obj'])
            p['obj_slots_final'] = [h.rd(vt + 0xc + 8 * k) for k in range(10)] if 0x10000000 <= vt < 0x10b00000 else []
            p['body'] = h.rd(vt + 0x14) if 0x10000000 <= vt < 0x10b00000 else None
            p['body_adjustor'] = (lambda a: a - 0x10000 if a & 0x8000 else a)(h.rd(vt + 0x10) >> 16) if 0x10000000 <= vt < 0x10b00000 else None
    if status == 'spin':
        # the boot task polls 0x104a3672(obj): bit 0x20000 of *(*(obj+0xc)+0x24); report the chain
        r8 = cpu.r[8]; o1 = h.rd(r8 + 0x134) if r8 else 0; o2 = h.rd(o1 + 0xc) if o1 else 0
        stop['poll'] = {'object': r8, 'obj+0x134': o1, 'status_holder': o2, 'status_word': h.rd(o2 + 0x24) if o2 else None, 'wait_bit': 0x20000,
                        'note': 'INFERRED: a hardware/ISR-set ready bit; no executed code sets it (boundary)'}
    out = {'name': name, 'prewrite': {hex(a): v for a, v in (prewrite or {}).items()}, 'init_hook': phase1, 'boot_mgr': {'getter_status': s2, 'object': mgr, 'vtable': vt},
           'boot_task': {'entry': BOOT_TASK, 'chunks': chunks, 'secs': round(time.time() - t1, 1)}, 'stop': stop,
           'services': services, 'n_services': len(services), 'service_ids': sorted(set(s['id'] for s in services)),
           'rtos_packets': rtos.packets, 'rtos_counts': dict(rtos.ids), 'kernel_calls': {hex(k): v for k, v in rtos.calls.items()},
           'flags': {str(k): v for k, v in rtos.flags.items()}, 'flag_log_len': len(rtos.log), 'foreign_acks': len(rtos.foreign_acks),
           'pools': {str(k): v for k, v in rtos.pools.items()}, 'io_reads': len(lcd.io_reads), 'io_writes': len(lcd.io_writes),
           'ctrl_registers_written': len(lcd.ctrl), 'lut_entries': {hex(b): len(d) for b, d in lcd.lut.items()},
           'boundaries': {'RTOS': 'M19 int #0x40 model (flags/pools) + acre_* ids assigned by the host; tasks are created but never scheduled',
                          'I/O': 'reads 0 except 0xa2 bit1 toggle (M16); writes logged', 'allocator': '0x101f55ae bump', 'card': 'no media service object: storage init runs without a card',
                          'stop': 'the boot task ends in a poll loop on a hardware status bit (see stop.poll)'},
           **rec.export()}
    return out


def _install_global_recorder():
    """Record PCs/edges for every Harness created afterwards (LCDRuntime/ScriptRuntime build theirs internally)."""
    recs = []
    orig = M.Harness.__init__
    def init(self, *a, **k):
        orig(self, *a, **k); recs.append(TraceRecorder(self))
    M.Harness.__init__ = init
    return recs, orig


def trace_ui_devmenu():
    recs, orig = _install_global_recorder()
    try:
        t = time.time(); rt = L.LCDRuntime(mode=M.MODE_DEV)
        r_open = rt.rt.open(); ev = rt.rt.press('DOWN')
        info, px = rt.frame('devmenu_down')
    finally:
        M.Harness.__init__ = orig
    rec = recs[-1]
    return {'name': 'ui_devmenu', 'secs': round(time.time() - t, 1), 'open': {'status': r_open['status'], 'insns': r_open['insns']},
            'down': {'status': ev['status'], 'insns': ev['insns'], 'verified': R.UIRuntime.verify_transition(ev)[0] if ev['dst'] != ev['src'] else 'same-screen'},
            'frame_sha256': info['sha256'], 'frame_writes': info['firmware_writes'], 'bring_up': rt.lcd.log,
            'registered_services': rt.lcd.registered_ids(), 'boundaries': dict(L.BOUNDARIES), **rec.export()}


def trace_script_path(card_dir=None):
    card_dir = card_dir or str(Path(__file__).resolve().parent / 'virtual_card')
    recs, orig = _install_global_recorder()
    try:
        t = time.time(); sr, out = S.run_path(card_dir, S.MODE_SERVICE, True)
    finally:
        M.Harness.__init__ = orig
    rec = recs[-1]
    keep = {k: out.get(k) for k in ('frames', 'osd_register', 'draw_surface', 'card', 'flags', 'pools') if k in out}
    return {'name': 'script_path', 'secs': round(time.time() - t, 1), 'summary': keep, 'steps': sr.steps,
            'boundaries': dict(S.BOUNDARIES), **rec.export()}


def write(trace, out_dir=OUT_DIR):
    out_dir.mkdir(exist_ok=True)
    p = out_dir / f"{trace['name']}.json"
    json.dump(_hex(trace), open(p, 'w'))
    return p


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('traces', nargs='*', default=['crt0', 'boot', 'ui_devmenu', 'script_path'])
    a = ap.parse_args()
    fns = {'crt0': trace_crt0, 'boot': trace_boot, 'ui_devmenu': trace_ui_devmenu, 'script_path': trace_script_path,
           # boot_ready: RECONSTRUCTED hardware state — the status word the boot task polls (MMIO 0x67000024, bit 0x20000) reads as ready
           'boot_ready': lambda: trace_boot(prewrite={0x67000024: 0x20000}, name='boot_ready', limit_chunks=20)}
    for name in a.traces:
        t = time.time(); tr = fns[name](); p = write(tr)
        print(f"{name}: {p.name}  pcs={tr['n_executed_pcs']} edges={tr['n_edges']} ({time.time()-t:.1f}s)")
        if name.startswith('boot'): print("  init hook:", tr['init_hook'], "\n  stop:", {k: v for k, v in tr['stop'].items() if k != 'regs'}, "\n  services:", tr['n_services'], "rtos:", tr['rtos_counts'])
        if name == 'crt0': print("  ", {k: tr[k] for k in ('status', 'insns', 'data_copy_matches_rom_image', 'data_copy_matches_m17_host_restore', 'bss_sample_cleared')})
