"""p3ntax_m42.py — M42 items 1-2: the consumer session's reaction to the manager's hand-back, and the objects the display server's
key logic consults for every key record.
Findings (K5II_M42_REPORT.md, investigation §28): the playback-menu hand-back is the display manager processing the MENU key record
a SECOND time — the controller's transition consumer (task 59, rp 0x105e66ca) pushes a pool copy of the record to the manager's push
0x102aeff8 while consuming the session's [1, 0x30012] request, before the menu exists; once the menu is up the exit path runs (task 24
context), finds the owner flag (M40) and stores the hand-back value 0x20000; task 59 resets the manager and wakes the session worker,
which acknowledges (flag 106 bit 2) and redraws "No image".  The "listeners" iterated by 0x10598426 are UI-stack elements (vtables
0x1072ebc0: slot +0x10 = a present routine; 0x1072eae8: slot +0x18 = an element state step; 0x10794ec4/b44/a9c), not key tables; the
"six controllers" of M41 are 20 static records (0xc0012d94.., stride 0x3b8) walked by 0x105ac15c.
Instrumentation on top of p3ntax_m41.py: every virtual call site of 0x10598210..0x10598700 records (t, task, site, object, its
vtable, target); the controllers' common entry 0x105ac15c records the object and its vtable; the manager's push 0x102aeff8 records
the record pointer and its image bytes.  Option: P3NTAX_M42_FROM=t (default 40 M) — record from this instruction count on.
Run: P3NTAX_SWITCH_STOP_T=45000000 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=26000000 P3NTAX_UI_REQUEST_VALUE=0x3001e P3NTAX_KEY_SCRIPT="50000000:0x07;51000000:idle;56000000:0x13;57000000:idle" P3NTAX_TAG=_m42a python3 p3ntax_m42.py"""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m41 as M41
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe

SITES = [0x1059822c, 0x1059823c, 0x10598258, 0x1059826a, 0x1059827a, 0x10598296, 0x1059829e, 0x105982b0, 0x105982c4, 0x105982ce, 0x105982e2, 0x105982fa, 0x10598306, 0x1059831c, 0x10598326, 0x10598342, 0x10598352, 0x1059835e, 0x10598386, 0x10598392, 0x1059839e, 0x105983d8, 0x105983e6, 0x105983f4, 0x10598402, 0x1059840e, 0x1059841c, 0x10598472, 0x10598486, 0x105984a4, 0x105984ba, 0x105984d4, 0x105984ec, 0x1059851a, 0x1059852e, 0x10598544, 0x10598560, 0x1059856c, 0x1059858c, 0x105985a2, 0x105985be, 0x105985e0, 0x10598602, 0x10598612, 0x1059861e, 0x1059862a, 0x10598668, 0x105986a6, 0x105986b4, 0x105986c2, 0x105986ce, 0x105986dc, 0x105986f6]
ST = {'vcalls': [], 'ctrl': [], 'push': []}


def setup_m42(ctx):
    M41.setup_m41(ctx)
    h, k = ctx['h'], ctx['k']
    t0 = int(os.environ.get('P3NTAX_M42_FROM', '40000000'), 0)
    for pc in SITES:
        def a_site(cpu, h_, k_, pc=pc):
            if k_.t < t0 or len(ST['vcalls']) >= 4000: return
            obj = cpu.r[4]; ST['vcalls'].append((k_.t, k_.current.id if k_.current else None, pc, obj, _safe(h_, obj) if obj else None, cpu.r[12], cpu.r[5], cpu.r[6]))
        ACTIONS[pc] = a_site
    old_menu = ACTIONS.get(0x105ac15c)
    def a_ctrl(cpu, h_, k_):
        if old_menu: old_menu(cpu, h_, k_)
        if k_.t >= t0 and len(ST['ctrl']) < 2000: ST['ctrl'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], _safe(h_, cpu.r[4]), cpu.r[5], cpu.r[6], cpu.rp))
    ACTIONS[0x105ac15c] = a_ctrl
    def a_push(cpu, h_, k_):
        if k_.t >= t0 and len(ST['push']) < 400: ST['push'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], cpu.r[5], [_safe(h_, cpu.r[5] + 4 + i, 1) for i in range(4)], cpu.rp))
    ACTIONS[0x102aeff8] = a_push


def phase_m42(ctx, budget=20_000_000):
    res = M41.phase_m41(ctx, budget)
    m = {'label': 'M42: hand-back reaction and key listeners'}
    try:
        vc = ST['vcalls']
        m['vcalls_total'] = len(vc)
        m['vcalls_by_site_vt'] = collections.Counter((hex(pc), hex(vt or 0), hex(tgt)) for t, task, pc, obj, vt, tgt, r5, r6 in vc).most_common(60)
        m['vcalls_timeline'] = [(t, task, hex(pc), hex(obj), hex(vt or 0), hex(tgt), hex(r5), hex(r6)) for t, task, pc, obj, vt, tgt, r5, r6 in vc][:300]
        m['listener_vtables'] = sorted({hex(vt or 0) for t, task, pc, obj, vt, tgt, r5, r6 in vc})
        m['ctrl_calls'] = [(t, task, hex(obj), hex(vt or 0), hex(r5), hex(r6), hex(rp)) for t, task, obj, vt, r5, r6, rp in ST['ctrl']][:120]
        m['ctrl_vtables'] = collections.Counter((hex(obj), hex(vt or 0)) for t, task, obj, vt, r5, r6, rp in ST['ctrl']).most_common(20)
        m['push_calls'] = [(t, task, hex(dm), hex(rec), img, hex(rp)) for t, task, dm, rec, img, rp in ST['push']][:60]
    except Exception as e:
        m['report_error'] = repr(e)
    res['m42'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_CARD_DIR', 'virtual_card_clean')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m42')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m42(ctx, budget=budget)), pre_hook=setup_m42)
    m = s.get('m26', {}).get('m42', {})
    print(json.dumps(R._hx(m), indent=1, default=str)[:40000])


if __name__ == '__main__': main()
