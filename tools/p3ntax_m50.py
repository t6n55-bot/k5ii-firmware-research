"""p3ntax_m50.py — M50: (1) the power-off sequence — who signals semaphore 12 (the display manager blocks on it after a menu close and
at the auto power-off alarm), (2) the 0x46 report's semantics, (3) the return from the menu.  On top of p3ntax_m49.
Knobs: P3NTAX_M50_SWEEP_T=<t>: once task 58 waits on semaphore 12 after instruction t, inject every registered interrupt vector in turn
(the firmware's own handlers; the hardware event is RECONSTRUCTED) and record which one signals the semaphore / wakes the manager — the
sweep stops at the first vector that does; P3NTAX_M50_IO="t0:t1": log every I/O-space write (FR I/O 0x0.., device window 0x40000000..
except the display controller) inside the window."""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m49 as M49
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe

ST = {'sweep': [], 'io': [], 'sweep_done': False}
MANAGER = 58; SEM = 12

def setup_m50(ctx):
    M49.setup_m49(ctx)
    h, k = ctx['h'], ctx['k']
    io = os.environ.get('P3NTAX_M50_IO'); IO = [int(x, 0) for x in io.split(':')] if io else None
    if IO:
        owr = h.cpu.mem.wr
        def wr(a, sz, v):
            if IO[0] <= k.t <= IO[1] and ((a < 0x01000000) or (0x40000000 <= a < 0x41000000 and not (0x40040000 <= a < 0x40051000))) and len(ST['io']) < 4000:
                ST['io'].append((k.t, k.current.id if k.current else None, a, sz, v, h.cpu.pc))
            return owr(a, sz, v)
        h.cpu.mem.wr = wr
    def a_sem(cpu, h_, k_):                                   # the kernel's wai_sem stub 0x101f56a0: who waits on semaphore 12 (caller chain from rp and the stack)
        if cpu.r[4] == SEM and len(ST.setdefault('sem_waits', [])) < 40:
            sp = cpu.r[15]; words = [_safe(h_, sp + 4 * i) or 0 for i in range(24)]
            ST['sem_waits'].append((k_.t, k_.current.id if k_.current else None, cpu.rp, cpu.r[5], cpu.r[6], words))
    ACTIONS[0x101f56a0] = a_sem
    def a_sig(cpu, h_, k_):                                   # the sig_sem stub 0x101f5688
        if cpu.r[4] == SEM and len(ST.setdefault('sem_sigs', [])) < 40: ST['sem_sigs'].append((k_.t, k_.current.id if k_.current else None, cpu.rp))
    ACTIONS[0x101f5688] = a_sig
    def a_cmd(cpu, h_, k_):                                   # the power manager's sub-CPU command function 0x104929e8 (request + wait on the caller's semaphore)
        if k_.t >= 40_000_000 and len(ST.setdefault('cmd_calls', [])) < 60: ST['cmd_calls'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], cpu.r[5], cpu.r[6], cpu.r[7], cpu.rp, [_safe(h_, cpu.r[5] + i, 1) for i in range(8)] if 0xc0000000 <= cpu.r[5] < 0xc4000000 else None))
    M49.M48._chain(0x104929e8, a_cmd)
    def a_done(cpu, h_, k_):                                  # its completion 0x10492b4a (called by the link when the reply arrives)
        if k_.t >= 40_000_000 and len(ST.setdefault('cmd_done', [])) < 60: ST['cmd_done'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], cpu.r[5], cpu.r[6], cpu.r[7], cpu.rp, [_safe(h_, cpu.r[4] + i, 1) for i in range(16)] if 0xc0000000 <= cpu.r[4] < 0xc4000000 else None))
    M49.M48._chain(0x10492b4a, a_done)
    REQ_FROM = int(os.environ.get('P3NTAX_M50_REQ_FROM', '42000000'), 0)
    def a_req(cpu, h_, k_):                                   # every synchronous request 0x101f39cc after the menu is up
        if k_.t >= REQ_FROM and len(ST.setdefault('sync_reqs', [])) < 120: ST['sync_reqs'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], cpu.r[5], cpu.rp, [_safe(h_, cpu.r[5] + i, 1) for i in range(12)] if 0xc0000000 <= cpu.r[5] < 0xc4000000 else None))
    M49.M48._chain(0x101f39cc, a_req)
    def a_classify(cpu, h_, k_):                              # M28's classification site 0x105e81b4: what the firmware sees (inline markers of the settings object, the backing block's head/tail)
        so = cpu.r[4]; hold = _safe(h_, so + 4); sobj = _safe(h_, hold + 0x14) if hold else None; back = _safe(h_, sobj + 0xc) if sobj else None
        ST.setdefault('classify', []).append({'t': k_.t, 'settings': hex(sobj or 0), 'backing': hex(back or 0), 'inline': [hex(_safe(h_, sobj + 0x1c + 4 * i) or 0) for i in range(3)] if sobj else None,
                                            'backing_words': [hex(_safe(h_, back + 8 + 4 * i) or 0) for i in range(3)] if back else None, 'master_head': hex(_safe(h_, 0xc005a790) or 0), 'master_tail': hex(_safe(h_, 0xc005a790 + 0x1990) or 0)})
    M49.M48._chain(0x105e81b4, a_classify)
    def a_valid(cpu, h_, k_):                                 # the backup block validity test 0x104880c0 (head and tail markers 0xa55a5aa5 at +0 and +0x1990)
        if len(ST.setdefault('valid_checks', [])) < 40: ST['valid_checks'].append((k_.t, k_.current.id if k_.current else None, hex(cpu.r[4]), hex(_safe(h_, cpu.r[4]) or 0), hex(_safe(h_, cpu.r[4] + 0x1990) or 0), hex(cpu.rp)))
    M49.M48._chain(0x104880c0, a_valid)
    for hp in (0x104880a6, 0x104880b2, 0x104880d2, 0x104880e6, 0x104880fe, 0x10488110, 0x10488126, 0x1048d012, 0x1048d2fc):   # the settings module's small helpers + the load/seal entries
        def a_helper(cpu, h_, k_, hp=hp):
            if len(ST.setdefault('helpers', [])) < 120: ST['helpers'].append((k_.t, k_.current.id if k_.current else None, hex(hp), hex(cpu.r[4]), hex(cpu.r[5]), hex(cpu.rp)))
        M49.M48._chain(hp, a_helper)
    img = os.environ.get('P3NTAX_SETTINGS_IMAGE')             # M51 power-cycle experiment: a settings master block (0x1994 bytes dumped at the end of a power-off run) retained across the reset
    if img:
        data = open(img, 'rb').read()
        prev_pb = getattr(h, 'pre_boot', None)
        def pre_boot(hh, host):
            if prev_pb is not None: prev_pb(hh, host)
            n = int(os.environ.get('P3NTAX_SETTINGS_IMAGE_LEN', '0x19b4'), 0)        # default: the object header + the 0x1994-byte block only (a 16 KB restore clobbered live objects: boot FAULT in _m51pc3)
            M49.ST['host_writing'] = True
            for i, b in enumerate(data[:n]): hh.wr(0xc005a770 + i, 1, b)
            M49.ST['host_writing'] = False
            host('settings master block retained', 'RECONSTRUCTED memory state (the backup area at 0xc005a790 — the 0x1994-byte block or the 16 KB region — restored after crt0 and before the boot task: battery-backed RAM retention hypothesis)', f'{img} ({len(data)} bytes, marker {data[:4].hex()})')
        h.pre_boot = pre_boot
    sw = os.environ.get('P3NTAX_M50_SWEEP_T')
    if sw:
        T0 = int(sw, 0)
        def waiting_on_sem(kern):
            t = kern.tasks.get(MANAGER); w = t.wait if t is not None else None
            return bool(t is not None and t.state == 'WAITING' and w and w.get('kind') == 'twai_sem' and w.get('sid') == SEM)
        def pred(kern): return (not ST['sweep_done']) and kern.t >= T0 and waiting_on_sem(kern)
        def action(kern, hh):
            ST['sweep_done'] = True
            vectors = [v for v in range(64) if (_safe(hh, 0xc000a0ec + 4 * v) or 0) not in (0, None)]
            ctx['say'](f'm50: semaphore-{SEM} sweep over {len(vectors)} registered vectors at t={kern.t}', {'vectors': vectors})
            for v in vectors:
                n_sig0 = sum(1 for x in kern.trace if x['ev'] == 'sig_sem' and x.get('sid') == SEM)
                wr0 = dict(getattr(hh.lcd, 'io_writes', {}) or {})
                try: st, hobj, used = kern.inject_irq(v, reason=f'M50 sweep: vector {v} fired by the host while the display manager waits on semaphore {SEM} (hardware event RECONSTRUCTED; handler code original)')
                except Exception as e: ST['sweep'].append({'vector': v, 'error': repr(e)[:120]}); continue
                r = kern.run(400_000, stop_when=(lambda kk: False))
                n_sig = sum(1 for x in kern.trace if x['ev'] == 'sig_sem' and x.get('sid') == SEM)
                woken = [x.get('tid') for x in kern.trace[-400:] if x['ev'] == 'wake' and x.get('tid') is not None]
                writes = sorted(set(hex(a) for (a, pc), c in (getattr(hh.lcd, 'io_writes', {}) or {}).items() if c > wr0.get((a, pc), 0)))[:10]
                rec = {'vector': v, 'status': st, 'handler': hex(hobj or 0), 'insns': used, 'run': r, 'sem_signalled': n_sig - n_sig0, 'woken': sorted(set(woken)), 'manager_still_waiting': waiting_on_sem(kern), 'io_writes': writes}
                ST['sweep'].append(rec)
                if rec['sem_signalled'] or not rec['manager_still_waiting']:
                    ctx['say'](f'm50: vector {v} released the display manager', rec); break
        h.boundary_actions = (getattr(h, 'boundary_actions', None) or []) + [{'label': f'semaphore-{SEM} interrupt sweep', 'pred': pred, 'action': action, 'done': False}]

def phase_m50(ctx, budget=20_000_000):
    if callable(ctx.get('host')) and os.environ.get('P3NTAX_M50_SWEEP_T'): ctx['host']('semaphore-12 interrupt sweep', 'RECONSTRUCTED hardware events (each registered vector fired once by the host while the display manager waits on semaphore 12; handlers are original code); stops at the first vector that releases it', os.environ.get('P3NTAX_M50_SWEEP_T'))
    res = M49.phase_m49(ctx, budget)
    m = {'label': 'M50: semaphore 12, I/O writes, 0x46 semantics'}
    try:
        m['sweep'] = ST['sweep']; m['sweep_done'] = ST['sweep_done']
        m['classify'] = ST.get('classify', []); m['valid_checks'] = ST.get('valid_checks', []); m['helpers'] = ST.get('helpers', [])
        m['cmd_calls'] = [(t, task, hex(r4), hex(r5), hex(r6), hex(r7), hex(rp), by) for t, task, r4, r5, r6, r7, rp, by in ST.get('cmd_calls', [])]; m['cmd_done'] = [(t, task, hex(r4), hex(r5), hex(r6), hex(r7), hex(rp), by) for t, task, r4, r5, r6, r7, rp, by in ST.get('cmd_done', [])]; m['sync_reqs'] = [(t, task, hex(r4), hex(r5), hex(rp), by) for t, task, r4, r5, rp, by in ST.get('sync_reqs', [])]
        m['sem_waits'] = [(t, task, hex(rp), r5, r6, [hex(w) for w in words]) for t, task, rp, r5, r6, words in ST.get('sem_waits', [])]; m['sem_sigs'] = [(t, task, hex(rp)) for t, task, rp in ST.get('sem_sigs', [])]
        m['io_writes'] = [(t, task, hex(a), sz, v, hex(pc)) for t, task, a, sz, v, pc in ST['io']]; m['io_n'] = len(ST['io'])
        k = ctx['k']; t58 = k.tasks.get(MANAGER); m['manager_end'] = (t58.state, t58.wait) if t58 else None
        import pathlib
        hh = ctx['h']; blk = bytes((_safe(hh, 0xc005a770 + i, 1) or 0) for i in range(0x4000)); (pathlib.Path(__file__).resolve().parent / 'm21_traces' / f"m50_master{os.environ.get('P3NTAX_TAG', '_m50')}.bin").write_bytes(blk)
        m['master_header'] = [hex(int.from_bytes(blk[i:i + 4], 'big')) for i in range(0, 0x80, 4)]; m['master_nonzero'] = sum(1 for b in blk if b)
        m['sem_census_end'] = [(t.id, t.wait.get('sid'), hex(t.wait.get('rp', 0)), [hex(x) for x in (t.wait.get('stack') or [])][:4]) for t in k.tasks.values() if t.state == 'WAITING' and t.wait and t.wait.get('kind') == 'twai_sem']
    except Exception as e:
        m['report_error'] = repr(e)
    res['m50'] = m
    return res

def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_BLIT_CAP', '20000'), ('P3NTAX_CARD_DIR', 'virtual_card_clean')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m50')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m50(ctx, budget=budget)), pre_hook=setup_m50)
    m = s.get('m26', {}).get('m50', {})
    print(json.dumps(R._hx({kk: v for kk, v in m.items() if kk != 'io_writes'}), indent=1, default=str)[:30000])

if __name__ == '__main__': main()
