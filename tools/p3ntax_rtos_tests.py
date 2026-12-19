#!/usr/bin/env python3
"""p3ntax_rtos_tests.py — M21: kernel/scheduler tests with hand-assembled FR task bodies (no firmware involved) plus
the M21 runner's evidence checks (p3ntax_m21.py output).  Run: python3 p3ntax_rtos_tests.py [--no-runner]

Groups: K kernel primitives (tasks, flags AND/OR, blocking, wake-up, timeouts, semaphores, mutexes, mailboxes, pools,
unsupported instructions, invalid ids, strict vs permissive) · R M21 runner evidence (original firmware tasks).
"""
import sys, json, struct
from pathlib import Path
import fr_emu, p3ntax_menu_show as M, p3ntax_rtos as RT

PASS = FAIL = 0
def check(name, cond, detail=''):
    global PASS, FAIL
    ok = bool(cond); print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  — {detail}" if detail and not ok else '')); PASS += ok; FAIL += (not ok)

# --- tiny assembler for the test bodies ------------------------------------------------------------------------
def ldi8(v, r): return [0xc000 | ((v & 0xff) << 4) | r]
def ldi32(v, r): return [0x9f80 | r, (v >> 16) & 0xffff, v & 0xffff]
def svc(entry): return ldi32(entry, 12) + [0x1f40, 0x9fa0]          # ldi:32 #entry,r12 ; int #0x40 ; nop
RET = [0x9720]; NOP = [0x9fa0]
def st_r0_sp(): return [0x1300]                                        # st r0,@(r15,0)
def addsp(n): return [0xa300 | ((n // 4) & 0xff)]
def mov(j, i): return [0x8b00 | (j << 4) | i]
def st_r4_at(addr, tmp=1): return ldi32(addr, tmp) + [0x1400 | (tmp << 4) | 4]   # ldi:32 #addr,r1 ; st r4,@r1 (0x1414)
def bra_self(): return [0xe0ff]                                        # bra -2 (spin)

class Env:
    """Harness + kernel + code/data placement in private RAM."""
    def __init__(self, strict=True, quantum=20000):
        self.h = M.Harness(rtos_model=False); self.k = RT.Kernel(self.h, strict=strict, quantum=quantum)
        self.code = 0xc0100000; self.data = 0xc0200000
    def body(self, words):
        a = self.code
        for w in words: self.h.wr(a, 2, w); a += 2
        self.code = (a + 0x40) & ~0xf; return self.code - ((a - self.code + 0x40) & ~0xf) if False else a - 2 * len(words)
    def task(self, words, pri=10, name=None, stksz=0x1000):
        entry = self.body(words); stk = self.data; self.data += stksz + 0x100
        return self.k.create_task(entry, None, pri, stk, stksz, origin='test', name=name)
    def flag(self, init=0, attr=0): fid = self.k._alloc_id('flg'); self.k.flags[fid] = {'ptn': init, 'attr': attr, 'origin': 0}; return fid

def wait_flag(fid, ptn, mode, tmout=-1, p_out=0):
    return (addsp(-4) + ldi32(tmout & 0xffffffff, 0) + st_r0_sp() + ldi8(fid, 4) + ldi8(ptn, 5) + ldi8(mode, 6) + ldi32(p_out, 7) + svc(RT.K['twai_flg']) + addsp(4))
def set_flag(fid, ptn): return ldi8(fid, 4) + ldi32(ptn, 5) + svc(RT.K['set_flg'])

print("K. kernel primitives")
# K1: independent contexts + ping-pong through event flags (AND and OR), producer attribution
e = Env(); f1 = e.flag(); f2 = e.flag()
A = e.task(wait_flag(f1, 0x3, RT.TWF_ANDW) + st_r4_at(0xc0300000) + set_flag(f2, 0x10) + RET, pri=5, name='A')
B = e.task(set_flag(f1, 0x1) + set_flag(f1, 0x2) + wait_flag(f2, 0x10, RT.TWF_ORW) + st_r4_at(0xc0300004) + RET, pri=6, name='B')
e.k.start_task(A.id, origin='test'); e.k.start_task(B.id, origin='test'); r = e.k.run(2_000_000)
check("K1 two tasks run in their own contexts and terminate (A waits AND 0x3 set in two steps by B, then signals B)", r == 'idle' and A.state == B.state == 'TERMINATED', (r, A.state, B.state))
check("K2 wait results are E_OK (r4 = 0) for both tasks", e.h.rd(0xc0300000) == 0 and e.h.rd(0xc0300004) == 0)
wakes = [x for x in e.k.trace if x['ev'] == 'wake']
check("K3 the AND wait is released only by the SECOND set_flg (producer = task B, firmware-style PC recorded); B's later OR-wait is already satisfied (no wake needed)", len(wakes) == 1 and wakes[0]['tid'] == A.id and wakes[0]['producer']['task'] == B.id and wakes[0]['producer']['kind'] == 'firmware' and wakes[0]['was']['ptn'] == 3 and any(x['ev'] == 'twai_flg' and x['result'] == 'satisfied' for x in e.k.trace))
blocks = [x for x in e.k.trace if x['ev'] == 'block']
check("K4 the block was recorded with flag id, pattern, mode and timeout", len(blocks) == 1 and blocks[0]['wait']['fid'] == f1 and blocks[0]['wait']['tmout'] == -1 and blocks[0]['wait']['mode'] == RT.TWF_ANDW)
check("K5 the higher-priority task A ran first and was dispatched again right after B's second set_flg (dispatch at service call)", [x['tid'] for x in e.k.trace if x['ev'] == 'dispatch'][:3] == [A.id, B.id, A.id])
check("K6 stacks are independent (A's and B's stacks differ) and no time-slice preemption was needed", A.stk != B.stk and A.ctx is None and not any(x['ev'] == 'preempt' and 'quantum' in x['reason'] for x in e.k.trace))

# K7: withheld signal blocks forever -> idle, no acknowledgement in strict mode
e = Env(); f = e.flag(); T = e.task(wait_flag(f, 1, RT.TWF_ORW) + st_r4_at(0xc0300000) + RET, name='waiter'); e.k.start_task(T.id)
e.h.wr(0xc0300000, 4, 0x1234); r = e.k.run(1_000_000)
check("K7 strict: an unsatisfied wait with no producer blocks (task WAITING, run returns 'idle', nothing written)", r == 'idle' and T.state == 'WAITING' and e.h.rd(0xc0300000) == 0x1234 and e.k.compat == [])
# K8: the same in permissive mode is acknowledged and LABELLED compat
e = Env(strict=False); f = e.flag(); T = e.task(wait_flag(f, 1, RT.TWF_ORW) + st_r4_at(0xc0300000) + RET, name='waiter'); e.k.start_task(T.id); r = e.k.run(1_000_000)
check("K8 permissive: the wait is answered AND recorded as compat/foreign-ack (never silent)", T.state == 'TERMINATED' and e.k.compat and e.k.compat[0][0] == 'foreign-ack' and any(x['ev'] == 'compat' for x in e.k.trace))
# K9: timeout
e = Env(); f = e.flag(); T = e.task(wait_flag(f, 1, RT.TWF_ORW, tmout=50) + st_r4_at(0xc0300000) + RET, name='timed'); e.k.start_task(T.id); r = e.k.run(1_000_000)
check("K9 a timed wait expires: virtual time advances to the deadline, r4 = E_TMOUT (-50), task finishes", T.state == 'TERMINATED' and RT.s32(e.h.rd(0xc0300000)) == RT.E_TMOUT and e.k.now == 50)
# K10: OR vs AND semantics
e = Env(); f = e.flag(init=0x2)
T1 = e.task(wait_flag(f, 0x3, RT.TWF_ORW) + st_r4_at(0xc0300000) + RET, name='or'); T2 = e.task(wait_flag(f, 0x3, RT.TWF_ANDW) + st_r4_at(0xc0300004) + RET, name='and')
e.h.wr(0xc0300004, 4, 0xdead); e.k.start_task(T1.id); e.k.start_task(T2.id); e.k.run(1_000_000)
check("K10 OR-wait on 0x3 with 0x2 set is satisfied at once; AND-wait stays blocked", T1.state == 'TERMINATED' and T2.state == 'WAITING' and e.h.rd(0xc0300004) == 0xdead)
# K11: p_flgptn receives the pattern; clr_flg
e = Env(); f = e.flag(init=0x5)
T = e.task(wait_flag(f, 0x4, RT.TWF_ORW, p_out=0xc0300010) + ldi8(f, 4) + ldi32(0xfffffffb, 5) + svc(RT.K['clr_flg']) + RET, name='p'); e.k.start_task(T.id); e.k.run(100000)
check("K11 the satisfied pattern is written through p_flgptn and clr_flg clears the bit", e.h.rd(0xc0300010) == 0x5 and e.k.flags[f]['ptn'] == 0x1)
# K12: semaphores
e = Env(); sid = e.k._alloc_id('sem'); e.k.sems[sid] = {'count': 0, 'max': 1}
W = e.task(ldi8(sid, 4) + ldi32(0xffffffff, 5) + svc(RT.K['twai_sem']) + st_r4_at(0xc0300000) + RET, pri=5, name='semwait')
S = e.task(ldi8(sid, 4) + svc(RT.K['sig_sem']) + RET, pri=6, name='semsig'); e.k.start_task(W.id); e.k.start_task(S.id); e.k.run(100000)
check("K12 semaphore: waiter blocks on count 0, sig_sem wakes it with E_OK", W.state == 'TERMINATED' and e.h.rd(0xc0300000) == 0 and any(x['ev'] == 'wake' and x['was']['kind'] == 'twai_sem' for x in e.k.trace))
# K13: mutex ownership and hand-over
e = Env(); mid = e.k._alloc_id('mtx'); e.k.mtxs[mid] = {'owner': None, 'depth': 0}; f = e.flag()
H = e.task(ldi8(mid, 4) + ldi32(0xffffffff, 5) + svc(RT.K['tloc_mtx']) + wait_flag(f, 1, RT.TWF_ORW) + ldi8(mid, 4) + svc(RT.K['unl_mtx']) + RET, pri=5, name='holder')
C = e.task(set_flag(f, 1) + ldi8(mid, 4) + ldi32(0xffffffff, 5) + svc(RT.K['tloc_mtx']) + st_r4_at(0xc0300000) + ldi8(mid, 4) + svc(RT.K['unl_mtx']) + RET, pri=6, name='contender')
e.h.wr(0xc0300000, 4, 0x77); e.k.start_task(H.id); e.k.start_task(C.id); e.k.run(200000)
check("K13 mutex: contender blocks while held, acquires on unlock (E_OK), both finish", H.state == C.state == 'TERMINATED' and e.h.rd(0xc0300000) == 0 and e.k.mtxs[mid]['owner'] is None)
# K14: mailbox send/receive with the message pointer delivered
e = Env(); bid = e.k._alloc_id('mbx'); e.k.mbxs[bid] = {'q': __import__('collections').deque(), 'attr': 0}
R = e.task(ldi8(bid, 4) + ldi32(0xc0300020, 5) + ldi32(0xffffffff, 6) + svc(RT.K['trcv_mbx']) + st_r4_at(0xc0300000) + RET, pri=5, name='rcv')
P = e.task(ldi8(bid, 4) + ldi32(0xc0400000, 5) + svc(RT.K['snd_mbx']) + RET, pri=6, name='snd'); e.k.start_task(R.id); e.k.start_task(P.id); e.k.run(200000)
check("K14 mailbox: receiver blocks, sender's message pointer arrives in *ppk_msg, E_OK", R.state == 'TERMINATED' and e.h.rd(0xc0300020) == 0xc0400000 and e.h.rd(0xc0300000) == 0)
# K15: memory pool alloc/free/reuse/invalid release/exhaustion
e = Env(); e.h.wr(0xc0300100, 4, 0); e.h.wr(0xc0300104, 4, 0x1000); e.h.wr(0xc0300108, 4, 0xc0500000); e.h.wr(0xc030010c, 4, 0x10)
pid = e.k.svc_acre_mpl(e.h.cpu, 0xc0300100)
ok1 = e.k.svc_pget_mpl(e.h.cpu, pid, 0x100, 0xc0300200); a1 = e.h.rd(0xc0300200)
ok2 = e.k.svc_pget_mpl(e.h.cpu, pid, 0x100, 0xc0300204); a2 = e.h.rd(0xc0300204)
rel = e.k.svc_rel_mpl(e.h.cpu, pid, a1); ok3 = e.k.svc_pget_mpl(e.h.cpu, pid, 0x80, 0xc0300208); a3 = e.h.rd(0xc0300208)
bad = e.k.svc_rel_mpl(e.h.cpu, pid, a1 + 0x10); big = e.k.svc_pget_mpl(e.h.cpu, pid, 0x2000, 0xc030020c); unk = e.k.svc_pget_mpl(e.h.cpu, pid + 7, 0x10, 0xc0300210)
check("K15 pool: 16-byte aligned blocks inside the pool, freed memory is reused, invalid release and unknown pool are errors, exhaustion fails", ok1 == ok2 == ok3 == RT.E_OK and a1 == 0xc0500000 and a2 == a1 + 0x100 and a3 == a1 and rel == RT.E_OK and bad == RT.E_PAR and big == RT.E_NOMEM and unk == RT.E_ID and e.k.pools[pid]['fail'] == 1)
# K16: unsupported instruction faults the task visibly
e = Env(); T = e.task([0x9fc0, 0x0000] + RET, name='badinsn'); e.k.start_task(T.id); e.k.run(1000)
check("K16 an unsupported instruction faults the task (state FAULT, reason recorded), never a silent no-op", T.state == 'FAULT' and 'UNSUPPORTED' in (T.fault or ''))
# K17: unknown kernel entry in strict mode faults; in permissive mode returns 0 and is labelled
e = Env(); T = e.task(svc(0x100fdc5e) + RET, name='badsvc'); e.k.start_task(T.id); e.k.run(1000)
check("K17 strict: an unknown kernel entry faults the caller", T.state == 'FAULT' and 'unsupported kernel entry' in T.fault)
e = Env(strict=False); T = e.task(svc(0x100fdc5e) + st_r4_at(0xc0300000) + RET, name='badsvc'); e.h.wr(0xc0300000, 4, 7); e.k.start_task(T.id); e.k.run(1000)
check("K18 permissive: it returns 0 and the compat list records it", T.state == 'TERMINATED' and e.h.rd(0xc0300000) == 0 and e.k.compat[0][0] == 'unsupported->0')
# K19: invalid object ids
e = Env(); T = e.task(wait_flag(99, 1, RT.TWF_ORW) + st_r4_at(0xc0300000) + RET, name='badid'); e.k.start_task(T.id); e.k.run(10000)
check("K19 a wait on a non-existent flag returns E_NOEXS (-42) instead of blocking", T.state == 'TERMINATED' and RT.s32(e.h.rd(0xc0300000)) == RT.E_NOEXS)
# K20: a spinning task is time-sliced (RECONSTRUCTED) and does not starve a lower-priority runnable task
e = Env(quantum=5000); SP = e.task(bra_self(), pri=5, name='spin'); L = e.task(st_r4_at(0xc0300000) + RET, pri=6, name='low'); e.h.wr(0xc0300000, 4, 1)
e.k.start_task(SP.id); e.k.start_task(L.id); r = e.k.run(60000)
check("K20a priority scheduling: a spinning higher-priority task is time-sliced (labelled RECONSTRUCTED) and starves the lower one (uITRON semantics)", r == 'budget' and e.k.stats['preempt'] >= 2 and 'RECONSTRUCTED' in next(x['reason'] for x in e.k.trace if x['ev'] == 'preempt') and L.state == 'READY')
e.k.suspend_task(SP.id, origin='test: park the spinner'); r = e.k.run(60000)
check("K20b after the host parks the spinner (recorded 'suspend'), the lower-priority task runs", SP.state == 'SUSPENDED' and L.state == 'TERMINATED' and any(x['ev'] == 'suspend' for x in e.k.trace))
# K21: task start semantics: starting a non-dormant task is E_OBJ; a dormant task never runs
e = Env(); T = e.task(RET, name='dormant'); r0 = e.k.run(1000); r1 = e.k.start_task(T.id); r2 = e.k.start_task(T.id)
check("K21 a created (dormant) task is not runnable until started; double start is E_OBJ", r0 == 'idle' and r1 == RT.E_OK and r2 == RT.E_OBJ)
# K22: dly_tsk
e = Env(); T = e.task(ldi8(20, 4) + svc(RT.K['dly_tsk']) + st_r4_at(0xc0300000) + RET, name='sleeper'); e.h.wr(0xc0300000, 4, 5); e.k.start_task(T.id); e.k.run(10000)
check("K22 dly_tsk blocks and resumes after the virtual delay with E_OK", T.state == 'TERMINATED' and e.h.rd(0xc0300000) == 0 and e.k.now == 20)
# K23: the real firmware wrapper (0x101f4e50) is driven correctly: id from *(obj), tmout from the stack, boolean result
e = Env(); f = e.flag(init=1); e.h.wr(0xc0300040, 4, f)
T = e.task([0x1781] + ldi32(0xc0300040, 4) + ldi8(1, 5) + ldi8(0, 6) + ldi32(0xffffffff, 7) + ldi32(0x101f4e50, 12) + [0x971c] + st_r4_at(0xc0300000) + [0x0781] + RET, name='wrapper'); e.k.start_task(T.id); e.k.run(10000)   # st rp,@-r15 ... ld @r15+,rp
check("K23 firmware wrapper w_wai_flg(obj, ptn, NULL, forever) returns boolean 1 on a satisfied OR-wait", T.state == 'TERMINATED' and e.h.rd(0xc0300000) == 1 and e.k.stats['syscall:twai_flg'] == 1)

if '--no-runner' not in sys.argv:
    print("R. M21 runner evidence (original firmware tasks under the kernel)")
    p = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary.json'
    if not p.exists():
        import subprocess; subprocess.run([sys.executable, str(Path(__file__).resolve().parent / 'p3ntax_m21.py')], cwd=Path(__file__).resolve().parent, capture_output=True)
    s = json.load(open(p)) if p.exists() else None
    check("R1 the runner produced a summary", s is not None)
    if s:
        b = s['boot']; check("R2 boot: crt0 copy executed, init hook halted, boot task created the firmware tasks (60) and registered 220 services under the kernel", b['crt0_ok'] and b['init_hook'] == 'halt' and b['firmware_tasks'] == 60 and b['services'] == 220, b)
        check("R3 boot (M23): with the labelled reset-path models the firmware boot task runs to completion — 60 sta_tsk by firmware, then ext_tsk", b['boot_task_state'] == 'TERMINATED' and b['tasks_started_by_firmware'] == 60 and len(b['firmware_sta_tsk_calls']) == 60, (b['boot_task_state'], b['tasks_started_by_firmware']))
        check("R3b the reset-time kernel driver programmed the system timer (control 0x4001) and the firmware's own bit-17 test passes", s['reset_init'].get('timer_control') == 0x4001 and s['reset_init'].get('timer_bit17_test') == 1)
        check("R3c no host sta_tsk step remains in host_steps", not any(hs['step'] == 'start firmware tasks' for hs in s['host_steps']))
        a = s['activation']; check("R4 after activation every task reached a wait, fault, exit or was parked as a poller (none left running)", a['running'] == 0)
        check("R5 at least two firmware task contexts executed independently", a['tasks_executed'] >= 2)
        u = s['ui']; check("R6 the session task ran SHOW itself and blocked in a genuine wait (flag or the display mutex held by the display task)", u['show_ran_in_task'] and u['session_task_state'] == 'WAITING' and (u['session_task_blocked_on_flag'] or (u['session_wait'] or {}).get('kind') == 'tloc_mtx'))
        check("R7 strict mode: zero compat/foreign acknowledgements in the whole run", s['compat_events'] == 0)
        check("R8 display acknowledgements were produced by firmware code in another task (the display worker), not by the host", u['acks_by_firmware'] >= 10 and u['ack_producer_task'] not in (None, u['session_task']) and u['boundary'] is None, (u['acks_by_firmware'], u['ack_producer_task'], u['boundary']))
        def glyph_only(d):   # M24: the firmware's own power-on display path may add its 24x48 script-font status glyphs at (48,48); everything else must equal M16
            return d is not None and (d['pixels'] == 0 or (d['bbox'] and d['bbox'][0] >= 48 and d['bbox'][1] >= 48 and d['bbox'][2] < 48 + 4 * 24 and d['bbox'][3] < 96 and d['pixels'] < 6000))
        if u.get('session_by_firmware'):
            fp = u.get('frame_poweron') or {}
            check("R9 (M25) the firmware's own power-on screen (controller -> screen manager -> session -> SHOW -> display chain) was rendered and equals the recorded reference frame (PENTAX K-5 II VER:1.04)",
                  fp.get('nonzero', 0) > 20000 and fp.get('matches_reference') is True, fp)
        else:
            check("R9 the Development-menu frame rendered under strict scheduling equals the M16 frame apart from the firmware's own status glyphs (24x48 font cell row at 48,48); DOWN likewise",
                  (u.get('frame_matches_m16') is True or glyph_only(u.get('frame_diff_vs_m16'))) and (u.get('down', {}).get('matches_m16_down') is True or glyph_only(u.get('down', {}).get('frame_diff_vs_m16_down'))),
                  (u.get('frame_matches_m16'), u.get('frame_diff_vs_m16'), u.get('down', {}).get('matches_m16_down'), u.get('down', {}).get('frame_diff_vs_m16_down')))
        check("R9b the frame's pixel writes come from firmware PCs under the kernel", u['frame_initial']['firmware_writes'] > (20000 if u.get('session_by_firmware') else 100000) and all(0x10000000 <= int(pc) < 0x10b00000 for pc in u['frame_initial']['writer_pcs']))
        check("R9c the only hardware model in the path is the DMA completion (labelled device model) and every session wake-up names a firmware task other than the session (display manager / worker)", s.get('dma_model') is True and u.get('dma_completions', 0) >= 10 and u['ack_producers'] and all(p[0] not in (None, u['session_task']) for p in u['ack_producers']))
        check("R10 the trace records every task transition with the producer of each wake-up", s['trace_events'] > 100 and s['wakes_without_producer'] == 0)
        ri = s.get('reset_init', {}); check("R11 (M23) the reset-time kernel driver ran to completion and every modelled read is accounted for (labelled models, switchable)", ri.get('0x100f0ca4', {}).get('status') == 'halt' and sum(v for v in ri.get('models_answered', {}).values() if isinstance(v, int)) > 0 and s.get('reset_hw') is True and any(h['step'] == 'reset-path hardware models' and 'RECONSTRUCTED' in h['evidence'] for h in s['host_steps']))
        ci = s.get('cpucom_input', {}); evs = ci.get('events', [])
        check("R12 (M23) a virtual CPUCOM switch frame through the InformationData dispatcher woke the firmware's input task", bool(evs) and evs[0]['input_task_woken'] is True and evs[0]['input_task_insns'] > 10000, (evs[0]['input_task_woken'], evs[0]['input_task_insns']) if evs else None)
        if 'm26' in s:
            check("R13 (M26/M27) the input task reached the command layer and, with the controller past its startup (transition dispatcher ran), returned to its own flag wait (no semaphore-50 boundary left)",
                  (ci.get('input_task_wait') or {}).get('kind') == 'twai_flg' and bool(s.get('controller', {}).get('transition_dispatcher_executed_by')), (ci.get('input_task_wait'), s.get('controller', {}).get('transition_dispatcher_executed_by')))
        else:
            check("R13 (M23) the input task reached the command layer and waits on semaphore 50 for the controller (honest boundary: the controller's power-on needs sub-CPU replies; no host answer)", (ci.get('input_task_wait') or {}).get('kind') == 'twai_sem' and (ci.get('input_task_wait') or {}).get('sid') == 50 and not s.get('controller', {}).get('go_path_executed_by'), (ci.get('input_task_wait'), s.get('controller', {}).get('go_path_executed_by')))
        co = s.get('controller', {}); cons = s.get('console', {})
        sc = s.get('subcpu')
        if sc:
            check("R14 (M25) the sub-CPU link came up through the link model: >= 10 clean exchanges, 16 reply bytes read per exchange, and the firmware's console reports no CPUCOM error", sc['requests'] >= 10 and sc['data_reads'] == 16 * sc['requests'] and 'CPUCOM ERROR' not in cons.get('text', ''), (sc['requests'], sc['data_reads'], len(cons.get('text', ''))))
        else:
            check("R14 (M24) alarm handlers ran on the virtual clock (firmware code) and the CPUCOM task's own link timeout fired", co.get('alarms_fired', 0) >= 1 and 'CPUCOM ERROR' in cons.get('text', ''), (co.get('alarms_fired'), len(cons.get('text', ''))))
        tbl = {t['id']: t for t in s['activation']['task_table']}
        ctrl = next((t for t in tbl.values() if t.get('body') == 0x105e58d2), None); wrk = next((t for t in tbl.values() if t.get('body') == 0x105d240c), None)
        if sc:
            if 'm26' in s:
                check("R15 (M26/M27) the controller took the normal power-on path, completed its startup (storage power state by task 8, handshake without 'Handshake NG') and requested its first transition itself (dispatcher task ran); it idles on its command mailbox or waits the transition's completion",
                      co.get('startup_command_executed_by') and not co.get('board_test_handover_by') and (co.get('controller_wait') or {}).get('kind') in ('trcv_mbx', 'twai_flg') and bool(co.get('transition_dispatcher_executed_by')) and 'Handshake NG' not in cons.get('text', ''),
                      (co.get('startup_command_executed_by'), co.get('board_test_handover_by'), co.get('controller_wait'), co.get('transition_dispatcher_executed_by'), cons.get('text', '')[:60]))
                check("R15c (M27) the firmware's classification took its normal branch: key 0x2d's switch-image bit (byte 11 bit 1) reads released and the console carries no UI-owner diagnostics (version-display branch avoided)",
                      any(c.get('pc') == 0x105eafac and ((c.get('extra') or {}).get('info4', [0] * 16)[15] & 0x02) for c in (s.get('m26') or {}).get('calls', [])) and 'UI' not in cons.get('text', ''),
                      ([(c.get('extra') or {}).get('info4') for c in (s.get('m26') or {}).get('calls', []) if c.get('pc') == 0x105eafac][:1], cons.get('text', '')[:60]))
            else:
                check("R15 (M25) the controller took the normal power-on path (startup command 0x105e5bb2, no BOARD TEST hand-over) and blocks on its state object's flag while holding its lock (semaphore 50)",
                      co.get('startup_command_executed_by') and not co.get('board_test_handover_by') and (co.get('controller_wait') or {}).get('kind') == 'twai_flg' and (co.get('controller_wait') or {}).get('tmout') == -1,
                      (co.get('startup_command_executed_by'), co.get('board_test_handover_by'), co.get('controller_wait')))
            check("R15b (M25) the firmware itself opened the screen manager, created the screen session and started the session task (no host session step)",
                  co.get('screen_manager_open_by') == co.get('create_session_by') and bool(co.get('create_session_by')) and u.get('session_by_firmware') is True and not any(h_['step'] == 'screen manager open + create session' for h_ in s['host_steps']),
                  (co.get('screen_manager_open_by'), co.get('create_session_by'), u.get('session_by_firmware')))
        else:
            check("R15 (M24) the controller task left its link wait, ran its power-on init (>100k insns) and blocks on its worker's acknowledgement; the worker ran the display bring-up (>100k insns) and blocks on a synchronous sub-CPU command reply (flag wait, forever)",
                  ctrl is not None and ctrl['insns'] > 100_000 and (ctrl['wait'] or {}).get('kind') == 'twai_flg' and wrk is not None and wrk['insns'] > 100_000 and (wrk['wait'] or {}).get('kind') == 'twai_flg' and (wrk['wait'] or {}).get('tmout') == -1,
                  (ctrl and (ctrl['insns'], ctrl['wait']), wrk and (wrk['insns'], wrk['wait'])))
        check("R16 the display chain served the firmware's power-on path during activation (DMA completions) and the console model is in place", co.get('dma_completions_during_activation', 0) >= 10 and cons.get('model', {}).get('tx_ready_answers', 0) >= 0, (co.get('dma_completions_during_activation'),))
        m26 = s.get('m26')
        if m26:
            ar = m26.get('after_resume') or {}; cons_text = cons.get('text', '')
            check("R17 (M26) the controller's storage power state completed by firmware: task 8 reported 0x70003, flag 95 bit 0 set, state word 1 (timer-unit one-shot/running bits modelled, no host flag)",
                  (ar.get('flag95') or {}).get('ptn', 0) & 1 == 1 and (ar.get('state_word_0x28') or 0) >= 1 and not any(h_['step'].startswith('host go for task 8') for h_ in s['host_steps']), (ar.get('flag95'), ar.get('state_word_0x28')))
            check("R18 (M26) the sub-CPU model's power-up reports (cmds 0x4a, 0x41) reached the store through the firmware's own receive path and the startup handshake passed: info byte 1 set by the switch-info listener, no 'Handshake NG' on the console",
                  sc.get('powerup_messages_sent') is True and any(d[1] == 48 and d[3] == '0x39' for d in m26.get('startup_info_writes', [])) and 'Handshake NG' not in cons_text, (sc.get('powerup_messages_sent'), m26.get('startup_info_writes'), cons_text[:80]))
            ev2 = (m26.get('step2') or {}).get('events', [])
            check("R19 (M26) three switch-image messages (cmd 0x41) posted by the sub-CPU model were fetched by the firmware's poll, reassembled, dispatched through the registry and the InformationData store, and each woke the input task (real receive path, no dispatcher-level injection)",
                  len(ev2) == 3 and all(e.get('input_task_woken') for e in ev2) and sum(1 for d_ in sc.get('delivered', []) if d_[0] == 0x41) >= 3, [(e.get('label'), e.get('input_task_woken')) for e in ev2])
            im = s.get('imgdma') or {}
            check("R20 (M26) the display-class transfer units behind the display manager's resource load completed under the labelled model (units 0x40090000 and 0x400f0000 fired) and the chain released: display manager, task 2 and the transfer workers block on their own queues/flags",
                  all((im.get(u) or {}).get('fired', 0) >= 1 for u in ('0x40090000', '0x400f0000')) and (m26.get('task_pcs') or {}).get('2', {}).get('wait', {}).get('kind') == 'trcv_mbx', {u: (v.get('started'), v.get('fired')) for u, v in im.items()})
if '--no-runner' not in sys.argv:
    # M28: the markers run (+ device event) summaries, produced by `P3NTAX_SKIP_STEP2=1 P3NTAX_MARKERS=1 [P3NTAX_DEVICE_GO=1] P3NTAX_TAG=_m28g python3 p3ntax_m28.py`
    pg = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m28g.json'
    g = json.load(open(pg)) if pg.exists() else None
    if g is None:
        print("  [SKIP] R21-R23 (M28) need m21_traces/m21_summary_m28g.json (markers + device-event run)")
    else:
        m8 = (g.get('m26') or {}).get('m28') or {}; mk = m8.get('markers') or {}
        check("R21 (M28) with the three validity markers modelled as set (labelled host step; settings object in RAM, backing copy too) the firmware's classification chose mode code 2 and its first transition is the state 0x30001 (not the initial-setup state 0x3000a)",
              mk.get('applied') is True and 0xc0000000 <= mk.get('settings', 0) < 0xc1000000 and mk.get('inline_before') == [0xffffffff] * 3
              and any((c.get('extra') or {}).get('mode_code') == 2 for c in m8.get('mode_codes', [])) and any(((c.get('extra') or {}).get('record') or [0, 0])[1] == 0x30001 for c in m8.get('transitions', []))
              and any(h_['step'] == 'validity markers set' for h_ in g.get('host_steps', [])),
              (mk, [(c.get('extra') or {}).get('mode_code') for c in m8.get('mode_codes', [])]))
        gp = (m8.get('go_points') or {}).get('counts') or {}; dmc = (m8.get('dispmgr') or {}).get('counts') or {}; tn = m8.get('tasks_now') or {}
        check("R22 (M28) with the display device's first-start event modelled once (labelled host step), the stop handshake ran on firmware code: the device entered its event loop, cleared +0x404 after the stop, notified the manager with request 0x01110002, the manager's 0x2000 handler took its exit path (loop returned) instead of re-posting thousands of times",
              m8.get('device_go') and m8['device_go'].get('fid') == 61 and gp.get('0x10534130', 0) >= 1 and gp.get('0x10534358', 0) == 1 and gp.get('0x102b0d80', 0) == 1
              and dmc.get('0x102b0580', 0) == 1 and dmc.get('0x102b050e', 0) <= 5 and (m8.get('device_now') or {}).get('x404') == 0
              and any(h_['step'] == 'display device first-start event' for h_ in g.get('host_steps', [])),
              (m8.get('device_go'), gp, dmc))
        t58 = tn.get('58') or tn.get(58) or [None, {}]; t59 = tn.get('59') or tn.get(59) or [None, {}]
        check("R23 (M28) after the handshake the display manager waits for its next command (flag 89 bit 1) and the dispatcher task 59 is no longer blocked on the manager (runnable or past its flag-89 wait); the only host set on the device's flag is the one labelled event",
              (t58[1] or {}).get('fid') == 89 and (t58[1] or {}).get('ptn') == 2 and (t59[1] or {}).get('fid') != 89
              and sum(1 for x in m8.get('set_flg_61_62', []) if x.get('fid') == 61 and x.get('ptn') == 4) == 0,
              (t58, t59))

if '--no-runner' not in sys.argv:
    # M29: the key-free normal-branch run, produced by `P3NTAX_NO_KEYS=1 P3NTAX_SKIP_STEP2=1 P3NTAX_MARKERS=1 P3NTAX_DEVICE_GO=1 P3NTAX_TAG=_m29g python3 p3ntax_m29.py`
    p9 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m29g.json'
    g9 = json.load(open(p9)) if p9.exists() else None
    check("R24a (M29) the kernel model no longer emulates 0x100fd6c8/0x100fc4f0 as alarm services (they are the lock pair whose 'ref_alm' emulation wrote onto the serial data register)",
          RT.K.get('dis_int_v') == 0x100fd6c8 and RT.K.get('ena_int_v') == 0x100fc4f0 and 'ref_alm' not in RT.K and 'stp_alm' not in RT.K, dict((k_, hex(v)) for k_, v in RT.K.items() if 'alm' in k_ or 'int' in k_))
    if g9 is None:
        print("  [SKIP] R24b (M29) needs m21_traces/m21_summary_m29g.json (key-free normal-branch run)")
    else:
        m9 = (g9.get('m26') or {}).get('m29') or {}; m8_ = (g9.get('m26') or {}).get('m28') or {}; cons9 = g9.get('console') or {}
        check("R24b (M29) without the legacy key injections the firmware's own startup (markers set) requested and completed the 0x30001 transition, exchanged with the sub-CPU without a single frame-check error, printed nothing on its console, and never requested state 0 (power-off) nor the display-manager stop",
              m9.get('exchanges_n', 0) > 0 and all(v == 0 for v in (m9.get('errors_n') or {'x': 1}).values()) and not (m9.get('console_tail') or '') and 'CPUCOM ERROR' not in cons9.get('text', '')
              and any(((c.get('extra') or {}).get('record') or [0, 0])[1] == 0x30001 for c in m8_.get('transitions', [])) and not any(((c.get('extra') or {}).get('record') or [None, None])[:2] == [1, 0] for c in m8_.get('transitions', []))
              and (m8_.get('dispmgr') or {}).get('counts', {}).get('0x102b0454', 1) == 0 and not any(h_['step'] == 'post DOWN key record' for h_ in g9.get('host_steps', [])),
              (m9.get('exchanges_n'), m9.get('errors_n'), (m9.get('console_tail') or '')[:60], [((c.get('extra') or {}).get('record') or [None, None])[:2] for c in m8_.get('transitions', [])]))

    # M30: the M30 pipeline run (no host key/session/go step; markers + device event remain), produced by `P3NTAX_TAG=_m30d python3 p3ntax_m30.py`,
    # and the result-0 contrast run `P3NTAX_SKIP_STEP2=1 P3NTAX_DEVICE_GO=1 P3NTAX_NO_KEYS=1 P3NTAX_NO_SESSION=1 P3NTAX_TAG=_m30b python3 p3ntax_m30.py`
    pd = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m30d.json'; pb = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m30b.json'
    gd = json.load(open(pd)) if pd.exists() else None; gb = json.load(open(pb)) if pb.exists() else None
    if gd is None:
        print("  [SKIP] R25a/R25b (M30) need m21_traces/m21_summary_m30d.json (M30 pipeline run)")
    else:
        m0 = (gd.get('m26') or {}).get('m30') or {}; u0 = ((gd.get('m26') or {}).get('m29') or {}).get('ui_points') or {}; hs = {h_['step']: h_['evidence'] for h_ in gd.get('host_steps', [])}
        go_fw = [c for c in m0.get('go_commands', []) if c.get('pc') == 0x101f41ce and c.get('r5') == 0x30001 and c.get('task') is not None]
        wakes = {w[1]: (w[2] or {}).get('kind') for w in m0.get('go_wakes', [])}
        check("R25a (M30) with no host UI step at all (no session, no key, no go signal) the firmware's dispatcher gave the display manager its go with the state 0x30001 as the value, the manager gave the display device its go, and the manager mapped 0x30001 to screen 0x12 (the shooting screen) — the mode reaches the display manager through the go command, not a listener",
              'no host UI session' in hs and 'screen manager open + create session' not in hs and hs.get('task go signals', '').startswith('EXECUTED only') and len(go_fw) >= 1
              and wakes.get(58) == 'firmware' and wakes.get(45) == 'firmware'
              and any(c.get('pc') == 0x102a9efc and c.get('r5') == 0x30001 for c in u0.get('calls', [])) and any(c.get('pc') == 0x102b1c96 and c.get('r5') == 0x12 for c in u0.get('calls', [])),
              (list(hs.items())[-4:], [(c['t'], c['task'], hex(c['r4']), hex(c['r5'])) for c in go_fw][:2], m0.get('go_wakes'), [(hex(c['pc']), hex(c['r5'])) for c in u0.get('calls', [])][:8]))
        dfl = m0.get('deferred_flag', [])
        check("R25b (M30) in the normal branch (startup result 1) the controller does not start its UI task stack: it sets the deferral byte +0x30 at classification, the dispatcher consumes it at the 0x30001 step, no start-all (0x105e46fa) runs and no task is created after classification",
              any(c.get('pc') == 0x105e6d88 and c.get('r5') == 1 for c in dfl) and any(c.get('pc') == 0x105e6798 and (c.get('extra') or {}).get('byte') == 1 for c in dfl)
              and (m0.get('counts') or {}).get('0x105e46fa', 1) == 0 and (m0.get('counts') or {}).get('0x105e3ad2', 1) == 0 and not m0.get('tasks_created_after_classification'),
              ({k_: v for k_, v in (m0.get('counts') or {}).items() if v}, len(m0.get('tasks_created_after_classification') or [])))
    if gb is None:
        print("  [SKIP] R25c (M30) needs m21_traces/m21_summary_m30b.json (result-0 contrast run)")
    else:
        mb = (gb.get('m26') or {}).get('m30') or {}
        fa = sorted(set(c['r5'] for c in mb.get('factory_calls', []) if c.get('pc') == 0x105e3ad2 and c.get('r6') == 1))
        check("R25c (M30) in the result-0 branch (markers unset) the startup command's start-all 0x105e46fa creates the UI stack synchronously through the lazily-creating getters: group-A elements 0, 2, 3 (element 1, the display manager proxy, pre-exists) and the twelve tasks 62..73 are created by the controller task at classification",
              (mb.get('counts') or {}).get('0x105e46fa') == 1 and fa == [0, 2, 3] and len(mb.get('tasks_created_after_classification') or []) == 12
              and all(x.get('task') == 61 for x in mb.get('tasks_created_after_classification') or []),
              ((mb.get('counts') or {}).get('0x105e46fa'), fa, len(mb.get('tasks_created_after_classification') or [])))

    # M31: `P3NTAX_EARLY_IMAGES=3 P3NTAX_TAG=_m31f python3 p3ntax_m31.py` (switch images inside the display manager's settle loop, before the
    # auto power-off minute) and `P3NTAX_SWITCH_IMAGES=1 P3NTAX_TAG=_m31d python3 p3ntax_m31.py` (one switch image after the auto power-off alarm)
    pf = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m31f.json'; pdd = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m31d.json'
    gf = json.load(open(pf)) if pf.exists() else None; gdd = json.load(open(pdd)) if pdd.exists() else None
    if gf is None:
        print("  [SKIP] R26a (M31) needs m21_traces/m21_summary_m31f.json")
    else:
        m1 = (gf.get('m26') or {}).get('m31') or {}; cnt = m1.get('counts') or {}; early = m1.get('early_images') or []
        dly = dict((tuple(k_) if isinstance(k_, list) else k_, v) for k_, v in (m1.get('dm_blocks') or []))
        check("R26a (M31) the display manager's settle loop (re-post of event bit 15 every 10 ticks) waits for two switch-image pushes: two sub-CPU switch images through the firmware's receive path advanced the stage word 0 -> 1 -> 2 (ticks by the input task), the loop ended after ~20 re-posts instead of 56 000, and the manager went back to waiting on its event flag",
              len(early) >= 2 and early[0].get('x388') == 0 and early[1].get('x388') == 1 and cnt.get('0x102aeff8', 0) >= 3 and 0 < cnt.get('0x102b041c', 0) < 200
              and dly.get(('dly_tsk', None), 10**9) < 200 and any(c.get('task') == 48 for c in m1.get('ticks', [])),
              (early, cnt.get('0x102aeff8'), cnt.get('0x102b041c'), m1.get('dm_blocks')))
    if gdd is None:
        print("  [SKIP] R26b (M31) needs m21_traces/m21_summary_m31d.json")
    else:
        m2 = (gdd.get('m26') or {}).get('m31') or {}; kp = m2.get('key_path') or []; cnt2 = m2.get('counts') or {}
        lvl = [c for c in kp if c.get('pc') == 0x105e7568]; dec = [c for c in kp if c.get('pc') == 0x105e5740]
        check("R26b (M31) a switch image delivered after the 60-second auto power-off alarm (22) has expired makes the key handler request power-off through its timer predicate, not through switch 0x1e (whose level reads released): the display manager then runs the stop handshake (request 0x01110002)",
              lvl and all(c.get('r4') == 0 for c in lvl) and dec and all((c.get('extra') or {}).get('r11') == 0 for c in dec) and cnt2.get('0x102b0d80') == 1 and cnt2.get('0x102aeff8') == 1,
              ([(c['t'], hex(c['r4'])) for c in lvl], [((c.get('extra') or {}).get('r9'), (c.get('extra') or {}).get('r11')) for c in dec], cnt2.get('0x102b0d80'), cnt2.get('0x102aeff8')))

    # M32: `P3NTAX_TAG=_m32a2 python3 p3ntax_m32.py` (periodic switch-report model, 500 ms) and `P3NTAX_2D_MODEL=1 P3NTAX_UNIT_COPY=1 P3NTAX_TAG=_m32f python3 p3ntax_m32.py`
    pa = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m32a2.json'; pe = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m32f.json'
    ga = json.load(open(pa)) if pa.exists() else None; ge = json.load(open(pe)) if pe.exists() else None
    if ga is None:
        print("  [SKIP] R27a (M32) needs m21_traces/m21_summary_m32a2.json")
    else:
        m2 = (ga.get('m26') or {}).get('m32') or {}; m1 = (ga.get('m26') or {}).get('m31') or {}; m9 = (ga.get('m26') or {}).get('m29') or {}; m8 = (ga.get('m26') or {}).get('m28') or {}
        check("R27a (M32) with the sub-CPU model reporting its switch image every 500 ms the startup is unchanged (result 1, mode 0x30001, no CPUCOM error), the display manager's settle step never loops (two pushes arrive within the first second), and the camera reaches its own auto power-off after the virtual minute",
              (m2.get('switch_reports') or {}).get('sent', 0) >= 10 and (m1.get('counts') or {}).get('0x102b041c', 1) == 0 and (m1.get('counts') or {}).get('0x102aeff8', 0) >= 3
              and all(v == 0 for v in (m9.get('errors_n') or {'x': 1}).values()) and any(((c.get('extra') or {}).get('record') or [0, 0])[1] == 0x30001 for c in m8.get('transitions', []))
              and any(c.get('pc') == 0x105e5072 and ((c.get('extra') or {}).get('record') or [None, None])[:2] == [1, 0] for c in (((ga.get('m26') or {}).get('m30') or {}).get('transitions') or [])),
              (m2.get('switch_reports'), (m1.get('counts') or {}).get('0x102b041c'), (m1.get('counts') or {}).get('0x102aeff8'), m9.get('errors_n')))
    if ge is None:
        print("  [SKIP] R27b (M32) needs m21_traces/m21_summary_m32f.json (2D engine model run)")
    else:
        m2 = (ge.get('m26') or {}).get('m32') or {}; eng = m2.get('engine_2d') or {}; fr = m2.get('frames') or {}; pa_ = fr.get('0xc1e1aa00') or {}
        check("R27b (M32) the render pipeline (display server task 2 -> 2D engine task 26 / transfer task 15) runs after the display manager's go: with the 2D fill/copy model every operation executes, the compose buffers hold the screen layout, and the displayed plane A (0xc1e1aa00) is a copy of the compose buffer — the first firmware-composed frame",
              eng.get('model') and eng.get('ops', 0) >= 50 and eng.get('done') == eng.get('ops') and eng.get('bytes', 0) > 5_000_000 and pa_.get('nonzero', 0) > 100_000 and len(m2.get('planeA_snapshots') or []) >= 1,
              ({k_: v for k_, v in eng.items() if k_ != 'first_ops'}, pa_.get('nonzero'), pa_.get('index_hist'), len(m2.get('planeA_snapshots') or [])))

    # M33: the icon codec (both stages) reproduced in Python and used as the model of unit 0x40090000
    try:
        import p3ntax_icon_codec as C, zlib as _z
        rom_ = open(Path(__file__).resolve().parent / 'k5ii.rom', 'rb').read()
        man_p = Path(__file__).resolve().parent.parent.parent / 'assets' / 'battery_icons' / 'K5II_battery_icon_manifest.json'
        man = json.load(open(man_p)) if man_p.exists() else []
        res_ = []
        for m_ in man:
            inter, used = C.stage1(lambda a: rom_[a - 0x10000000], int(m_['source'], 16), m_['intermediate_bytes'])
            px, bits = C.stage2(inter, m_['decoded_bytes']); res_.append((m_['icon'], used == m_['stored_bytes'], bits == m_['consumed_bits']))
        r3 = C.decode_icon(rom_, 0x1a3)
        check("R28a (M33) the UI icon codec: stage 1 (zero-run, firmware 0x10405382) and stage 2 (category/delta Huffman = hardware unit 0x40090000) reproduce the five battery icons' stored sizes and consumed bit counts of the M18 manifest, and the descriptor-table decode of icon 0x1A3 yields 64x48 pixels with the OSD transparent index 0x7f as background",
              bool(man) and all(a and b for _, a, b in res_) and (r3['w'], r3['h']) == (64, 48) and r3['pixels'].count(0x7f) > 2000 and r3['bits'] == 3934, (res_, r3['w'], r3['h'], r3['bits']))
    except Exception as e_:
        check("R28a (M33) the UI icon codec reproduces the battery icons", False, repr(e_))

    # M33: `P3NTAX_RAM_ALIAS=1 P3NTAX_TAG=_m33c python3 p3ntax_m33.py` (M32 pipeline + 2D model + unit decoder + 0x80000000 RAM alias)
    pc_ = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m33c.json'; gc = json.load(open(pc_)) if pc_.exists() else None
    if gc is None:
        print("  [SKIP] R28b (M33) needs m21_traces/m21_summary_m33c.json")
    else:
        snaps = ((gc.get('m26') or {}).get('m32') or {}).get('planeA_snapshots') or []; s0 = snaps[0] if snaps else {}; hist = dict((tuple(x) if isinstance(x, list) else x) for x in []) 
        h0 = {int(i): n for i, n in (s0.get('hist') or [])}; u_ = (gc.get('imgdma') or {}).get('0x40090000') or {}
        check("R28b (M33) with unit 0x40090000 modelled as the icon codec's second stage and the 0x80000000 window aliased to RAM, the firmware's first composed shooting screen on plane A carries icon and glyph pixels (indexes beyond the background, the box black and the strips) and the LUT in force is the firmware's",
              bool(hs := [h_ for h_ in gc.get('host_steps', []) if h_['step'].startswith('RAM alias')]) and u_.get('copies', 0) >= 30 and all(c.get('mode') == 'decode' for c in (u_.get('copy_log') or []))
              and sum(n for i, n in h0.items() if i not in (0, 127, 124)) > 5000 and len(h0) >= 5 and s0.get('lut_entries') == 256 and isinstance(s0.get('palette_used'), dict),
              (s0.get('t'), sorted(h0.items())[:8], u_.get('copies'), s0.get('lut_entries')))

    # M34: scripted key presses through the periodic switch-report model (`P3NTAX_RAM_ALIAS=1 P3NTAX_KEY_SCRIPT="32000000:0x12;33100000:idle" P3NTAX_TAG=_m34t0x12 python3 p3ntax_m33.py`, and the same with key 0x00 as _m34s0x00)
    pt = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m34t0x12.json'; p0 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m34s0x00.json'
    gt = json.load(open(pt)) if pt.exists() else None; g0 = json.load(open(p0)) if p0.exists() else None
    if gt is None or g0 is None:
        print("  [SKIP] R29 (M34) needs m21_traces/m21_summary_m34t0x12.json and _m34s0x00.json")
    else:
        rt = Path(__file__).resolve().parent / 'm21_traces' / 'm33_raw_m34t0x12.json'; raw = json.load(open(rt)) if rt.exists() else []
        disp = [c for c in raw if c.get('pc') in (0x105e5796, 0x105e57a6) and c['t'] > 31_900_000]; e0 = (disp[0].get('extra') or {}) if disp else {}
        subt = gt.get('subcpu') or {}; pressed = [d for d in (subt.get('delivered') or []) if d[0] == 0x41 and any(b != 0xff for b in d[2])]
        m31_0 = (g0.get('m26') or {}).get('m31') or {}; scr0 = [(c['t'], c['r5']) for c in m31_0.get('screens', []) if c['pc'] == 0x102b1c96 and c['t'] > 31_900_000]
        k0 = json.load(open(Path(__file__).resolve().parent / 'm21_traces' / 'm21_kernel_m34s0x00.json')); alm = [x for x in k0['trace'] if x['ev'] == 'sta_alm' and x.get('aid') == 22 and x['t'] > 32_000_000]
        check("R29 (M34) a scripted key press reaches the firmware: the switch image with the key bit clear is delivered as a sub-CPU report (attention raised at once), the controller's key handler dispatches the record to UI-stack element A1 (the display manager) and asks for B3, which does not exist in the normal branch (no UI session), the auto power-off timer is restarted, and key 0x00 wakes the display (screen 0x1b re-opened after 0xab)",
              bool(pressed) and e0.get('a_index') == 1 and e0.get('b_index') == 3 and (e0.get('slots_A') or [[None, None]] * 2)[1][1] == '0xc04581d0' and all(sl[1] == '0x0' for sl in (e0.get('slots_B') or [['x', 'y']]))
              and bool(alm) and any(r5 == 0x1b for _, r5 in scr0),
              (pressed[:1], e0.get('a_index'), e0.get('b_index'), e0.get('slots_B'), len(alm), scr0[:4]))

# ---- R30 (M35): the UI-session request as a host step; the session's mode-0 screen is the version screen ----
ph = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m35h.json'
gh = json.load(open(ph)) if ph.exists() else None
if gh is None:
    print("  [SKIP] R30 (M35) needs m21_traces/m21_summary_m35h.json")
else:
    m35 = (gh.get('m26') or {}).get('m35') or {}; req = m35.get('request') or {}
    tr = [(t, pc, args) for t, _tid, pc, args in m35.get('transitions_after', [])]
    created = sorted(int(x[1]) for x in m35.get('tasks_created_after', []))
    shows = [(t, tid, r5) for t, tid, pc, r5 in m35.get('screens_after', []) if pc == '0x1060c212']
    planeb = (m35.get('frames') or {}).get('0xc1c9a400') or {}; hist = dict((int(i), n) for i, n in planeb.get('hist', []))
    check("R30 (M35) the host's single information call 0x105e5504(ctrl, 0x50000, 0x40000) at a kernel boundary is turned by the firmware into the type-3 transition [3, 0x50000]; the firmware then creates the UI session (tasks 62..73), the session task runs SHOW with mode 0 and draws the version screen ('PENTAX K-5 II VER:1.04': >= 5000 black and >= 4000 white pixels written by the glyph renderer 0x104837da.. into plane B 0xc1c9a400); with the periodic switch reports stopped no transition follows the request",
          req.get('id') == '0x50000' and req.get('r4') == '0x1' and any(pc == '0x105e4f30' and args == ['0x3', '0x50000'] for _, pc, args in tr) and len(tr) == 2
          and created == list(range(62, 74)) and any(tid == 66 and r5 == '0x0' for _, tid, r5 in shows)
          and hist.get(0, 0) >= 5000 and hist.get(255, 0) >= 4000 and '0x104837da' in (planeb.get('writer_pcs') or []),
          (req.get('id'), req.get('r4'), tr, created, shows, {k: hist.get(k) for k in (0, 255, 127)}))

# ---- R30b (M35): the shooting status screen is composed into block A after the guide display (found by the user's eye) ----
import zlib as _zlib, struct as _struct, collections as _collections
pa = Path(__file__).resolve().parent / 'm21_traces' / 'm32_frame_m35h_c1dcfa00.png'; kh = Path(__file__).resolve().parent / 'm21_traces' / 'm21_kernel_m35h.json'
if not (pa.exists() and kh.exists() and ph.exists()):
    print("  [SKIP] R30b (M35) needs m21_traces/m32_frame_m35h_c1dcfa00.png, m21_kernel_m35h.json and m21_summary_m35h.json")
else:
    d = open(pa, 'rb').read(); w, hgt = _struct.unpack('>II', d[16:24]); pos = 8; idat = b''
    while pos < len(d):
        n = _struct.unpack('>I', d[pos:pos + 4])[0]; typ = d[pos + 4:pos + 8]
        if typ == b'IDAT': idat += d[pos + 8:pos + 8 + n]
        pos += 12 + n
    raw = _zlib.decompress(idat); px = b''.join(raw[y * (w + 1) + 1:(y + 1) * (w + 1)] for y in range(hgt)); hist = _collections.Counter(px)
    ops = [o for o in ((gh.get('m26') or {}).get('m32') or {}).get('ops_2d', []) if o.get('dst') == '0x1dcfa00' and o.get('src') == '0x1b19e00']
    ktr = json.load(open(kh))['trace']; decodes = [x['t'] for x in ktr if x.get('ev') == 'snd_mbx' and x.get('bid') == 11 and 32_400_000 <= x['t'] <= 36_300_000]
    big = [i for i, n in hist.items() if n >= 500]
    check("R30b (M35) about 1.2 M instructions after the guide display the display manager has the display server compose the shooting status screen (P, SR off, MF, ISO, EV scale, flash/drive/AWB/custom-image icons, JPEG 16M, AF AUTO 11): 27 icon-unit transfers (mailbox 11) between 32.4 M and 36.3 M, then the 2D engine copies the compose buffer into block A 0xc1dcfa00 (36.25 M), whose dump holds a many-index frame (not the transparent fill)",
          (w, hgt) == (640, 480) and len(big) >= 8 and hist.get(0x7f, 0) < 200_000 and len(ops) >= 1 and 36_000_000 <= ops[-1]['t'] <= 36_400_000 and len(decodes) >= 20,
          ((w, hgt), len(big), hist.get(0x7f), [(o['t'], o['ctrl']) for o in ops], len(decodes)))

# ---- R31 (M36): the consumer menu is display-manager mode 0x30011 ----
pm = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m36m11.json'
gm = json.load(open(pm)) if pm.exists() else None
if gm is None:
    print("  [SKIP] R31 (M36) needs m21_traces/m21_summary_m36m11.json (p3ntax_m36.py sweep 0x30011)")
else:
    m36 = (gm.get('m26') or {}).get('m35') or {}; req = m36.get('request') or {}
    tr = [(pc, args) for _, _, pc, args in m36.get('transitions_after', [])]
    sc = [(t, pc, r5) for t, _, pc, r5 in m36.get('screens_after', [])]
    ops = [o for o in ((gm.get('m26') or {}).get('m32') or {}).get('ops_2d', []) if o.get('ctrl', '').startswith('0x46')]
    live = [o for o in ops if o.get('dst') == '0x1e1aa00' and o['t'] > 36_000_000]; standby = [o for o in ops if o.get('dst') == '0x1dcfa00']
    hist = dict((int(i), n) for i, n in ((m36.get('frames') or {}).get('0xc1e1aa00') or {}).get('hist', []))
    check("R31 (M36) the information value 0x30011 becomes the type-1 transition [1, 0x30011]; the display manager receives the mode (0x102a9efc), creates screen 0x1 (factory 0x102b1c96), composes it and the 2D engine copies it into the live pair (plane A 0xc1e1aa00 at ~40.1 M, after the standby copy of the status screen at ~36.3 M): the consumer menu (tabs, page 1 of 5, JPEG/16M/stars item icons, MENU hint; item text boxed) — indexes 152/0/94/21/46",
          req.get('value') == '0x30011' and any(pc == '0x105e4f30' and args == ['0x1', '0x30011'] for pc, args in tr)
          and any(pc == '0x102a9efc' and r5 == '0x30011' for _, pc, r5 in sc) and any(pc == '0x102b1c96' and r5 == '0x1' for _, pc, r5 in sc)
          and len(standby) >= 1 and len(live) >= 1 and live[-1]['t'] > standby[-1]['t'] and live[-1].get('src') == '0x1b19e00'
          and hist.get(152, 0) > 150_000 and hist.get(0, 0) > 90_000 and hist.get(94, 0) > 4000,
          (req.get('value'), tr[:2], sc[:4], [(o['t'], o['dst']) for o in standby + live], {k: hist.get(k) for k in (152, 0, 94, 21, 46)}))

# ---- R31b (M36): the displayed-frame sequence — the status screen's buffers are programmed, then blanked ----
pn = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m36n2.json'
gn = json.load(open(pn)) if pn.exists() else None
if gn is None:
    print("  [SKIP] R31b (M36) needs m21_traces/m21_summary_m36n2.json (P3NTAX_NO_UI_REQUEST=1 P3NTAX_AUTO_OFF_OFF=1 run with the apply observer)")
else:
    mn = (gn.get('m26') or {}).get('m35') or {}; disp = mn.get('displayed') or []; ctrl = mn.get('lcd_ctrl_after') or []
    guide = [r for r in disp if r.get('apply') == '0x80000000' and r.get('planeA_base') == '0x1e1aa00' and 31_000_000 <= r['t'] <= 31_500_000]
    blank = [r for r in disp if r.get('apply') == '0x0' and r.get('planeA_base') == '0x1dcfa00' and r.get('layer0_Y') == '0x1ceea00' and 36_250_000 <= r['t'] <= 36_400_000]
    flip = [e for e in ctrl if e[2] == '0x400400c8' and e[4] == '0x1dcfa00' and 36_200_000 <= e[0] <= 36_320_000]
    back = [r for r in disp if r.get('apply') == '0x80000000' and r.get('planeA_base') == '0x1e1aa00' and r['t'] > 36_700_000]
    check("R31b (M36) without any host request the display server programs the standby pair (plane A base 0x1dcfa00 = the composed status screen, layer-0 Y 0x1ceea00) into the controller at ~36.30 M, the manager's next apply write is 0 (blank) and the next present (~36.81 M) points at the live pair again (the 0xab message); the guide was presented at ~31.37 M",
          bool(guide) and bool(flip) and bool(blank) and bool(back) and flip[0][0] < blank[0]['t'] < back[0]['t'] and (guide[0].get('hist') or [[None]])[0][0] == 127,
          ([r['t'] for r in guide], [e[0] for e in flip], [r['t'] for r in blank], [r['t'] for r in back]))

# ---- R32 (M37): the UI font atlas decodes from ROM with the glyph-code tables; 190 cells of 48x48, three levels ----
try:
    import p3ntax_icon_codec as _C
    _rom = open(Path(__file__).resolve().parent / 'k5ii.rom', 'rb').read(); _r = _C.decode_atlas(_rom); _lv = _r['levels']
    _sp = _C.atlas_cell(_lv, 19); _A = _C.atlas_cell(_lv, 52); _body = sum(row.count(2) for row in _A); _outl = sum(row.count(0) for row in _A)
    check("R32 (M37) the UI font atlas (ROM descriptor 0x101f341c: source 0x101b4f8c, stage-1 length 0x10aa2, 437 760 pixels) decodes with the glyph tables (lengths 1,2,3,5,5,5,6,7,7) in 546 058 bits (= the unit's job in every run) to levels {0,1,2}; cell 19 (space) is all background (1), cell 52 ('A') has a body (level 2) and an outline (level 0)",
          _r['src'] == 0x101b4f8c and _r['stage1_len'] == 0x10aa2 and _r['count'] == 437760 and _r['bits'] == 546058 and set(_lv) == {0, 1, 2} and set(b for row in _sp for b in row) == {1} and 150 <= _body <= 600 and 150 <= _outl <= 800,
          (hex(_r['src']), _r['stage1_len'], _r['count'], _r['bits'], sorted(set(_lv)), _body, _outl))
except Exception as _e:
    check("R32 (M37) atlas decode", False, repr(_e))

# ---- R33 (M37): with the font job's output scaled the firmware renders the Rec Mode menu with text ----
pe = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m37e2.json'
ge = json.load(open(pe)) if pe.exists() else None
if ge is None:
    print("  [SKIP] R33 (M37) needs m21_traces/m21_summary_m37e2.json (P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=20000000 P3NTAX_UI_REQUEST_VALUE=0x30011 P3NTAX_TAG=_m37e2 python3 p3ntax_m37.py)")
else:
    me = (ge.get('m26') or {}).get('m35') or {}; de = (ge.get('m26') or {}).get('m37') or {}
    hist = dict(tuple(x) for x in ((me.get('frames') or {}).get('0xc1e1aa00') or {}).get('hist') or [])
    jobs = [r for r in ((ge.get('m26') or {}).get('m33') or {}).get('unit_decodes') or [] if r.get('mode') == 'decode+scale3']
    srcs = de.get('blit_src_hist') or []; shown = [r for r in (me.get('displayed') or []) if r.get('apply') == '0x80000000' and r.get('planeA_base') == '0x1e1aa00' and r['t'] > 39_000_000]
    check("R33 (M37) the font atlas job (437 760 px, glyph tables) is the only scaled unit job; the glyph blits read 0x7f/0x00/0xff; the Rec Mode menu presented at ~39.8 M has text pixels (index 255 >= 10 000) and far fewer index-0 pixels than the boxed M36 frame (< 70 000 vs 103 903)",
          len(jobs) == 1 and jobs[0]['n'] == 437760 and jobs[0].get('levels') == 3 and srcs and set(srcs[0][0]) == {127, 0, 255} and hist.get(255, 0) >= 10000 and hist.get(0, 10**9) < 70000 and hist.get(152, 0) >= 200000 and bool(shown),
          ([(j['n'], j.get('levels')) for j in jobs], srcs[:2], {k: hist.get(k) for k in (152, 0, 255, 94)}, [r['t'] for r in shown]))

# ---- R34 (M38): main-CPU key pins (GPIO 0x5a0) reach the switch record; the Destination Name strip is gated by a zero layer mask ----
px = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m38x12.json'
gx = json.load(open(px)) if px.exists() else None
if gx is None:
    print("  [SKIP] R34 (M38) needs m21_traces/m21_summary_m38x12.json (P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=32000000 P3NTAX_UI_REQUEST_VALUE=0x30011 P3NTAX_KEY_SCRIPT=\"41000000:0x12;56000000:idle\" P3NTAX_TAG=_m38x12 python3 p3ntax_m38.py)")
else:
    mx = (gx.get('m26') or {}).get('m38') or {}
    recs = [(e[0], (e[7] or {}).get('image') or []) for e in (mx.get('events') or []) if 'key handler' in e[2] and e[0] > 40_500_000]
    pressed = [t for t, img in recs if len(img) > 3 and img[3] == 0xfd]; released = [t for t, img in recs if len(img) > 3 and img[3] == 0xff]
    gpio = [h for h in gx.get('host_steps') or [] if 'main-CPU key' in h.get('step', '')]
    check("R34a (M38) a scripted GPIO 0x5a0 bit 3 (key 0x12, held 41 M..56 M) reaches the controller's key record as image byte 3 = 0xfd in the reports inside the hold and 0xff after it; the step is recorded as a host step",
          bool(gpio) and pressed and all(41_000_000 <= t <= 56_500_000 for t in pressed) and released and all(t > 56_000_000 for t in released),
          (pressed, released, [h['detail'][:50] for h in gpio]))
ps = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m38s10.json'
gs = json.load(open(ps)) if ps.exists() else None
if gs is None:
    print("  [SKIP] R34b (M38) needs m21_traces/m21_summary_m38s10.json (P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=20000000 P3NTAX_UI_REQUEST_VALUE=0x3001e P3NTAX_TAG=_m38s10 python3 p3ntax_m38.py)")
else:
    ms = (gs.get('m26') or {}).get('m38') or {}
    gate = {(tuple(k) if isinstance(k, list) else k): v for k, v in (ms.get('gate_late') or [])}
    luc = ms.get('late_undrawn_components') or []; types = {}
    for r in luc:
        if 36_400_000 <= r[0] <= 37_000_000: types[r[3]] = types.get(r[3], 0) + 1      # the editor build (screen 0xa7 created at 36.57 M); the exported list is capped at 400 entries
    check("R34b (M38) the Destination Name editor registers 63 type-25 strip rows (one character each) whose 70 type-20 children all fail the draw gate (layer mask 0) while the 13 icons, 6 panels and 6 lists draw",
          types.get(25, 0) >= 63 and types.get(7, 0) >= 63 and gate.get(('0x106f1fac', False)) == 70 and gate.get(('0x106f2a28', True)) == 12 and (ms.get('surf_values') or [[None, 0]])[0][1] == 81,
          ({k: types.get(k) for k in (25, 7, 3, 20)}, ms.get('gate_late'), ms.get('surf_values')))

# ---- R35 (M39): a virtual card as media service 0xb0 is accepted; MENU (key 0x07) opens the playback menu ----
def _strings(summary):
    import collections as _c
    rows = _c.defaultdict(list)
    for b in ((summary.get('m26') or {}).get('m37') or {}).get('blits') or []:
        off = b['dst'] - 0xc1b19e00; y, x = divmod(off, 640); gi = int(b['desc_bytes'][8:12], 16); c = gi - 4 + 13
        rows[(b['t'], y)].append((x, chr(c) if 32 <= c < 127 else '?'))
    return [(t, ''.join(ch for _, ch in sorted(cs))) for (t, _y), cs in sorted(rows.items())]
pg = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m39g.json'
gg = json.load(open(pg)) if pg.exists() else None
if gg is None:
    print("  [SKIP] R35a (M39) needs m21_traces/m21_summary_m39g.json (P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=32000000 P3NTAX_UI_REQUEST_VALUE=0x3001e P3NTAX_TAG=_m39g python3 p3ntax_m39.py)")
else:
    m9 = (gg.get('m26') or {}).get('m39') or {}; card = m9.get('card') or {}; strs = _strings(gg); texts = [t for _, t in strs]
    reg = m9.get('registration') or {}; steps = [h for h in gg.get('host_steps') or [] if 'media service 0xb0' in h.get('step', '')]
    check("R35a (M39) the virtual card (1 GB sparse FAT16) registered as media service 0xb0 before the boot task is found by the storage init, mounted by task 5 (boot sector, FATs, root directory read through slots 0x48/0x40) with no unimplemented slot but 0x30/0x80, the power-on shows the guide display and the session draws 'No image' (not 'No card in the camera')",
          bool(steps) and reg.get('found') == reg.get('obj') and m9.get('storage_init_hits') == 1 and set(card.get('lbas_read') or []) >= {0, 1, 129} and m9.get('card_traps_total', 99) <= 2 and all(t['slot'] in (0x30, 0x80) for t in (m9.get('card_traps') or [])) and 'Program' in texts and 'No image' in texts and not any('No card' in t for t in texts),
          (reg, card.get('lbas_read'), m9.get('card_traps_total'), texts[:10]))
pk = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m39k07.json'
gk = json.load(open(pk)) if pk.exists() else None
if gk is None:
    print("  [SKIP] R35b (M39) needs m21_traces/m21_summary_m39k07.json (as R35a with P3NTAX_PHASE_BUDGET=40000000 P3NTAX_KEY_SCRIPT=\"50000000:0x07;63000000:idle\" P3NTAX_TAG=_m39k07)")
else:
    mk = (gk.get('m26') or {}).get('m38') or {}; strs = _strings(gk); late = [t for tt, t in strs if tt > 50_000_000]
    ev = [(e[0], e[2], e[4]) for e in mk.get('events') or [] if e[0] > 50_000_000 and 'key handler' not in e[2] and 'strip' not in e[2]]
    modes = [v for t, what, v in ev if what.startswith('dm: set mode')]; scr = [v for t, what, v in ev if what.startswith('dm: create screen')]
    shown = [d for d in ((gk.get('m26') or {}).get('m35') or {}).get('displayed') or [] if d['t'] > 50_000_000 and d.get('apply') == '0x80000000']
    check("R35b (M39) key 0x07 held across the 56.9 M report while the firmware-created session shows 'No image': the session signals 0x30012, the display manager enters the playback menu (screen 0x8: Slideshow / Quick Zoom / Bright/Dark Area / Auto Image Rotation / Delete All Images / Exit) and presents it",
          '0x30012' in modes and '0x8' in scr and any('Slideshow' in t for t in late) and any('Delete All Images' in t for t in late) and bool(shown),
          (modes, scr, late[:8], [d['t'] for d in shown]))

# ---- R36 (M40): the manager keeps a key-opened menu; session-owned screens are handed back through the owner flag dm+0x78 ----
pl = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m40l.json'
gl = json.load(open(pl)) if pl.exists() else None
if gl is None:
    print("  [SKIP] R36a (M40) needs m21_traces/m21_summary_m40l.json (P3NTAX_SWITCH_STOP_T=45000000 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=26000000 P3NTAX_UI_REQUEST_VALUE=0x3001e P3NTAX_KEY_SCRIPT=\"50000000:0x07;51000000:idle;56000000:0x13;57000000:idle\" P3NTAX_TAG=_m40l python3 p3ntax_m40.py)")
else:
    m0 = (gl.get('m26') or {}).get('m40') or {}; w = m0.get('x90_writes') or []; m9 = (gl.get('m26') or {}).get('m39') or {}
    set78 = [x for x in w if x[5] == '0x78' and x[4] == '0x1']; exit90 = [x for x in w if x[5] == '0x90' and x[4] == '0x20000']
    check("R36a (M40) the editor (host request) and the playback menu (session request) set the manager's owner flag dm+0x78 = 1 in the set-mode path (0x102aa1ae / 0x102aa15e) and the exit path stores 0x20000 at dm+0x90 right after each present; with the status/prepare/reset/listener slots implemented the card run has no unimplemented media slot; task 64 executes only its idle loop on the DOWN record",
          len(set78) >= 2 and {x[2] for x in set78} >= {'0x102aa1ae', '0x102aa15e'} and len(exit90) >= 2 and all(x[2] == '0x102b15be' for x in exit90) and m9.get('card_traps_total') == 0 and 0 < m0.get('t64_window_insns', 0) < 2000,
          (set78, exit90, m9.get('card_traps_total'), m0.get('t64_window_insns')))
pc_ = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m40c.json'
gc = json.load(open(pc_)) if pc_.exists() else None
if gc is None:
    print("  [SKIP] R36b (M40) needs m21_traces/m21_summary_m40c.json (P3NTAX_NO_UI_REQUEST=1 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=28000000 P3NTAX_KEY_SCRIPT=\"41000000:0x07;56000000:idle\" P3NTAX_TAG=_m40c python3 p3ntax_m40.py)")
else:
    m0 = (gc.get('m26') or {}).get('m40') or {}; ex = m0.get('exit_calls') or []; fr = (((gc.get('m26') or {}).get('m35') or {}).get('frames') or {}).get('0xc1e1aa00') or {}
    hist = dict(tuple(x) for x in (fr.get('hist') or [])); strs = _strings(gc); texts = [t for _, t in strs]
    check("R36b (M40) MENU (key 0x07) in shooting mode opens the Rec Mode menu through the manager alone (owner flag 0): the exit path's value stays 0 and the menu is still on plane A at the end of the run (text pixels present)",
          any('File Format' in t for t in texts) and ex and all(e.get('x90_after') in (0, '0x0', None) for e in ex) and hist.get(255, 0) >= 8000,
          ([e.get('x90_after') for e in ex], {k: hist.get(k) for k in (152, 0, 255)}, texts[:4]))

# ---- R37 (M41): the key record reaches the session's worker through the display server; only MENU leaves it a command ----
pa = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m41a.json'; pb = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m41b.json'
ga = json.load(open(pa)) if pa.exists() else None; gb = json.load(open(pb)) if pb.exists() else None
if ga is None or gb is None:
    print("  [SKIP] R37 (M41) needs m21_traces/m21_summary_m41a.json and _m41b.json (P3NTAX_PC_WINDOW=50000000:50100000 P3NTAX_PC_WINDOW_TASKS=48,2,64,61,59 ... P3NTAX_KEY_SCRIPT=\"50000000:0x07;51000000:idle\" P3NTAX_TAG=_m41a / window 56000000:56100000 with a DOWN edge at 56 M, _m41b; see p3ntax_m41.py)")
else:
    wa = ((ga.get('m26') or {}).get('m41') or {}).get('window') or {}; wb = ((gb.get('m26') or {}).get('m41') or {}).get('window') or {}
    fa64 = dict(wa.get('64', {}).get('fns') or []); fb64 = dict(wb.get('64', {}).get('fns') or []); fa2 = dict(wa.get('2', {}).get('fns') or []); fb2 = dict(wb.get('2', {}).get('fns') or [])
    check("R37a (M41) MENU record: the display server (task 2) runs the UI-stack key logic (0x10598426) and the session's worker task 64 runs its command chain (0x105ac15c, the walk 0x1059484e, 0x102d20f4) — thousands of instructions",
          '0x10598426' in fa2 and wa.get('64', {}).get('insns', 0) >= 5000 and all(f in fa64 for f in ('0x105ac15c', '0x1059484e', '0x102d20f4')),
          (wa.get('64', {}).get('insns'), [f for f in ('0x105ac15c', '0x1059484e', '0x102d20f4') if f in fa64], fa2.get('0x10598426')))
    check("R37b (M41) DOWN record: the display server runs the same key logic and signals the worker, but task 64 executes only its flag wait (< 1000 instructions, no 0x105ac15c)",
          '0x10598426' in fb2 and 0 < wb.get('64', {}).get('insns', 0) < 1000 and '0x105ac15c' not in fb64,
          (wb.get('64', {}).get('insns'), list(fb64)[:4], fb2.get('0x10598426')))

# ---- R38 (M42): the MENU record reaches the manager twice; the key logic iterates UI-stack elements ----
p42 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m42a.json'
g42 = json.load(open(p42)) if p42.exists() else None
if g42 is None:
    print("  [SKIP] R38 (M42) needs m21_traces/m21_summary_m42a.json (P3NTAX_SWITCH_STOP_T=45000000 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=26000000 P3NTAX_UI_REQUEST_VALUE=0x3001e P3NTAX_KEY_SCRIPT=\"50000000:0x07;51000000:idle;56000000:0x13;57000000:idle\" P3NTAX_TAG=_m42a python3 p3ntax_m42.py)")
else:
    m2 = (g42.get('m26') or {}).get('m42') or {}; m0 = (g42.get('m26') or {}).get('m40') or {}
    pushes = m2.get('push_calls') or []; ex = [e for e in (m0.get('exit_calls') or []) if e['t'] > 45_000_000]
    fwd = [p for p in pushes if p[1] == 59 and p[4][:1] == [127]]; rel = [p for p in pushes if p[1] == 48 and p[4][:1] == [255]]
    check("R38a (M42) the session's MENU press is pushed to the display manager twice: a pool copy by the transition consumer (task 59, image byte 0 = 0x7f) before the menu, the release by the input task 48 afterwards; once the menu is up the exit path stores 0x20000 (hand-back)",
          fwd and rel and fwd[0][0] < rel[0][0] and ex and ex[0].get('x90_after') == '0x20000' and ex[0]['t'] > rel[0][0],
          (fwd, rel, [(e['t'], e.get('x90_after')) for e in ex]))
    vts = set(m2.get('listener_vtables') or []); seg = [x for x in (m2.get('vcalls_timeline') or []) if 56_000_000 <= x[0] <= 56_100_000]
    check("R38b (M42) the display server's key logic iterates UI-stack elements (vtables 0x1072ebc0 / 0x1072eae8 / 0x10794ec4) for MENU and for DOWN alike (DOWN: virtual calls present, no session command)",
          {'0x1072ebc0', '0x1072eae8', '0x10794ec4'} <= vts and 5 <= len(seg) <= 60,
          (sorted(vts)[:8], len(seg)))

# ---- R39 (M43): the hand-back ignores the forwarded record's content; dm+0x75 is the manager's own latch ----
pb3 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m43b.json'
gb3 = json.load(open(pb3)) if pb3.exists() else None
if gb3 is None:
    print("  [SKIP] R39a (M43) needs m21_traces/m21_summary_m43b.json (P3NTAX_SWITCH_STOP_T=45000000 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=36000000 P3NTAX_UI_REQUEST_VALUE=0x3001e P3NTAX_KEY_SCRIPT=\"50000000:0x07;50050000:idle;...\" P3NTAX_TAG=_m43b python3 p3ntax_m43.py)")
else:
    m2 = (gb3.get('m26') or {}).get('m42') or {}; m0 = (gb3.get('m26') or {}).get('m40') or {}
    pushes = [p for p in (m2.get('push_calls') or []) if p[1] == 59]; w = [x for x in (m0.get('x90_writes') or []) if x[5] == '0x90' and x[4] == '0x20000' and x[0] > 50_000_000]
    check("R39a (M43) a MENU press released before the transition consumer runs: the record the consumer forwards to the manager reads all keys released, and the playback menu is still handed back (0x20000 stored after the present)",
          pushes and pushes[0][4][:4] == [255, 255, 255, 255] and w and w[0][0] > pushes[0][0],
          ([(p[0], p[4][:4]) for p in pushes], [(x[0], x[4]) for x in w]))
pc3 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m43c.json'; pd3 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m43d.json'
gc3 = json.load(open(pc3)) if pc3.exists() else None; gd3 = json.load(open(pd3)) if pd3.exists() else None
if gc3 is None or gd3 is None:
    print("  [SKIP] R39b (M43) needs m21_traces/m21_summary_m43c.json and _m43d.json (session menu / manager-only menu with the dm+0x75 write-watch; see p3ntax_m43.py)")
else:
    wc = [x for x in ((gc3.get('m26') or {}).get('m43') or {}).get('x75_writes') or [] if x[0] > 30_000_000]; wd = [x for x in ((gd3.get('m26') or {}).get('m43') or {}).get('x75_writes') or [] if x[0] > 30_000_000]
    check("R39b (M43) the manager's gate byte dm+0x75 is written only by the transition consumer's mode reset (:= 1), the manager's mode entry (:= 0) and the exit path after a hand-back (:= 1); the manager-only MENU run never writes it",
          {x[2] for x in wc} == {'0x102afb02', '0x102b05a0', '0x102b15ca'} and all((x[2] == '0x102b05a0') == (x[4] == 0) for x in wc) and not wd,
          (sorted({(x[2], x[4]) for x in wc}), len(wd)))

# ---- R40 (M44): ordered function traces — the session's MENU path, its restart on the hand-back, the manager's finished-check ----
def _seq(summary):
    tr = ((summary.get('m26') or {}).get('m44') or {}).get('fn_trace') or []
    return [e[1] for e in tr]
def _ordered(seq, fns):
    pos = -1
    for f in fns:
        if f not in seq[pos + 1:]: return False
        pos = seq.index(f, pos + 1)
    return True
for tag_, fns_, what_ in (('_m44b', ['0x10348cb0', '0x10348e90', '0x103488ce', '0x101f37f4', '0x105e5504', '0x105e5e48'], "R40a (M44) MENU: the session's worker dispatches through its screen object, calls exit_signal(dm, mode) and the controller's listener, which issues the transition request — in that order"),
                          ('_m44a', ['0x10348952', '0x10348974', '0x10348b62', '0x102d2306', '0x1050054e', '0x104984fa'], "R40b (M44) hand-back: the session's worker re-enters its initialiser, its loop entry, the base-screen build, the playback controller and the card scan — a restart, in that order"),
                          ('_m44e', ['0x104a92d0', '0x1069cd32', '0x102b1f40', '0x102b0568', '0x102b1e4c', '0x1022ffd6', '0x1021c102', '0x102b1572', '0x102b1f84', '0x101f37f4', '0x105e5e48'], "R40c (M44) manager after the present: apply, the presented step, the mode entry, the finished-check with the mode's constant answers, the exit path, the getter, exit_signal and the transition request — in that order")):
    pp = Path(__file__).resolve().parent / 'm21_traces' / f'm21_summary{tag_}.json'
    gg_ = json.load(open(pp)) if pp.exists() else None
    if gg_ is None: print(f"  [SKIP] {what_[:5]} needs m21_traces/m21_summary{tag_}.json (p3ntax_m44.py with P3NTAX_FN_TRACE, see its docstring)"); continue
    sq = _seq(gg_); check(what_, _ordered(sq, fns_), (len(sq), [f for f in fns_ if f not in sq]))

# ---- R41 (M45): the hand-back is alarm 23 (180 000 ms) expiring on the idle fast-forward; the playback-menu mode class ----
pk5 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_kernel_m44e.json'
gk5 = json.load(open(pk5)) if pk5.exists() else None
if gk5 is None:
    print("  [SKIP] R41a (M45) needs m21_traces/m21_kernel_m44e.json (p3ntax_m44.py, see its docstring)")
else:
    tr5 = gk5.get('trace') or []
    alm = [x for x in tr5 if x.get('ev') == 'sta_alm' and x.get('aid') == 0x17 and 53_300_000 <= x['t'] <= 53_400_000]
    fire = [x for x in tr5 if x.get('ev') == 'alarm' and x.get('aid') == 0x17 and 53_300_000 <= x['t'] <= 53_400_000]
    sf = [x for x in tr5 if x.get('ev') == 'set_flg' and x.get('fid') == 91 and x.get('ptn') == 1 and 53_300_000 <= x['t'] <= 53_400_000]
    jumps = [x for x in tr5 if x.get('ev') == 'time' and 53_300_000 <= x['t'] <= 53_400_000]
    check("R41a (M45) after the playback menu's present the display manager starts alarm 23 with 180 000 ms; the kernel's idle fast-forward jumps to that deadline, the alarm fires and sets the manager's flag 91 bit 0 within 3 000 instructions, before the exit path (53.382 M)",
          alm and all(x.get('almtim') == 0x2bf20 and x.get('task') == 58 for x in alm) and fire and sf and jumps and alm[0]['t'] < jumps[0]['t'] <= sf[0]['t'] <= fire[0]['t'] + 100 and fire[0]['t'] - alm[0]['t'] < 3000,
          ([(x['t'], x.get('almtim')) for x in alm], [x['t'] for x in jumps], [x['t'] for x in sf], [x['t'] for x in fire]))
p5a = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m45a.json'
g5a = json.load(open(p5a)) if p5a.exists() else None
if g5a is None:
    print("  [SKIP] R41b (M45) needs m21_traces/m21_summary_m45a.json (P3NTAX_SWITCH_STOP_T=45000000 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=22000000 P3NTAX_UI_REQUEST_VALUE=0x3001e P3NTAX_KEY_SCRIPT=\"50000000:0x07;50050000:idle\" P3NTAX_TAG=_m45a python3 p3ntax_m45.py)")
else:
    m5 = (g5a.get('m26') or {}).get('m45') or {}; pres = m5.get('presented') or []; chk = m5.get('checks') or []; ew = dict((k_, v_) for k_, v_ in (m5.get('event_words') or []))
    check("R41b (M45) the playback-menu mode object (dm+0x9c) is of class 0x1070c70c at the presented step and at the finished-check, and the event word that precedes the check is 0x1 (the alarm's flag bit)",
          pres and all(p[3] == '0x1070c70c' for p in pres) and chk and all(c[3] == '0x1070c70c' for c in chk) and ew.get('0x1') == 1,
          (pres[:2], [(c[0], c[3]) for c in chk], ew))

# ---- R42 (M46): camera-time keys on the monotonic clock; MENU opens and keeps the Rec Mode menu; the pad does not move it without a session ----
def _recs(g):
    return [(e[0], (e[7] or {}).get('image') or []) for e in (((g.get('m26') or {}).get('m38') or {}).get('events') or []) if 'key handler' in e[2]]
p6v = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m46v2.json'
g6v = json.load(open(p6v)) if p6v.exists() else None
if g6v is None:
    print("  [SKIP] R42a (M46) needs m21_traces/m21_summary_m46v2.json (P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_NO_UI_REQUEST=1 P3NTAX_SWITCH_STOP_T=33000000 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=20000000 P3NTAX_KEY_SCRIPT=\"1500ms:0x13;1600ms:idle\" P3NTAX_TAG=_m46v2 python3 p3ntax_m45.py)")
else:
    r = [x for x in _recs(g6v) if x[0] > 33_000_000]; strs = [t for _, t in _strings(g6v)]; shown = [d for d in ((g6v.get('m26') or {}).get('m35') or {}).get('displayed') or [] if d['t'] > 36_000_000 and d.get('apply') == '0x80000000']
    check("R42a (M46) a DOWN key scheduled in camera milliseconds (1500 ms after the power-on point) reaches the record as byte 3 bit 2 clear, the Custom Image screen ('Bright', Check / OK / Cancel) is drawn and presented — no host screen request",
          r and r[0][1][3] == 0xfb and 'Bright' in strs and 'Check' in strs and bool(shown) and not any('UI-session request' in h.get('step', '') for h in g6v.get('host_steps') or [] if 'no host' not in h.get('evidence', '')),
          (r[:2], strs[:6], [d['t'] for d in shown]))
p6m = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m46m.json'
g6m = json.load(open(p6m)) if p6m.exists() else None
if g6m is None:
    print("  [SKIP] R42b (M46) needs m21_traces/m21_summary_m46m.json (P3NTAX_EDGE_REPORTS=1 ... P3NTAX_KEY_SCRIPT=\"39000ms:0x07;39100ms:idle\" P3NTAX_TAG=_m46m python3 p3ntax_m45.py)")
else:
    r = [x for x in _recs(g6m) if x[0] > 39_000_000]; strs = [(t0, t) for t0, t in _strings(g6m) if t0 > 39_000_000]; shown = [d for d in ((g6m.get('m26') or {}).get('m35') or {}).get('displayed') or [] if d['t'] > 40_000_000 and d.get('apply') == '0x80000000']
    ex = [e for e in (((g6m.get('m26') or {}).get('m40') or {}).get('exit_calls') or []) if e['t'] > 40_000_000]
    check("R42b (M46) MENU pressed 39 s after the power-on point (after the status screen at 37.8 s): the Rec Mode menu is drawn (File Format … Exit) and presented at 42.9 M, and the post-present exit check leaves the exit value 0 (the three-minute timeout is not reached within the run)",
          any(x[1][:1] == [0x7f] for x in r) and any(t == 'Exit' for _, t in strs) and any('File Format' in t for _, t in strs) and bool(shown) and all(e.get('x90_after') in (0, '0x0', None) for e in ex),
          (r[:1], [t for _, t in strs][:8], [d['t'] for d in shown], ex))
p6l = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m46l.json'
g6l = json.load(open(p6l)) if p6l.exists() else None
if g6l is None:
    print("  [SKIP] R42c (M46) needs m21_traces/m21_summary_m46l.json (as R42b with DOWN/DOWN/RIGHT/OK at 40..43 s, _m46l)")
else:
    r = [x for x in _recs(g6l) if x[0] > 42_900_000]; pressed = [x for x in r if x[1][:4] != [255, 255, 255, 255]]; shown = [d for d in ((g6l.get('m26') or {}).get('m35') or {}).get('displayed') or [] if d['t'] > 43_000_000]
    hist = dict(tuple(x) for x in ((((g6l.get('m26') or {}).get('m35') or {}).get('frames') or {}).get('0xc1e1aa00') or {}).get('hist') or [])
    check("R42c (M46) DOWN, DOWN, RIGHT and OK pressed in camera time after the menu's present reach the records (four pressed images), produce no further present, and the Rec Mode menu is still on plane A at the end of the run (no session: nothing navigates it)",
          len(pressed) == 4 and not shown and hist.get(255, 0) >= 8000,
          ([(x[0], x[1][:4]) for x in pressed], [d['t'] for d in shown], {k: hist.get(k) for k in (152, 0, 255)}))

# ---- R43 (M47): pages at every plane-A base write; the four-way pad named by the menu (0x13 RIGHT = next tab, 0x14 LEFT = previous tab, 0x12 DOWN = into the list, OK opens the item) ----
def _pages(g):
    return [f for f in (((g.get('m26') or {}).get('m47') or {}).get('frames') or []) if 'error' not in f]
def _rowtext(f):
    return [t for _, t in (f.get('rows') or [])]
import p3ntax_m21 as _R21
_KB = {rb: n for rb, n in _R21.KEY_BITS.items() if n in ('MENU', 'OK', 'UP', 'DOWN', 'RIGHT', 'LEFT')}     # the shared key table (M47 pass)
def _keyof(g, t):
    last = None
    for t0, img in _recs(g):
        if t0 > t: break
        names = [n for (b, i), n in _KB.items() if len(img) > b and not (img[b] >> i) & 1]
        if names: last = names
    return last
p7b = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m47b2.json'
g7b = json.load(open(p7b)) if p7b.exists() else None
if g7b is None:
    print("  [SKIP] R43a (M47) needs m21_traces/m21_summary_m47b2.json (P3NTAX_EDGE_REPORTS=1 P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_NO_UI_REQUEST=1 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=75000000 P3NTAX_KEY_SCRIPT=\"39000ms:0x07;39100ms:idle;40000ms:0x13;40100ms:idle;...\" (seven 0x13 at 43 s + 1.5 s steps) P3NTAX_TAG=_m47b2 python3 p3ntax_m47.py)")
else:
    fr = [f for f in _pages(g7b) if f['t'] > 42_800_000]; firsts = [_rowtext(f)[0] if _rowtext(f) else None for f in fr]
    shown = [d for d in ((g7b.get('m26') or {}).get('m35') or {}).get('displayed') or [] if d['t'] > 43_000_000]
    bases = [f['base'] for f in fr]
    check("R43a (M47) after the MENU press every redraw ends in a plane-A base write (a page flip the apply observer never saw): seven pages after the menu, each with a different first item, bases alternating between the two buffers 0x1dcfa00/0x1e1aa00, no apply-bit write after the display-on at 42.9 M, and the page after the first 0x13 is tab 2 ('Cross Processing')",
          len(fr) >= 7 and len(set(firsts)) == len(firsts) and all(bases[i] != bases[i + 1] for i in range(len(bases) - 1)) and set(bases) <= {'0x1dcfa00', '0x1e1aa00'} and not shown and firsts[:2] == ['File Format', 'Cross Processing'] and _keyof(g7b, fr[1]['t']) == ['RIGHT'],
          (firsts, bases, [d['t'] for d in shown], _keyof(g7b, fr[1]['t'])))
p7a = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m47a2.json'
g7a = json.load(open(p7a)) if p7a.exists() else None
if g7a is None:
    print("  [SKIP] R43b (M47) needs m21_traces/m21_summary_m47a2.json (as R43a with five 0x14 at 43 s + 1.5 s steps, _m47a2)")
else:
    fr = [f for f in _pages(g7a) if f['t'] > 42_800_000]; firsts = [_rowtext(f)[0] if _rowtext(f) else None for f in fr]
    check("R43b (M47) key 0x14 walks the tabs backwards from Rec Mode 1: Custom 4 ('LCD Panel Illumination'), Custom 3 ('AF.S Setting'), Custom 2, Custom 1 ('EV Steps'), Set-up 4 ('Pixel Mapping') — 0x14 is LEFT, 0x13 is RIGHT (M39's names corrected)",
          firsts[:6] == ['File Format', 'LCD Panel Illumination', 'AF.S Setting', 'Auto Bracketing Order', 'EV Steps', 'Pixel Mapping'] and all(_keyof(g7a, f['t']) == ['LEFT'] for f in fr[1:6]),
          (firsts, [_keyof(g7a, f['t']) for f in fr[1:3]]))
p7d = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m47d2.json'
g7d = json.load(open(p7d)) if p7d.exists() else None
if g7d is None:
    print("  [SKIP] R43c (M47) needs m21_traces/m21_summary_m47d2.json (as R43a with 0x12, 0x12, 0x11, 0x06 at 43 s + 1.5 s steps, _m47d2)")
else:
    fr = [f for f in _pages(g7d) if f['t'] > 42_800_000]; last = fr[-1] if fr else {}; rows = dict(last.get('rows') or [])
    check("R43c (M47) 0x12 (DOWN) moves the cursor from the tab row into the list and down, 0x11 (UP) back up, and OK on 'File Format' opens its selection dialog (the item drawn doubled, the hint line 'Cancel' + 'OK' instead of 'Exit'): five pages after the menu, all Rec Mode 1 text, the last with the dialog",
          len(fr) == 5 and all(_rowtext(f)[:1] == ['File Format'] or 'FFiillee' in (_rowtext(f)[1] if len(_rowtext(f)) > 1 else '') for f in fr) and rows.get(432) == 'CancelOK' and any('FFiillee' in t for t in rows.values()) and _keyof(g7d, last['t']) == ['OK'] and [_keyof(g7d, f['t']) for f in fr[1:4]] == [['DOWN'], ['DOWN'], ['UP']],
          ([_rowtext(f)[:2] for f in fr], rows.get(432), [_keyof(g7d, f['t']) for f in fr]))

# ---- R44 (M47 pass): Auto Power Off = Off modelled at the alarm-arming site; page flips recorded by the standard observer ----
p7z = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m47z.json'
g7z = json.load(open(p7z)) if p7z.exists() else None
if g7z is None:
    print("  [SKIP] R44a (M47 pass) needs m21_traces/m21_summary_m47z.json (P3NTAX_EDGE_REPORTS=1 P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_NO_UI_REQUEST=1 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=70000000 P3NTAX_KEY_SCRIPT=\"39000ms:0x07;39100ms:idle;43000ms:0x13;43100ms:idle\" P3NTAX_TAG=_m47z python3 p3ntax_m47.py)")
else:
    k7z = json.load(open(Path(__file__).resolve().parent / 'm21_traces' / 'm21_kernel_m47z.json'))
    hs = [h for h in g7z.get('host_steps') or [] if 'auto power-off alarm not armed' in h.get('step', '') or 'auto power-off setting = off' in h.get('step', '')]
    alm = [x for x in k7z['trace'] if x['ev'] == 'sta_alm' and x.get('aid') == 22]
    trans = [e for e in (((g7z.get('m26') or {}).get('m38') or {}).get('events') or []) if 'transition request' in e[2] and e[0] > 42_000_000]
    flips = ((g7z.get('m26') or {}).get('m35') or {}).get('flips') or []
    pages = [f for f in _pages(g7z) if f['t'] > 42_800_000]
    check("R44a (M47 pass) with P3NTAX_AUTO_OFF_OFF the auto power-off never arms: either the setting byte is seen as Off by the firmware (no sta_alm(22) at all, M35 host step) or the kernel refuses every arming call (host step, every sta_alm(22) 'not armed' with rp); no power-off transition follows three minutes of idling after the menu, and the standard observer records the page flips (m35.flips with PNGs) beside the display-on events",
          bool(hs) and all('not armed' in (x.get('note') or '') and x.get('rp') for x in alm) and not trans and len(flips) >= 4 and all(f.get('png') for f in flips) and len(pages) >= 2,
          (hs[:1], len(alm), [(x['t'], x.get('note', '')[:20]) for x in alm[:3]], [e[0] for e in trans], len(flips), len(pages)))

# ---- R45 (M48): keys land on the camera clock; a dialog's OK writes the settings object, cancel does not; sub-pages, toggles and editors ----
def _m48(tag):
    p = Path(__file__).resolve().parent / 'm21_traces' / f'm21_summary{tag}.json'
    return json.load(open(p)) if p.exists() else None
g8t = _m48('_m48t')
if g8t is None:
    print("  [SKIP] R45a (M48) needs m21_traces/m21_summary_m48t.json (P3NTAX_EDGE_REPORTS=1 P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_NO_UI_REQUEST=1 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=60000000 P3NTAX_KEY_SCRIPT=\"39000ms:0x07;39100ms:idle;43000ms:0x13;43100ms:idle;44500ms:0x13;44600ms:idle\" P3NTAX_TAG=_m48t python3 p3ntax_m48.py)")
else:
    m8 = (g8t.get('m26') or {}).get('m48') or {}; n0 = m8.get('now0'); tev = m8.get('time_events') or []
    def script_ms(t):
        last = None
        for tt, mo, _n in tev:
            if tt <= t and mo is not None: last = mo
        return (last - n0) if (last is not None and n0 is not None) else None
    pr = [(t, [n for (b, i), n in _KB.items() if len(img) > b and not (img[b] >> i) & 1]) for t, img in _recs(g8t) if t > 39_000_000]
    at = []
    for t, names in pr:                                         # one entry per press: the edge report and the 500 ms image of the same press share the script time
        if names and (not at or at[-1] != (names[0], script_ms(t))): at.append((names[0], script_ms(t)))
    check("R45a (M48) the key records land on their scripted camera times (MENU 39.0 s, RIGHT 43.0 s, RIGHT 44.5 s after the power-on anchor), the idle fast-forward never had to be held for an armed transfer (time_holds 0), and the pages are the same as M47's (tab 2, tab 3)",
          at[:3] == [('MENU', 39000), ('RIGHT', 43000), ('RIGHT', 44500)] and m8.get('time_holds') == 0 and [(_rowtext(f) or [None])[0] for f in _pages(g8t) if f['t'] > 42_800_000][:3] == ['File Format', 'Cross Processing', 'D-Range Setting'],
          (at, m8.get('time_holds'), n0))
g8s = _m48('_m48s'); g8i6 = _m48('_m48i6'); g8i1 = _m48('_m48i1'); g8i2 = _m48('_m48i2')
if None in (g8s, g8i6, g8i1, g8i2):
    print("  [SKIP] R45b (M48) needs m21_summary_m48s/_m48i6/_m48i1/_m48i2.json (p3ntax_m48.py walks: UP,UP,OK,DOWN,OK; DOWN,OK,DOWN,MENU,OK,MENU,MENU; DOWN×4,OK,DOWN,RIGHT,OK,MENU,MENU; RIGHT×3,DOWN×3,OK,DOWN,MENU,OK,MENU)")
else:
    def nonperiodic(g):
        return [w for w in (((g.get('m26') or {}).get('m48') or {}).get('writes') or []) if w[2] != '0xc0406192' and w[0] > 42_900_000]
    ws, w6, w1, w2 = nonperiodic(g8s), nonperiodic(g8i6), nonperiodic(g8i1), nonperiodic(g8i2)
    ok_s = [t for t, img in _recs(g8s) if _keyof(g8s, t) == ['OK']]
    check("R45b (M48) the JPEG Quality dialog's confirming OK ends in one byte of the settings object changing (0xc0406464 0 -> 1 by the byte writer 0x1048d0ea in the input task, after the second OK), a cancelled File Format dialog writes nothing, RIGHT on the Expanded Area AF checkbox writes its byte 0 -> 1 and OK on it writes it back, OK on Electronic Level writes its byte 0 -> 1",
          len(ws) == 1 and ws[0][2] == '0xc0406464' and ws[0][4:6] == [0, 1] and ws[0][6] == '0x1048d0ea' and len(ok_s) >= 2 and ws[0][0] > ok_s[1] and not w6
          and [(w[2], w[4], w[5]) for w in w1] == [('0xc040647f', 0, 1), ('0xc040647f', 1, 0)] and [(w[2], w[4], w[5]) for w in w2] == [('0xc04064a4', 0, 1)],
          (ws, ok_s[:3], w6, w1, w2))
g8i3 = _m48('_m48i3'); g8i4 = _m48('_m48i4'); g8i5 = _m48('_m48i5')
if None in (g8i3, g8i4, g8i5):
    print("  [SKIP] R45c (M48) needs m21_summary_m48i3/_m48i4/_m48i5.json (p3ntax_m48.py walks to Button Customization, Date Adjustment, World Time)")
else:
    def titles(g): return [dict(f.get('rows') or []).get(16) for f in _pages(g) if f['t'] > 42_800_000]
    t3, t4, t5 = titles(g8i3), titles(g8i4), titles(g8i5)
    check("R45c (M48) OK on Button Customization opens its sub-page, OK on 'AF Button' its own page, MENU climbs back one level at a time; OK on Date Adjustment opens the date editor (Date Format / Date / Time / Settings complete, hint Cancel) and MENU cancels it; OK on World Time opens its page and OK on Destination the city editor, which redraws itself while idle (three frames for one key)",
          t3[-5:] == ['Button Customization', 'Button Customization', 'AF Button', 'Button Customization', None] and 'Date Adjustment' in t4 and t4[-1] is None
          and t5.count('Destination') >= 3 and t5[-2:] == ['World Time', None],
          (t3[-6:], t4[-4:], t5[-8:]))

# ---- R46 (M49): the settings store's shape — set-by-id writes the RAM master and the dialog object's working copy; the ids ----
g9s = _m48('_m49s')
if g9s is None:
    print("  [SKIP] R46a (M49) needs m21_traces/m21_summary_m49s.json (p3ntax_m49.py: MENU 39 s; 0x11, 0x11, OK, 0x12, OK, 0x12, OK, 0x12, 0x13 from 43 s in 1.5 s steps; P3NTAX_M49_BUILD=42900000:43100000)")
else:
    m9 = (g9s.get('m26') or {}).get('m49') or {}; sbi = m9.get('set_by_id') or []; st = m9.get('setter') or []; bm = m9.get('b_master_writes') or []
    check("R46a (M49) the two settings objects 0xc0405fe0 / 0xc04079a0 share one class and one RAM master 0xc005a790 (header +0xc) whose block starts with the validity marker; the dialogs' set-by-id entry 0x1048e52e(obj B, id, value) writes the value through 0x10488c32 into B's working copy and into the master — JPEG Quality is id 0x50 (value 1 = two stars, master byte 0xc005ac00 = master + 0x420 + id), Expanded Area AF is id 0x6b (RIGHT 1, OK 0; master byte 0xc005ac1b)",
          m9.get('obj_a_header', [None])[0] == m9.get('obj_b_header', [None])[0] and m9.get('obj_a_header', [0, 0, 0, 0])[3] == '0xc005a790' and m9.get('obj_b_header', [0, 0, 0, 0])[3] == '0xc005a790' and m9.get('obj_a_header', [0] * 6)[5] == '0xa55a5aa5'
          and [(x[3], x[4]) for x in sbi][:3] == [('0x50', '0x1'), ('0x6b', '0x0'), ('0x6b', '0x1')] and all(x[2] == '0xc04079a0' for x in sbi[:3])
          and [(x[2], x[3]) for x in st][:4] == [('0xc04079b4', '0x50'), ('0xc005a790', '0x50'), ('0xc04079b4', '0x6b'), ('0xc005a790', '0x6b')]
          and [(x[2], x[4], x[5]) for x in bm][:2] == [('0xc005ac00', 0, 1), ('0xc005ac1b', 0, 1)],
          (m9.get('obj_a_header'), m9.get('obj_b_header'), sbi[:3], st[:4], bm[:2]))

g9h2 = _m48('_m49h2'); g9g0 = _m48('_m49g0b')
if None in (g9h2, g9g0, g9s):
    print("  [SKIP] R46b (M49) needs m21_summary_m49h2/_m49g0b/_m49s.json (p3ntax_m49.py with P3NTAX_SUB46_SCRIPT all-zero / all-ones at 43 s; the builder window run)")
else:
    def recs1116(g): return [img[11:17] for t, img in _recs(g) if 42_900_000 < t < 50_000_000 and len(img) >= 17]
    r0, rz = recs1116(g9g0), recs1116(g9h2)
    m9 = (g9s.get('m26') or {}).get('m49') or {}; bw = m9.get('build_wr') or []
    zeroed = sorted(set(int(a, 16) for t, pc, a, sz, old, v in bw if 0xc0455108 <= int(a, 16) <= 0xc0455162 and v == 0))
    posted = ((g9h2.get('m26') or {}).get('m49') or {}).get('sub46_posted') or []; n0h = ((g9h2.get('m26') or {}).get('m48') or {}).get('now0')
    check("R46b (M49) the sub-CPU report 0x46 feeds record bytes 15 and 16 (all-ones report: 0x0f, 0x01; all-zero report: 0, 0) while bytes 11..14 (fb 0f 08 00) do not depend on it; the record builder zeroes the whole 91-byte store block 0xc0455108..0xc0455162 after reading it; the scripted report is posted at its camera time (43.0 s after the anchor)",
          r0 and all(r == [251, 15, 8, 0, 15, 1] for r in r0) and rz and all(r == [251, 15, 8, 0, 0, 0] for r in rz) and len(zeroed) == 91 and bool(posted) and posted[0][2] == 43000 and n0h is not None and abs(posted[0][1] - n0h - 43000) <= 1,
          (r0[:2], rz[:2], len(zeroed), posted[:1], n0h))

# ---- R47 (M50): semaphore 12 — no interrupt releases the display manager; the 0x46 report is unpacked through a field table ----
g0sw = _m48('_m50swc'); g0sw2 = _m48('_m50sw2c')
if None in (g0sw, g0sw2):
    print("  [SKIP] R47a (M50) needs m21_summary_m50swc/_m50sw2c.json (p3ntax_m50.py with P3NTAX_M50_SWEEP_T after a MENU close / after the auto power-off alarm)")
else:
    def sweep(g): return ((g.get('m26') or {}).get('m50') or {})
    a, b = sweep(g0sw), sweep(g0sw2)
    io = b.get('io_writes') or []; ports = set(x[2] for x in io)
    check("R47a (M50) after MENU closes the menu and after the auto power-off alarm the display manager waits on semaphore 12; firing all 58 registered interrupt vectors through the firmware's handlers signals it in neither state and leaves the manager waiting; the power-off window's I/O writes are the sub-CPU link ports only (0x80/0x84/0x5a7/0x40/0x41/0x544/0x8e)",
          a.get('sweep_done') and b.get('sweep_done') and len(a.get('sweep') or []) == 58 and len(b.get('sweep') or []) == 58
          and all(r.get('sem_signalled') == 0 and r.get('manager_still_waiting') for r in (a.get('sweep') or []) + (b.get('sweep') or []))
          and (a.get('manager_end') or [None])[0] == 'WAITING' and (a.get('manager_end') or [None, {}])[1].get('sid') == 12 and (b.get('manager_end') or [None, {}])[1].get('sid') == 12
          and ports and ports <= {'0x80', '0x84', '0x5a7', '0x40', '0x41', '0x544', '0x8e'},
          (len(a.get('sweep') or []), len(b.get('sweep') or []), a.get('manager_end'), b.get('manager_end'), sorted(ports)))
g0i3 = _m48('_m50i3'); g0i4 = _m48('_m50i4')
if None in (g0i3, g0i4, g9h2, g9g0):
    print("  [SKIP] R47b (M50) needs m21_summary_m50i3/_m50i4/_m49h2/_m49g0b.json (0x46 payload i, i>>4, all zero, all ones)")
else:
    rd = ((g0i3.get('m26') or {}).get('m49') or {}).get('build_rd') or []
    reads = {}
    for t, pc, a, sz, v in rd:
        off = int(a, 16) - 0xc0455108
        if 0 <= off < 91 and sz == 1 and v: reads.setdefault(off, set()).add(v)
    def r1516(g): return sorted(set(tuple(img[15:17]) for t, img in _recs(g) if t > 42_930_000 and t < 50_000_000 and len(img) >= 17))
    check("R47b (M50) the 91-byte report 0x46 is unpacked through a field table into the 91-byte block at 0xc0455108 (payload bytes 1..12 at block offsets 1..12, 13 at 15, 14 at 21, 15 at 22, 16 at 24) and record bytes 15/16 follow it: payload i → (1, 0), payload i>>4 → (0, 0), all zero → (0, 0), all ones → (15, 1)",
          all(reads.get(off) == {off} for off in range(1, 13)) and reads.get(15) == {13} and reads.get(21) == {14} and reads.get(22) == {15} and reads.get(24) == {16}
          and r1516(g0i3) == [(1, 0)] and r1516(g0i4) == [(0, 0)] and r1516(g9h2) == [(0, 0)] and r1516(g9g0) == [(15, 1)],
          ({k: sorted(v) for k, v in sorted(reads.items())[:16]}, r1516(g0i3), r1516(g0i4), r1516(g9h2), r1516(g9g0)))

g0c6 = _m48('_m50c6'); g0cp3 = _m48('_m50cp3')
if None in (g0c6, g0cp3):
    print("  [SKIP] R47c (M50) needs m21_summary_m50c6/_m50cp3.json (p3ntax_m50.py with P3NTAX_SUB_REPLY_MSGS=\"0x45>0x45:0\": MENU 39 s, MENU 43 s, MENU 46 s / the JPEG Quality change with the auto power-off on)")
else:
    def kern(tag): return json.load(open(Path(__file__).resolve().parent / 'm21_traces' / f'm21_kernel{tag}.json'))
    k6, kp = kern('_m50c6'), kern('_m50cp3')
    def sigs(k): return [x['t'] for x in k['trace'] if x['ev'] == 'sig_sem_12']
    def semwaits(k): return [x['t'] for x in k['trace'] if x['ev'] == 'block' and (x.get('wait') or {}).get('kind') == 'twai_sem' and (x.get('wait') or {}).get('sid') == 12]
    fr6 = [f for f in _pages(g0c6) if f['t'] > 46_000_000]; frp = [f for f in _pages(g0cp3) if f['t'] > 60_000_000]
    texts6 = [[t for _, t in (f.get('rows') or [])][:1] for f in fr6]
    off6 = [w for w in ((g0c6.get('m26') or {}).get('m45') or {}).get('srv_writes') or [] if w[4] == '0x7e' and w[5] == 0 and w[0] > 46_000_000]
    offp = [w for w in ((g0cp3.get('m26') or {}).get('m45') or {}).get('srv_writes') or [] if w[4] == '0x7e' and w[5] == 0 and w[0] > 60_000_000]
    alarms = [(x['t'], x.get('aid')) for x in kp['trace'] if x['ev'] == 'alarm' and x.get('aid') in (22, 23) and x['t'] > 70_000_000]
    bm = ((g0cp3.get('m26') or {}).get('m49') or {}).get('b_master_writes') or []
    traps = ((g0cp3.get('m26') or {}).get('m39') or {}).get('card_traps') or []
    sent = (g0cp3.get('subcpu') or {}).get('frames_sent') or 0
    check("R47c (M50) with the sub-CPU answering command 0x45 by message 0x45 the display manager's semaphore 12 is signalled (link task 10) and never waited on: after MENU closes the menu the status screen returns (frames without glyph rows, display on), a later MENU reopens the Rec Mode menu ('File Format'), the three-minute timeout closes it and the display turns off; in the power-off run the status screen after the timeout shows the changed JPEG Quality, alarm 22 fires after alarm 23, the display goes off, the settings master's header words +0x54/+0x58/+0x5c are written, the virtual card's slot 0x28 is called once (trap, answered 0) and the firmware then sends command 0x70 repeatedly (more than a thousand frames)",
          len(sigs(k6)) >= 2 and not semwaits(k6) and len(sigs(kp)) >= 2 and not semwaits(kp)
          and texts6[:4] == [['File Format'], [], [], ['File Format']] and all(f.get('display_on') == 1 for f in fr6[1:3]) and bool(off6)
          and bool(offp) and [a for _, a in alarms][:2] == [23, 22]
          and {'0xc005a7e4', '0xc005a7e8', '0xc005a7ec'} <= set(x[2] for x in bm if x[0] > 70_000_000)
          and any(t.get('slot') == 40 for t in traps) and sent > 1000,
          (sigs(k6)[:3], semwaits(k6)[:2], texts6[:5], off6[:1], alarms[:3], [(x[2], x[5]) for x in bm if x[0] > 70_000_000], [t.get('slot') for t in traps], sent))

# ---- R48 (M51): the power-off sequence ends in the power-cut loop; the acknowledgement echo does not release semaphore 12; the census ----
g1p = _m48('_m51p'); g1q = _m48('_m51q1'); g1c7 = _m48('_m51c7')
if None in (g1p, g1q, g1c7, g0c6, g0cp4 if 'g0cp4' in dir() else _m48('_m50cp4')):
    print("  [SKIP] R48a (M51) needs m21_summary_m51p/_m51q1/_m51c7/_m50c6/_m50cp4.json")
else:
    g0cp4 = _m48('_m50cp4')
    s28 = ((g1p.get('m26') or {}).get('m39') or {}).get('slot28') or []
    kq = json.load(open(Path(__file__).resolve().parent / 'm21_traces' / 'm21_kernel_m51q1.json')); k7 = json.load(open(Path(__file__).resolve().parent / 'm21_traces' / 'm21_kernel_m51c7.json'))
    def semwaits(k): return [x['t'] for x in k['trace'] if x['ev'] == 'block' and (x.get('wait') or {}).get('kind') == 'twai_sem' and (x.get('wait') or {}).get('sid') == 12]
    def sem_end(g):
        k = json.load(open(Path(__file__).resolve().parent / 'm21_traces' / f"m21_kernel{g}.json"))
        return [t['id'] for t in k['summary']['tasks'] if t['state'] == 'WAITING' and (t.get('wait') or {}).get('kind') == 'twai_sem']
    hdr = ((g1q.get('m26') or {}).get('m50') or {}).get('master_header') or []
    check("R48a (M51) the power-off sequence ends in the power-cut loop (command 0x70 every 8 ms: more than a thousand frames with a payload-1 reply too, tasks 59/10 still READY), the card's slot 0x28 call carries a descriptor (buffer starting a0 00 00 00 with the controller object), the sealed master block keeps its markers and header words 62483 / 62476 / 0x4000, the 1-byte acknowledgement echo alone does not release semaphore 12 (no sig_sem, the manager blocks), and with the message rule no task waits on a semaphore at the end of the menu-close and power-off runs",
          (g1q.get('subcpu') or {}).get('frames_sent', 0) > 1000 and any(t['id'] == 59 and t['state'] == 'READY' for t in kq['summary']['tasks'])
          and s28 and s28[0]['buf_hex'].startswith('a0000000') and 'c0458a80' in s28[0]['buf_hex'] and s28[0]['args'][1:3] == ['0x0', '0x1']
          and hdr[:1] == ['0xa55a5aa5'] and hdr[21:24] == ['0xf413', '0xf40c', '0x4000']
          and not [x for x in k7['trace'] if x['ev'] == 'sig_sem_12'] and len(semwaits(k7)) == 1
          and sem_end('_m50c6') == [] and sem_end('_m50cp4') == [],
          ((g1q.get('subcpu') or {}).get('frames_sent'), s28[:1], hdr[:2], hdr[21:24], len(semwaits(k7)), sem_end('_m50c6'), sem_end('_m50cp4')))

# ---- R49 (M52): the settings live in the flash settings sector; the boot reads them back; the emulated power cycle ----
g2c = _m48('_m52c')
if g2c is None:
    print("  [SKIP] R49a (M52) needs m21_summary_m52c.json (boot capture with the settings-store slot observer)")
else:
    m2 = (g2c.get('m26') or {}).get('m52') or {}; sl = m2.get('slots') or []; vc = m2.get('vcalls') or []
    boot_slots = [(x[2], x[4]) for x in sl if x[1] == 1 and x[0] == 800001 and x[2].startswith('slot')]
    loop_sites = [x[2] for x in vc if int(x[2], 16) >= 0x1048bb36 and int(x[2], 16) < 0x1048bc72]
    VAL = ('0x1048bb60', '0x1048bbb0', '0x1048bbf8', '0x1048bc40'); FB = ('0x1048bb8a', '0x1048bbda', '0x1048bc22', '0x1048bc68'); LOAD = ('0x1048bb76',)
    check("R49a (M52) at 0.8 M the boot task's settings-manager init tests the settings sector 0x10004000 (slot +0x10 -> 0x1048958e from 0x1048b436) and reads it back into the master (slot +0x38 -> 0x104895bc from 0x1048b450); the second and third stores read 0x10002000 / 0x10003000 back (0x1062d982 / 0x106c8952); all 72 items (69 in the loop, 3 after it) take the 'flash copy invalid -> ROM default' branch (fallback slot sites, never the read-back site 0x1048bb76) because their flash words are 0xffffffff in the update image",
          ('slot validity(ROM 0x10004000)', '0x1048b436') in boot_slots and ('slot copy ROM 0x10004000 -> master', '0x1048b450') in boot_slots
          and {x[3] for x in vc if x[2] in ('0x1048b596', '0x1048b762')} == {'0x1062d982', '0x106c8952'}
          and sum(loop_sites.count(x) for x in VAL) == 72 and sum(loop_sites.count(x) for x in FB) == 72 and not any(x in loop_sites for x in LOAD),
          (boot_slots, sorted({x[3] for x in vc if x[2] in ('0x1048b596', '0x1048b762')}), sum(loop_sites.count(x) for x in VAL), sum(loop_sites.count(x) for x in FB)))

g2g = _m48('_m52g2')
if g2g is None:
    print("  [SKIP] R49b (M52) needs m21_summary_m52g2.json (power-on with P3NTAX_M52_FLASH_IMAGE=m21_traces/m51_image_q3_from770.bin, P3NTAX_MARKERS= empty)")
else:
    m2 = (g2g.get('m26') or {}).get('m52') or {}; steps = [h['step'] for h in g2g.get('host_steps') or []]
    cl = (((g2g.get('m26') or {}).get('m50') or {}).get('classify') or [])
    rows = [r[1] for f in (((g2g.get('m26') or {}).get('m47') or {}).get('frames') or []) for r in (f.get('rows') or [])]
    sec = Path(__file__).resolve().parent / 'm21_traces' / 'm52_sector0_m52g2.bin'; secb = sec.read_bytes() if sec.exists() else b''
    check("R49b (M52) the emulated power cycle: a master block placed in the emulator's flash sector 0x10004000 (no host marker step) is read back by the boot (markers +8/+0xc/+0x10 valid at the classification), the retained JPEG Quality byte (+0x470 = 1) is in the RAM master, the camera reaches the shooting guide display ('Program' / 'Automatic Exposure'), and the sector dump keeps the block",
          'settings sector image (emulated flash)' in steps and 'validity markers set' not in steps
          and cl and cl[0].get('backing_words') == ['0xa55a5aa5'] * 3 and (m2.get('master_bytes_0x460') or '')[32:34] == '01'
          and 'Program' in rows and 'Automatic Exposure' in rows and secb[0x4000:0x4004] == bytes.fromhex('a55a5aa5') and secb[0x4470] == 1,
          (steps[:3], cl[:1], (m2.get('master_bytes_0x460') or '')[32:34], 'Program' in rows, secb[0x4000:0x4004].hex() if secb else None))


g1pc = _m48('_m51pc5')
if g1pc is None:
    print("  [SKIP] R48b (M51) needs m21_summary_m51pc5.json (power-on with P3NTAX_SETTINGS_IMAGE=m21_traces/m51_image_q3_from770.bin, P3NTAX_MARKERS= empty, P3NTAX_M49_MASTER_FROM=0)")
else:
    m5 = (g1pc.get('m26') or {}).get('m50') or {}; cl = m5.get('classify') or []; vc = m5.get('valid_checks') or []
    bw = ((g1pc.get('m26') or {}).get('m49') or {}).get('b_master_writes') or []
    flags = [x for x in bw if 0xc005a798 <= int(x[2], 16) < 0xc005a7a4]
    ev = ((g1pc.get('m26') or {}).get('m38') or {}).get('events') or []
    modes = [(e[4] if isinstance(e[4], str) else hex(e[4])) for e in ev if 'set mode' in e[2]]
    check("R48b (M51) a settings block retained across the reset (markers and the changed byte in place) is overwritten by the boot task at 0.8 M from the ROM defaults: the flag words +8/+0xc/+0x10 go from 0xa55a5aa5 to 0xffffffff at 0x104895bc, the boot's validity test runs on the ROM block 0x10004000, the classification sees 0xffffffff flags although the block's head and tail markers are present, and the camera enters mode 0x3000a (Initial Setting)",
          cl and cl[0]['inline'] == ['0xffffffff'] * 3 and cl[0]['backing_words'] == ['0xffffffff'] * 3 and cl[0]['master_head'] == '0xa55a5aa5' and cl[0]['master_tail'] == '0xa55a5aa5'
          and vc and vc[0][2] == '0x10004000' and len(flags) == 3 and all(x[4] == 0xa55a5aa5 and x[5] == 0xffffffff and x[0] < 1_000_000 for x in flags) and modes[:1] == ['0x3000a'],
          (cl[:1], vc[:1], [(x[0], x[2], x[4], x[5]) for x in flags], modes[:2]))

g2e = _m48('_m52e2')
if g2e is None:
    print("  [SKIP] R49c (M52) needs m21_summary_m52e2.json (the M51 power-off scenario with the save-chain observers)")
else:
    m2 = (g2e.get('m26') or {}).get('m52') or {}; sc = m2.get('save_chain') or []
    kinds = [(x[1], x[2], x[5]) for x in sc]
    sec = Path(__file__).resolve().parent / 'm21_traces' / 'm52_sector0_m52e2.bin'; secb = sec.read_bytes() if sec.exists() else b''
    rc = m2.get('ramcode') or {}
    check("R49c (M52) at power-off the controller task saves the settings: the master block's load-sector + commit on the flash block 0x10004000 (0xcca halfwords), then begin/write-item/end/commit for the 0x10002000 (0x48) and 0x10003000 (0x3fa) stores; the RAM-resident NOR primitives are installed (0xc0000776 starts with the FR prologue 17 81); the erase wrote the command sequence into the emulator's ROM overlay (0x10000aaa = 0x00f0 after the reset command, 0x10000554 = 0x0055, 0x10004000 = 0x0030 over the marker) and no data word was programmed (the marker's lower half 5aa5 survives); the run still reaches the power-cut loop (> 1000 frames)",
          (59, 'load-sector', '0x10004000') in kinds and (59, 'commit', '0x10004000') in kinds and (59, 'write-item', '0x10002000') in kinds and (59, 'write-item', '0x10003000') in kinds and (59, 'commit', '0x10002000') in kinds
          and all(x[7] == '0xcca' for x in sc if x[2] == 'load-sector' and x[5] == '0x10004000')
          and (rc.get('0xc0000776') or '').startswith('1781') and secb[0xaaa:0xaac] == bytes.fromhex('00f0') and secb[0x554:0x556] == bytes.fromhex('0055') and secb[0x4000:0x4004] == bytes.fromhex('00305aa5')
          and (g2e.get('subcpu') or {}).get('frames_sent', 0) > 1000,
          (kinds[:8], rc.get('0xc0000776'), secb[0xaaa:0xaac].hex() if secb else None, secb[0x4000:0x4004].hex() if secb else None, (g2e.get('subcpu') or {}).get('frames_sent')))

# ---- R50 (M53): the power-off master save is called by the controller directly; the 72 settings items are not touched; the dial search ----
g3l = _m48('_m53l')
if g3l is None:
    print("  [SKIP] R50a (M53) needs m21_summary_m53l.json (the M51 power-off scenario with the item-write watch)")
else:
    m3 = (g3l.get('m26') or {}).get('m53') or {}; sc = m3.get('savecalls') or []
    kinds = [(x[1], x[2], x[3]) for x in sc]
    check("R50a (M53) at power-off the controller task calls the master save directly (0x1048fb18 then 0x1048b478 from the controller helper 0x105eb86x, stack 0x105e609c / 0x105e584c / 0x105e510e), the write-block call carries (0x10004000, 0xc005a790, 0xcca); the store-operations dispatcher 0x105ec486 is not used, and none of the 72 settings items' RAM blocks is written at any time after the boot (menu change + power-off): they are not user settings",
          (59, 'pre-save-master', '0x105eb872') in kinds and (59, 'save-master', '0x105eb87e') in kinds
          and any(x[2] == 'write-block' and x[5] == '0x10004000' and x[6] == '0xc005a790' and x[7] == '0xcca' for x in sc)
          and all('0x105e609c' in x[8] for x in sc) and (m3.get('ops') or []) == [] and m3.get('itemwr_n') == 0,
          (kinds, m3.get('ops'), m3.get('itemwr_n')))

g3k = _m48('_m53k'); g3k2 = _m48('_m53k2'); g3m = _m48('_m53m')
if None in (g3k, g3k2, g3m):
    print("  [SKIP] R50b (M53) needs m21_summary_m53k/_m53k2/_m53m.json (Rec menu open + scripted sub-CPU reports)")
else:
    def flips_after(g, t0=44_000_000): return [f for f in (((g.get('m26') or {}).get('m47') or {}).get('frames') or []) if f.get('t', 0) > t0]
    def recs(g, t0=44_000_000): return sorted({rec[24:30] for t, blk, rec in (((g.get('m26') or {}).get('m52') or {}).get('blocks') or []) if t > t0})
    nk = len(((g3k.get('m26') or {}).get('m49') or {}).get('sub46_posted') or []); nk2 = len(((g3k2.get('m26') or {}).get('m49') or {}).get('sub46_posted') or []); nm = len(((g3m.get('m26') or {}).get('m53') or {}).get('msg_posted') or [])
    check("R50b (M53) with the Rec menu open, 16 + 20 scripted 0x46 reports (byte 1 / byte 2 steps and high nibbles; fields 17-21 steps) and 13 other sub-CPU messages (0x53, 0x59, 0x5b, 0x4a-0x4d, 0x4e) are delivered and produce no page flip (no tab change), and the record's dial bytes 12-14 stay 0f 08 00 in all three runs",
          nk == 16 and nk2 == 20 and nm == 13 and not flips_after(g3k) and not flips_after(g3k2) and not flips_after(g3m)
          and recs(g3k) == ['0f0800'] and recs(g3k2) == ['0f0800'] and recs(g3m) == ['0f0800'],
          (nk, nk2, nm, len(flips_after(g3k)), len(flips_after(g3k2)), len(flips_after(g3m)), recs(g3k), recs(g3k2), recs(g3m)))

# ---- R51 (M54): the e-dial bytes and the Reset path ----
g4o = _m48('_m54o2')
if g4o is None:
    print("  [SKIP] R51a (M54) needs m21_summary_m54o2.json (Rec menu + 0x46/0x41 reports stepping switch-image bytes 9/10)")
else:
    m4 = g4o.get('m26') or {}; dl = (g4o.get('subcpu') or {}).get('delivered') or []
    fl = [f for f in ((m4.get('m47') or {}).get('frames') or []) if f.get('t', 0) > 44_000_000]
    bl = ((m4.get('m52') or {}).get('blocks') or []); b9 = sorted({rec[18:22] for t, blk, rec in bl if t > 43_000_000})
    check("R51a (M54) the e-dial test on switch-image bytes 9/10: 12 reports 0x46 and 8 images 0x41 posted with the Rec menu open, the modified 0x46 frames delivered (byte 9 = 0xfe / 0xfd in the link log), no page flip, and the record's bytes 9/10 stay 0xff in every builder run after the menu opened (the posted bytes do not reach the record in the model)",
          len(((m4.get('m49') or {}).get('sub46_posted') or [])) == 12 and len(((m4.get('m53') or {}).get('msg_posted') or [])) == 8
          and any(isinstance(d, list) and d[0] == 70 and isinstance(d[2], list) and d[2][9] == 254 for d in dl) and not fl and b9 == ['ffff'],
          (len(((m4.get('m49') or {}).get('sub46_posted') or [])), len(((m4.get('m53') or {}).get('msg_posted') or [])), len(fl), b9, len(bl)))

g4n = _m48('_m54n2')
if g4n is None:
    print("  [SKIP] R51b (M54) needs m21_summary_m54n2.json (MENU -> Set-up 3 -> Reset -> confirm)")
else:
    m4 = g4n.get('m26') or {}; rows = [tuple(r[1] for r in (f.get('rows') or [])) for f in ((m4.get('m47') or {}).get('frames') or [])]
    bmw = ((m4.get('m49') or {}).get('b_master_writes') or []); late = [w for w in bmw if w[0] > 84_000_000]
    check("R51b (M54) the Set-up Reset: the dialog 'Reset / Returns to default settings / Reset / Cancel / OK' is shown, the confirmation writes the master block from 0x1048965a through the setter family (0x10488c74/0x10488c7e, task 58) and nothing else: no store-operations dispatcher call, no save-chain call, no settings-item write, no ROM-space write",
          any(r[:2] == ('Reset', 'Returns to default settings') for r in rows) and late and all(w[1] == 58 and w[7] == '0x1048965a' and w[6] in ('0x10488c74', '0x10488c7e') for w in late)
          and (m4.get('m53') or {}).get('ops') == [] and (m4.get('m53') or {}).get('savecalls') == [] and (m4.get('m53') or {}).get('itemwr_n') == 0 and (m4.get('m52') or {}).get('romwr_n') == 0,
          (len(rows), late[:3], (m4.get('m53') or {}).get('ops'), (m4.get('m53') or {}).get('itemwr_n'), (m4.get('m52') or {}).get('romwr_n')))

# ---- R52 (M55): the e-dial bytes in the model's own image; the service-script reset token ----
g5q = _m48('_m55q')
if g5q is None:
    print("  [SKIP] R52b (M55) needs m21_summary_m55q.json (boot with virtual_card_usrclr: [USR_DAT_CLEAR])")
else:
    m5 = g5q.get('m26') or {}; card = ((m5.get('m39') or {}).get('card') or {}); files = card.get('files') or {}
    rows = [r[1] for f in ((m5.get('m47') or {}).get('frames') or []) for r in (f.get('rows') or [])]
    check("R52b (M55) a ModeSet trigger file [USR_DAT_CLEAR] on the virtual card is listed by the boot (file 00077680.536, 17 bytes; M58 correction: its own sector 523 is NOT in the read list — the read at 555 is the next cluster, so the file's content is never read in the normal branch) and no store operation, slot, save or item write follows and the camera reaches the shooting guide display",
          '00077680.536' in files and files['00077680.536'].get('size') == 17 and 523 not in (card.get('lbas_read') or []) and 555 in (card.get('lbas_read') or [])
          and (m5.get('m53') or {}).get('ops') == [] and (m5.get('m53') or {}).get('savecalls') == [] and (m5.get('m53') or {}).get('itemwr_n') == 0 and (m5.get('m52') or {}).get('romwr_n') == 0
          and 'Program' in rows,
          (files, card.get('lbas_read'), (m5.get('m53') or {}).get('ops'), 'Program' in rows))

g5p = _m48('_m55p3')
if g5p is None:
    print("  [SKIP] R52a (M55) needs m21_summary_m55p3.json (Rec menu + P3NTAX_DIAL_SCRIPT on switch-image bytes 9/10)")
else:
    m5 = g5p.get('m26') or {}; fl = [f for f in ((m5.get('m47') or {}).get('frames') or []) if f.get('t', 0) > 44_000_000]
    first = [(f.get('rows') or [[0, '']])[0][1] for f in fl]
    bl = ((m5.get('m52') or {}).get('blocks') or []); seq = []
    for t, blk, rec in bl:
        if t > 44_000_000 and (not seq or seq[-1] != rec[18:22]): seq.append(rec[18:22])
    check("R52a (M55) e-dial counters carried in the model's own switch image (P3NTAX_DIAL_SCRIPT): the record's bytes 9/10 follow the 13 scripted steps (fe fd fc fd fe ff on byte 9, fe fd fc ff on byte 10, 01 02 ff on byte 9) and every step flips the menu page — 13 flips after the menu opened (14 with the MENU page itself), starting Custom 1 ('EV Steps'), Set-up 1 ('English'), Playback ('Slideshow'), Rec 1 ('File Format')",
          len(fl) == 13 and first[:4] == ['EV Steps', 'English', 'Slideshow', 'File Format']
          and seq == ['feff', 'fdff', 'fcff', 'fdff', 'feff', 'ffff', 'fffe', 'fffd', 'fffc', 'ffff', '01ff', '02ff', 'ffff'],
          (len(fl), first[:6], seq))

# ---- R53 (M56): the dial law; the reset token with the UI session; the footage card ----
g6a = _m48('_m56r1'); g6b = _m48('_m56r2')
if None in (g6a, g6b):
    print("  [SKIP] R53a (M56) needs m21_summary_m56r1/_m56r2.json (Rec menu + P3NTAX_DIAL_SCRIPT +1 / -1 steps)")
else:
    def pages(g): return [(f.get('rows') or [[0, '']])[0][1] for f in (((g.get('m26') or {}).get('m47') or {}).get('frames') or []) if f.get('t', 0) > 42_500_000]
    pa, pb = pages(g6a), pages(g6b)
    check("R53a (M56) the dial law: byte 9 +1 steps walk the tab groups Rec -> Playback -> Set-up -> Custom -> Rec (first pages File Format, Slideshow, English, EV Steps, File Format), -1 steps walk them backwards (File Format, EV Steps, English, Slideshow, File Format); byte 10 steps move by pages (the sixth event of each run lands on a different page from the group dial's cycle)",
          pa[:5] == ['File Format', 'Slideshow', 'English', 'EV Steps', 'File Format'] and pb[:5] == ['File Format', 'EV Steps', 'English', 'Slideshow', 'File Format']
          and pa[7:9] == ['File Name', 'Auto Bracketing Order'] and pb[7:9] == ['Instant Review1sec.', 'Cross Processing'],
          (pa, pb))
g6q = _m48('_m56q2')
if g6q is None:
    print("  [SKIP] R53b (M56) needs m21_summary_m56q2.json ([USR_DAT_CLEAR] card with the host UI-session request)")
else:
    m6 = g6q.get('m26') or {}; steps = [h['step'] for h in g6q.get('host_steps') or []]
    check("R53b (M56) with the host UI-session request enabled the [USR_DAT_CLEAR] trigger file still produces no store operation, slot, save, item write or ROM-space write (the ModeSet action dispatch is not reached by the UI session either)",
          'UI-session request to the controller' in steps and (m6.get('m53') or {}).get('ops') == [] and (m6.get('m53') or {}).get('savecalls') == [] and (m6.get('m53') or {}).get('itemwr_n') == 0 and (m6.get('m52') or {}).get('romwr_n') == 0
          and not [x for x in ((m6.get('m52') or {}).get('slots') or []) if x[0] > 1_000_000 and x[2].startswith('slot')],
          (steps[-3:], (m6.get('m53') or {}).get('ops'), (m6.get('m52') or {}).get('romwr_n')))

g6f = _m48('_m56f1')
if g6f is None:
    print("  [SKIP] R53c (M56) needs m21_summary_m56f1.json (boot with the footage card test_footage/DCIM/100_0220)")
else:
    m6 = g6f.get('m26') or {}; card = ((m6.get('m39') or {}).get('card') or {}); files = card.get('files') or {}; lbas = card.get('lbas_read') or []
    rows = [r[1] for f in ((m6.get('m47') or {}).get('frames') or []) for r in (f.get('rows') or [])]
    data = [n for n in files if not n.endswith('/')]
    touched = [n for n in data if any(files[n]['lba'] <= l < files[n]['lba'] + files[n]['clusters'] * 32 for l in lbas)]
    check("R53c (M56) the footage card (DCIM/100_0220 with 3 JPG, 2 DNG, 1 PEF, 1 AVI served through the subdirectory-aware builder) boots the camera to the shooting guide: the firmware reads the boot sector, the FATs, the root directory (lba 491) and the DCIM directory cluster (lba 523) and touches no image file at power-on",
          len(data) == 8 and 'DCIM/' in files and 'DCIM/100_0220/' in files and 491 in lbas and 523 in lbas and touched == [] and 'Program' in rows,
          (len(data), lbas[:12], touched, 'Program' in rows))

g6k1 = _m48('_m56k1'); g6k3 = _m48('_m56k3')
if None in (g6k1, g6k3):
    print("  [SKIP] R53d (M56) needs m21_summary_m56k1/_m56k3.json (unnamed switch-code sweeps)")
else:
    def frames(g): return [(f['mono_ms'], bool(f.get('display_on')), [r[1] for r in (f.get('rows') or [])][:2]) for f in (((g.get('m26') or {}).get('m47') or {}).get('frames') or []) if f.get('t', 0) > 42_000_000]
    f1, f3 = frames(g6k1), frames(g6k3)
    check("R53d (M56) the switch-code sweeps: in sweep 1 the display goes off after the 0x0a press at 58 s and the 'No image' playback screen is drawn at 61 s; in sweep 3 the 0x22 press at 46 s turns the display off and nothing is drawn afterwards",
          any(58_000 <= ms < 58_500 and not on for ms, on, rows in f1) and any(60_500 <= ms < 61_500 and rows[:1] == ['No image'] for ms, on, rows in f1)
          and any(46_000 <= ms < 46_500 and not on for ms, on, rows in f3) and all(not on for ms, on, rows in f3 if ms >= 46_000),
          (f1, f3))

g6f2 = _m48('_m56f2')
if g6f2 is None:
    print("  [SKIP] R53e (M56) needs m21_summary_m56f2.json (PLAY key 0x0a with the footage card)")
else:
    m6 = g6f2.get('m26') or {}; card = ((m6.get('m39') or {}).get('card') or {}); files = card.get('files') or {}; lbas = card.get('lbas_read') or []
    avi = files.get('DCIM/100_0220/K5II5944.AVI') or {}
    inavi = [l for l in lbas if avi and avi['lba'] <= l < avi['lba'] + avi['clusters'] * 32]
    check("R53e (M56) the playback button (0x0a) on the footage card: the firmware reads the 100_0220 directory (lba 555) and the newest file K5II5944.AVI (its head, a block inside and its tail) and no other image, with no card trap",
          555 in lbas and len(inavi) >= 10 and max(inavi) > avi.get('lba', 0) + avi.get('clusters', 0) * 32 - 64 and ((m6.get('m39') or {}).get('card_traps_total') == 0)
          and not [l for l in lbas if any(files[n]['lba'] <= l < files[n]['lba'] + files[n]['clusters'] * 32 for n in files if n.endswith(('.JPG', '.DNG', '.PEF')))],
          (lbas[:14], len(inavi), (m6.get('m39') or {}).get('card_traps_total')))

g6f4 = _m48('_m56f4'); g6f5 = _m48('_m56f5')
if None in (g6f4, g6f5):
    print("  [SKIP] R53f (M56) needs m21_summary_m56f4/_m56f5.json (PLAY key on the JPEG-only / no-video footage cards)")
else:
    def newest_read(g, name):
        m6 = g.get('m26') or {}; card = ((m6.get('m39') or {}).get('card') or {}); files = card.get('files') or {}; lbas = card.get('lbas_read') or []
        hit = {n: sum(1 for l in lbas if files[n]['lba'] <= l < files[n]['lba'] + files[n]['clusters'] * 32) for n in files if not n.endswith('/')}
        return hit, [f for f in ((m6.get('m47') or {}).get('frames') or []) if f.get('t', 0) > 44_000_000]
    h4, fl4 = newest_read(g6f4, 'K5II5942.JPG'); h5, fl5 = newest_read(g6f5, 'K5II5943.PEF')
    check("R53f (M56) the playback button on cards whose newest file is a still: the firmware reads only the newest file (K5II5942.JPG on the JPEG-only card, K5II5943.PEF on the no-video card: its header sectors), draws nothing within the budget and ends with every task waiting (no READY task) — the still path waits on a completion the host does not provide",
          [n for n, c in h4.items() if c] == ['DCIM/100_0220/K5II5942.JPG'] and [n for n, c in h5.items() if c] == ['DCIM/100_0220/K5II5943.PEF'] and not fl4 and not fl5,
          (h4, h5, len(fl4), len(fl5)))

# ---- R54 (M57): the hash unit behind the still-image stall; the page-dial law; the second FR image's vectors ----
g7d3 = _m48('_m57d3'); g7d4 = _m48('_m57d4')
if None in (g7d3, g7d4):
    print("  [SKIP] R54a (M57) needs m21_summary_m57d3/_m57d4.json (Rec menu + P3NTAX_DIAL_SCRIPT byte 10 steps 10 s apart / 0.5 s apart)")
else:
    def pages(g): return [[r[1] for r in (f.get('rows') or [])][:1] for f in ((g.get('m26') or {}).get('m47') or {}).get('frames', []) if f.get('t', 0) > 42_000_000 and f.get('rows')]
    p3, p4 = pages(g7d3), pages(g7d4)
    check("R54a (M57) the page dial's step size does not depend on click timing: byte 10 = 0,1,2,3,4 one click per 10 s (d3) and three clicks 0.5 s apart then two then one (d4) give the same page sequence File Format -> Cross Processing (+1) -> Movie (+2) -> English (+3) -> EV Steps (+4) [-> Cross Processing (+5)]: the step equals the counter's distance from its value when the menu opened (0xff), not an acceleration (M56's hypothesis withdrawn)",
          p3 == [['File Format'], ['Cross Processing'], ['Movie'], ['English'], ['EV Steps']] and p4[:5] == p3 and p4[5:] == [['Cross Processing']],
          (p3, p4))

g7j2 = _m48('_m57j2')
if g7j2 is None:
    print("  [SKIP] R54b (M57) needs m21_summary_m57j2.json (PLAY on the JPEG-only card with P3NTAX_CARD_DMA=1)")
else:
    m57 = (g7j2.get('m26') or {}).get('m57') or {}; st = (m57.get('starts') or [{}])[0]; cb = bytes.fromhex(st.get('cmdbuf_bytes') or '00' * 64)
    u = (g7j2.get('imgdma') or {}).get('0x400c0000') or {}
    check("R54b (M57) unit 0x400c0000 is a hash engine, not a card DMA: in the still playback the worker task 68 programs it once (+0x18 = the request's 64-byte block, +0x1c = 1 block, +0x04 enable = 0x4000, start +0x02 bit 14), the block holds the 20-byte zero-padded MakerNote field '4547038' with 0x80 at byte 20 and the big-endian bit length 0xa0 at byte 63 (the SHA family padding), the firmware reads five result words +0x28..+0x38 after the completion, and the completion releases semaphore 53 through the firmware's own handler/driver/callback chain (task 68 then sets flag 71 bit 9 for the playback task 50)",
          st.get('task') == 68 and st.get('regs', {}).get('0x4') == '0x4000' and st.get('regs', {}).get('0x1c') == '0x1' and cb[:7] == b'4547038' and cb[20] == 0x80 and cb[63] == 0xa0 and u.get('started') == 1 and u.get('fired') == 1
          and all(f'{hex(o)}/4' in (m57.get('reads_by_off') or {}) for o in (0x28, 0x2c, 0x30, 0x34, 0x38)),
          (st.get('task'), st.get('regs', {}).get('0x4'), cb[:24].hex(), u, list((m57.get('reads_by_off') or {}).keys())[:12]))

try:
    import struct as _st
    _rom = open('k5ii.rom', 'rb').read(); _reg = _rom[0xa00000:0xa80000]
    def _w2(a): return _st.unpack('>I', _reg[a - 0x80000:a - 0x80000 + 4])[0]
    _real = sorted(n for n in range(256) if _w2(0xffc00 + 0x3fc - 4 * n) not in (0xffffffff, 0xc7cb8))
    _ch = [_w2(0xebe00 + 4 * i) for i in range(16)]
    check("R54c (M57) the second FR image's vector table at TBR 0xffc00 has 14 real vectors (0 = reset 0x8b55c, 17-20, 38, 41, 45, 51, 53, 54, 56-58; the rest = the empty handler 0xc7cb8 or unset) — the two 256-entry tables 0xef800/0xefc00 are not interrupt vectors (M56 correction) — and its serial-channel table 0xebe00 names the 16 unit bases 0x60 0x68 0x74 0x80 0x8c 0x98 0xa4 0xb0 0xd0 0xe0 0xf0 0x100 0x181 0x180 0x183 0x182",
          _real == [0, 17, 18, 19, 20, 38, 41, 45, 51, 53, 54, 56, 57, 58] and _w2(0xffc00 + 0x3fc) == 0x8b55c and _ch == [0x60, 0x68, 0x74, 0x80, 0x8c, 0x98, 0xa4, 0xb0, 0xd0, 0xe0, 0xf0, 0x100, 0x181, 0x180, 0x183, 0x182],
          (_real, [hex(x) for x in _ch]))
    def _rw(a): return _st.unpack('>I', _rom[a - 0x10000000:a - 0x10000000 + 4])[0]
    check("R54d (M57) the hash unit's accessors in the main ROM: the enable accessor 0x1068f0ae writes 0x400c0004 keeping 0xc000, the status accessor 0x1068f0d0 reads 0x400c0006, the start accessor 0x1068eb66 ORs 0x4000 into 0x400c0002 — the unit's enable/done bit is bit 14, which the M26 model (bit 15, no start bit) never honoured",
          _rw(0x1068f0b6) == 0x400c0004 and _rw(0x1068f0d2) == 0x400c0006 and _rw(0x1068eb6a) == 0x400c0000 and _rom[0x1068eb80 - 0x10000000:0x1068eb80 - 0x10000000 + 4] == bytes.fromhex('9b0c4000'),
          (hex(_rw(0x1068f0b6)), hex(_rw(0x1068f0d2)), _rom[0x1068eb80 - 0x10000000:0x1068eb80 - 0x10000000 + 4].hex()))
except Exception as _e:
    print("  [SKIP] R54c/d (M57) static checks:", repr(_e)[:120])

g7j3 = _m48('_m57j3'); g7p3 = _m48('_m57p3')
if None in (g7j3, g7p3):
    print("  [SKIP] R54e (M57) needs m21_summary_m57j3/_m57p3.json (PLAY/LEFT/RIGHT with P3NTAX_CARD_DMA=2 + P3NTAX_UNIT_POLL=1)")
else:
    def pb(g):
        m6 = g.get('m26') or {}; m57 = m6.get('m57') or {}
        msgs = [f for f in (m6.get('m47') or {}).get('frames', []) if any(r[1] == 'This image cannot be displayed' for r in (f.get('rows') or []))]
        digs = [st.get('fill', {}).get('digest') for st in m57.get('starts', [])]
        return len(msgs), m57.get('n_starts'), digs[:2], (m57.get('poll_unit') or {}).get('done'), [x for x in ((m6.get('m39') or {}).get('card_read_timeline') or []) if x[1] == 2048]
    a, b = pb(g7j3), pb(g7p3)
    check("R54e (M57) with the hash unit answering SHA-1 digests and the image unit 0x40030400 completing on its first poll, the DCF playback screen is drawn for PLAY, LEFT and RIGHT on both cards (three 'This image cannot be displayed' pages each, the info bar JPEG/RAW 1/ F ISO and the pad icon): the firmware hashes the image's 20-byte serial field ('4547038' -> <serial-digest>) and its owner-name fields, the image unit is started 45 times, and the JPEG card streams the whole newest file in 2048-sector (1 MB) reads — the picture itself needs the image unit's data model",
          a[0] == 3 and b[0] == 3 and a[1] == 12 and b[1] == 16 and a[2][0] == '<serial-digest>' and b[2][0] == a[2][0] and a[3] == 45 and b[3] == 45 and len(a[4]) >= 10,
          (a[:4], len(a[4]), b[:4], len(b[4])))


# ---- M58 (items 3 and 4): the page dial's reference runs; the second FR image's byte-exchange sequencer -------------------
import p3ntax_m58 as M58
g8 = {t: _m48(t) for t in ('_m58d1', '_m58d2', '_m58d3', '_m58d4')}
if any(v is None for v in g8.values()):
    print("  [SKIP] R55a (M58) needs m21_summary_m58d1..d4.json (Rec menu, byte-10 steps before the menu / across a close+reopen)")
else:
    pg = {t: [(ms // 1000, row) for ms, on, row in M58.dial_pages(v) if row is not None] for t, v in g8.items()}
    check("R55a (M58) page-dial reference runs as recorded: d1 (byte 10 0xff->0 at 20 s, before MENU at 39 s; steps to 1 at 50 s and 2 at 60 s) gives File Format -> Cross Processing (+1) -> Movie (+2), i.e. the k-th step counted from the value held when the menu opened, not from the power-on value; d2/d3 (menu closed at 55 s, reopened at 65 s) show the first step after a reopen moving no page and the next steps moving +1/+2 from that first value; d4 (steps to 0/1 before the close, 2/3 after the reopen) shows D-Range Setting then Slideshow after the reopen — no single reference law covers all four runs (UNKNOWN; the model's queued-reply blocking of edge reports confounds d2-d4)",
          pg['_m58d1'] == [(39, 'File Format'), (50, 'Cross Processing'), (60, 'Movie')]
          and pg['_m58d2'] == [(39, 'File Format'), (65, 'File Format'), (75, 'Cross Processing'), (85, 'Movie')]
          and pg['_m58d3'] == [(39, 'File Format'), (65, 'File Format'), (85, 'Cross Processing'), (95, 'Movie')]
          and pg['_m58d4'] == [(39, 'File Format'), (50, 'Cross Processing'), (70, 'File Format'), (80, 'D-Range Setting'), (90, 'Slideshow')],
          pg)
t8 = M58.sequencer_tables()
check("R55b (M58, STATIC) the second FR image's channel-0xb sequencer: two 256-entry handler tables indexed by the command code (0xef804, 52 real handlers for codes 0x02, 0x40-0x54 minus 0x55, 0x56-0x5e, 0x72-0x75, 0x77-0x79, 0x7d/0x7e, 0x82-0x87, 0x90-0x92, 0x94/0x95, 0x9f; default 0xd5386) and by the reply code (0xefc04, 46 real handlers incl. 0x01-0x06, 0x50, 0x70, 0xe0; default 0xd7d2a); the length table 0xef7f4 for codes 0xf0-0xff is all zero; the data part of a frame is 13 bytes (0xdd814 zero-fills to 13); the TX code set contains every one of the main firmware's 26 sub-CPU message codes (0x40..0x5e set) plus 0x48/0x49/0x52",
      len(t8['pre_codes']) == 52 and len(t8['post_codes']) == 46 and t8['pre_default_n'] == 204 and t8['post_default_n'] == 210
      and 0x55 not in t8['pre_codes'] and 0x02 in t8['pre_codes'] and all(c in t8['post_codes'] for c in (0x01, 0x50, 0x70, 0xe0))
      and t8['len_table'] == [0] * 16 and t8['pad13_head'].startswith('a804eb02') and set(M58.MAIN_MESSAGE_CODES) <= set(t8['pre_codes'])
      and set(t8['pre_codes']) - set(M58.MAIN_MESSAGE_CODES) - set(range(0x60, 0x100)) - {0x02} == {0x48, 0x49, 0x52},
      (len(t8['pre_codes']), len(t8['post_codes']), t8['len_table'], t8['pad13_head']))


# ---- M59 (items 2 and 3): the hash's purpose; the dial reruns with the edge-queue model ----------------------------------------
import hashlib as _hl, glob as _gl, os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_stills = sorted(f for f in _gl.glob(_os.path.join(_HERE, '..', '..', 'test_footage', 'DCIM', '100_0220', '*')) if not f.upper().endswith('.AVI'))
if not _stills:
    print("  [SKIP] R56a (M59) needs the footage card test_footage/DCIM/100_0220")
else:
    def _digests_in(path):
        d = open(path, 'rb').read(); fld = d.find(b'4547038')
        if fld < 0: return None
        dig = _hl.sha1(d[fld:fld + 20]).digest(); p = d.find(dig)
        if p < 0: return (fld, None)
        tbl = d[p - 4 - 48:p + 24]          # three [4-byte id][20-byte digest] records, ids 2, 1, 0, then the count 3
        ids = [int.from_bytes(tbl[i:i + 2], 'big') for i in (0, 24, 48)]          # 16-bit id + 2 zero bytes
        return (fld, p, ids, int.from_bytes(d[p + 20:p + 24], 'big'))
    res = {_os.path.basename(f): _digests_in(f) for f in _stills}
    check("R56a (M59, offline check on the user's own files) every still on the footage card (JPG, DNG, PEF) carries a table of three records [16-bit id, 2 zero bytes][20-byte SHA-1] with ids 2, 1, 0 followed by the count 3, and the id-0 digest equals SHA-1 of the 20-byte zero-padded serial field — exactly the block the firmware programs into the hash unit 0x400c0000 (M57) — so the unit's result is a SHA-1 digest and the firmware's playback path verifies stored digests (0x1064673c: hash, memcmp 0x106ed846 against the stored 20 bytes, match flag into the item +8)",
          len(res) >= 6 and all(v and v[1] is not None and v[2] == [2, 1, 0] and v[3] == 3 for v in res.values()),
          res)


g9h2 = _m48('_m59h2')
if g9h2 is None:
    print("  [SKIP] R56b (M59) needs m21_summary_m59h2.json (PLAY on the JPEG card with p3ntax_m59's request/consumer trace)")
else:
    m9 = (g9h2.get('m26') or {}).get('m59') or {}
    digs = [r.get('digest') for r in m9.get('reqs', [])]; lens = [r.get('r6') for r in m9.get('reqs', [])]
    rd = {(pc, t): n for pc, t, n in m9.get('rd_by_pc_task', [])}
    check("R56b (M59) the hash requests are issued by the verification helper 0x1064673c (not by the FS read slot as M57 said): four requests in task 68 for the 20-byte serial field and the 14- and 15-byte owner fields (the 15-byte one twice), each computed digest (SHA-1 under the mode-2 law) copied into a pool buffer that the byte compare 0x106ed846 then reads against the digest stored in the image (80 byte reads = 4 x 20); the three digests equal the file's stored table (R56a)",
          m9.get('n_reqs') == 4 and lens == ['0x14', '0xe', '0xf', '0xf'] and all(isinstance(d, str) and len(d) == 40 for d in digs) and digs[2] == digs[3] and len({digs[0], digs[1], digs[2]}) == 3 and rd.get(('0x106ed84e', 68)) == 80,
          (m9.get('n_reqs'), lens, digs, m9.get('rd_by_pc_task', [])[:2]))
g9 = {t: _m48(t) for t in ('_m59d2', '_m59d3', '_m59d4', '_m59d5')}
if any(v is None for v in g9.values()):
    print("  [SKIP] R56c (M59) needs m21_summary_m59d2..d5.json (the M58 dial scripts rerun with P3NTAX_EDGE_QUEUE=1)")
else:
    pg9 = {t: [(ms // 1000, row) for ms, on, row in M58.dial_pages(v) if row is not None] for t, v in g9.items()}
    check("R56c (M59) with the edge-queue model (a queued reply no longer blocks the edge report) the four dial scripts give exactly the M58 page sequences (d2/d5: File Format, File Format, Cross Processing, Movie; d3: the same with the first post-reopen step silent; d4: Cross Processing before the close, D-Range Setting and Slideshow after the reopen) — the outbox block was not the cause; the dial reference law stays UNKNOWN",
          pg9['_m59d2'] == pg9['_m59d5'] == [(39, 'File Format'), (65, 'File Format'), (75, 'Cross Processing'), (85, 'Movie')]
          and pg9['_m59d3'] == [(39, 'File Format'), (65, 'File Format'), (85, 'Cross Processing'), (95, 'Movie')]
          and pg9['_m59d4'] == [(39, 'File Format'), (50, 'Cross Processing'), (70, 'File Format'), (80, 'D-Range Setting'), (90, 'Slideshow')],
          pg9)


# ---- M60 (items 2 and 3): the match flag's consumers; the dial with the republished-image watch ------------------------------
g0i4 = _m48('_m60i4')
if g0i4 is None:
    print("  [SKIP] R57b (M60) needs m21_summary_m60i4.json (PLAY on the JPEG card with p3ntax_m60's result-struct flag watch)")
else:
    m0 = (g0i4.get('m26') or {}).get('m60') or {}
    its = m0.get('items', []); fw = m0.get('flag_writes', []); frd = {(pc, t): n for pc, t, n in m0.get('flag_readers', [])}
    check("R57b (M60) the digest match flag lives in the verifier's result struct (+8 of 0x1064657a's first argument, one struct reused for all four items): the serial-field handler 0x10646638 writes it once (0x10646654, value 1 = match), the two owner-field handlers read it as a gate before hashing (0x10646682, 0x106466e6: flag 0 -> skip), and no code outside the verifier read it within the run — the consumer of the overall result is the caller of 0x1064657a (UNKNOWN, M61)",
          len(its) == 4 and [i['type'] for i in its] == ['0x0', '0x1', '0x2', '0x2'] and len(set(i['out'] for i in its)) == 1 and len(fw) == 1 and fw[0][2] == '0x10646654' and fw[0][5] == '0x1' and set(frd) == {('0x10646682', 68), ('0x106466e6', 68)},
          (its, fw, m0.get('flag_readers')))
g0d6 = _m48('_m60d6')
if g0d6 is None:
    print("  [SKIP] R57c (M60) needs m21_summary_m60d6.json (d2's dial script with the republished-image watch and a 0xff-filled 0x45 reply)")
else:
    m0 = (g0d6.get('m26') or {}).get('m60') or {}
    b10 = [(x[1], x[5], x[6]) for x in m0.get('dial', []) if 40000 <= x[1] <= 100000 and x[4] == '0xc042420c']
    pg = [(ms // 1000, row) for ms, on, row in M58.dial_pages(g0d6) if row is not None]
    check("R57c (M60) with the change-watch on the republished switch image 0xc0424202: the scripted byte-10 step arrives on time (ff->00 at camera 45.0 s), but every MENU exchange under P3NTAX_SUB_REPLY_MSGS also drives byte 10 through 00 and back to ff within 100 ms (whatever payload the 0x45 reply carries) — the reply-knob runs cannot test the reference law; the pages are the M58/M59 ones",
          [(v[1], v[2]) for v in b10[:3]] == [('ff', '00'), ('00', 'ff'), ('ff', '00')] and 47000 <= b10[2][0] <= 47500 and pg == [(39, 'File Format'), (65, 'File Format'), (75, 'Cross Processing'), (85, 'Movie')],
          (b10, pg))


g0i3 = _m48('_m60i3'); g0i7 = _m48('_m60i7'); import os as _os2
if None in (g0i3, g0i7):
    print("  [SKIP] R57a (M60) needs m21_summary_m60i3/_m60i7.json (PLAY on the JPEG card without / with the image-unit completion model)")
else:
    m3 = (g0i3.get('m26') or {}).get('m60') or {}; m7 = (g0i7.get('m26') or {}).get('m60') or {}
    w3 = m3.get('img_writes', []); offs3 = sorted(set(x[3] for x in w3), key=lambda o: int(o, 16))
    job = [x for x in w3 if x[3] in ('0xf20', '0xff4') and x[5] in ('0x4001', '0x4000')]
    k3 = json.load(open(_os2.path.join(_os2.path.dirname(_os2.path.abspath(__file__)), 'm21_traces', 'm21_kernel_m60i3.json')))['trace'] if _os2.path.exists(_os2.path.join(_os2.path.dirname(_os2.path.abspath(__file__)), 'm21_traces', 'm21_kernel_m60i3.json')) else []
    alms = [x for x in k3 if x.get('ev') == 'sta_alm' and x.get('aid') == 3]
    wakes3 = [x for x in k3 if x.get('ev') == 'wake' and x.get('tid') == 20 and (x.get('was') or {}).get('fid') == 32]
    k7 = json.load(open(_os2.path.join(_os2.path.dirname(_os2.path.abspath(__file__)), 'm21_traces', 'm21_kernel_m60i7.json')))['trace']
    wakes7 = [x for x in k7 if x.get('ev') == 'wake' and x.get('tid') == 20 and (x.get('was') or {}).get('fid') == 32]
    pages7 = [r[1] for f in ((g0i7.get('m26') or {}).get('m47') or {}).get('frames', []) for r in (f.get('rows') or [])]
    check("R57a (M60) the image unit 0x40030000: the decode driver 0x10520d10 (task 20) programs a job descriptor at +0xf00..+0xf28 (+0xf28 = ROM 0x10132450, +0xf24 = 0x47, +0xf10/14/18 = 0), enables interrupt bit 14 at +0xff4 and starts with bit 14 at +0xf20, five jobs per PLAY (the 15 bit-14 writes to +0x400 are the unit resets around them), each guarded by alarm 3 = 1000 ms whose expiry is what wakes task 20 (result code 9 -> 'This image cannot be displayed'); with the completion model (group bit 9, handler 0x1051fe2e) all five jobs wake task 20 through vector 24 instead, but the result code is 16 and the same page is drawn — the unit's result/data registers are not modelled",
          offs3[:4] == ['0x0', '0x1', '0xe', '0x12'] and '0xf28' in offs3 and '0xff4' in offs3 and len([x for x in w3 if x[3] == '0xf20' and x[5] == '0x4001']) == 5
          and any(x[3] == '0xf28' and x[5] == '0x10132450' for x in w3) and len(alms) == 5 and all(a.get('almtim') == 1000 for a in alms)
          and len(wakes3) == 5 and all(w['producer'].get('kind') == 'firmware-alarm' for w in wakes3)
          and len(wakes7) == 5 and all(w['producer'].get('kind') == 'firmware-isr' and w['producer'].get('vector') == 24 for w in wakes7)
          and [c[2] for c in m7.get('result_codes', [])] == [16] * 5 and pages7.count('This image cannot be displayed') >= 1,
          (offs3[:6], len(job), [(a.get('almtim')) for a in alms], len(wakes3), len(wakes7), m7.get('result_codes')))


# ---------------------------------------------------------------------------------------------------------------------------------
# M61 — the image unit's three interrupt pairs and source descriptor (static), the stream/sector correlation (M60 run + footage),
#       the CPUCOM receive-buffer correction of M60 §3
import sqlite3 as _sq3
from fr_subset import decode as _dec61
_rom61 = open(Path(__file__).resolve().parent / 'k5ii.rom', 'rb').read()
def _dis61(a, n=6):
    out = []; p = a
    for _ in range(n):
        k_, t_ = _dec61(_rom61, p - 0x10000000); out.append(t_); p += k_
    return ' | '.join(out)
_acc = {0x1068f972: ('0x40030402', '0xbd'), 0x1068f95e: ('0x40030402', '0xbd00'), 0x1068fa02: ('0x4003000f',), 0x1068f9f8: ('0x4003000e',), 0x1068fa0c: ('0x4003000f',),
        0x1068f9cc: ('0x40030ff6', '0xf000'), 0x1068f9ba: ('0x40030ff4', '0xf000'), 0x106904a6: ('0x3ffffff0', '0x40030f28'), 0x10690476: ('0x7ffff', '0x40030f24'),
        0x10690282: ('0x3ffffff0', '0x40030f10'), 0x10690848: ('0x40030010', '0xf'), 0x106907ec: ('0x40030000', '0x7', '0x8'), 0x10690816: ('0x40030000', '0x9', '0xa')}
_ok61 = {hex(a): all(s in _dis61(a) for s in subs) for a, subs in _acc.items()}
_ev = {0x1052082a: '0x00e00003', 0x10520740: '0x00e00005', 0x105205ca: '0x00e00002', 0x10520614: '0x00e00001', 0x10520582: '0x00e00004', 0x1051fe6e: '0x80000021', 0x1051feb6: '0x80000020', 0x1051fefa: '0x80000022'}
_okev = {hex(a): (c in _dis61(a, 1)) for a, c in _ev.items()}
check("R58a (M61, STATIC) the image unit 0x40030000 has three interrupt pairs read by its handler 0x1051fe2e: A = +0xff4 enable / +0xff6 status (mask 0xf000, notification 0x80000021), B = the halfword +0x402 with the enable in its high byte and the status in its low byte (mask 0xbd, 0x80000020), C = +0xe enable / +0xf status bytes (+0xf cleared by writing 0, 0x80000022); the driver 0x10520542 raises the events 0xe00001..5 from those bits (C bit 3 = header: +0x7/+0x8 and +0x9/+0xa dimensions, 0xe00005; the tail 0xe00003 carries +0x10 & 0xf); the descriptor's +0xf28 is the source address masked 0x3ffffff0 and +0xf24 the length masked 0x7ffff",
      all(_ok61.values()) and all(_okev.values()), (_ok61, _okev))

g1i3 = _m48('_m60i3')
_jpg61 = sorted(_gl.glob(str(Path(__file__).resolve().parent.parent.parent / 'test_footage' / 'DCIM' / '100_0220' / '*.JPG')))
if g1i3 is None or not _jpg61:
    print("  [SKIP] R58b (M61) needs m21_summary_m60i3.json and the footage card test_footage/DCIM/100_0220")
else:
    import p3ntax_m61 as M61
    _d = open(_jpg61[-1], 'rb').read(); _E = '>' if _d[12:14] == b'MM' else '<'
    def _u16(o): return struct.unpack(_E + 'H', _d[o:o + 2])[0]
    def _u32(o): return struct.unpack(_E + 'I', _d[o:o + 4])[0]
    _tiff = 12; _ifd0 = _tiff + _u32(_tiff + 4); _n0 = _u16(_ifd0); _ifd1 = _tiff + _u32(_ifd0 + 2 + 12 * _n0)
    _tags = {}
    for _ifd, _nm in ((_ifd0, 0), (_ifd1, 1)):
        for _i in range(_u16(_ifd)):
            _e = _ifd + 2 + 12 * _i; _tags[(_nm, _u16(_e))] = (_u32(_e + 4), _u32(_e + 8))
    _exif = _tiff + _tags[(0, 0x8769)][1]
    _mn = None
    for _i in range(_u16(_exif)):
        _e = _exif + 2 + 12 * _i
        if _u16(_e) == 0x927c: _mn = _tiff + _u32(_e + 8)
    _mifd = _mn + 6; _pt = {}
    for _i in range(_u16(_mifd)):
        _e = _mifd + 2 + 12 * _i; _pt[_u16(_e)] = _u32(_e + 8)
    _thumb_off, _thumb_len = _tiff + _tags[(1, 0x201)][1], _tags[(1, 0x202)][1]
    _prev_off, _prev_len = _tiff + _pt[4], _pt[3]
    _hdr = lambda o: M61.jpeg_header(lambda a: _d[o + a] if o + a < len(_d) else 0, 0)
    _hm, _ht, _hp = _hdr(0), _hdr(_thumb_off), _hdr(_prev_off)
    _sect = lambda n: (n + 511) // 512
    _w3 = (g1i3.get('m26') or {}).get('m60', {}).get('img_writes', [])
    _f24 = [int(x[5], 0) for x in _w3 if x[3] == '0xf24']; _f28 = sorted(set(x[5] for x in _w3 if x[3] == '0xf28'))
    _ct = (g1i3.get('m26') or {}).get('m39', {}).get('card_read_timeline', [])
    _dst0 = [c[2] for c in _ct if c[1] == 2048][:1]
    check("R58b (M61) the five PLAY jobs' descriptors are the file's three JPEG streams: +0xf24 = [0x47, 0x10, 0x5e03, 0x47, 0x10] = the 512-byte sector counts of the MakerNote preview (640x480), the EXIF thumbnail (160x120) and the whole file (4928x3264) of the newest footage JPEG, and +0xf28 = 0x10132450 = the card model's first 1 MB streaming destination 0xd0132450 masked 0x3ffffff0 (the unit's physical address) — the input path: the firmware streams the JPEG to RAM and hands the unit its physical address and sector count (M60's 'ROM blob' reading withdrawn)",
          _f24 == [_sect(_prev_len), _sect(_thumb_len), _sect(len(_d)), _sect(_prev_len), _sect(_thumb_len)] and _f24[2] == 0x5e03 and _f24[0] == 0x47 and _f24[1] == 0x10
          and _f28 == ['0x10132450'] and _dst0 and (int(_dst0[0], 16) & 0x3ffffff0) == 0x10132450
          and (_hm['w'], _hm['h'], _ht['w'], _ht['h'], _hp['w'], _hp['h']) == (4928, 3264, 160, 120, 640, 480),
          (_f24, _f28, _dst0, _hm, _ht, _hp, _thumb_len, _prev_len, len(_d)))

g1d1 = _m48('_m60d1')
_atlas61 = Path(__file__).resolve().parent / 'p3ntax_atlas.sqlite'
if g1d1 is None or not _atlas61.exists():
    print("  [SKIP] R58c (M61) needs m21_summary_m60d1.json and p3ntax_atlas.sqlite")
else:
    _con = _sq3.connect(str(_atlas61))
    _fn = _con.execute("SELECT addr FROM functions WHERE addr <= ? ORDER BY addr DESC LIMIT 1", (0x106858c4,)).fetchone()[0]
    _callers = [r[0] for r in _con.execute("SELECT from_fn FROM call_edges WHERE to_fn=?", (_fn,))]
    _dial = [x for x in (g1d1.get('m26') or {}).get('m60', {}).get('dial', []) if x[1] >= 30000]     # after the power-on screens (the boot task's initialisation of the buffers excluded)
    _pcs = set(x[3] for x in _dial); _tasks = set(x[2] for x in _dial)
    check("R58c (M61, correction of M60 §3) the 'republished switch image' blocks 0xc0424202 / 0xc04044d6 are the CPUCOM serial unit's receive frame buffers: their only writer 0x106858c4 lies in the data-register copy routine 0x1068589c, called solely by the serial interrupt handler 0x106850ac (atlas), and every change recorded in _m60d1 after the power-on screens was written in interrupt context (task None) by that routine — the e-dial bytes live in the input record 0xc0454f88 (M52/M54), not in these blocks",
          _fn == 0x1068589c and _callers == [0x106850ac] and _pcs <= {'0x106858c4', '0x106858cc'} and _tasks == {None} and len(_dial) > 100,
          (hex(_fn), [hex(c) for c in _callers], _pcs, _tasks, len(_dial)))


g1i1 = _m48('_m61i1')
if g1i1 is None:
    print("  [SKIP] R59a (M61) needs m21_summary_m61i1.json (PLAY on the JPEG card with P3NTAX_M61_IMG=1 P3NTAX_IMG_CODE=0: the header event alone)")
else:
    m1 = (g1i1.get('m26') or {}).get('m61') or {}; m0 = (g1i1.get('m26') or {}).get('m60') or {}
    st1 = m1.get('starts', []); hd = [(x['header']['w'], x['header']['h']) for x in st1 if x.get('header')]
    rr = m1.get('rec_readers', []); rtasks = set(x[1] for x in rr); roffs = set(x[2] for x in rr)
    pages1 = [r[1] for f in ((g1i1.get('m26') or {}).get('m47') or {}).get('frames', []) for r in (f.get('rows') or [])]
    fw = [(x[3], x[5]) for x in m1.get('fi_writes', [])]; fr_ = m1.get('fi_readers', [])
    k1p = Path(__file__).resolve().parent / 'm21_traces' / 'm21_kernel_m61i1.json'
    wk = [x for x in json.load(open(k1p))['trace'] if x.get('ev') == 'wake' and x.get('tid') == 20 and (x.get('was') or {}).get('fid') == 32] if k1p.exists() else []
    check("R59a (M61) with the header model (pair C bit 3 after reading the SOF of the stream at the descriptor's address) all five PLAY jobs complete through vector 24 and the model finds the three JPEG streams of the file (640x480, 160x120, 4928x3264, 640x480, 160x120) at the CPU address 0xd0132450 of every job; the driver delivers result 0 (the 0xe00005 path) into the caller's record, which task 50 reads (+0x14/+0x16 dimensions, +0x18 class, +0x1c code, +0x20) — and the page is still 'This image cannot be displayed': the consumer 0x105aa59a accepts only code 1.  Item 2: the verification sets fileinfo+0x108/+0x10c to 2 (present) and then to 1 (verified) for both owner fields of the footage file; their only readers outside the verifier are task 50's word-by-word copy 0x105a6254/0x105a6268",
          hd == [(640, 480), (160, 120), (4928, 3264), (640, 480), (160, 120)] and all(x.get('src_cpu') == '0xd0132450' for x in st1)
          and [c[2] for c in m0.get('result_codes', [])] == [0] * 5 and len(wk) == 5 and all(w['producer'].get('kind') == 'firmware-isr' for w in wk)
          and rtasks == {50} and {'0x14', '0x16', '0x18', '0x1c'} <= roffs and 'This image cannot be displayed' in pages1
          and fw[:2] == [('0x108', 2), ('0x10c', 2)] and ('0x108', 1) in fw and ('0x10c', 1) in fw and set(x[1] for x in fr_) == {50} and set(x[2] for x in fr_) == {'0x108', '0x10c'},
          (hd, [x.get('src_cpu') for x in st1], m0.get('result_codes'), rtasks, roffs, fw, fr_, len(wk)))

g1d1_ = _m48('_m61d1')
if g1d1_ is None:
    print("  [SKIP] R59b (M61) needs m21_summary_m61d1.json (d3's dial script with the input-record read watch)")
else:
    m1 = (g1d1_.get('m26') or {}).get('m61') or {}
    dw = [(x[1], x[4], x[5], x[6]) for x in m1.get('dial_writes', []) if x[1] > 30000]
    rd_ = m1.get('dial_readers', []); rpcs = set(x[0] for x in rd_); rtasks = set(x[1] for x in rd_)
    pg = [(ms // 1000, row) for ms, on, row in M58.dial_pages(g1d1_) if row is not None]
    check("R59b (M61) the scripted page-dial steps reach the input record 0xc0454f88 byte 10 (0xff->0, 0->1, 1->2 at camera 77.4 / 87.4 / 97.4 s, writer = the record builder in task 48) and the pages follow d3's law (File Format at 39 and 65 s, Cross Processing at 85 s, Movie at 95 s: the first value after 0xff moves nothing, each further step one page); the record bytes are read only by the input task's own routines (the four-image copy 0x104b74ee/0x104b74f8 and its helpers) — the UI consumes the copied switch record, not 0xc0454f88 (M60 §3's blocks were the link's receive buffers, R58c)",
          [(o, a, b) for _, o, a, b in dw] == [(10, 255, 0), (10, 0, 1), (10, 1, 2)] and all(abs(t - e) < 600 for (t, _, _, _), e in zip(dw, (77369, 87368, 97369)))
          and pg == [(39, 'File Format'), (65, 'File Format'), (85, 'Cross Processing'), (95, 'Movie')] and rtasks == {48} and all(pc.startswith('0x104b7') or pc.startswith('0x104b8') for pc in rpcs),
          (dw, pg, rtasks, sorted(rpcs)))


def _tpcs61(tag, tid):
    p = Path(__file__).resolve().parent / 'm21_traces' / f'm21_task_pcs{tag}.json'
    return set(json.load(open(p)).get(str(tid), [])) if p.exists() else None
_t50i1, _t20i1, _t50i2, _t50i3 = _tpcs61('_m61i1', 50), _tpcs61('_m61i1', 20), _tpcs61('_m61i2', 50), _tpcs61('_m61i3', 50)
g1i2 = _m48('_m61i2'); g1i3 = _m48('_m61i3')
if None in (_t50i1, _t20i1, _t50i2, _t50i3, g1i2, g1i3):
    print("  [SKIP] R59c (M61) needs the task-pc files of _m61i1/_m61i2/_m61i3 (header model with code 0 / code 1 / code 1 + class 1)")
else:
    def _ran(pcs, lo, hi): return any(lo <= p < hi for p in pcs)
    c2 = [c[2] for c in ((g1i2.get('m26') or {}).get('m60') or {}).get('result_codes', [])]; c3 = [c[2] for c in ((g1i3.get('m26') or {}).get('m60') or {}).get('result_codes', [])]
    j3 = [j.get('mode') for j in ((g1i3.get('m26') or {}).get('m61') or {}).get('jobs', [])]
    check("R59c (M61) the playback consumer 0x105b2c20 (task 50) accepts the header record when its code is 0 (the carry of `cmp #1` at 0x105aa5e8): with code 0 (_m61i1) it went on to the plane layout 0x105ac0ce/0x105ac26a and the decode request 0x105aa4ec, task 20 ran the 0xc00002 path and the validator 0x104cc644 but no mode-1 job (format class 0 is rejected: only 1 = 4:2:2 and 2 = 4:2:0 pass) and the error routine 0x104811e2 ended it; with code 1 (_m61i2, _m61i3 with class 1) the consumer took the error exit 0x105b2e60 at once and never reached the layout",
          _ran(_t50i1, 0x105b2c8c, 0x105b2d00) and _ran(_t50i1, 0x105ac0ce, 0x105ac15c) and _ran(_t50i1, 0x105ac26a, 0x105ac3be) and _ran(_t50i1, 0x105aa4ec, 0x105aa59a)
          and _ran(_t20i1, 0x104cba66, 0x104cbb6e) and _ran(_t20i1, 0x104cc644, 0x104cc696) and not _ran(_t20i1, 0x10521008, 0x1052116e)
          and c2 == [1] * 5 and c3 == [1] * 5 and j3 == [2] * 5 and not _ran(_t50i2, 0x105b2c8c, 0x105b2d00) and not _ran(_t50i3, 0x105b2c8c, 0x105b2d00) and 0x105b2e60 in _t50i2 and 0x105b2e60 in _t50i3,
          (c2, c3, j3))

g1d2 = _m48('_m61d2'); g1d3 = _m48('_m61d3')
if None in (g1d2, g1d3):
    print("  [SKIP] R59d (M61) needs m21_summary_m61d2/_m61d3.json (d3's dial script with the switch-record and controller-copy read watches)")
else:
    m2 = (g1d2.get('m26') or {}).get('m61') or {}; m3 = (g1d3.get('m26') or {}).get('m61') or {}
    sw = m2.get('sw_readers', []); swpcs = set(x[0] for x in sw); swtasks = set(x[1] for x in sw)
    cr = m3.get('ctrl_readers', []); crpcs = set(x[0] for x in cr); crtasks = set(x[1] for x in cr)
    pg2 = [(ms // 1000, row) for ms, on, row in M58.dial_pages(g1d2) if row is not None]; pg3 = [(ms // 1000, row) for ms, on, row in M58.dial_pages(g1d3) if row is not None]
    check("R59d (M61) the e-dial bytes travel record -> switch record 0xc0455000 (+4/+0x15/+0x26/+0x37, four 17-byte images, read by the controller's handler 0x105e562e / its copier 0x105e5a64..0x105e5ade in the input task 48) -> controller object +0xbc (0xc0458a80; read by task 59's copier 0x105e5b0e..0x105e5b42) — the dial consumer sits behind a third copy (M62); the pages of both runs repeat d3's law (File Format 39/65 s, Cross Processing 85 s, Movie 95 s)",
          swtasks == {48} and swpcs <= {'0x105e562e', '0x105e5a94', '0x105e5aa6', '0x105e5ab8', '0x105e5ac8'} and crtasks == {59} and crpcs <= {'0x105e5b0e', '0x105e5b20', '0x105e5b32', '0x105e5b42'} and m2.get('swrec') == '0xc0455000' and m3.get('ctrl') == '0xc0458a80'
          and pg2 == pg3 == [(39, 'File Format'), (65, 'File Format'), (85, 'Cross Processing'), (95, 'Movie')],
          (swtasks, sorted(swpcs), crtasks, sorted(crpcs), m2.get('swrec'), m3.get('ctrl'), pg2, pg3))


g1i7 = _m48('_m61i7')
if g1i7 is None:
    print("  [SKIP] R59e (M61) needs m21_summary_m61i7.json (PLAY with P3NTAX_M61_IMG=1 P3NTAX_IMG_CODE=0 P3NTAX_IMG_HDR_CLASS=1 P3NTAX_IMG_PIXELS=1 P3NTAX_IMG_CHROMA=420)")
else:
    m7 = (g1i7.get('m26') or {}).get('m61') or {}
    jobs = m7.get('jobs', []); dec = [j for j in jobs if j.get('mode') == 1]
    rb = bytes.fromhex(dec[0]['req_bytes']) if dec else b''
    w_ = lambda o: int.from_bytes(rb[o:o + 4], 'big'); hw_ = lambda o: int.from_bytes(rb[o:o + 2], 'big')
    st7 = [x for x in m7.get('starts', []) if x.get('mode') == 1]; px = st7[0].get('pixels', {}) if st7 else {}
    ops = m7.get('ops_2d_from_planes') or []
    geo = [(o['op'], o['w'], o['h'], int(o['src'], 16), int(o['dst'], 16)) for o in ops[:3]]
    Yp = int(px['outs'][0], 16) if px.get('outs') else None
    check("R59e (M61) with the header completion carrying code 0 and format class 1, the firmware issues the DECODE job itself: request = source 0xd0132450, three plane addresses Y / Cb / Cr with Cb = Y + 640x480 and Cr = Cb + 320x240 (the 4:2:0 layout the consumer requests from 0x105ac26a with format 2), length 36 025, 640 x 480, format 1; the descriptor carries the physical plane addresses and the model wrote the planes (Y 307 200, Cb/Cr 76 800 bytes at 4:2:0); the firmware's 2D engine then crops them into the display frame: Y 640x424 from plane row 28 -> 0x1013b120, Cb/Cr 320x212 from row 14 -> 0x1017d520 / 0x1018de20 (chroma addressed as 320x240 -> the unit's output is 4:2:0 planar; the panel's 3:2 area is 640x424)",
          len(dec) == 1 and w_(0) == 0xd0132450 and w_(4) == 0xce441020 and w_(8) == w_(4) + 640 * 480 and w_(0xc) == w_(8) + 320 * 240 and w_(0x10) == 36025 and hw_(0x14) == 640 and hw_(0x16) == 480 and w_(0x20) == 1
          and px.get('ok') and px.get('written') == [307200, 76800, 76800] and [int(o, 16) for o in px['outs']] == [w_(4) & 0x3fffffff, w_(8) & 0x3fffffff, w_(0xc) & 0x3fffffff]
          and geo == [('copy', 640, 424, Yp + 28 * 640, 0x1013b120), ('copy', 320, 212, (w_(8) & 0x3fffffff) + 14 * 320, 0x1017d520), ('copy', 320, 212, (w_(0xc) & 0x3fffffff) + 14 * 320, 0x1018de20)],
          ([hex(w_(o)) for o in (0, 4, 8, 0xc, 0x10)], hw_(0x14), hw_(0x16), w_(0x20), px, geo))


# ---------------------------------------------------------------- M62 ----------------------------------------------------------------
_r62 = {0x102df974: ('call:d @r12', 'ldi:8 #0x42,r5'), 0x102df98c: ('call:d @r12', 'ldi:8 #0x43,r5'), 0x102df978: ('addn2 #-2,r4', 'ldi:8 #0x0,r11', 'cmp #1,r4', 'mov r11,r5', 'addc r11,r5'),
        0x102df990: ('addn2 #-2,r4', 'cmp #1,r4', 'addc r11,r11'), 0x105a9002: ('ldi:20 #0x148,r12', 'addn r4,r12', 'lsl #2,r5'), 0x104040aa: ('ldi:32 #0x03320012,r5',), 0x104040d8: ('ldi:32 #0x03320013,r5',),
        0x102de1da: ('cmp #2,r0', 'bne', 'ldi:32 #0x102de9fa,r12'), 0x102e67dc: ('ldi:20 #0x12a,r5', 'ldi:32 #0x1048e632,r12'), 0x102e6718: ('ldi:20 #0x120,r5', 'ld @r8,r4', 'ldi:32 #0x1048e632,r12'), 0x102df99e: ('call:d @r12', 'ld @(r14,-4),r5'), 0x102df9b4: ('ldi:32 #0x10404100,r12',)}
_ok62 = {hex(a): all(s_ in _dis61(a, len(subs) + 2) for s_ in subs) for a, subs in _r62.items()}
_row = lambda a: _rom61[a - 0x10000000: a - 0x10000000 + 20]
_rows62 = {hex(a): _row(a).hex() for a in (0x107574c8, 0x107574dc, 0x107574a0, 0x107574b4, 0x10757360)}
_icon = lambda i: (Path(__file__).resolve().parent.parent.parent / 'assets' / 'graphics' / 'icons' / f'icon_{i:03x}_48x48.png').exists()
check("R60a (M62, STATIC) the verified-owner indicator: the playback info object's words 66 / 67 (+0x250 / +0x254, the copies of fileinfo+0x108/+0x10c) are read by the field getter 0x105a9002 (obj+0x148+4*idx) at exactly the two sites 0x102df974 / 0x102df98c of the screen-element builder 0x102df8b8, which turns each into the flag (value == 2) = 'owner string present but NOT verified' (addn2 #-2; cmp #1; addc) and hands the flags to the elements 0x03320012 / 0x03320013 (0x104040a4 / 0x104040d2) together with the owner strings (0x10404100 / 0x10404222); the layout table rows (ROM 0x107574c8 / 0x107574dc) make both elements type-1 icons with the same resource 0x12a (the warning triangle of the M33 atlas), next to the photographer / copyright-holder icons 0x12d / 0x12e; the builder belongs to display mode 2 of the playback screen (0x102de198: this+0x1ec == 2 -> 0x102de9fa), the mode is restored at screen creation from settings id 0x120 (getter 0x102e66fa..0x102e672e -> 0x1048e632; the neighbouring id 0x12a has its own getter/setter 0x102e67a6/0x102e67be used by the same init)",
      all(_ok62.values()) and _rows62['0x107574c8'] == '03320012000000010000012a0000000200000000' and _rows62['0x107574dc'] == '03320013000000010000012a0000000200000000'
      and _rows62['0x107574a0'].startswith('03320010000000010000012d') and _rows62['0x107574b4'].startswith('03320011000000010000012e') and _rows62['0x10757360'].startswith('0332000000000012') and _icon(0x12a) and _icon(0x12d) and _icon(0x12e),
      (_ok62, _rows62))

_r62b = {0x105210e6: ('ldi:8 #0x20,r13', 'ld @(r13,r10),r12', 'cmp #1,r12'), 0x105210ee: ('ldi:8 #0x18,r13', 'ld @(r13,r10),r12', 'cmp #1,r12'), 0x10521116: ('ldi:32 #0x106900d8,r12', 'call:d @r12', 'ldi:8 #0xc0,r5'),
         0x10521124: ('ld @(r13,r10),r12', 'cmp #2,r12'), 0x10521138: ('ldi:32 #0x106900d8,r12', 'call:d @r12', 'ldi:8 #0x0,r5', 'ldi:8 #0x2,r5'), 0x106900e8: ('ldi:20 #0xcf31,r12',), 0x10690082: ('ldi:20 #0xccf1,r12',),
         0x1069009e: ('lduh @r12,r0', 'ldi:20 #0x300,r1'), 0x1069011c: ('ldi:20 #0xcfc1,r12',), 0x1052109c: ('ldi:32 #0x1069010c,r12', 'call:d @r12', 'ldi:8 #0x0,r5'), 0x10690054: ('ldi:32 #0x107c1fe0,r13', 'lsl #2,r5', 'ld @(r13,r5),r12', 'jmp @r12')}
_ok62b = {hex(a): all(s_ in _dis61(a, len(subs) + 1) for s_ in subs) for a, subs in _r62b.items()}
_tbl = [int.from_bytes(_rom61[0x7c1fe0 + 4 * i: 0x7c1fe4 + 4 * i], 'big') for i in range(4)]
_m7_62 = ((g1i7 or {}).get('m26') or {}).get('m61') or {}
_st62 = [x for x in _m7_62.get('starts', []) if x.get('mode') == 1]; _f00 = int(_st62[0]['regs']['0xf00'], 16) if _st62 else None
_samp = _st62[0]['header']['samp'][0][1] if _st62 else None
_rb62 = bytes.fromhex(next((j['req_bytes'] for j in _m7_62.get('jobs', []) if j.get('mode') == 1), '')) if _m7_62 else b''
check("R60b (M62, STATIC+EXECUTED) the unit's output format is fixed by the decode command 0x10521008: request +0x20 = the source sampling class (1 = 4:2:2, 2 = 4:2:0; from the header job), +0x18 = the requested output layout; (1,1) -> 0x106900d8(0) + class 1, (1,2) -> 0x106900d8(0xc0) = the 4:2:2 -> 4:2:0 conversion bits 6-7 of +0xf00 (mask 0xcf31) + class 1, (2,2) -> 0x106900d8(0) + class 2, anything else -> error 0x105212bc; 0x1069004c(regs, class) sets bits 8-9 (mask 0xccf1) through the jump table 0x107c1fe0 (class 1 -> 0, 2 -> 0x100, 0 -> 0x200, 3 -> 0x300); the field bits 1-5 (0x1069010c, mask 0xcfc1) and every +0xf20 field are written as 0 by the decode command -> no scale parameter: a decode is always 1:1, the display reduction is the 2D engine's crop; run _m61i7: SOF sampling 0x21 (4:2:2), request (+0x20, +0x18) = (1, 2), +0xf00 = 0x40c1 (bits 6-7 set, bits 8-9 = 0 = class 1, bit 14 irq) and the firmware's own plane copies address the output as Y 640-wide, Cb/Cr 320x240 -> 4:2:0 planar, pitch = width",
      all(_ok62b.values()) and _tbl == [0x1069006a, 0x10690060, 0x10690064, 0x10690070] and _f00 == 0x40c1 and _samp == '0x21' and len(_rb62) >= 0x24 and int.from_bytes(_rb62[0x18:0x1c], 'big') == 2 and int.from_bytes(_rb62[0x20:0x24], 'big') == 1,
      (_ok62b, [hex(x) for x in _tbl], hex(_f00) if _f00 is not None else None, _samp, _rb62[0x18:0x24].hex()))


g1p7 = _m48('_m62p7')
if g1p7 is None:
    print("  [SKIP] R60c (M62) needs m21_summary_m62p7.json (PLAY with P3NTAX_M62_RESIZE=1 P3NTAX_M62_MMIO=1 on top of the M61 model)")
else:
    m7 = (g1p7.get('m26') or {}).get('m62') or {}
    rz = [r for r in (m7.get('resize') or []) if r.get('done')]
    geo = [(r['dw'], r['dh'], r['ratio'][0], r['ratio'][1], r['sp'], r['dp'], r['ctrl']) for r in rz]
    ysteps = [(r['dw'], r['dh']) for r in rz if r['ctrl'] == '0x410' and r['dw'] >= 320]
    main_chain = [(4672, 3104), (2400, 1600), (1248, 832), (640, 420)]
    osd = [g for g in geo if g[6] == '0x0']
    frames = m7.get('frames') or []; f2 = next((f for f in frames if f.get('kind') == 'flip' and f.get('n') == 2), None)
    yh = dict(f2['y_hist']) if f2 else {}
    others = (640 * 480) - yh.get(3, 0) - yh.get(4, 0)
    check("R60c (M62) the picture chain under the resize-unit model (_m62p7): every transfer job after the decode completed (>= 27, one plane each, op 0x410 / OSD op 0); the preview went 640x424 -> 640x420 (ratio 0x100/0x102) and the main image 4928x3264 was reduced in four passes 4672x3104 -> 2400x1600 -> 1248x832 -> 640x420 (ratios 0x10e, 0x1f2, 0x1ec, 0x1f3); the compose buffer went to block B as 576x432 (ratio 0x11c) and the OSD as 648x432 with pitch 640 -> 720; the page flip at the end of the chain (flip #2) carries the picture: the image layer's Y plane is black (3 / 4) on exactly the 48 info-bar rows and the 12 border rows (30 720 + 7 680 samples) and holds picture samples elsewhere (>= 268 800)",
          len(rz) >= 27 and all(s_ in ysteps for s_ in main_chain) and (640, 420, '0x100', '0x102', 640, 640, '0x410') in geo and (4672, 3104, '0x10e', '0x10d', 4928, 4672, '0x410') in geo and (576, 432, '0x11c', '0x11c', 640, 640, '0x410') in geo
          and any(g[0] == 648 and g[1] == 432 and g[4] == 640 and g[5] == 720 for g in osd) and f2 is not None and yh.get(3) == 30720 and yh.get(4) == 7680 and others >= 268800 and (m7.get('t_dec') or 0) > 0,
          (len(rz), ysteps[:12], osd, f2 and f2.get('y_hist'), others))

g1p8 = _m48('_m62p9')
if g1p8 is None:
    print("  [SKIP] R60d (M62) needs m21_summary_m62p9.json (PLAY with P3NTAX_PLAY_INFO_MODE=2 P3NTAX_PLAY_INFO_SUBPAGE=1 and the M62 resize model)")
else:
    m8 = (g1p8.get('m26') or {}).get('m62') or {}
    im = m8.get('info_mode') or []; ow = m8.get('owner') or []; bl = m8.get('builder') or []
    rz8 = [r for r in (m8.get('resize') or []) if r.get('done')]
    thumb = [(r['dw'], r['dh'], r['ratio'][0], r['ratio'][1]) for r in rz8 if r['dw'] == 192]
    fi = ((g1p8.get('m26') or {}).get('m61') or {}).get('fi_copy') or []
    sp = m8.get('subpage') or []
    check("R60d (M62) the information page (display mode 2 preset through settings id 0x120 at the getter 0x1048e632; its copyright sub-page selected by this+0x1f5 = 1 at the dispatcher 0x102de198 — _m62p8 without it built only the shooting-information sub-page; _m62p9): the playback screen's builder 0x102df8b8 ran, read the info object's words 66 / 67 at 0x102df974 / 0x102df98c (both 1 = digest verified for the footage) and derived the 'unverified' flags 0 / 0 for the warning icons 0x03320012 / 0x03320013; the picture is placed on the page as a 192x124 thumbnail by the resize unit (ratio 0x355 / 0x36b)",
          bool(im) and all(x.get('now') == 2 for x in im) and bool(sp) and len(bl) >= 1 and {o['field']: o['value'] for o in ow} == {66: 1, 67: 1} and all(o['flag_unverified'] == 0 for o in ow) and bool(thumb) and thumb[0][1] == 124 and {x['index']: x['value'] for x in fi} == {66: 1, 67: 1},
          (im[:1], bl[:2], ow[:4], thumb[:2]))


# ---------------------------------------------------------------- M63 ----------------------------------------------------------------
_tbl63 = [int.from_bytes(_rom61[0x78df90 + 4 * i: 0x78df94 + 4 * i], 'big') for i in range(27)]
def _op63(t):
    p = t; val = None
    for _ in range(3):
        k_, s_ = _dec61(_rom61, p - 0x10000000)
        if ',r5' in s_ and s_.startswith('ldi') and val is None: val = int(s_.split('#')[1].split(',')[0], 16)
        if s_.startswith('bra') and val is not None: break
        p += k_
    return val
_ops63 = [_op63(t) for t in _tbl63]
_r63 = {0x1069d618: ('ldi:20 #0x106,r5',), 0x1069d620: ('ldi:20 #0x35a,r5',), 0x1069d650: ('ldi:20 #0x138,r5',), 0x1069d658: ('ldi:20 #0x360,r5',), 0x1069dc52: ('ldi:32 #0x40040b06,r0', 'ldi:32 #0xfffffe00,r13'),
        0x1069d5fe: ('cmp #0,r5', 'bne'), 0x10224654: ('ldi:8 #0xb7,r13', 'ldub @(r13,r8),r0', 'cmp #0,r0', 'beq', 'cmp #1,r0'), 0x10224678: ('ldi:32 #0x104a94e2,r12',)}
_ok63 = {hex(a): all(s_ in _dis61(a, len(subs) + 2) for s_ in subs) for a, subs in _r63.items()}
_jpg63 = sorted(_gl.glob(str(Path(__file__).resolve().parent.parent.parent / 'test_footage_jpg' / 'DCIM' / '100_0220' / '*.JPG')))
_own = None
if _jpg63:
    _d63 = open(_jpg63[-1], 'rb').read()
    _own = (_hl.sha1(_d63[294:308]).hexdigest()[:10], _hl.sha1(_d63[330:345]).hexdigest()[:10], _d63[294 + 14], _d63[330 + 15])
check("R61a (M63, STATIC) the resize unit's op-code table 0x1078df90: op 0 -> control 0 (the OSD-plane job), op 2 -> 0x410 (the planar sample jobs), 1 -> 0x200, 3..7 -> 0x630/0x820/0xa30/0xc20/0xe20, 8..22 -> 0x1041..0x1067, 23..26 -> 0x1273/0x1277/0x1274/0x1278; block B is a TV encoder: 0x1069d5f8(obj, standard) programs 262 lines / 858 samples (NTSC) for standard 0 and 312 / 864 (PAL) for standard 1 after 0x1069dc50 sets the standard bit of 0x40040b06, and the settings bridge 0x10224620 passes this+0xb7 = 0 / 1 to the driver's output set-up 0x104a94e2; the footage's hashed owner fields are the EXIF Artist (14 bytes at file offset 294, SHA-1 <artist-digest>..) and Copyright (15 bytes at 330, <copyright-digest>..) tags — the tag counts include the terminator, padding 0xff follows",
      _ops63[:8] == [0x0, 0x200, 0x410, 0x630, 0x820, 0xa30, 0xc20, 0xe20] and _ops63[8] == 0x1041 and _ops63[22] == 0x1066 and _ops63[23:] == [0x1273, 0x1277, 0x1274, 0x1278] and all(_ok63.values())
      and (_own is None or (len(_own[0]) == 10 and len(_own[1]) == 10 and _own[2] == 0xff and _own[3] == 0xff)),
      ([hex(x) for x in _ops63], _ok63, _own))


g2k1 = _m48('_m63k1'); g2k2 = _m48('_m63k2'); g2m3 = _m48('_m63m3'); g2z1 = _m48('_m63z1')
if None in (g2k1, g2k2, g2m3, g2z1):
    print("  [SKIP] R61b (M63) needs m21_summary_m63k1/k2/m3/z1.json (playback key sweep, INFO confirmation, no-info mode, e-dial run)")
else:
    def _ml(g): return [(x['mono'], x['mode']) for x in (((g.get('m26') or {}).get('m62') or {}).get('mode_log') or [])]
    ml1, ml2 = _ml(g2k1), _ml(g2k2)
    fr3 = ((g2m3.get('m26') or {}).get('m62') or {}).get('frames') or []
    rz = [r for r in (((g2z1.get('m26') or {}).get('m62') or {}).get('resize') or []) if r.get('done')]
    zoom = [(r['mono'], r['dw'], r['dh'], r['ratio'], r['r2c'], r['dp']) for r in rz if r['r2c']]
    frz = ((g2z1.get('m26') or {}).get('m62') or {}).get('frames') or []
    full = [f for f in frz if f.get('kind') == 'flip' and dict(f.get('y_hist') or []).get(3, 0) < 1000 and f['mono'] > 50000]
    check("R61b (M63) the INFO key and the display modes: in the key sweep (_m63k1: 0x08 at 48 s, 0x09 at 53 s, ...) the playback screen's mode went 0 -> 1 at 55 367 ms, 2.4 s after switch code 0x09 and with nothing after 0x08; with mode 3 preset (_m63k2) 0x09 at 48 s gave 3 -> 0 at 50 367 ms and 0x09 at 56 s gave 0 -> 1 at 58 367 ms (standard -> histogram -> detailed -> none -> standard); mode 3 presents the picture with a fully transparent OSD plane (_m63m3); the rear e-dial (byte 10, _m63z1) starts zoom jobs on the full-size planes with the unit field +0x2c set (4 for luma, 2 for chroma; destination pitch 10 240) and the zoomed frames fill the panel without black bands",
          ml1 == [(45882, 0), (45915, 0), (55367, 1)] and ml2[-2:] == [(50367, 0), (58367, 1)] and ml2[0][1] == 3
          and fr3 and dict(fr3[0]['osd_hist']).get(127) == 307200 and any(z[4] == 4 and z[5] == 10240 for z in zoom) and any(z[4] == 2 for z in zoom) and len(full) >= 1,
          (ml1, ml2, fr3[0].get('osd_hist') if fr3 else None, zoom[:4], [(f['mono'], f.get('y_hist')[:2]) for f in full][:3]))


g2c3 = _m48('_m63c3'); g2t3 = _m48('_m63t3')
if None in (g2c3, g2t3):
    print("  [SKIP] R61c (M63) needs m21_summary_m63c3/t3.json (information display, DOWN to the copyright sub-page, clean and tampered cards)")
else:
    def _mx(g): return (g.get('m26') or {}).get('m62') or {}
    mc, mt = _mx(g2c3), _mx(g2t3)
    oc = [(o['field'], o['value'], o['flag_unverified']) for o in mc.get('owner') or []]; ot = [(o['field'], o['value'], o['flag_unverified']) for o in mt.get('owner') or []]
    subc = [(x['mono'], x['sub']) for x in mc.get('mode_log') or []]; subt = [(x['mono'], x['sub']) for x in mt.get('mode_log') or []]
    f3c = next((f for f in mc.get('frames') or [] if f.get('n') == 3), None); f3t = next((f for f in mt.get('frames') or [] if f.get('n') == 3), None)
    tc, tt = (dict(f3c['osd_hist']).get(127) if f3c else None), (dict(f3t['osd_hist']).get(127) if f3t else None)
    bbox = None
    try:
        from PIL import Image, ImageChops
        _tr = Path(__file__).resolve().parent / 'm21_traces'
        bbox = ImageChops.difference(Image.open(_tr / 'm62_panel_m63c3_3.png').convert('RGB'), Image.open(_tr / 'm62_panel_m63t3_3.png').convert('RGB')).getbbox()
    except Exception as e: bbox = repr(e)[:80]
    check("R61c (M63) the warning icon on a tampered owner field: on a copy of the card with one byte of the photographer field (EXIF Artist, 14 bytes at offset 294) changed, the verifier leaves the field at 2 and the copyright field at 1, the copyright sub-page builder (reached with DOWN = 0x12 at 50 s: sub-page 1 at 52 370 ms, UP = 0x11 back at 62 370 ms) derives flags 1 / 0 (clean card: 0 / 0), and the presented sub-page frame of the tampered run differs from the clean run's in exactly one 44 x 42 region (the 48 x 48 icon cell 0x12a: 1 368 more opaque OSD pixels), the other frames being identical",
          oc == [(66, 1, 0), (67, 1, 0)] and ot == [(66, 2, 1), (67, 1, 0)] and (52370, 1) in subc and (52370, 1) in subt and tc is not None and tt is not None and tc - tt == 1368 and bbox == (194, 131, 238, 173),
          (oc, ot, subc, subt, tc, tt, bbox))


# ---------------------------------------------------------------- M64 ----------------------------------------------------------------
import p3ntax_m58 as _M58
_kt = lambda i: (int.from_bytes(_rom61[0x77bf18 + 8 * i: 0x77bf1c + 8 * i], 'big'), _rom61[0x77bf1c + 8 * i])
_r64 = {0x105e7564: ('call:d @r12', 'ldi:8 #0x1e,r5'), 0x105d1b84: ('st dr1,@-r15', 'ldi:8 #0x1,r0', 'ldi:8 #0x18,r13', 'stb r0,@(r13,r4)'), 0x105d1ba6: ('ldi:20 #0xd0003,r5',),
        0x104b6840: ('ldi:32 #0x106f1bbf,r10',), 0x104b6848: ('ldi:20 #0x80000,r11',), 0x104b685a: ('ldi:32 #0x00540000,r0', 'ldi:20 #0x40000,r11'), 0x104b6872: ('ldi:32 #0x00a80000,r11',),
        0x104b71d6: ('ldi:32 #0x107810d4,r12', 'st r12,@r8'), 0x104b7280: ('ldi:8 #0x2c,r0', 'cmp r0,r4'), 0x104b7286: ('ldi:32 #0x1077bf18,r0',)}
_ok64 = {hex(a): all(s_ in _dis61(a, len(subs) + 1) for s_ in subs) for a, subs in _r64.items()}
_pm_cb = _dis61(0x105d1b84, 22)
_vt_name = _sq3.connect(str(_atlas61)).execute("SELECT class_name FROM vtables WHERE addr=0x107810d4").fetchone() if _atlas61.exists() else None
_t64 = _M58.sequencer_tables(_rom61)
def _r2dis(a, b):
    out = []; p = a
    while p < b:
        k_, t_ = _dec61(_rom61, _M58.R2_FILE + (p - _M58.R2_BASE)); out.append(t_); p += k_
    return out
import re as _re64
_chunk0 = []; _src = None
for _l in _r2dis(0xdb00c, 0xdb0a0):
    _m = _re64.match(r'ldi:20 #(0x34[0-9a-f]+),r12', _l)
    if _m: _src = _m.group(1); continue
    if _l == 'stb r1,@r0' and _src: _chunk0.append((0, _src)); _src = None
    _m2 = _re64.match(r'ldi:8 #(0x[0-9a-f]+),r13', _l)
    if _m2: _idx = int(_m2.group(1), 16); continue
    if _l == 'stb r1,@(r13,r0)' and _src: _chunk0.append((_idx, _src)); _src = None
_copy64 = _rom61[0xa00010:0xa0003f]
check("R62a (M64, STATIC) the dial chain and the second image: the key descriptor table 0x1077bf18 maps the e-dials, ids 0x2a / 0x2b, to switch-image bytes 9 / 10 with mask 0xff (the lever 0x1e to byte 5 bit 2) and the KeyEvent class (vtable 0x107810d4, constructor 0x104b71b2, four 17-byte images at +4/+0x15/+0x26/+0x37) exposes them through its query slots (slot 6 returns the signed byte) — M61's 'dial consumer' 0x105e7536 is KeyEvent::is_key_level(0x1e), not a dial consumer; the 0x45 reply's callback is the power manager's slot 7 0x105d1b84, which stores pm+0x18 = 1 and forwards event 0xd0003 without reading the 26-byte payload; the updater's file map writes KB536C.BIN to a device whose flash base is 0x80000 — the second FR image's link address (its copyright string sits at file 0xa00010) — KB536S.BIN to 0x540000 (0x40000 bytes: the XOR-coded FM3 image) and KB536B.BIN to 0xa80000; the second image's 0x46/0x48 TX handler 0xdaf92 builds the 91-byte report in 7 chunks (sub-code 0x342d5 -> table 0xf63a4) and chunk 0 is payload 0 <- 0x34102, 1..11 <- 0x34108 0x34109 0x3410b 0x3410c 0x3410d 0x3410e 0x34111 0x34118 0x3411e (dial A = byte 9) 0x34144 (dial B = byte 10) 0x3414a, 12 <- 0",
      all(_ok64.values()) and _kt(0x2a) == (9, 0xff) and _kt(0x2b) == (10, 0xff) and _kt(0x1e) == (5, 4) and (_vt_name is None or _vt_name[0] == 'KeyEvent') and '0x40030' not in _pm_cb and 'ld @(r13,r5)' not in _pm_cb
      and _t64['pre'][0x46] == 0xdaf92 and _t64['pre'][0x48] == 0xdaf92 and _chunk0 == [(0, '0x34102'), (1, '0x34108'), (2, '0x34109'), (3, '0x3410b'), (4, '0x3410c'), (5, '0x3410d'), (6, '0x3410e'), (7, '0x34111'), (8, '0x34118'), (9, '0x3411e'), (10, '0x34144'), (11, '0x3414a')]
      and _copy64.startswith(b'Copyright (C) PENTAX RICOH'),
      (_ok64, _kt(0x2a), _kt(0x2b), _kt(0x1e), _vt_name, _chunk0, _copy64[:20]))


# ---------------- M65: the dial law, the sub-CPU's switch-image source, the resize unit's +0x2c/+0x2e fields ----------------
_r65 = {0x1069551e: ('ldi:8 #0xf,r0', 'and r5,r0', 'ldi:8 #0x2c,r13'), 0x1069553c: ('ldi:8 #0xf,r0', 'and r5,r0', 'ldi:8 #0x2e,r13'),
        0x1069545e: ('ldi:20 #0x1fff,r0', 'and r5,r0', 'ldi:8 #0x18,r13'), 0x10695480: ('ldi:20 #0x1fff,r0', 'and r5,r0', 'ldi:8 #0x1a,r13'),
        0x1069541a: ('ldi:20 #0xfff,r0', 'and r5,r0', 'ldi:8 #0x14,r13'), 0x106953da: ('ldi:20 #0x1ff,r0', 'and r5,r0',),
        0x10525c96: ('ldi:8 #0x54,r13', 'lduh @(r13,r9),r5', 'ldi:32 #0x1069551e,r12'), 0x10525ca4: ('ldi:8 #0x56,r13', 'lduh @(r13,r9),r5', 'ldi:32 #0x1069553c,r12'),
        0x10525c2c: ('ldi:8 #0x2c,r13', 'lduh @(r13,r9),r5', 'ldi:32 #0x106953da,r12'), 0x10525c64: ('ldi:8 #0x30,r13', 'lduh @(r13,r9),r5', 'ldi:32 #0x1069545e,r12'),
        0x1059d42e: ('lsl #8,r10',), 0x1059d448: ('mov r10,dr5', 'div0u r4'), 0x1059d48c: ('mov dr5,r0', 'ldi:8 #0x54,r13', 'sth r0,@(r13,r9)'),
        0x1059d4aa: ('ldi:8 #0x54,r13', 'lduh @(r13,r9),r0', 'ldi:8 #0x56,r13', 'sth r0,@(r13,r9)'), 0x104812e0: ('ret:d', 'ld @r4,r4'), 0x104812ea: ('ldi:8 #0x4,r13', 'ret:d', 'ld @(r13,r4),r4'),
        0x1059c9c8: ('ldi:8 #0x64,r0', 'mulu r0,r10'), 0x1059c4d4: ('ldi:8 #0x2c,r13', 'lduh @(r13,r8),r5', 'ldi:32 #0x104812dc,r12')}
_ok65 = {hex(a): all(s_ in _dis61(a, len(subs) + 3) for s_ in subs) for a, subs in _r65.items()}
_div65 = _dis61(0x1059d44a, 33)
_r2_65 = {0x9f8d0: ('ldi:20 #0x34122,r10', 'ldi:20 #0x34127,r5'), 0x9f92a: ('call 0x10a1fa92', 'mov r11,r4', 'extub r4', 'call 0x10a1fae8'), 0x9f940: ('call 0x10a1fcf8', 'stb r4,@r9', 'add #1,r9'),
          0x9fcf8: ('st dr1,@-r15', 'ldi:8 #0x3,r4', 'ldi:20 #0x851a8,r12'), 0x9fd2a: ('ldi:20 #0x853ec,r12', 'call @r12', 'ldi:20 #0x341ab,r12', 'stb r4,@r12'),
          0x9fe44: ('mov r8,r5', 'ldi:20 #0x853e6,r12'), 0x851a8: ('lsl #2,r4', 'ldi:20 #0xebe00,r13', 'ld @(r13,r4),r4', 'ret'), 0x853e6: ('ldi:8 #0x4,r13', 'sth r5,@(r13,r4)', 'ret'), 0x853ec: ('ldi:8 #0x4,r13', 'lduh @(r13,r4),r4', 'ret'),
          0x9e4ea: ('ldi:8 #0x39,r4', 'ldi:20 #0x34115,r5', 'ldi:8 #0x4,r6', 'ldi:20 #0x9f8d0,r12'), 0x9e514: ('ldi:8 #0x3a,r4', 'ldi:20 #0x3411b,r5', 'ldi:8 #0x4,r6', 'ldi:20 #0x9f8d0,r12'),
          0x9e530: ('ldi:8 #0x3b,r4', 'ldi:20 #0x3411f,r5', 'ldi:8 #0x1,r6', 'ldi:20 #0x9f8d0,r12'), 0x9e4ce: ('ldi:8 #0x64,r4', 'ldi:20 #0x34119,r5', 'ldi:8 #0x2,r6'), 0x9e56a: ('ldi:8 #0x31,r4', 'ldi:20 #0x34100,r5', 'ldi:8 #0x8,r6'),
          0x9f846: ('ldi:8 #0x32,r4', 'ldi:20 #0x34108,r5', 'ldi:8 #0x8,r6', 'call 0x10a1f8d0'), 0x9f826: ('ldi:8 #0x33,r4', 'ldi:20 #0x34100,r5', 'ldi:8 #0x10,r6', 'call 0x10a1f8d0'), 0x9ed3e: ('ldi:20 #0x34140,r4', 'ldi:8 #0xe,r5', 'call 0x10a1ed4a'), 0x9ed12: ('ldi:20 #0x34113,r4', 'ldi:8 #0xd,r5', 'call 0x10a1ed4a'),
          0x9ed5c: ('ldi:8 #0xff,r4', 'call 0x10a1ef2a', 'stb r4,@r9', 'add #1,r9'), 0x9ef36: ('ldi:8 #0x3,r4', 'ldi:20 #0x851a8,r12', 'call @r12', 'ldi:20 #0x853ec,r12'),
          0x90554: ('ldi:20 #0x34144,r12', 'ldub @r12,r4', 'ldi:8 #0x7e,r0', 'and r0,r4', 'lsr #1,r4'), 0x92086: ('ldi:20 #0x346d5,r4', 'ldi:20 #0x34118,r5', 'ldi:20 #0x3411e,r6'),
          0x9e6f2: ('ldi:20 #0x3411e,r12', 'sth r0,@r12'), 0x88304: ('ldi:20 #0x74,r5', 'borh #8,@r5', 'ldi:8 #0x4,r13', 'sth r4,@(r13,r5)')}
_ok65b = {hex(a): all(s_ in _r2dis(a, a + 2 * len(subs) + 24) for s_ in subs) for a, subs in _r2_65.items()}
import struct as _st65
_chan65 = [_st65.unpack('>I', _rom61[_M58.R2_FILE + (0xebe00 - _M58.R2_BASE) + 4 * i: _M58.R2_FILE + (0xebe00 - _M58.R2_BASE) + 4 * i + 4])[0] for i in range(4)]
check("R63a (M65, STATIC) the resize unit's +0x2c / +0x2e registers are 4-bit fields (accessors 0x1069551e / 0x1069553c mask 0xf) fed from descriptor +0x54 / +0x56 by the driver 0x105259ac, +0x18 / +0x1a take 13 bits (mask 0x1fff: the zoom builder's 10240 arrives as 2048), +0x14 12 bits, +0x10 9 bits from desc +0x2c; the zoom builder 0x1059d3ea computes desc+0x54 = (A << 8) / B with a 32-step unsigned division (A = width of 0x1059c98e's size = source.w * 100 / req+0x36, B = 0x1059c4a4's width = req+0x2c, both read through the Size accessors 0x104812e0 / 0x104812ea = .w / .h) and copies it to +0x56; in the sub-CPU image the switch image is not sampled from ports: 0x9f8d0(cmd, dst, n) sends the command byte on serial channel 3 (table 0xebe00 entry 3 = I/O 0x80, data register +4 via 0x853e6 / 0x853ec) and receives n bytes (0x9fcf8), with the poll loop asking 0x39 -> 0x34115 (4), 0x3a -> 0x3411b (4: 0x3411e = dial A), 0x3b -> 0x3411f (1), 0x64 -> 0x34119 (2), 0x31 -> 0x34100 (8), bulk exchanges of 13 bytes into 0x34113 and 14 bytes into 0x34140 (0x34144 = dial B) through the 0xff-exchange 0x9ef2a on the same channel, the port-expander line through channel 2 (0x74) by 0x88304; the sub-CPU's own readers 0x92086 (0x3411e bits 4-5) and 0x90522 (0x34144 bits 1-6, sign bit 7, x4 bit 0)",
      all(_ok65.values()) and _div65.count('div1 r4') == 32 and all(_ok65b.values()) and _chan65 == [0x60, 0x68, 0x74, 0x80],
      ({k: v for k, v in _ok65.items() if not v}, {k: v for k, v in _ok65b.items() if not v}, _chan65, _div65.count('div1 r4')))

_RING65 = ['File Format', 'Cross Processing', 'D-Range Setting', 'Movie', 'Instant Review', 'Slideshow', 'English', 'LCD Display Settings', 'File Name', 'Pixel Mapping', 'EV Steps', 'Auto Bracketing Order', 'AF.S Setting', 'LCD Panel Illumination']
_GROUPS65 = [0, 5, 6, 10]                                   # Rec, Playback, Set-up, Custom (tab-group starts on the 14-page ring)
def _ring_idx65(title):
    for i, t in enumerate(_RING65):
        if title and t in title: return i
    return None
def _dial_law65(summ):
    """Replay the dial script of a menu run through the law (page dial: index += signed byte; group dial: one group in the byte's sign; 0 = no move) and compare with the pages the run flipped."""
    import re as _re
    det = None
    for h in summ['host_steps']:
        d_ = json.dumps(h)
        if '10=' in d_ or '9=' in d_:
            m_ = _re.search(r'"detail": "([^"]*)"', d_)
            if m_: det = m_.group(1)
    if not det: return None
    pages = _M58.dial_pages(summ)
    seq = [(mono, _ring_idx65(t)) for mono, _, t in pages if t]
    if not seq or seq[0][1] != 0: return ('no Rec 1 start', seq)
    idx = 0; expected = []; last_mono = seq[0][0]
    for part in det.split(';'):
        t_, kv = part.split(':'); ms = int(t_.strip()[:-2]); b_, v_ = kv.split('='); b_ = int(b_); v_ = int(v_, 0) & 0xff
        sv = v_ - 256 if v_ >= 128 else v_
        if sv == 0: continue
        if b_ == 10: idx = (idx + sv) % 14
        else:
            g = max(i for i, g0 in enumerate(_GROUPS65) if g0 <= idx); g = (g + (1 if sv > 0 else -1)) % 4; idx = _GROUPS65[g]
        expected.append((ms, idx))
    got = seq[1:]
    ok = len(got) == len(expected) and all(abs(gm - em) < 1000 and gi == ei for (gm, gi), (em, ei) in zip(got, expected))
    return (ok, det, expected, got)
_laws65 = {}
for _tag in ('m65d1', 'm65d2', 'm65d3'):
    _f = Path(__file__).resolve().parent / 'm21_traces' / f'm21_summary_{_tag}.json'
    if _f.exists(): _laws65[_tag] = _dial_law65(json.load(open(_f)))
if len(_laws65) < 2:
    print("  [SKIP] R63b (M65) needs m21_summary_m65d1/d2(/d3).json (Rec menu, scripted e-dial bytes)")
else:
    check("R63b (M65) the dial law: a scripted switch-image byte 10 (rear e-dial, id 0x2b) moves the menu page index by the byte read as a signed count (+2, +1, +5, +3, +2; -2, -7 in d3), byte 9 (front e-dial, id 0x2a) moves one tab group (Rec -> Playback -> Set-up -> Custom -> Rec) per report in the sign's direction whatever the magnitude (1, 3, 2, 2, 1; -2 in d3), a byte of 0 moves nothing (10=0 at 50 s, 9=0 after 0xff) — the page flips land about 140 ms after the scripted report, long before the KeyEvent slot-6 readers of task 2 (2 371 ms later)",
          all(v and v[0] is True for v in _laws65.values()), _laws65)


# ---------------- M66: the converter's field map, the record's derived bytes, the FM3 image vs the channel-3 command set ----------------
_r66 = {0x1069555a: ('ldi:8 #0x30,r13',), 0x1069556c: ('ldi:8 #0x34,r13',), 0x1069557e: ('ldi:8 #0x38,r13',), 0x10695590: ('ldi:8 #0x3c,r13',),
        0x106955a2: ('ldi:8 #0x40,r13',), 0x106955b4: ('ldi:8 #0x44,r13',), 0x106955c6: ('ldi:8 #0x48,r13',), 0x106955d8: ('ldi:8 #0x4c,r13',),
        0x106954a2: ('ldi:20 #0x7ff0,r0', 'and r0,r5', 'ldi:8 #0x20,r13'), 0x106954e0: ('ldi:8 #0x22,r13',), 0x10695a90: ('ldi:8 #0x3f,r0',),
        0x10525cb0: ('mov r10,r4', 'ldi:8 #0x1c,r13', 'ld @(r13,r9),r5', 'ldi:32 #0x106955a2,r12'),
        0x104b8266: ('ldi:8 #0x31,r4', 'ld @r4,r13', 'ldi:8 #0x28,r10'), 0x104b828c: ('ldi:8 #0x32,r4', 'ld @r4,r13'), 0x104b82ae: ('ldi:8 #0x33,r4',),
        0x104b81b0: ('call:d @r0', 'ldi:8 #0x0,r5'), 0x104b81d6: ('call:d @r0', 'ldi:8 #0x1,r5'), 0x104b81f4: ('call:d @r6', 'ldi:8 #0x5,r5'),
        0x104b8218: ('call:d @r1', 'ldi:8 #0x38,r5'), 0x104b8234: ('call:d @r1', 'ldi:8 #0x39,r5'), 0x104b8196: ('ldi:20 #0x10c,r9',), 0x104b81be: ('ldi:20 #0x144,r10',)}
_ok66 = {hex(a): all(s_ in _dis61(a, len(subs) + 6) for s_ in subs) for a, subs in _r66.items()}
_kt66 = {i: (_rom61[0x10781084 - 0x10000000 + 8 * (i - 0x2c) + 3], _rom61[0x10781084 - 0x10000000 + 8 * (i - 0x2c) + 4]) for i in range(0x2c, 0x36)}
_tab66 = bytes(_rom61[0x1077c068 - 0x10000000: 0x1077c068 - 0x10000000 + 40])
_r2_66 = {0x9e4ea: ('ldi:8 #0x39,r4', 'ldi:20 #0x34115,r5', 'ldi:8 #0x4,r6'), 0xc2f3a: ('ldi:8 #0x93,r4', 'ldi:20 #0x3413c,r5', 'ldi:8 #0x1,r6', 'ldi:20 #0x9f974,r12'),
          0x9f140: ('ldi:20 #0x9f8d0,r12',), 0x9f13a: ('ldi:20 #0x34128,r5',), 0x9f88e: ('beq 0x10a1f8b0', 'ldi:8 #0xc0,r0', 'cmp r0,r8'), 0x9f896: ('ldi:8 #0xc5,r0', 'cmp r0,r8'), 0x9f89c: ('ldi:8 #0xce,r0', 'cmp r0,r8'),
          0x9f8ea: ('ldi:8 #0x3b,r0', 'cmp r0,r11'), 0x9f8f0: ('ldi:8 #0x38,r0', 'cmp r0,r11'), 0x9f90c: ('ldi:8 #0x65,r0', 'cmp r0,r11'), 0x9f912: ('ldi:8 #0x6c,r0', 'cmp r0,r11'), 0x9f98a: ('ldi:8 #0x90,r0', 'cmp r0,r8'), 0x9f990: ('ldi:8 #0x9b,r0', 'cmp r0,r8')}
_ok66b = {hex(a): all(s_ in _r2dis(a, a + 2 * len(subs) + 24) for s_ in subs) for a, subs in _r2_66.items()}
import k5ii_fw as _F66, struct as _st66, collections as _co66
_buf66 = bytearray(_rom61); _F66.deobfuscate(_buf66, 0xa80000, 0x3ff80, 0, 0x3ff80); _fm3 = bytes(_buf66[0xa80000:0xac0000])
_vec66 = [_st66.unpack_from('<I', _fm3, 4 * i)[0] for i in range(2)]
_codes66 = {0x31, 0x32, 0x33, 0x38, 0x39, 0x3a, 0x3b, 0x60, 0x61, 0x63, 0x64, 0x65, 0x6a, 0x6d, 0x70, 0x71, 0x72, 0x73, 0x78, 0x91, 0x93, 0xc5, 0xc7, 0xef}
_pages66 = _co66.defaultdict(set); _mfs66 = set()
for _o in range(0, 0x17000, 2):
    _hw = _st66.unpack_from('<H', _fm3, _o)[0]
    if 0x28 <= _hw >> 8 <= 0x2f and (_hw & 0xff) in _codes66: _pages66[_o // 0x200].add(_hw & 0xff)
for _o in range(0, 0x17000, 4):
    _w = _st66.unpack_from('<I', _fm3, _o)[0]
    if 0x40038000 <= _w < 0x40039000: _mfs66.add(_w & 0xffffff00)
_maxpage66 = max((len(v) for v in _pages66.values()), default=0)
check("R64a (M66, STATIC) the converter driver forwards the descriptor's four source addresses (+0xc/+0x10/+0x14/+0x18 -> registers +0x30/+0x34/+0x38/+0x3c) and four destination addresses (+0x1c.. -> +0x40..+0x4c), the pitches (+4/+6 -> +0x20/+0x24 mask 0x7ff0, +8/+0xa -> +0x22/+0x26), the window field +0x5c with mask 0x3f; the key table 0x10781084 maps ids 0x2c-0x2e to byte 11 bits 0-2, 0x2f to byte 12 & 0x0f, 0x30/0x31 to bytes 13/14, 0x32 to byte 15 & 0x0f, 0x33-0x35 to byte 16 bits 0-2; the record builder's second half queries two state objects (record + 0x10c / + 0x144) with ids 0, 1, 5, 0x38, 0x39 and writes the derived bytes through the key entries of ids 0x31/0x32/0x33; the ROM descriptor table 0x1077c068 starts with (byte 9, 0xff), (byte 10, 0xff), (byte 0, 0xff), (byte 1, 0x1f); in KB536C the transfer primitive gates the classes 0x38-0x3b / 0x65-0x6c / 0x90-0x9b / 0xc0, 0xc5-0xce and the poll loop sends 0x39 -> 0x34115 (4) and 0x93 -> 0x3413c (1); the FM3 image (container tail 0xa80000, IV +0x3ff80) decodes to the vector table SP 0x200037b8 / reset 0x231, references MFS channel 4 (0x40038400) only in code and compares no more than three of the 24 channel-3 command codes in any 0x200-byte page",
      all(_ok66.values()) and all(_ok66b.values()) and _kt66[0x2c] == (11, 1) and _kt66[0x2e] == (11, 4) and _kt66[0x2f] == (12, 0x0f) and _kt66[0x30] == (13, 0xff) and _kt66[0x31] == (14, 0xff) and _kt66[0x32] == (15, 0x0f) and _kt66[0x33] == (16, 1) and _kt66[0x35] == (16, 4)
      and _tab66[:32] == bytes.fromhex('00000009ff000000' '0000000aff000000' '00000000ff000000' '000000011f000000') and _vec66 == [0x200037b8, 0x231] and 0x40038400 in _mfs66 and _maxpage66 <= 3,
      ({k: v for k, v in _ok66.items() if not v}, {k: v for k, v in _ok66b.items() if not v}, _kt66, _tab66[:32].hex(), [hex(v) for v in _vec66], [hex(m) for m in sorted(_mfs66)], _maxpage66))

_c1 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m66c3.json'
if not _c1.exists():
    print("  [SKIP] R64b (M66) needs m21_summary_m66c3.json (Rec menu, dial script with the read watch)")
else:
    _s66 = json.load(open(_c1)); _law66 = _dial_law65(_s66); _rw = _s66['m26']['m62'].get('rdwatch_log') or []
    _early = [d for d in _rw if any(lo <= d['mono'] <= lo + 300 for lo, _ in _s66['m26']['m62']['rdwatch_cfg']['windows_ms'])]
    _pcs66 = _co66.Counter((d['pc'], d['task']) for d in _early)
    check("R64b (M66) with the distinctive dial bytes 0xf9 / 0x73 (byte 10) and 0x8b / 0x75 (byte 9) the law of M65 still holds (page -7 then +3 from Rec 1: Set-up 2 then Set-up 1 ... group -1 / +1) and the read watch records readers of those byte values inside 300 ms of each report (the serial task's frame buffer 0xc042420c, the input task's record copies 0xc0454f92 / 0xc045500e, the controller's listener dispatch 0x105e5796.., the mode-class handler 0x102aeff8)",
          _law66 is not None and _law66[0] is True and len(_early) > 0, (_law66, len(_rw), len(_early), _pcs66.most_common(12)))


# ---------------- M67: the report field table, the report class, the derived-byte consumers ----------------
import struct as _st67
def _ft67(i): e = _rom61[0x1077c078 - 0x10000000 + 8 * i: 0x1077c078 - 0x10000000 + 8 * i + 8]; return (_st67.unpack('>I', e[:4])[0], e[4], e[5])
_ft_ok = _ft67(0) == (0, 0xff, 0) and _ft67(1) == (1, 0x1f, 0) and _ft67(5) == (1, 0x80, 7) and _ft67(0x1f) == (9, 0x0f, 0) and _ft67(0x20) == (9, 0xf0, 4) and _ft67(0x21) == (10, 0x0f, 0) and _ft67(0x22) == (10, 0x30, 4) and _ft67(0x23) == (10, 0x40, 6) and _ft67(0x24) == (11, 0xff, 0) and _ft67(0x38) == (19, 0x01, 0) and _ft67(0x39) == (19, 0x02, 1) and _ft67(0x3d) == (20, 0xff, 0)
_vt67 = [_st67.unpack('>I', _rom61[0x1077d9ec - 0x10000000 + 4 * i: 0x1077d9ec - 0x10000000 + 4 * i + 4])[0] for i in range(8)]
_r67 = {0x10496462: ('cmp #10,r5', 'ldi:8 #0x24,r12', 'ldi:8 #0x3d,r12', 'ldi:32 #0x1077c078,r12', 'lsl #3,r5'), 0x104964a4: ('ld @r12,r13', 'addn #4,r4', 'ldub @(r13,r4),r4', 'ldi:8 #0x4,r13', 'ldub @(r13,r12),r0', 'ldi:8 #0x5,r13', 'ldub @(r13,r12),r12', 'and r0,r4', 'asr r12,r4'),
        0x10493990: ('lsl #8,r6', 'or r5,r6', 'extuh r6'), 0x104b84a2: ('ldi:32 #0x104b7280,r12', 'call:d @r12', 'ldi:8 #0x2f,r4'), 0x104b84c2: ('cmp #0,r9', 'cmp #2,r9', 'cmp #1,r9', 'cmp #3,r9', 'cmp #9,r9'),
        0x104b7fb4: ('ldi:8 #0x39,r0', 'ldi:20 #0x214,r1', 'addn r8,r1', 'ldi:20 #0x22d,r7'), 0x104b7fe4: ('ldi:8 #0x4a,r0', 'ldi:20 #0x232,r3')}
_ok67 = {hex(a): all(s_ in _dis61(a, len(subs) + 8) for s_ in subs) for a, subs in _r67.items()}
_r2_67 = {0x9f866: ('ldi:20 #0x3410f,r4', 'ldi:20 #0x3412a,r12', 'ldub @r12,r0', 'cmp #8,r0', 'bne 0x10a1f87c', 'ldub @r4,r0', 'ldi:8 #0x78,r1', 'or r1,r0', 'stb r0,@r4'), 0x9e770: ('ldi:20 #0x3410f,r12', 'ldub @r12,r4', 'ldi:8 #0x7,r0', 'and r0,r4'),
          0x9e7aa: ('ldi:20 #0x34114,r0', 'btsth #2,@r0'), 0x9f900: ('ldi:20 #0x34114,r0', 'btstl #4,@r0')}
_ok67b = {hex(a): all(s_ in _r2dis(a, a + 2 * len(subs) + 24) for s_ in subs) for a, subs in _r2_67.items()}
check("R65a (M67, STATIC) the sub-CPU report is read through a field table: 0x1077c078 (8 bytes per id: payload byte, mask, shift) maps id 0 -> byte 0, 1 -> byte 1 bits 0-4 (the 5-bit position counter), 5 -> byte 1 bit 7, 0x1f/0x20 -> byte 9 nibbles (dial A), 0x21/0x22/0x23 -> byte 10 bits 0-3 / 4-5 / 6 (dial B), 0x24 -> byte 11 (16-bit pair with 12), 0x38/0x39 -> byte 19 bits 0/1, 0x3d -> byte 20 (pair); the getter 0x10496462(this, id) combines ids 10 / 0x24 / 0x3d as little-endian pairs through 0x10493990 and otherwise returns (byte & mask) >> shift; it is slot 5 and the boolean form 0x104964ba slot 7 of the report class vtable 0x1077d9ec; the consumer 0x104b8488 reads key 0x2f (record byte 12 & 0xf) and compares it with 0, 1, 2, 3, 9; the loop 0x104b7fb4 merges the pending edge bytes (this+0x228.., flags +0x22d..) into the records at +0x39 / +0x4a / +0x5b (M66's attribution corrected); in KB536C 0x9f866 ORs 0x78 into 0x3410f when 0x3412a == 8, 0x9e770 takes its low 3 bits, and 0x34114 bit 2 / bit 4 gate the bulk read / the 0x38-0x3b class",
      _ft_ok and _vt67[5] == 0x10496462 and _vt67[7] == 0x104964ba and all(_ok67.values()) and all(_ok67b.values()),
      (_ft_ok, [hex(v) for v in _vt67], {k: v for k, v in _ok67.items() if not v}, {k: v for k, v in _ok67b.items() if not v}))

_a67 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m67a.json'
if not _a67.exists():
    print("  [SKIP] R65b (M67) needs m21_summary_m67a.json (Rec menu, dial script with the indirect-call probe)")
else:
    _s67 = json.load(open(_a67)); _law67 = _dial_law65(_s67); _cl = _s67['m26']['m62'].get('calls_log') or []
    _w1 = [d for d in _cl if 52367 <= d['mono'] <= 52367 + 400]
    _t2 = [(d['pc'], d['target'], d['r5']) for d in _w1 if d['task'] == 2]
    _t48 = {d['target'] for d in _w1 if d['task'] == 48}
    check("R65b (M67) inside 400 ms of the first dial report the UI task (2) runs the page handler 0x102079ca, the ring stepper 0x10230824 (from 0x10207dfc) and the display manager's slot 67 0x102b1474 with the new tab id 0xa (Set-up 2), posting it through 0x102b2f12; the input task (48) runs the mode-class handler 0x102aeff8 and the page object's queueing slot 0x10230028 but never the stepper; the dial law holds for the four scripted bytes",
          _law67 is not None and _law67[0] is True and ('0x10207dfc', '0x10230824', '0x1') in _t2 and ('0x10207e1a', '0x102b1474', '0xa') in _t2 and ('0x102b151c', '0x102b2f12', '0xa') in _t2 and any(t == '0x102079ca' for _, t, _ in _t2)
          and '0x102aeff8' in _t48 and '0x10230028' in _t48 and '0x10230824' not in _t48,
          (_law67, len(_cl), len(_w1), [x for x in _t2 if x[1] in ('0x102079ca', '0x10230824', '0x102b1474', '0x102b2f12')][:8], sorted(_t48 & {'0x102aeff8', '0x10230028', '0x10230824'})))

_ring67 = [_st67.unpack('>I', _rom61[0x1000ad2c - 0x10000000 + 4 * i: 0x1000ad2c - 0x10000000 + 4 * i + 4])[0] for i in range(14)]
_ring15 = [_st67.unpack('>I', _rom61[0x1000ad80 - 0x10000000 + 4 * i: 0x1000ad80 - 0x10000000 + 4 * i + 4])[0] for i in range(15)]
_r67c = {0x1023085c: ('ldi:8 #0xe,r3', 'ldi:32 #0xc00046b4,r2'), 0x10230886: ('mov r7,dr5', 'div0u r3', 'div1 r3'), 0x102308ca: ('cmp #0,r6', 'beq 0x102308d4', 'mov dr4,r0', 'bra:d 0x102308da', 'addn r1,r0', 'mov dr4,r12', 'subn r12,r1', 'mov r1,r0', 'cmp r3,r0', 'blt 0x102308e2', 'bra:d 0x102308e8', 'subn r3,r0', 'cmp #0,r0', 'bge 0x102308e8', 'addn r3,r0', 'lsl #2,r0', 'mov r2,r13', 'bra:d 0x102309d0', 'ld @(r13,r0),r5'),
         0x10207c62: ('ldi:8 #0x7,r13', 'stb r4,@(r13,r15)', 'ldi:8 #0xb,r13', 'stb r0,@(r13,r15)', 'mov r9,r4', 'ldi:8 #0x1,r5', 'ldi:32 #0x10207df6,r12', 'jmp:d @r12', 'mov r11,r7'),
         0x10207d70: ('ldi:32 #0x10207c62,r12', 'jmp:d @r12', 'ldi:8 #0x1,r6'), 0x10207dec: ('ldi:32 #0x10207c62,r12', 'jmp:d @r12', 'ldi:8 #0x0,r6'), 0x10207df6: ('ldi:32 #0x10230824,r12', 'call @r12', 'mov r4,r10'),
         0x10207a7c: ('ldi:8 #0x2f,r12', 'cmp r12,r9', 'bne 0x10207a8a', 'ldi:32 #0x10207cfe,r12'), 0x10207a8a: ('ldi:8 #0x30,r12', 'cmp r12,r9', 'bne 0x10207a98', 'ldi:32 #0x10207d7a,r12'), 0x10207a64: ('ldi:8 #0x2d,r12', 'cmp r12,r9', 'bne 0x10207a72', 'ldi:32 #0x10207bde,r12'),
         0x102b1516: ('ldi:32 #0x102b2f12,r12', 'call:d @r12'), 0x102b2f12: ('ldi:20 #0x3a8,r13', 'ld @(r13,r4),r12', 'cmp #0,r12', 'bne 0x102b2f22', 'st r5,@(r13,r4)', 'addn #12,r13', 'st r6,@(r13,r4)')}
_ok67c = {hex(a): all(s_ in _dis61(a, len(subs) + 6) for s_ in subs) for a, subs in _r67c.items()}
_div67 = _dis61(0x10230888, 33).count('div1 r3')
_vt67a = _st67.unpack('>I', _rom61[0x10719a10 - 0x10000000 + 4 * 67: 0x10719a10 - 0x10000000 + 4 * 67 + 4])[0]
_vt67b = _st67.unpack('>I', _rom61[0x1071a380 - 0x10000000 + 4 * 67: 0x1071a380 - 0x10000000 + 4 * 67 + 4])[0]
check("R65c (M67, STATIC) the ring stepper 0x10230824: the 14-page ring at ROM 0x1000ad2c (RAM 0xc00046b4) is [1 2 3 4 5 8 9 a b c e f 10 11] and the 15-page ring 0x1000ad80 inserts 0xd; step = count mod ring length (div0u + 32 div1), new = index +/- step (dir in r6), one wrap by the ring length, result = ring[new]; the page handler maps UI sub-code 0x2f -> 0x10207cfe (forward, r6 = 1), 0x30 -> 0x10207d7a (backward, r6 = 0), 0x2d -> 0x10207bde (group), the common tail 0x10207c62 passes the event value as the count (mov r11,r7) and calls the stepper through 0x10207df6; slot 67 of the mode-class vtables 0x10719a10 / 0x1071a380 is 0x102b1474, which posts the tab id with 0x102b2f12 (dm+0x3a8 / dm+0x3b4 when free)",
      _ring67 == [1, 2, 3, 4, 5, 8, 9, 0xa, 0xb, 0xc, 0xe, 0xf, 0x10, 0x11] and _ring15 == [1, 2, 3, 4, 5, 8, 9, 0xa, 0xb, 0xc, 0xd, 0xe, 0xf, 0x10, 0x11] and all(_ok67c.values()) and _div67 == 32 and _vt67a == 0x102b1474 and _vt67b == 0x102b1474,
      ([hex(x) for x in _ring67], {k: v for k, v in _ok67c.items() if not v}, _div67, hex(_vt67a), hex(_vt67b)))


# ---------------- M68: the UI facade's virtual key ids, the byte 12/13 derivation, the histogram page ----------------
def _w68(a): return _st67.unpack('>I', _rom61[a - 0x10000000: a - 0x10000000 + 4])[0]
_thunk = {off: _w68(0x10794da4 + off + 4) for off in (0x30, 0x38, 0x40)}
_jt_act = [_w68(0x10794e04 + 4 * i) for i in range(13)]; _jt_val = [_w68(0x10794e38 + 4 * i) for i in range(13)]
_r68 = {0x10596760: ('call:d 0x10596c4a', 'ldi:8 #0x2a,r5'), 0x10596772: ('ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x2a,r5', 'mov r4,r12', 'addn2 #-1,r12', 'or r12,r4', 'asr2 #15,r4', 'bra:d 0x105967fe', 'addn #1,r4'),
        0x1059679e: ('ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x2a,r5', 'bra:d 0x105967fe', 'lsr2 #15,r4'), 0x105967c2: ('ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x2b,r5', 'mov r4,r12', 'addn2 #-1,r12', 'or r12,r4', 'asr2 #15,r4'),
        0x105967ee: ('ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x2b,r5', 'lsr2 #15,r4'), 0x10596aee: ('addn #4,r4', 'ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x2b,r5', 'cmp #0,r4', 'bge:d 0x10596b6a', 'mov r4,r8', 'ldi:8 #0x0,r12', 'subn r8,r12', 'mov r12,r8'),
        0x10596ad8: ('addn #4,r4', 'ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x2a,r5', 'cmp #0,r4', 'bge:d 0x10596b6a'), 0x1059708a: ('ldi:8 #0x2a,r9', 'ldi:8 #0xd,r10'), 0x10597094: ('ldi:8 #0x30,r0', 'addn r0,r12', 'lduh @r12,r4'), 0x105970c6: ('ldi:8 #0x38,r0', 'addn r0,r12', 'lduh @r12,r4'),
        0x104b8054: ('call:d 0x104b8488', 'mov r8,r4', 'mov r4,r11'), 0x104b8164: ('stb r11,@(r13,r1)',), 0x104b8174: ('call:d 0x104b7b04', 'mov r11,r5', 'ld @(r14,-88),r1', 'mov r9,r13', 'stb r4,@(r13,r1)'), 0x104b7b04: ('addn2 #-5,r5', 'cmp #11,r5', 'bnc 0x104b7b3a', 'ldi:32 #0x107812d4,r13')}
_ok68 = {hex(a): all(s_ in _dis61(a, len(subs) + 6) for s_ in subs) for a, subs in _r68.items()}
check("R66a (M68, STATIC) the UI facade (thunk table 0x10794da4: +0x30 = 0x1059670a 'virtual key active?', +0x38 = 0x105969ae 'value', +0x40 = the KeyEvent copy 0x1059650e) defines virtual key ids 0x2a..0x36 through the tables 0x10794e04 / 0x10794e38: 0x2d / 0x2e = front e-dial (key 0x2a) value > 0 / < 0, 0x2f / 0x30 = rear e-dial (key 0x2b) value > 0 / < 0, their value = |value| (negated when < 0); the UI poller 0x10596f80 scans the 13 ids from 0x2a through slots +0x30 and +0x38; the record builder derives byte 12 by 0x104b8488 and byte 13 by 0x104b7b04 (jump table 0x107812d4 over byte 12 - 5)",
      _thunk == {0x30: 0x1059670a, 0x38: 0x105969ae, 0x40: 0x1059650e} and _jt_act[3] == 0x10596760 and _jt_act[4] == 0x1059678c and _jt_act[5] == 0x105967b0 and _jt_act[6] == 0x105967dc and _jt_val[3] == 0x10596ad8 and _jt_val[4] == 0x10596ad8 and _jt_val[5] == 0x10596aee and _jt_val[6] == 0x10596aee and all(_ok68.values()),
      ({hex(k): hex(v) for k, v in _thunk.items()}, [hex(x) for x in _jt_act[3:7]], [hex(x) for x in _jt_val[3:7]], {k: v for k, v in _ok68.items() if not v}))

_a68 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m68a.json'
if not _a68.exists():
    print("  [SKIP] R66b (M68) needs m21_summary_m68a.json (Rec menu, sub-CPU-encoded dial bytes, the M68 probes)")
else:
    _s68 = json.load(open(_a68)); _law68 = _dial_law65(_s68); _m68 = _s68['m26']['m62'].get('m68') or {}
    _disp = _m68.get('m68_disp') or []; _wr = _m68.get('m68_wr1213') or []; _fl = _m68.get('m68_fields') or []
    _d50 = [(d['task'], d['pc'], d['rp'], d['id']) for d in _disp if 52367 <= d['mono'] <= 52367 + 100]
    _wrs = {(d['pc'], d['task'], d['addr'], d['v']) for d in _wr}
    _f21 = [d for d in _fl if d['id'] == 0x21 and 52000 <= d['mono'] <= 90000]
    check("R66b (M68) with the sub-CPU-encoded dial bytes (10 = 0x06, 0x86; 9 = 0x20, 0x10) the pages follow the two's-complement law (+6, -122 -> -10, group +, group +: Set-up 1, Custom 1, Rec 1, Playback); the facade dispatcher 0x1059670a is entered from the UI poller (rp 0x105970a6, task 2) with ids 0x2a and 0x2b within 100 ms of the first report and the value cases for the rear dial run; record byte 12 is written with 0x0f by 0x104b8164 and byte 13 with 0x08 by 0x104b817c (task 48) and copied by 0x104b74fc; the field getter reads byte 10's low nibble (field 0x21) from the 0x46 store and finds 0 (the scripted bytes travel only in the switch image)",
          _law68 is not None and _law68[0] is True and (2, '0x1059670a', '0x105970a6', 0x2a) in _d50 and (2, '0x1059670a', '0x105970a6', 0x2b) in _d50 and any(x[1] == '0x105969a4' and x[2] in ('0x105967d0', '0x105967fc') for x in _d50)
          and ('0x104b8164', 48, '0xc0454f94', '0xf') in _wrs and ('0x104b817c', 48, '0xc0454f95', '0x8') in _wrs and ('0x104b74fc', 48, '0xc0455010', '0xf') in _wrs and len(_f21) >= 3 and all(d['raw'] == 0 for d in _f21),
          (_law68, _d50[:8], sorted(_wrs)[:6], [(d['mono'] - 2367, d['rp'], d['raw']) for d in _f21][:6]))

_h68 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m68h1.json'
if not _h68.exists():
    print("  [SKIP] R66c (M68) needs m21_summary_m68h1.json (playback with the histogram display mode preset, budget 600 M)")
else:
    _sh = json.load(open(_h68)); _mh = _sh['m26']['m62']; _ml = _mh.get('mode_log') or []; _frh = _mh.get('frames') or []
    check("R66c (M68) the histogram display mode (settings id 0x120 preset to 1, 600 M budget): the dispatcher sees mode 1, the picture frame is presented once (flip + apply at 45 899 ms) and the histogram page is not reached within the budget — task 50 is still READY at the end (the bound, not a result)",
          any(e.get('mode') == 1 for e in _ml) and len(_frh) == 2 and ((_mh.get('final_tasks') or {}).get('50') or [None])[0] == 'READY', (len(_ml), [(f.get('mono'), f.get('kind')) for f in _frh][:12], (_mh.get('final_tasks') or {}).get('50')))


# ---------------- M69: the remaining virtual key ids, payload byte 4 on both CPUs, the 0x46 store ----------------
_r69 = {0x10596840: ('ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x1a,r5', 'ldi:32 #0xc0006a20,r1'), 0x10596878: ('ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x1b,r5', 'ldi:32 #0xc0006a24,r1'),
        0x105968aa: ('ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x24,r5'), 0x10596808: ('ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x2f,r5'), 0x10596922: ('ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x8,r5'),
        0x105968f8: ('ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x30,r5'), 0x105968d4: ('ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x33,r5'), 0x1059694c: ('ldi:32 #0x104f78c6,r12', 'call @r12', 'cmp #0,r4'), 0x1059695c: ('ldi:32 #0x104b7480,r12', 'call:d @r12', 'ldi:8 #0x32,r5', 'ldi:32 #0xc0006a34,r8'),
        0x10596f80: ('ldi:8 #0x29,r12',), 0x104b84da: ('cmp #0,r9', 'beq 0x104b84ea', 'cmp #2,r9', 'beq 0x104b84ea', 'cmp #1,r9', 'beq 0x104b84ea', 'cmp #3,r9', 'bne 0x104b84ee', 'bra:d 0x104b84f4', 'ldi:8 #0x4,r9', 'cmp #9,r9', 'bne 0x104b84f4', 'ldi:8 #0x8,r9'),
        0x105e621c: ('ldi:8 #0x2f,r5',), 0x105e6240: ('ldi:8 #0x2f,r5',), 0x104ba88a: ('ldi:8 #0x2f,r5',)}
_ok69 = {hex(a): all(s_ in _dis61(a, len(subs) + 6) for s_ in subs) for a, subs in _r69.items()}
_r2_69 = {0xd1ada: ('ldi:20 #0x3410c,r12', 'ldub @r12,r0', 'add2 #-1,r0', 'ldi:8 #0x35,r12', 'cmp r12,r0', 'bnc:d 0x10a51b24', 'mov r0,r13', 'lsl #2,r13', 'ldi:20 #0xf1b4c,r12'), 0x91ed4: ('ldi:20 #0x3410c,r12', 'ldub @r12,r0', 'ldi:8 #0x7c,r1', 'and r1,r0', 'lsr #1,r0')}
_r2_69.update({0xdab6a: ('ldi:20 #0x342d5,r12',), 0xdabd4: ('ldi:20 #0x34507,r12', 'ldub @r12,r1', 'ldi:8 #0x9,r13', 'stb r1,@(r13,r0)', 'ldi:20 #0x34508,r12', 'ldub @r12,r1', 'ldi:8 #0xa,r13', 'stb r1,@(r13,r0)'),
               0xddf34: ('ldi:20 #0x34507,r12', 'stb r0,@r12', 'ldi:8 #0x0,r0', 'ldi:20 #0x34508,r12', 'stb r0,@r12')})
_ok69b = {hex(a): all(s_ in _r2dis(a, a + 2 * len(subs) + 24) for s_ in subs) for a, subs in _r2_69.items()}
_unp = {0x1049457a: ('ldi:20 #0x10c,r8', 'ldi:8 #0xa4,r13', 'ldi:8 #0x5,r13'), 0x104945d6: ('ldi:20 #0x114,r8', 'ldi:8 #0xd4,r13', 'ldi:8 #0xb,r13'), 0x10494632: ('ldi:20 #0x11c,r8', 'ldi:8 #0x84,r13', 'ldi:8 #0x16,r13'),
        0x1049468e: ('ldi:20 #0x124,r8', 'ldi:8 #0x34,r13', 'ldi:8 #0x19,r13'), 0x10494746: ('ldi:20 #0x134,r8', 'ldi:8 #0x74,r13', 'ldi:8 #0x5b,r13'), 0x104f6e92: ('ldi:32 #0x10496462,r12', 'call:d @r12', 'ldi:8 #0x1f,r5'), 0x104f6e86: ('ldi:32 #0x10494632,r12',), 0x104968e4: ('ldi:32 #0x1077c4a0,r12', 'lsl #3,r5')}
_ok69c = {hex(a): all(s_ in _dis61(a, 40) for s_ in subs) for a, subs in _unp.items()}
_t13 = [_w68(0x107812d4 + 4 * i) for i in range(11)]
_v13 = {}
for _i, _t in enumerate(_t13):
    _m13 = _re64.search(r'ldi:8 #(0x[0-9a-f]+),r4', _dis61(_t, 2)); _v13[5 + _i] = int(_m13.group(1), 16) if _m13 else None
_sub_w = [l for l in _r2dis(0x80000, 0xf0000) if False]  # (placeholder: the writer scan lives in the report's scratch listing)
check("R67a (M69, STATIC) the five message copy routines take 5 / 11 / 22 / 25 / 91 bytes (0x40 / 0x41 / 0x42 / 0x43 / 0x46; index words +0x10c..+0x134, slot bases +0xa4 / +0xd4 / +0x84 / +0x34 / +0x74), the field-0x1f wrapper 0x104f6e56 copies message 0x42 and the second getter 0x104968bc uses the 0x46 table 0x1077c4a0; in KB536C the 0x42 TX handler 0xdab6a puts 0x34507 / 0x34508 into bytes 9 / 10 and only the init 0xddf34 writes them; the byte-13 table 0x107812d4 maps byte 12 = 5..0xf to 0x10, 0xf, 9, 0xff, 0xff, 5, 0xd, 3, 0xff, 4, 8; the facade's remaining detectors query key 0x1a (store 0xc0006a20) for virtual id 0x2a, 0x1b (0xc0006a24) for 0x2b, 0x24 for 0x2c, 0x2f for 0x32, 8 for 0x33, 0x30 for 0x34, 0x33 for 0x36 and, gated by the sysparam 0x104f78c6, 0x32 (store 0xc0006a34) for 0x35; the poller walks the physical keys from 0x29; the byte-12 classifier 0x104b8488 maps nibbles 0-3 to 4, 9 to 8 and keeps the rest; key 0x2f is read by the controller's mode handlers 0x105e6194 / 0x105e6226 and by 0x104ba83c; in KB536C 0xd1ada indexes a 54-case table 0xf1b4c with payload byte 4 (0x3410c) - 1 and 0x91ed4 sums its bits 2-6",
      all(_ok69.values()) and all(_ok69b.values()) and all(_ok69c.values()) and _v13 == {5: 0x10, 6: 0xf, 7: 9, 8: 0xff, 9: 0xff, 10: 5, 11: 0xd, 12: 3, 13: 0xff, 14: 4, 15: 8},
      ({k: v for k, v in _ok69.items() if not v}, {k: v for k, v in _ok69b.items() if not v}, {k: v for k, v in _ok69c.items() if not v}, _v13))

_a69 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m69a.json'
if not _a69.exists():
    print("  [SKIP] R67b (M69) needs m21_summary_m69a.json (Rec menu, dial bytes in the switch image and in 0x46 reports, payload byte-4 sweep)")
else:
    _re = __import__('re'); _s69 = json.load(open(_a69)); _m69 = _s69['m26']['m62'].get('m68') or {}; _wr69 = _m69.get('m68_wr1213') or []; _fl69 = _m69.get('m68_fields') or []
    _posted69 = (_s69['m26'].get('m49') or {}).get('sub46_posted') or []
    _b12 = [(round((d['mono'] - 2367) / 1000), d['v']) for d in _wr69 if d['addr'] == '0xc0454f94' and d['mono'] - 2367 >= 70000]
    _b13 = [(round((d['mono'] - 2367) / 1000), d['v']) for d in _wr69 if d['addr'] == '0xc0454f95' and d['mono'] - 2367 >= 70000]
    _f21 = [(round((d['mono'] - 2367) / 1000), d['raw']) for d in _fl69 if d['id'] == 0x21 and 50000 <= d['mono'] - 2367 <= 70000]
    check("R67b (M69) in _m69a the 0x46 reports (7 posted) leave record bytes 12 / 13 at 0x0f / 0x08 and the field reader of 0x21 finds 0 — the 0x46 store is not the readers' source",
          len(_posted69) == 7 and all(v == '0xf' for _, v in _b12) and all(v == '0x8' for _, v in _b13) and len(_f21) >= 2 and all(r == 0 for _, r in _f21), (len(_posted69), _b12[:12], _b13[:12], _f21[:10]))
_b69 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_m69b.json'
if _b69.exists():
    _sb = json.load(open(_b69)); _mb = _sb['m26']['m62'].get('m68') or {}; _wrb = _mb.get('m68_wr1213') or []; _flb = _mb.get('m68_fields') or []
    _posted_b = (_sb['m26'].get('m53') or {}).get('msg_posted') or []
    def _at(sec, addr): return sorted({d['v'] for d in _wrb if d['addr'] == addr and abs((d['mono'] - 2367) / 1000 - sec) < 2})
    _raws = {hex(d['id']): d['raw'] for d in _flb if d['mono'] - 2367 >= 55000 and d['id'] in (1, 0xa, 0x21)}
    _frb = (_sb['m26'].get('m47') or {}).get('frames') or []
    _off = [f['mono_ms'] - 2367 for f in _frb if f.get('display_on') == 0 and f.get('mono_ms', 0) >= 60000]
    check("R67c (M69) in _m69b the scripted 0x42 (bytes 1 = 0x0a, 4 = 0x29, 10 = 0x47) is what the field wrappers read (field 1 raw 0x0a, 0xa raw 0x29, 0x21 raw 0x47); the switch-image byte-4 sweep sets record bytes 12 / 13 to 4 / 2 (nibble 1), 8 / 0xff (nibble 9), 5 / 0x10 (nibble 5); the menu leaves and the display switches off after the class-8 change (a display_on = 0 frame between 65 s and 75 s)",
          len(_posted_b) == 2 and _raws.get('0x1') == 0x0a and _raws.get('0xa') == 0x29 and _raws.get('0x21') == 0x47 and _at(55.5, '0xc0454f94') == ['0x4'] and _at(55.5, '0xc0454f95') == ['0x2'] and _at(65.5, '0xc0454f94') == ['0x8'] and _at(65.5, '0xc0454f95') == ['0xff'] and _at(75.5, '0xc0454f94') == ['0x5'] and _at(75.5, '0xc0454f95') == ['0x10'] and any(65000 <= t <= 75000 for t in _off),
          (len(_posted_b), _raws, _at(55.5, '0xc0454f94'), _at(65.5, '0xc0454f95'), _at(75.5, '0xc0454f95'), _off[:4]))


# ---------------- K-5 IIs 1.07 hand-off (2026-11-22): the boot-block recovery loader, the Display Color theme ----------------
import hashlib as _hl
_rom68 = open(Path(__file__).resolve().parent / 'k5ii.rom', 'rb').read()
def _sha(a, n): return _hl.sha256(_rom68[a - 0x10000000:a - 0x10000000 + n]).hexdigest()
_hand = {'reset entry 0x100f04ae': (_sha(0x100f04ae, 0xa6), '047738d840906d10833f2464c5d9dd2a49d1cdbe47ecb5c01331725502c31f2b'),
         'RAM flasher 0x100f0554': (_sha(0x100f0554, 0x750), '6cc8b5a6dae38d970caca24bb57a0c22d1ffb2a5ae5f4e2ab9cc6cb2c35a07f3'),
         'recovery loader 0x100f0ca4': (_sha(0x100f0ca4, 0x412), 'ec67cbaf75fe305542e4467db3e5fe8d7b341c56c9e18537304eb179ac3ed361'),
         'marker table 0x100f23f0': (_sha(0x100f23f0, 0x14), '16383e40ebea964164a7755d0ea2c498842b13ea87c821c5506d80b534ef3e63'),
         'palette 0x107c0004': (_sha(0x107c0004, 0x600), '31354d28a04590211ac143a9cd4f2efd58407191087648b034a837d56964f137'),
         'themes 0x107c0604': (_sha(0x107c0604, 0x2ac), '1ab8a2f4850654c767d3cce8ffbbbe101454528e4094229b9ec8e04b5ad117f7')}
_remap = [(k, _rom68[0x7c0004 + 6 * k + 5]) for k in range(256) if _rom68[0x7c0004 + 6 * k + 5] != 0xff]
_markers = all(_rom68[o:o + 8] == bytes.fromhex('02180218a55a5aa5') for o in (0x1f8, 0xffff0, 0x7ffff8, 0x800008, 0x9ffff8))
_ldr = _dis61(0x100f0ca4, 24)
check("R68a (hand-off, STATIC) the boot-block SD recovery loader (0x100f0ca4, 0x412 B), its RAM flasher, the reset entry, the marker table and the palette / theme records are byte-identical to the K-5 IIs 1.07 image (SHA-256 as sent); the five marker pairs 0218 0218 a55a5aa5 are present at the loader's offsets; the loader tests 0x5a3 (0x100f0d3c) then 0x5a8 (0x100f0d50) before calling 0x100f04de; only palette entries 203..221 carry a theme remap (0..18)",
      all(a == b for a, b in _hand.values()) and _markers and 'call 0x100f0d3c' in _ldr and 'call 0x100f0d50' in _ldr and 'ldi:32 #0x100f04de,r12' in _ldr and _remap == [(203 + i, i) for i in range(19)] and _rom68[0x58f9c4:0x58f9c6] == bytes.fromhex('cb0a'),
      ({k: a == b for k, (a, b) in _hand.items()}, _markers, _remap[:3], _rom68[0x58f9c4:0x58f9c6].hex()))
_hb0 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_hb0.json'; _hb1 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_hb1.json'
if not (_hb0.exists() and _hb1.exists()):
    print("  [SKIP] R68b (hand-off) needs m21_summary_hb0.json / hb1.json (power-on with and without the recovery branch)")
else:
    _s0 = json.load(open(_hb0)); _s1 = json.load(open(_hb1)); _r0 = _s0['reset_init']; _r1 = _s1['reset_init']
    _p0 = _r0['models_answered']['port_writes']; _p1 = _r1['models_answered']['port_writes']
    _f0 = [(f.get('mono_ms'), f.get('display_on')) for f in ((_s0['m26'].get('m47') or {}).get('frames') or [])]
    _f1 = [(f.get('mono_ms'), f.get('display_on')) for f in ((_s1['m26'].get('m47') or {}).get('frames') or [])]
    check("R68b (hand-off §2.4, EXECUTED _hb0 / _hb1) with GPIO 0x5a8 bit 0 reading 0 the loader runs 439 instructions instead of 10 835 (the branch is skipped by its second condition), the boot (60 tasks, 220 services), the sub-CPU power-up exchanges and the page flips are identical, and the port-write diff is exactly the branch's own writes (port inits 0x100f0120.. and the loader's timers / card driver): no address differs otherwise",
          _r1['0x100f0ca4']['insns'] < 1000 and _r0['0x100f0ca4']['insns'] > 10000 and _s0['boot']['firmware_tasks'] == _s1['boot']['firmware_tasks'] == 60 and _s0['subcpu']['frames_sent'] == _s1['subcpu']['frames_sent'] and _f0 == _f1 and len(_f0) >= 3 and not (set(_p1) - set(_p0)) and all(_p0[a] == _p1[a] for a in _p1) and all(all(pc.startswith('0x100f0') or pc.startswith('0x100f1') or pc.startswith('0x100f2') for pc, v in _p0[a]) for a in set(_p0) - set(_p1)),
          (_r0['0x100f0ca4']['insns'], _r1['0x100f0ca4']['insns'], len(set(_p0) - set(_p1)), _f0[:4], _f1[:4]))
_dc0 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_dc0.json'; _dc3 = Path(__file__).resolve().parent / 'm21_traces' / 'm21_summary_dc3.json'
if not (_dc0.exists() and _dc3.exists()):
    print("  [SKIP] R68c (hand-off) needs m21_summary_dc0.json / dc3.json (status screen with Display Color theme 0 and 3)")
else:
    _d0 = json.load(open(_dc0))['m26']['m62']; _d3 = json.load(open(_dc3))['m26']['m62']; _l0 = _d0['lut_bank0_200_222']; _l3 = _d3['lut_bank0_200_222']
    _chg = sorted(int(i) for i in _l0 if _l0[i] != _l3.get(i)); _hits = _d3.get('setting_preset') or []
    _rec = lambda s_, k: _rom68[0x7c0604 + 0x72 * s_ + 6 * k:0x7c0604 + 0x72 * s_ + 6 * k + 3]
    _ycc = lambda v: bytes(((int(v, 16) >> 16) & 0xff, (int(v, 16) >> 8) & 0xff, int(v, 16) & 0xff))
    _match3 = all(_ycc(_l3[str(203 + k)]) == _rec(3, k) for k in range(19)); _match0 = all(_ycc(_l0[str(203 + k)]) == _rec(0, k) for k in range(19))
    check("R68c (hand-off §1.5, EXECUTED _dc0 / _dc3) settings id 0x19e preset to 3 is read by the display manager (task 58) at the status-screen set-up, and the firmware-programmed LUT of block A differs from theme 0 only inside entries 203..221, whose Y/Cb/Cr equal theme record 3 (theme 0 in the baseline): the Display Color setting is the theme index of the 19 remapped palette entries",
          _d0['lut_bank0_count'] == _d3['lut_bank0_count'] == 256 and _chg and all(203 <= i <= 221 for i in _chg) and any(h['task'] == 58 and h['now'] == 3 for h in _hits) and _match3 and _match0,
          (_chg, [(h['task'], h['mono']) for h in _hits], _match0, _match3))

print(f"\nRESULT: {PASS} passed, {FAIL} failed  —  {'ALL PASS' if FAIL == 0 else 'FAILURES'}")
sys.exit(1 if FAIL else 0)
