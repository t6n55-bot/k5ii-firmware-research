#!/usr/bin/env python3
"""p3ntax_rtos.py — M21: a deterministic multi-task RTOS model (uITRON 4.0 semantics) for fr_emu.

The ORIGINAL firmware code runs: task bodies (entered through the firmware's own trampoline 0x101f5944 exactly as
the kernel would), wrappers, modules.  This module replaces only the kernel behind the `int #0x40` gate (vector 64,
0x100f9442) — the kernel entry travels in r12 (M19/M20) — and the scheduler.  It is a MODEL (evidence class
RECONSTRUCTED for scheduling decisions and for the kernel's internal behaviour; the firmware's calls and the objects
it creates are EXECUTED).

Service-call conventions (STATIC, from the wrappers 0x101f4e50.., see K5II_RTOS_ARCHITECTURE.md §1):
  r4 = first argument, r5/r6/r7 = next, extra arguments on the stack (@r15); return value in r4: E_OK = 0, errors
  negative (E_TMOUT -50 ...).  The firmware wrappers convert E_OK into a boolean 1.
Function codes/entries: p3ntax_atlas_static.UITRON_FC + the service-call table at 0x100fe0f4 (49 entries).

Strict mode (default): an unsatisfied wait SUSPENDS the task and the scheduler runs another runnable task; nothing
is acknowledged on the firmware's behalf; unknown kernel entries FAULT the calling task (no silent 0).  Permissive
mode reproduces the M19 behaviour (unsatisfied waits on flags never set by executed code return 0; unknown entries
return 0) and labels every such event 'compat' in the trace.

Trace: kernel.trace is a list of dicts {t (global instruction count), task, ev, pc, ...}; every wake-up names its
producer (task + PC of the firmware instruction that signalled) or the host ('host' / 'timeout').
"""
import os as _os
import collections, json
import fr_emu
from fr_emu import u32

# --- kernel entries (ROM addresses) --------------------------------------------------------------------------
K = dict(acre_tsk=0x100f9c28, cre_tsk=0x100f924e, sta_tsk=0x100f93b6, ext_tsk=0x100f9356, dly_tsk=0x100fa2b8, chg_pri=0x100fcba8,
         get_pri=0x100fa64c, ref_tsk=0x100fa8d4, chg_ilm=0x100fda88,
         acre_flg=0x100f98e8, cre_flg=0x100f9f8c, set_flg=0x100fad28, clr_flg=0x100f9f20, twai_flg=0x100fc2c4, ref_flg=0x100fa6d4,
         acre_sem=0x100f9b88, cre_sem=0x100fa124, sig_sem=0x100faecc, twai_sem=0x100fc40c, ref_sem=0x100fa868,
         acre_mtx=0x100f9ae8, cre_mtx=0x100fdd0c, tloc_mtx=0x100fbfe4, unl_mtx=0x100fc500, ploc_mtx=0x100fa090,
         acre_mbx=0x100f9968, cre_mbx=0x100fa000, snd_mbx=0x100fafac, trcv_mbx=0x100fc1c0, prcv_mbx=0x100fd97c, ref_mbx=0x100fa740,
         acre_mpl=0x100f9a10, pget_mpl=0x100fd83c, rel_mpl=0x100faa14,
         acre_alm=0x100f97c8, cre_alm=0x100fcee4, dis_int_v=0x100fd6c8, ena_int_v=0x100fc4f0, sta_alm_v=0x100fb138, stp_alm_v=0x100fbee0,   # _v: vendor codes -0xab/-0xac, INFERRED from the wrappers 0x101f4b78/0x101f4b9c (id, time>0) / (id)   # M29: 0x100fd6c8/0x100fc4f0 carry the stp_alm/ref_alm codes (-0x59/-0x5a) but their bodies clear/set bit 4 (PS.I) of the context state word *(0x6a0142e8)+76 and take no arguments: a lock/unlock pair bracketing the RAM-resident flash routines (INFERRED); the earlier 'ref_alm' emulation wrote 8 bytes through r5 — once onto the serial unit's data register 0x84 (M29 #1)
         acre_cyc=0x100f9840, cre_cyc=0x100fb1d4, del_cyc=0x100fbf54, ref_cyc=0x100fac94,
         set_tim=0x100faea4, get_tim=0x100fcf08)
KNAME = {v: k for k, v in K.items()}
E_OK, E_PAR, E_ID, E_CTX, E_ILUSE, E_NOMEM, E_OBJ, E_NOEXS, E_QOVR, E_RLWAI, E_TMOUT = 0, -17, -18, -25, -28, -33, -41, -42, -43, -49, -50
TMO_FEVR, TMO_POL = -1, 0
TWF_ANDW, TWF_ORW = 0, 1
TRAMPOLINE = 0x101f5944
STATES = ('DORMANT', 'READY', 'RUNNING', 'WAITING', 'SUSPENDED', 'TERMINATED', 'FAULT')


def s32(v): v &= 0xffffffff; return v - (1 << 32) if v & 0x80000000 else v


class Task:
    def __init__(self, tid, entry, exinf, pri, stk, stksz, origin, attr=0, name=None):
        self.id, self.entry, self.exinf, self.pri, self.stk, self.stksz = tid, entry, exinf, pri, stk, stksz
        self.origin, self.attr, self.name = origin, attr, name or f"task{tid}"
        self.state = 'DORMANT'; self.ctx = None; self.wait = None; self.deadline = None; self.wake_value = None
        self.insns = 0; self.slices = 0; self.fault = None; self.stacd = 0; self.wupcnt = 0
    def __repr__(self): return f"<Task {self.id} {self.name} {self.state} pri {self.pri}>"


class Kernel:
    INSNS_PER_TICK = 20_000   # RECONSTRUCTED clock: one kernel tick (1 ms nominal) per 20 000 executed instructions (FR ~50 MIPS, INFERRED)
    # M46: monotonic camera time (ms): executed instructions / INSNS_PER_TICK + the milliseconds skipped while idle; the firmware's
    # RTC set moves time_base and `now`, never this.  Key scripts in camera ms, Kernel.idle_limit and the runner's idle jumps use it.
    @property
    def mono(self):                        # M46: monotonic camera time in ms = executed instructions / INSNS_PER_TICK + skipped idle ms (unaffected by the firmware's RTC set)
        return self.t // self.INSNS_PER_TICK + self.idle_ms
    def __init__(self, h, strict=True, quantum=400_000, host_heap_fallback=False):
        self.h = h; self.cpu = h.cpu; self.strict = strict; self.quantum = quantum
        self.host_heap_fallback = host_heap_fallback and not strict
        self.tasks = {}; self.next_tid = 1
        self.flags = {}; self.sems = {}; self.mtxs = {}; self.mbxs = {}; self.pools = {}; self.alms = {}; self.cycs = {}
        self.next_id = collections.Counter()
        self.now = 0; self.t = 0              # virtual time (ticks) / global instruction count
        self.idle_ms = 0                      # M46: milliseconds the host/kernel skipped while idle (deadline jumps, scripted-key jumps); the firmware's own clock set moves time_base, not this
        self.idle_class_pri = None; self.idle_class_patience = 2; self._idle_class_runs = 0   # M26: see run()
        self.time_base = 0                    # M24: now = time_base + t // INSNS_PER_TICK (set_tim and idle jumps move the base)
        self.current = None; self.pending = None
        self.trace = []; self.compat = []; self.stats = collections.Counter(); self.unsupported = collections.Counter()
        self.set_by_firmware = set()          # flag ids set by executed code (for the permissive mode's rule)
        self.halt_base = 0xDEAD0000
        self.cpu.stub_int = self.gate
        self.set_by_pc = {}                   # flag id -> last (task, pc) that set it (producer attribution)
        self._woken = None
        self.sync_log = []                    # uncapped block/wake record (the trace caps these kinds; metrics use this list)
        self.run_alarms = True                # M24: alarm handlers run (firmware code) when their virtual time expires
        self.run_cyclics = False              # M24: cyclic handlers (opt-in; off by default so that earlier results are unchanged)

    # ---- trace ---------------------------------------------------------------------------------------------
    TRACE_CAP = {'dispatch': 20000, 'time': 5000, 'preempt': 5000, 'block': 50000, 'wake': 50000}   # per-kind caps (counts continue in stats)
    def ev(self, kind, **kw):
        d = {'t': self.t, 'task': self.current.id if self.current else None, 'ev': kind, 'pc': self.cpu.pc}
        d.update(kw); self.stats[kind] += 1
        if kind in ('block', 'wake'): self.sync_log.append(d)
        cap = self.TRACE_CAP.get(kind)
        if cap is None or self.stats[kind] <= cap: self.trace.append(d)
        elif self.stats[kind] == cap + 1: self.trace.append({'t': self.t, 'task': None, 'ev': 'trace_capped', 'kind': kind, 'note': f'further {kind} events counted in stats only'})
        return d

    # ---- objects (also usable by the host for RECONSTRUCTED set-up; origin is recorded) ----------------------
    def _alloc_id(self, kind):
        self.next_id[kind] += 1; return self.next_id[kind]
    def create_task(self, entry, exinf, pri, stk, stksz, origin, attr=0, name=None, tid=None):
        tid = tid or self._alloc_id('tsk'); t = Task(tid, entry, exinf, pri, stk, stksz, origin, attr, name)
        self.tasks[tid] = t; self.ev('create_task', tid=tid, entry=entry, exinf=exinf, pri=pri, stk=stk, stksz=stksz, origin=origin); return t
    def start_task(self, tid, stacd=0, origin='firmware'):
        t = self.tasks.get(tid)
        if t is None: return E_NOEXS
        if t.state != 'DORMANT': return E_OBJ
        top = u32(t.stk + t.stksz) if t.stk else u32(0xc0020000 - 0x4000 * tid)     # stack: the firmware's (pool 5) or a host stack (recorded)
        t.ctx = {'r': [0] * 16, 'rp': self.halt_base + tid, 'pc': t.entry, 'N': 0, 'Z': 0, 'V': 0, 'C': 0, 'ps': 0, 'md': 0}
        t.ctx['r'][4] = u32(t.exinf if t.exinf is not None else stacd); t.ctx['r'][15] = top; t.stacd = stacd
        t.state = 'READY'; self.ev('start_task', tid=tid, stacd=stacd, origin=origin, stack_top=top, host_stack=(t.stk == 0)); return E_OK

    # ---- context switch -----------------------------------------------------------------------------------------
    def _save(self, t):
        c = self.cpu
        t.ctx = {'r': list(c.r), 'rp': c.rp, 'pc': c.pc, 'N': c.N, 'Z': c.Z, 'V': c.V, 'C': c.C, 'ps': c.ps_extra, 'md': c.md}
    def _load(self, t):
        c = self.cpu; x = t.ctx
        c.r = list(x['r']); c.rp = x['rp']; c.pc = x['pc']; c.N, c.Z, c.V, c.C = x['N'], x['Z'], x['V'], x['C']; c.ps_extra = x['ps']; c.md = x['md']
        c.halt_addr = self.halt_base + t.id

    # ---- scheduler ----------------------------------------------------------------------------------------------
    def ready_tasks(self):
        return sorted((t for t in self.tasks.values() if t.state == 'READY'), key=lambda t: (t.pri, t._rq))
    def _enqueue(self, t):
        t._rq = self.t; t.state = 'READY'
    def pick(self):
        r = [t for t in self.tasks.values() if t.state == 'READY']
        return min(r, key=lambda t: (t.pri, getattr(t, '_rq', 0))) if r else None
    def run(self, max_insns=50_000_000, stop_when=None):
        """Run tasks until nothing is runnable (and no timeout pending), the budget is spent, or stop_when(kernel) is true.
        Returns the reason."""
        c = self.cpu; spent = 0
        while spent < max_insns:
            if stop_when and stop_when(self): self.current = None; return 'stop_when'
            t = self.pick()
            if t is None:
                if not self._advance_time(): self.current = None; return 'idle'          # deadlock / everything blocked without timeout
                continue
            if self.idle_class_pri is not None and t.pri >= self.idle_class_pri and all(x.pri >= self.idle_class_pri for x in self.tasks.values() if x.state == 'READY'):
                # M26: only idle-class tasks (the firmware's lowest-priority pollers, e.g. the UI pump created by the controller) are
                # runnable: run one for a quantum, then let virtual time jump to the next deadline as it would while such a task
                # spins (RECONSTRUCTED scheduling of the virtual clock; the task's own code is still executed)
                self._idle_class_runs += 1
                if self._idle_class_runs > self.idle_class_patience:
                    self._idle_class_runs = 0
                    if not self._advance_time(): self.current = None; return 'idle'
                    continue
            else: self._idle_class_runs = 0
            self._load(t); t.state = 'RUNNING'; self.current = t; t.slices += 1; self.ev('dispatch', tid=t.id, name=t.name, pri=t.pri)
            self.pending = None; n0 = c.icount; end = c.icount + self.quantum; st = None
            while c.icount < end:
                if c.pc == c.halt_addr: st = 'halt'; break
                if c.step() == 'STOP': st = 'stop'; break
                c.icount += 1
            used = c.icount - n0; t.insns += used; self.t += used; spent += used
            self._tick()
            if st is None:
                self._save(t); self._enqueue(t); self.ev('preempt', tid=t.id, reason='quantum (RECONSTRUCTED time-slice)', insns=used); continue
            if st == 'halt':                                 # body returned to the sentinel (a trampoline always ends in ext_tsk; direct bodies may return)
                t.state = 'TERMINATED'; t.ctx = None; self.ev('exit', tid=t.id, reason='returned'); continue
            # 'stop': a blocking service (pending set) or an emulator stop (unsupported instruction / reti / fault)
            if self.pending is not None:
                kind = self.pending[0]
                if kind == 'wait':
                    c.pc = u32(c.pc + 2); self._save(t); t.state = 'WAITING'; t.wait = self.pending[1]; t.deadline = self.pending[2]
                    t.insns_at_block = t.insns     # M46: instructions since this mark tell a spinner from a busy task
                    self.ev('block', tid=t.id, wait=t.wait, deadline=t.deadline)
                elif kind == 'exit':
                    t.state = 'TERMINATED'; t.ctx = None; self.ev('exit', tid=t.id, reason='ext_tsk')
                elif kind == 'switch':                     # a higher-priority task became ready at this service call
                    c.pc = u32(c.pc + 2); c.r[4] = u32(self.pending[1]); self._save(t); self._enqueue(t); t._rq = -1  # stays first in its class
                    self.ev('preempt', tid=t.id, reason='higher-priority task ready (dispatch at service call)')
                elif kind == 'fault':
                    t.state = 'FAULT'; t.fault = self.pending[1]; self._save(t); self.ev('fault', tid=t.id, reason=self.pending[1])
                self.pending = None
            else:
                t.state = 'FAULT'; t.fault = c.log[-1] if c.log else 'emulator stop'; self._save(t); self.ev('fault', tid=t.id, reason=t.fault)
            self.current = None
        self.current = None
        return 'budget'
    def _tick(self):
        """Virtual time follows executed instructions (RECONSTRUCTED clock); expired timed waits are released."""
        now = self.time_base + self.t // self.INSNS_PER_TICK
        if now <= self.now: return
        self.now = now
        for w in [t for t in self.tasks.values() if t.state == 'WAITING' and t.deadline is not None and t.deadline <= now]:
            self._wake(w, E_OK if w.wait and w.wait.get('kind') == 'dly_tsk' else E_TMOUT, producer={'kind': 'timeout', 'clock': 'instruction-driven (RECONSTRUCTED)'})
        self._fire_timers()
    def _timer_deadlines(self):
        d = []
        if self.run_alarms: d += [a['start'] for a in self.alms.values() if a.get('start') is not None]
        if self.run_cyclics: d += [c['next'] for c in self.cycs.values() if c.get('next') is not None]
        return d
    def _advance_time(self):
        waiting = [t for t in self.tasks.values() if t.state == 'WAITING' and t.deadline is not None]
        cands = [t.deadline for t in waiting] + self._timer_deadlines()
        if not cands: return False
        if getattr(self, 'hold_time', None) is not None and self.hold_time():      # M48: a modelled transfer is armed — its completion is delivered by the runner without virtual time passing
            self.time_holds = getattr(self, 'time_holds', 0) + 1; return False
        target = min(cands)
        lim = self.idle_limit() if getattr(self, 'idle_limit', None) is not None else None     # M46: the next scripted host event (a key) on the monotonic camera clock (ms)
        if lim is not None and lim - self.mono < target - self.now:                          # the fast-forward must not pass it: a 3-minute screen timeout would otherwise expire before the next scripted key (M45)
            d = max(0, lim - self.mono)
            if d: self.time_base += d; self.now += d; self.idle_ms += d
            self.ev('time', now=self.now, mono=self.mono, note='virtual time advanced to the next scripted host event, not to the earliest deadline (RECONSTRUCTED)')
            return False
        if target > self.now: d = target - self.now; self.time_base += d; self.now = target; self.idle_ms += d
        self.ev('time', now=self.now, mono=self.mono, note='virtual time advanced to the earliest deadline (RECONSTRUCTED)')
        for w in list(waiting):
            if w.deadline <= self.now: self._wake(w, E_OK if w.wait and w.wait.get('kind') == 'dly_tsk' else E_TMOUT, producer={'kind': 'timeout'})
        self._fire_timers()
        return True
    def _fire_timers(self):
        """M24: alarm/cyclic handlers whose virtual time has come run now, in handler context (firmware code; the clock is the
        RECONSTRUCTED instruction-driven one). Every wake-up they cause is attributed to producer kind 'firmware-alarm'/'firmware-cyclic'."""
        if self.run_alarms:
            for aid, a in list(self.alms.items()):
                if a.get('start') is not None and a['start'] <= self.now and a.get('hdr'):
                    a.pop('start'); self.run_handler(a['hdr'], a.get('exinf', 0), f'alarm {aid} expired on the virtual clock', kind='firmware-alarm', ev='alarm', aid=aid)
        if self.run_cyclics:
            for cid, c in list(self.cycs.items()):
                if c.get('next') is not None and c['next'] <= self.now and c.get('hdr') and c.get('cyctim'):
                    c['next'] = c['next'] + max(c['cyctim'], 1); self.run_handler(c['hdr'], c.get('exinf', 0), f'cyclic {cid} period {c["cyctim"]}', kind='firmware-cyclic', ev='cyclic', cid=cid)
    def suspend_task(self, tid, origin='host'):
        """Park a task (SUSPENDED): used by the host for the boot task spinning at a hardware poll (RECONSTRUCTED) and by sus_tsk."""
        t = self.tasks.get(tid)
        if t is None: return E_NOEXS
        if t.state == 'RUNNING': t.state = 'SUSPENDED'; self._save(t)
        elif t.state in ('READY', 'WAITING'): t.state = 'SUSPENDED'
        else: return E_OBJ
        self.ev('suspend', tid=tid, origin=origin); return E_OK
    def resume_task(self, tid, origin='host'):
        t = self.tasks.get(tid)
        if t is None or t.state != 'SUSPENDED': return E_OBJ
        self._enqueue(t); self.ev('resume', tid=tid, origin=origin); return E_OK
    def _wake(self, t, value, producer, out=None):
        t.ctx['r'][4] = u32(value)
        if out:
            for a, v in out: self.cpu.mem.wr(a, 4, v)
        w = t.wait; t.wait = None; t.deadline = None; self._enqueue(t)
        self.ev('wake', tid=t.id, value=value, was=w, producer=producer)
    def _maybe_preempt(self, woken):
        """uITRON dispatch rule: if a woken task has higher priority than the running one, dispatch now (at the service call)."""
        if self.current and woken and min(w.pri for w in woken) < self.current.pri:
            return True
        return False

    # ---- the gate ---------------------------------------------------------------------------------------------
    def gate(self, cpu):
        k = cpu.r[12]; name = KNAME.get(k); r4, r5, r6, r7 = cpu.r[4], cpu.r[5], cpu.r[6], cpu.r[7]
        fn = getattr(self, 'svc_' + name, None) if name else None
        self.stats['syscall:' + (name or hex(k))] += 1
        if fn is None:
            self.unsupported[k] += 1
            if self.strict:
                self.pending = ('fault', f'unsupported kernel entry 0x{k:08x} ({name or "unknown"})'); return fr_emu.BLOCK
            self.compat.append(('unsupported->0', k, cpu.pc)); self.ev('compat', what='unsupported kernel entry returns 0', entry=k); return 0
        rv = fn(cpu, r4, r5, r6, r7)
        if rv is fr_emu.BLOCK: return rv
        woken = getattr(self, '_woken', None); self._woken = None
        if woken and self._maybe_preempt(woken):
            self.pending = ('switch', rv); return fr_emu.BLOCK
        return rv

    def _producer(self, cpu):
        isr = getattr(self, '_isr', None)
        if isr: return {'kind': isr.get('kind', 'firmware-isr'), 'vector': isr.get('vector'), 'hardware_event': ('RECONSTRUCTED: ' if isr.get('kind', 'firmware-isr') == 'firmware-isr' else 'virtual clock: ') + isr['reason'], 'pc': cpu.pc, 'rp': cpu.rp}
        return {'kind': 'firmware', 'task': self.current.id if self.current else None, 'pc': cpu.pc, 'rp': cpu.rp}

    # ---- tasks ---------------------------------------------------------------------------------------------------
    def svc_acre_tsk(self, cpu, pk, *a):
        w = [cpu.mem.rd(pk + 4 * i, 4) for i in range(8)]
        t = self.create_task(entry=w[2], exinf=w[1], pri=(w[3] >> 16) or 16, stk=w[5] if 0x80000000 <= w[5] < 0xa0000000 or 0x6a000000 <= w[5] < 0x6b000000 or 0xc0000000 <= w[5] < 0xe0000000 else 0,
                             stksz=w[4], origin='firmware acre_tsk', attr=w[0], name=f"tsk{self.next_id['tsk']+1}@0x{w[2]:08x}")
        return t.id
    def svc_cre_tsk(self, cpu, tid, pk, *a):
        w = [cpu.mem.rd(pk + 4 * i, 4) for i in range(8)]
        self.create_task(entry=w[2], exinf=w[1], pri=(w[3] >> 16) or 16, stk=w[5], stksz=w[4], origin='firmware cre_tsk', attr=w[0], tid=tid); return E_OK
    def svc_sta_tsk(self, cpu, tid, stacd, *a):
        r = self.start_task(tid, stacd, origin='firmware sta_tsk')
        if r == E_OK: self._woken = [self.tasks[tid]]
        return r
    def svc_ext_tsk(self, cpu, *a):
        self.pending = ('exit',); return fr_emu.BLOCK
    def svc_dly_tsk(self, cpu, dlytim, *a):
        self.pending = ('wait', {'kind': 'dly_tsk', 'time': dlytim}, self.now + max(dlytim, 1)); return fr_emu.BLOCK
    def svc_chg_pri(self, cpu, tid, pri, *a):
        t = self.tasks.get(tid) if tid else self.current
        if t is None: return E_NOEXS
        if pri: t.pri = pri
        return E_OK
    def svc_get_pri(self, cpu, tid, p_pri, *a):
        t = self.tasks.get(tid) if tid else self.current
        if t is None: return E_NOEXS
        cpu.mem.wr(p_pri, 4, t.pri); return E_OK
    def svc_ref_tsk(self, cpu, tid, pk, *a):
        t = self.tasks.get(tid) if tid else self.current
        if t is None: return E_NOEXS
        cpu.mem.wr(pk, 4, {'DORMANT': 0x10, 'READY': 1, 'RUNNING': 1, 'WAITING': 4, 'SUSPENDED': 2, 'TERMINATED': 0x10, 'FAULT': 0x10}[t.state]); cpu.mem.wr(pk + 4, 4, t.pri); return E_OK
    def svc_chg_ilm(self, cpu, ilm, *a): self.ev('chg_ilm', ilm=ilm); return E_OK

    # ---- event flags ------------------------------------------------------------------------------------------------
    def _flag(self, fid): return self.flags.get(fid)
    def svc_acre_flg(self, cpu, pk, *a):
        fid = self._alloc_id('flg'); self.flags[fid] = {'ptn': cpu.mem.rd(pk + 4, 4), 'attr': cpu.mem.rd(pk, 4), 'origin': cpu.rp}; return fid
    def svc_cre_flg(self, cpu, fid, pk, *a):
        self.flags[fid] = {'ptn': cpu.mem.rd(pk + 4, 4), 'attr': cpu.mem.rd(pk, 4), 'origin': cpu.rp}; return E_OK
    def _flag_ok(self, cur, ptn, mode): return (cur & ptn) != 0 if mode & TWF_ORW else (cur & ptn) == ptn
    def svc_set_flg(self, cpu, fid, ptn, *a):
        f = self._flag(fid)
        if f is None: return E_NOEXS
        f['ptn'] |= ptn; self.set_by_firmware.add(fid); self.set_by_pc[fid] = (self.current.id if self.current else None, cpu.pc)
        self.ev('set_flg', fid=fid, ptn=ptn, now=f['ptn']); self._release_flag_waiters(fid, cpu); return E_OK
    def _release_flag_waiters(self, fid, cpu):
        f = self.flags[fid]; woken = []
        for t in sorted((t for t in self.tasks.values() if t.state == 'WAITING' and t.wait and t.wait.get('kind') == 'twai_flg' and t.wait['fid'] == fid), key=lambda t: (t.pri, t.deadline or 0)):
            w = t.wait
            if self._flag_ok(f['ptn'], w['ptn'], w['mode']):
                out = [(w['p_flgptn'], f['ptn'])] if w['p_flgptn'] else []
                self._wake(t, E_OK, producer=self._producer(cpu), out=out); woken.append(t)
                if f['attr'] & 0x4: f['ptn'] = 0     # TA_CLR: clear on release (only if the attribute says so)
        if woken: self._woken = (self._woken or []) + woken
    def svc_clr_flg(self, cpu, fid, clrptn, *a):
        f = self._flag(fid)
        if f is None: return E_NOEXS
        f['ptn'] &= clrptn; self.ev('clr_flg', fid=fid, clrptn=clrptn, now=f['ptn']); return E_OK
    def svc_twai_flg(self, cpu, fid, waiptn, mode, p_flgptn):
        tmout = s32(cpu.mem.rd(cpu.r[15], 4))                       # 5th argument on the stack (wrapper 0x101f4e50: st r0,@r15)
        f = self._flag(fid)
        if f is None: return E_NOEXS
        if waiptn == 0: return E_PAR
        if self._flag_ok(f['ptn'], waiptn, mode):
            if p_flgptn: cpu.mem.wr(p_flgptn, 4, f['ptn'])
            if f['attr'] & 0x4: f['ptn'] = 0
            self.ev('twai_flg', fid=fid, ptn=waiptn, mode=mode, result='satisfied'); return E_OK
        if tmout == TMO_POL: self.ev('twai_flg', fid=fid, ptn=waiptn, mode=mode, result='poll-timeout'); return E_TMOUT
        if not self.strict and fid not in self.set_by_firmware:
            # M19 permissive rule: a flag no executed code ever set is acknowledged on behalf of a non-executed task
            self.compat.append(('foreign-ack', fid, cpu.pc)); self.ev('compat', what='foreign-ack (RECONSTRUCTED): unsatisfied wait answered', fid=fid, ptn=waiptn)
            return E_OK
        wait = {'kind': 'twai_flg', 'fid': fid, 'ptn': waiptn, 'mode': 'OR' if mode & 1 else 'AND', 'p_flgptn': p_flgptn, 'tmout': tmout, 'current': f['ptn']}
        wait['mode'] = mode
        self.pending = ('wait', wait, None if tmout == TMO_FEVR else self.now + tmout); return fr_emu.BLOCK
    def svc_ref_flg(self, cpu, fid, pk, *a):
        f = self._flag(fid)
        if f is None: return E_NOEXS
        cpu.mem.wr(pk, 4, 0); cpu.mem.wr(pk + 4, 4, f['ptn']); return E_OK

    # ---- semaphores -------------------------------------------------------------------------------------------------
    def svc_acre_sem(self, cpu, pk, *a):
        sid = self._alloc_id('sem'); self.sems[sid] = {'count': cpu.mem.rd(pk + 4, 4), 'max': cpu.mem.rd(pk + 8, 4) or 1}; return sid
    def svc_cre_sem(self, cpu, sid, pk, *a):
        self.sems[sid] = {'count': cpu.mem.rd(pk + 4, 4), 'max': cpu.mem.rd(pk + 8, 4) or 1}; return E_OK
    def svc_sig_sem(self, cpu, sid, *a):
        s = self.sems.get(sid)
        if sid == 12: self.ev('sig_sem_12', sid=sid, rp=cpu.rp)      # M50: who signals the display manager's semaphore
        if s is None: return E_NOEXS
        waiters = sorted((t for t in self.tasks.values() if t.state == 'WAITING' and t.wait and t.wait.get('kind') == 'twai_sem' and t.wait['sid'] == sid), key=lambda t: (t.pri, t.deadline or 0))
        if waiters:
            self._wake(waiters[0], E_OK, producer=self._producer(cpu)); self._woken = (self._woken or []) + [waiters[0]]
        elif s['count'] < s['max']: s['count'] += 1
        else: return E_QOVR
        self.ev('sig_sem', sid=sid, count=s['count']); return E_OK
    def svc_twai_sem(self, cpu, sid, tmout, *a):
        s = self.sems.get(sid); tmout = s32(tmout)
        if s is None: return E_NOEXS
        if s['count'] > 0: s['count'] -= 1; return E_OK
        if tmout == TMO_POL: return E_TMOUT
        w = {'kind': 'twai_sem', 'sid': sid, 'tmout': tmout, 'rp': cpu.rp}                      # M50: the caller chain of a semaphore wait (rp + ROM words on the stack)
        try: w['stack'] = [x for x in (cpu.mem.rd(cpu.r[15] + 4 * i, 4) for i in range(32)) if 0x10000000 <= x < 0x10800000][:8]
        except Exception: pass
        self.pending = ('wait', w, None if tmout == TMO_FEVR else self.now + tmout); return fr_emu.BLOCK
    def svc_ref_sem(self, cpu, sid, pk, *a):
        s = self.sems.get(sid)
        if s is None: return E_NOEXS
        cpu.mem.wr(pk, 4, 0); cpu.mem.wr(pk + 4, 4, s['count']); return E_OK

    # ---- mutexes ------------------------------------------------------------------------------------------------------
    def svc_acre_mtx(self, cpu, pk, *a):
        mid = self._alloc_id('mtx'); self.mtxs[mid] = {'owner': None, 'depth': 0}; return mid
    def svc_cre_mtx(self, cpu, mid, pk, *a):
        self.mtxs[mid] = {'owner': None, 'depth': 0}; return E_OK
    def svc_tloc_mtx(self, cpu, mid, tmout, *a):
        m = self.mtxs.get(mid); tmout = s32(tmout); me = self.current.id if self.current else 0
        if m is None: return E_NOEXS
        if m['owner'] is None: m['owner'] = me; m['depth'] = 1; self.ev('tloc_mtx', mid=mid, result='acquired'); return E_OK
        if m['owner'] == me: m['depth'] += 1; self.ev('mutex_recursive_lock', mid=mid); return E_OK   # observed firmware pattern; uITRON would return E_ILUSE
        if tmout == TMO_POL: return E_TMOUT
        self.pending = ('wait', {'kind': 'tloc_mtx', 'mid': mid, 'owner': m['owner'], 'tmout': tmout}, None if tmout == TMO_FEVR else self.now + tmout); return fr_emu.BLOCK
    svc_ploc_mtx = svc_tloc_mtx
    def svc_unl_mtx(self, cpu, mid, *a):
        m = self.mtxs.get(mid); me = self.current.id if self.current else 0
        if m is None: return E_NOEXS
        if m['owner'] != me: return E_ILUSE
        m['depth'] -= 1
        if m['depth'] > 0: return E_OK
        waiters = sorted((t for t in self.tasks.values() if t.state == 'WAITING' and t.wait and t.wait.get('kind') == 'tloc_mtx' and t.wait['mid'] == mid), key=lambda t: (t.pri, t.deadline or 0))
        if waiters:
            m['owner'] = waiters[0].id; m['depth'] = 1; self._wake(waiters[0], E_OK, producer=self._producer(cpu)); self._woken = (self._woken or []) + [waiters[0]]
        else: m['owner'] = None
        self.ev('unl_mtx', mid=mid, handed_to=waiters[0].id if waiters else None); return E_OK

    # ---- mailboxes -------------------------------------------------------------------------------------------------------
    def svc_acre_mbx(self, cpu, pk, *a):
        bid = self._alloc_id('mbx'); self.mbxs[bid] = {'q': collections.deque(), 'attr': cpu.mem.rd(pk, 4)}; return bid
    def svc_cre_mbx(self, cpu, bid, pk, *a):
        self.mbxs[bid] = {'q': collections.deque(), 'attr': cpu.mem.rd(pk, 4)}; return E_OK
    def svc_snd_mbx(self, cpu, bid, msg, *a):
        b = self.mbxs.get(bid)
        if b is None: return E_NOEXS
        waiters = sorted((t for t in self.tasks.values() if t.state == 'WAITING' and t.wait and t.wait.get('kind') == 'trcv_mbx' and t.wait['bid'] == bid), key=lambda t: (t.pri, t.deadline or 0))
        self.ev('snd_mbx', bid=bid, msg=msg, waiting=[t.id for t in waiters])
        if waiters:
            t = waiters[0]; self._wake(t, E_OK, producer=self._producer(cpu), out=[(t.wait['ppk'], msg)]); self._woken = (self._woken or []) + [t]
        else: b['q'].append(msg)
        return E_OK
    def svc_trcv_mbx(self, cpu, bid, ppk, tmout, *a):
        b = self.mbxs.get(bid); tmout = s32(tmout)
        if b is None: return E_NOEXS
        if b['q']: cpu.mem.wr(ppk, 4, b['q'].popleft()); return E_OK
        if tmout == TMO_POL: return E_TMOUT
        self.pending = ('wait', {'kind': 'trcv_mbx', 'bid': bid, 'ppk': ppk, 'tmout': tmout}, None if tmout == TMO_FEVR else self.now + tmout); return fr_emu.BLOCK
    def svc_prcv_mbx(self, cpu, bid, ppk, *a):
        b = self.mbxs.get(bid)
        if b is None: return E_NOEXS
        if b['q']: cpu.mem.wr(ppk, 4, b['q'].popleft()); return E_OK
        return E_TMOUT
    def svc_ref_mbx(self, cpu, bid, pk, *a):
        b = self.mbxs.get(bid)
        if b is None: return E_NOEXS
        cpu.mem.wr(pk, 4, 0); cpu.mem.wr(pk + 4, 4, b['q'][0] if b['q'] else 0); return E_OK

    # ---- memory pools (variable size): first-fit free list, 16-byte alignment, validated release -------------------------
    def svc_acre_mpl(self, cpu, pk, *a):
        pid = self._alloc_id('mpl'); base = cpu.mem.rd(pk + 8, 4); size = cpu.mem.rd(pk + 4, 4)
        self.pools[pid] = {'base': base, 'size': size, 'attr': cpu.mem.rd(pk, 4), 'blksz': cpu.mem.rd(pk + 12, 4), 'free': [(base, size)], 'alloc': {}, 'peak': 0, 'fail': 0}
        self.ev('acre_mpl', pid=pid, base=base, size=size); return pid
    def svc_pget_mpl(self, cpu, pid, blksz, p_blk, *a):
        p = self.pools.get(pid)
        if p is None:
            if self.host_heap_fallback:
                a = self.h.heap[0]; self.h.heap[0] += max((blksz + 0xf) & ~0xf, 0x10); cpu.mem.wr(p_blk, 4, a)
                self.compat.append(('host-heap', pid, cpu.pc)); self.ev('compat', what='unknown pool -> host heap (RECONSTRUCTED)', pid=pid); return E_OK
            return E_ID
        n = max((blksz + 0xf) & ~0xf, 0x10)
        for i, (fa, fs) in enumerate(p['free']):
            if fs >= n:
                p['free'][i] = (fa + n, fs - n)
                if p['free'][i][1] == 0: del p['free'][i]
                p['alloc'][fa] = n; p['peak'] = max(p['peak'], sum(p['alloc'].values())); cpu.mem.wr(p_blk, 4, fa); return E_OK
        p['fail'] += 1; self.ev('pget_mpl_fail', pid=pid, size=n); return E_TMOUT if False else E_NOMEM
    def svc_rel_mpl(self, cpu, pid, blk, *a):
        p = self.pools.get(pid)
        if p is None: return E_ID
        n = p['alloc'].pop(blk, None)
        if n is None: self.ev('rel_mpl_invalid', pid=pid, blk=blk); return E_PAR
        p['free'].append((blk, n)); p['free'].sort(); merged = []
        for a, s in p['free']:
            if merged and merged[-1][0] + merged[-1][1] == a: merged[-1] = (merged[-1][0], merged[-1][1] + s)
            else: merged.append((a, s))
        p['free'] = merged; return E_OK

    # ---- time, alarms, cyclic handlers (recorded; handlers are not run — see docs) --------------------------------------------
    def svc_acre_alm(self, cpu, pk, *a):
        aid = self._alloc_id('alm'); self.alms[aid] = {'exinf': cpu.mem.rd(pk + 4, 4), 'hdr': cpu.mem.rd(pk + 8, 4)}; return aid
    def svc_cre_alm(self, cpu, aid, pk, *a):
        self.alms[aid] = {'exinf': cpu.mem.rd(pk + 4, 4), 'hdr': cpu.mem.rd(pk + 8, 4)}; return E_OK
    def svc_stp_alm(self, cpu, aid, *a): return E_OK if aid in self.alms else E_NOEXS
    def svc_sta_alm_v(self, cpu, aid, almtim, *a):
        if aid not in self.alms: return E_NOEXS
        if aid == 22 and _os.environ.get('P3NTAX_AUTO_OFF_OFF'):      # M47 pass: Auto Power Off = Off modelled where the firmware arms alarm 22 (the M35 setting-byte hook never ran in the camera-time runs)
            self.auto_off_skipped = getattr(self, 'auto_off_skipped', 0) + 1; self.alms[aid].pop('start', None)
            self.ev('sta_alm', aid=aid, almtim=almtim, rp=cpu.rp, note='not armed: P3NTAX_AUTO_OFF_OFF (RECONSTRUCTED camera setting Auto Power Off = Off)'); return E_OK
        self.alms[aid]['start'] = self.now + almtim; self.ev('sta_alm', aid=aid, almtim=almtim, rp=cpu.rp, note='INFERRED vendor code -0xab' + ('' if self.run_alarms else '; alarm handlers are not run (boundary)')); return E_OK
    def svc_stp_alm_v(self, cpu, aid, *a):
        if aid not in self.alms: return E_NOEXS
        self.alms[aid].pop('start', None); self.ev('stp_alm', aid=aid, note='INFERRED vendor code -0xac'); return E_OK
    def host_set_flg(self, fid, ptn, origin):
        """Host-side flag signal (RECONSTRUCTED; recorded as such and as the producer of any wake-up)."""
        f = self.flags.get(fid)
        if f is None: return E_NOEXS
        f['ptn'] |= ptn; self.ev('host_set_flg', fid=fid, ptn=ptn, now=f['ptn'], origin=origin)
        woken = []
        for t in sorted((t for t in self.tasks.values() if t.state == 'WAITING' and t.wait and t.wait.get('kind') == 'twai_flg' and t.wait['fid'] == fid), key=lambda t: (t.pri, t.deadline or 0)):
            w = t.wait
            if self._flag_ok(f['ptn'], w['ptn'], w['mode']):
                self._wake(t, E_OK, producer={'kind': 'host', 'origin': origin}, out=[(w['p_flgptn'], f['ptn'])] if w['p_flgptn'] else []); woken.append(t)
        return woken
    def svc_dis_int_v(self, cpu, *a):
        """the lock half of the pair (body: clear bit 4 of the context state word); modelled as a no-op with an event — the
        model schedules one task at a time and injects host interrupts only at scheduling points, so the bracketed code
        (RAM-resident flash routines) is already atomic apart from the time slice; a full lock model stalled the boot (M29)"""
        self.ev('int_lock'); return E_OK
    def svc_ena_int_v(self, cpu, *a):
        self.ev('int_unlock'); return E_OK
    def svc_ref_alm(self, cpu, aid, pk, *a):
        if aid not in self.alms: return E_NOEXS
        cpu.mem.wr(pk, 4, 0); cpu.mem.wr(pk + 4, 4, 0); return E_OK
    def svc_acre_cyc(self, cpu, pk, *a):
        cid = self._alloc_id('cyc'); attr = cpu.mem.rd(pk, 4); cyctim = cpu.mem.rd(pk + 12, 4)
        self.cycs[cid] = {'attr': attr, 'exinf': cpu.mem.rd(pk + 4, 4), 'hdr': cpu.mem.rd(pk + 8, 4), 'cyctim': cyctim, 'cycphs': cpu.mem.rd(pk + 16, 4), 'next': (self.now + max(cpu.mem.rd(pk + 16, 4) or cyctim, 1)) if attr & 0x2 else None}; return cid
    def svc_cre_cyc(self, cpu, cid, pk, *a):
        attr = cpu.mem.rd(pk, 4); cyctim = cpu.mem.rd(pk + 12, 4)
        self.cycs[cid] = {'attr': attr, 'exinf': cpu.mem.rd(pk + 4, 4), 'hdr': cpu.mem.rd(pk + 8, 4), 'cyctim': cyctim, 'cycphs': cpu.mem.rd(pk + 16, 4), 'next': (self.now + max(cpu.mem.rd(pk + 16, 4) or cyctim, 1)) if attr & 0x2 else None}; return E_OK
    def svc_del_cyc(self, cpu, cid, *a): return E_OK if self.cycs.pop(cid, None) is not None else E_NOEXS
    def svc_ref_cyc(self, cpu, cid, pk, *a):
        if cid not in self.cycs: return E_NOEXS
        cpu.mem.wr(pk, 4, 0); cpu.mem.wr(pk + 4, 4, 0); return E_OK
    def svc_set_tim(self, cpu, pk, *a):
        v = cpu.mem.rd(pk + 4, 4); self.time_base += v - self.now; self.now = v; self.ev('set_tim', now=v); return E_OK
    def svc_get_tim(self, cpu, pk, *a): cpu.mem.wr(pk, 4, 0); cpu.mem.wr(pk + 4, 4, self.now); return E_OK

    # ---- interrupt injection (hardware-event MODEL; the handler code is the firmware's) ----------------------------------------------
    IRQ_DISPATCH = 0x101f46ca      # firmware IRQ runtime: handler object = table[0xc000a0ec + 4*vector]; calls its slot 1
    def run_handler(self, pc, r4, reason, kind='firmware-isr', max_insns=2_000_000, stack=0xc001f000, ev='irq', **evkw):
        """Run firmware code at `pc` (r4 = argument) in a handler context: no current task, a private stack, return to a sentinel.
        Used for interrupt dispatch (kind 'firmware-isr', the EVENT is RECONSTRUCTED) and for alarm/cyclic handlers (kinds
        'firmware-alarm'/'firmware-cyclic', the TIME is the RECONSTRUCTED virtual clock). Whatever the handler does — including
        any set_flg/sig_sem that wakes a task — is original code and is attributed to that producer kind."""
        c = self.cpu; saved = {'r': list(c.r), 'rp': c.rp, 'pc': c.pc, 'N': c.N, 'Z': c.Z, 'V': c.V, 'C': c.C, 'ps': c.ps_extra, 'md': c.md, 'halt': c.halt_addr, 'cur': self.current, 'pending': self.pending}
        self.current = None; self._isr = {'vector': evkw.get('vector'), 'reason': reason, 'kind': kind}; self.pending = None
        c.r = [0] * 16; c.r[4] = u32(r4); c.r[15] = stack; c.pc = pc; c.rp = 0xDEADBEE0; c.halt_addr = 0xDEADBEE0; c.icount = 0
        st = None; n0 = c.icount
        while c.icount < max_insns:
            if c.pc == c.halt_addr: st = 'halt'; break
            if c.step() == 'STOP': st = 'stop'; break
            c.icount += 1
        used = c.icount - n0; self.t += used
        woken = getattr(self, '_woken', None); self._woken = None
        self.ev(ev, handler=pc, status=st or 'limit', insns=used, reason=reason, pending=self.pending, woken=[w.id for w in woken] if woken else [], **evkw)
        self.pending = saved['pending']; self._isr = None
        c.r = saved['r']; c.rp = saved['rp']; c.pc = saved['pc']; c.N, c.Z, c.V, c.C = saved['N'], saved['Z'], saved['V'], saved['C']; c.ps_extra = saved['ps']; c.md = saved['md']; c.halt_addr = saved['halt']; self.current = saved['cur']
        return st, used
    def inject_irq(self, vector, reason, max_insns=2_000_000, stack=0xc001f000):
        """Run the firmware's interrupt dispatch 0x101f46ca(vector) in an interrupt context (no task; private stack).
        The hardware EVENT is RECONSTRUCTED (named in `reason`); everything the handler does — including any set_flg
        that wakes a task — is original code and is attributed to producer kind 'firmware-isr'."""
        handler = self.cpu.mem.rd(0xc000a0ec + 4 * vector, 4)
        st, used = self.run_handler(self.IRQ_DISPATCH, vector, reason, kind='firmware-isr', max_insns=max_insns, stack=stack, ev='irq', vector=vector)
        self.trace[-1]['handler'] = handler if self.trace and self.trace[-1].get('ev') == 'irq' else self.trace[-1].get('handler')
        return st, handler, used

    # ---- reports -----------------------------------------------------------------------------------------------------------------
    def task_table(self):
        return [{'id': t.id, 'name': t.name, 'state': t.state, 'pri': t.pri, 'entry': t.entry, 'exinf': t.exinf, 'stack': t.stk, 'stksz': t.stksz,
                 'origin': t.origin, 'insns': t.insns, 'slices': t.slices, 'wait': t.wait, 'deadline': t.deadline, 'fault': t.fault} for t in self.tasks.values()]
    def summary(self):
        return {'tasks': self.task_table(), 'flags': {k: v['ptn'] for k, v in self.flags.items()}, 'sems': {k: v['count'] for k, v in self.sems.items()},
                'mtxs': {k: v['owner'] for k, v in self.mtxs.items()}, 'mbx_queued': {k: len(v['q']) for k, v in self.mbxs.items()},
                'pools': {k: {'base': v['base'], 'size': v['size'], 'allocated': sum(v['alloc'].values()), 'blocks': len(v['alloc']), 'peak': v['peak'], 'fail': v['fail']} for k, v in self.pools.items()},
                'now': self.now, 'insns': self.t, 'events': dict(self.stats), 'compat': len(self.compat), 'unsupported': {hex(k): v for k, v in self.unsupported.items()}, 'strict': self.strict}
    def dump(self, path):
        def hx(o):
            if isinstance(o, dict): return {str(k): hx(v) for k, v in o.items()}
            if isinstance(o, (list, tuple, set)): return [hx(x) for x in o]
            return o
        json.dump({'summary': hx(self.summary()), 'trace': hx(self.trace), 'sync_log': hx(self.sync_log)}, open(path, 'w'))
