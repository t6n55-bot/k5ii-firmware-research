#!/usr/bin/env python3
"""p3ntax_m38.py — M38 items 1-2: (1) scripted keys in the rendered consumer menu, (2) the Destination Name editor (mode 0x3001e,
screen 0xa7): which components the screen registers, which are drawn, and why the character strip is empty.
Everything executed is firmware; the host steps are those of p3ntax_m35.py / p3ntax_m37.py (+ the optional session go step).
Findings (K5II_M38_REPORT.md, investigation §24):
 * the four-way pad and key 6 are main-CPU GPIO 0x5a0 pins (bit 0 -> key 0x06, 1 -> 0x14, 2 -> 0x13, 3 -> 0x12, 4 -> 0x11); the
   input task's builder overwrites the sub-CPU image bits for them (a pressed sub-CPU byte 3 reaches the record as 0xff);
   P3NTAX_KEY_SCRIPT drives these codes through ResetHwModel.gpio_script.  The switch image starts at record + 4.
 * the Rec Mode menu (display-manager mode 0x30011) ignores all five keys; navigation belongs to the UI session, which the
   firmware creates itself after the editor exits on its first switch report (0x18 -> 0x20000 -> tasks 62..67); the session
   draws "No card in the camera" (49.38 M) and wakes on keys without changing anything.
 * the strip = 63 type-25 rows (one character each, ROM table 0x10771104; row draw-one 0x1040c5e4) whose type-20 children all
   fail the draw gate 0x1061bb62 (the gate reads the owner's surface binding; the rows are never bound by the full draw 0x101fcf14).
Component factory 0x101fb9ba(registry, id): the registry (0xc000a294) holds a list of group tables (iterator 0x10481c9a:
element = *(node - 4), from *(registry+4) to *(registry)); a group is chosen by id & 0xffff0000 and scanned in records of
0x14 bytes (word 0 = id, 0 terminates): word 1 = type, +8, +0xc, +0x10/+0x12 = x/y.  The factory exit 0x101fbd70 leaves
r9 = the list node (+0 owner, +4 id, +0x18 visible, +0x1c component object, +0x28 node-class vtable).  Draw-one
0x101f8f88(node) calls the node class's slot +0x150 (0x101f9028 -> gate 0x1061bb62) and then the full draw 0x101fcf14.
Run (menu + GPIO key): P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=32000000 P3NTAX_UI_REQUEST_VALUE=0x30011 P3NTAX_KEY_SCRIPT="41000000:0x12;56000000:idle" P3NTAX_TAG=_m38x12 python3 p3ntax_m38.py
Run (editor census): P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=20000000 P3NTAX_UI_REQUEST_VALUE=0x3001e P3NTAX_TAG=_m38s10 python3 p3ntax_m38.py
Options: P3NTAX_SESSION_GO=<t> (host go signal for session tasks waiting for bit 1; found nothing in the normal branch)."""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m37 as M37
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT
from p3ntax_m28 import _safe

DRAW_ONE = 0x101f8f88        # (node): visible byte +0x18, object +0x28 -> vtable thunk +0x150
ST = {'comps': [], 'drawone': [], 'pending': None, 'dbg': [], 'events': [], 'surf': [], 'gate': [], 'dentry': [], 'pins': []}
EVENT_PCS = {0x102b01d0: 'dm: create screen (r5 = id)', 0x102a9efc: 'dm: set mode (r5)', 0x101f37f4: 'dm: exit_signal(dm, value r5)', 0x102b1f84: 'dm: exit value', 0x1060c212: 'session SHOW (mode r5)', 0x1060c332: 'session DISPATCH', 0x105e3bd8: 'controller: create UI session (factory-B)', 0x105e5e48: 'controller: transition request', 0x105e562e: 'controller key handler (record r5)', 0x1040c5e4: 'strip item: draw-one (type-25 node vt slot +0x128)', 0x1040c468: 'strip item: vt slot +0x30', 0x1040c520: 'strip item: vt slot +0x90', 0x1040ca16: 'strip item: vt slot +0x160', 0x1040c462: 'strip item: vt slot +0x80', 0x104a8f0e: 'display server: apply A (0x104a8f0e)', 0x104a8ff4: 'display server: apply B (0x104a8ff4)', 0x104ad4a6: 'display server: apply C (0x104ad4a6, manager path)', 0x1069cd32: 'display driver: apply write routine', 0x1060c428: 'screen manager open', 0x1060c45a: 'screen manager: create session', 0x1034b92a: 'session A0: present path 1', 0x1034baf2: 'session A0: present path 2'}


def _rd(h, a, sz=4):
    if a is None: return None
    if 0x80000000 <= a < 0x84000000: a = 0xc0000000 + (a - 0x80000000)      # M33: uncached RAM alias
    return _safe(h, a, sz)


def _tables(h, reg):
    """candidate group-table pointers of the registry: the factory walks a container from *(reg+4) to *(reg) with the iterator
    0x10481c9a (element = *(node - 4)) / 0x10481c52 (advance); three layouts are tried (list with value at node-4, list with
    value at node+0 / next at node+4, vector of pointers)"""
    start, end = _rd(h, reg + 4), _rd(h, reg)
    if not start or not end: return []
    out = []
    node = start
    for _ in range(64):                                   # layout A: value at node-4, next at node+0
        if node == end or not node: break
        v = _rd(h, node - 4); nxt = _rd(h, node)
        if v and 0x10000000 <= v < 0x10800000: out.append(('A', v))
        if not nxt or nxt == node: break
        node = nxt
    node = start
    for _ in range(64):                                   # layout B: value at node+0, next at node+4
        if node == end or not node: break
        v = _rd(h, node); nxt = _rd(h, node + 4)
        if v and 0x10000000 <= v < 0x10800000: out.append(('B', v))
        if not nxt or nxt == node: break
        node = nxt
    if end > start and end - start <= 0x1000:              # layout C: vector of pointers
        for p in range(start, end, 4):
            v = _rd(h, p)
            if v and 0x10000000 <= v < 0x10800000: out.append(('C', v))
    return out


def lookup(h, reg, cid):
    """the factory's lookup (0x101fb9ba..0x101fba70): group = the first table whose record-0 id has the class half of cid, then
    records of 0x14 bytes until id 0 (word 1 = type, +8, +0xc, +0x10/+0x12 = x/y)"""
    for lay, tbl in _tables(h, reg):
        first = _rd(h, tbl)
        if first is None or (first & 0xffff0000) != (cid & 0xffff0000): continue
        a = tbl
        for _ in range(512):
            w0 = _rd(h, a)
            if not w0: break
            if w0 == cid:
                return {'rec': a, 'tbl': tbl, 'lay': lay, 'type': _rd(h, a + 4), 'w8': _rd(h, a + 8), 'wc': _rd(h, a + 0xc), 'x': _rd(h, a + 0x10, 2), 'y': _rd(h, a + 0x12, 2)}
            a += 0x14
        return {'tbl': tbl, 'lay': lay, 'missing': True}
    return None


def setup_m38(ctx):
    M37.setup_m37(ctx)
    h, k = ctx['h'], ctx['k']
    def a_create(cpu, h_, k_):           # ACTIONS run on every hit (the WATCH/EXTRA path is capped by LIMIT)
        reg, cid = cpu.r[4], cpu.r[5]; info = lookup(h_, reg, cid)
        if info is None: ST['dbg'] = ST['dbg'][-19:] + [{'t': k_.t, 'reg': reg, 'id': cid, 'w0': _rd(h_, reg), 'w4': _rd(h_, reg + 4), 'around_start': [_rd(h_, (_rd(h_, reg + 4) or 16) - 16 + 4 * i) for i in range(12)], 'around_end': [_rd(h_, (_rd(h_, reg) or 16) - 16 + 4 * i) for i in range(12)]}]
        if False: ST['dbg'].append({'t': k_.t, 'reg': reg, 'id': cid, 'w0': _safe(h_, reg), 'w4': _safe(h_, reg + 4), })
        ST['pending'] = (k_.t, reg, cid, info); M37.STATE['pending'] = ST['pending']
    ACTIONS[M37.CREATE] = a_create
    old_exit = ACTIONS.get(M37.CREATE_EXIT)
    def a_exit(cpu, h_, k_):
        p = ST['pending']; node = cpu.r[9]; obj = _safe(h_, node + 0x28) if node else None; vt = _safe(h_, obj) if obj else None
        if len(ST['comps']) < 12000:
            ST['comps'].append({'t': k_.t, 'task': k_.current.id if k_.current else None, 'id': p and p[2], 'rec': p and p[3], 'node': node, 'obj': obj, 'vt': vt, 'vis': _safe(h_, node + 0x18, 1) if node else None})
        if old_exit: old_exit(cpu, h_, k_)
        ST['pending'] = None
    ACTIONS[M37.CREATE_EXIT] = a_exit
    WATCH[DRAW_ONE] = 'ui: draw one node'; LIMIT[DRAW_ONE] = 50
    def a_drawone(cpu, h_, k_):
        node = cpu.r[4]
        if len(ST['drawone']) < 40000: ST['drawone'].append((k_.t, node, _safe(h_, node + 0x18, 1), _safe(h_, node + 0x28), cpu.rp, _safe(h_, node), _safe(h_, node + 4), _safe(h_, node + 0x1c)))
    ACTIONS[DRAW_ONE] = a_drawone
    def a_surf(cpu, h_, k_):                          # draw entry 0x101fcf14: after the surface getter (comp+0x1c byte picks 0x104ac138 / 0x104ac13e), r12 = surface (0 -> no draw)
        if len(ST['surf']) < 20000: ST['surf'].append((k_.t, cpu.r[8], _safe(h_, cpu.r[8] + 0x1c, 1), cpu.r[12], _safe(h_, cpu.r[8])))
    ACTIONS[0x101fcf4a] = a_surf
    def a_gate(cpu, h_, k_):                          # draw-one 0x101f8f88 after the slot +0x150 call: r8 = node, r4 = result (0 -> not drawn)
        if len(ST['gate']) < 20000: ST['gate'].append((k_.t, cpu.r[8], cpu.r[4], _safe(h_, cpu.r[8] + 0x28), _safe(h_, cpu.r[8] + 0x24), _safe(h_, cpu.r[8] + 0x40), _safe(h_, cpu.r[8] + 0x1c)))
    ACTIONS[0x101f8fb2] = a_gate
    def a_drawentry(cpu, h_, k_):
        if len(ST['dentry']) < 20000: ST['dentry'].append((k_.t, cpu.r[4], cpu.rp, _safe(h_, cpu.r[4] + 0x1c, 1), _safe(h_, cpu.r[4])))
    ACTIONS[0x101fcf14] = a_drawentry
    if os.environ.get('P3NTAX_SESSION_GO'):              # M38: host go signal for the UI-session tasks the firmware creates in the normal branch (RECONSTRUCTED, as M35)
        t_go = int(os.environ['P3NTAX_SESSION_GO'], 0)
        def go_action(k_, h_):
            waiting = [t for t in k_.tasks.values() if t.id >= 62 and t.state == 'WAITING' and t.wait and t.wait['kind'] == 'twai_flg' and t.wait['ptn'] == 2 and t.wait['tmout'] == -1]
            for t in waiting: k_.host_set_flg(t.wait['fid'], 0x2, origin='host go signal for the firmware-created UI session task (RECONSTRUCTED: the controller go path 0x105e4ed0 -> 0x101f41ce is STATIC only)')
            ST['session_go'] = {'t': k_.t, 'tasks': [t.id for t in waiting]}
            ctx['say']('m38: session go signal', ST['session_go'])
        h.boundary_actions = (getattr(h, 'boundary_actions', None) or []) + [{'label': 'session go', 'pred': (lambda kern: kern.t >= t_go), 'action': go_action, 'done': False}]
    def a_pin(cpu, h_, k_):                           # M39: every hal pin read 0x1067d1d0(pin object): port +0x10, mask +0x1c
        if len(ST['pins']) < 20000: ST['pins'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], _safe(h_, cpu.r[4] + 0x10), _safe(h_, cpu.r[4] + 0x1c), cpu.rp))
    ACTIONS[0x1067d1d0] = a_pin
    for pc, what in EVENT_PCS.items():
        def a_ev(cpu, h_, k_, what=what):
            if len(ST['events']) < 8000: ST['events'].append((k_.t, k_.current.id if k_.current else None, what, cpu.r[4], cpu.r[5], cpu.r[6], cpu.rp, ({'image': [_safe(h_, cpu.r[5] + 4 + i, 1) for i in range(17)], 'dm_mode': _safe(h_, 0xc04581d0 + 0x9c), 'mode_vt': _safe(h_, _safe(h_, 0xc04581d0 + 0x9c) or 0), 'x380': [_safe(h_, 0xc04581d0 + 0x380 + i, 1) for i in range(9)]} if 'key handler' in what else ({'vis18': _safe(h_, cpu.r[4] + 0x18, 1), 'obj28': _safe(h_, cpu.r[4] + 0x28), 'objvt': _safe(h_, _safe(h_, cpu.r[4] + 0x28) or 0), 'kids': (_safe(h_, cpu.r[4] + 0x2c), _safe(h_, cpu.r[4] + 0x30)), 'h44': _safe(h_, cpu.r[4] + 0x44, 2), 'w48': _safe(h_, cpu.r[4] + 0x48), 'h54': _safe(h_, cpu.r[4] + 0x54, 2)} if 'strip item' in what else None))))
        ACTIONS[pc] = a_ev


def phase_m38(ctx, budget=20_000_000):
    res = M37.phase_m37(ctx, budget)
    k, h = ctx['k'], ctx['h']
    m = {'label': 'M38: menu keys / Destination Name editor components'}
    try:
        comps = ST['comps']; m['components_total'] = len(comps)
        m['lookup_hits'] = sum(1 for c in comps if c['rec'] and not c['rec'].get('missing')); m['lookup_missing'] = sum(1 for c in comps if c['rec'] and c['rec'].get('missing')); m['lookup_none'] = sum(1 for c in comps if not c['rec'])
        drawn_objs = collections.Counter(d[1] for d in M37.STATE['draws'])
        drawone_nodes = collections.Counter(d[1] for d in ST['drawone']); drawone_invisible = collections.Counter(d[1] for d in ST['drawone'] if not d[2])
        late = [c for c in comps if c['t'] >= 36_400_000]
        m['lookup_dbg'] = ST['dbg']
        m['late_undrawn_components'] = [(c['t'], c['task'], hex(c['id'] or 0), (c['rec'] or {}).get('type'), (c['rec'] or {}).get('x'), (c['rec'] or {}).get('y'), hex((c['rec'] or {}).get('w8') or 0), hex((c['rec'] or {}).get('wc') or 0), hex(c['obj'] or 0), hex(c['vt'] or 0), c['vis'], drawn_objs.get(c['obj'], 0), drawone_nodes.get(c['node'], 0), drawone_invisible.get(c['node'], 0)) for c in late if not drawn_objs.get(c['obj'])][:400]
        m['late_drawn_by_type'] = collections.Counter((c['rec'] or {}).get('type') for c in late if drawn_objs.get(c['obj'])).most_common()
        m['late_types'] = collections.Counter((c['rec'] or {}).get('type') for c in late).most_common()
        m['late_vtables_by_type'] = {str(ty): sorted({hex(c['vt'] or 0) for c in late if (c['rec'] or {}).get('type') == ty}) for ty in {(c['rec'] or {}).get('type') for c in late}}
        m['late_undrawn_by_type'] = collections.Counter((c['rec'] or {}).get('type') for c in late if not drawn_objs.get(c['obj'])).most_common()
        m['drawone_total'] = len(ST['drawone']); m['drawone_invisible'] = sum(1 for d in ST['drawone'] if not d[2])
        m['drawone_late'] = [(d[0], hex(d[1]), d[2], hex(d[3] or 0), hex(d[4]), hex(d[5] or 0), hex(d[6] or 0), hex(d[7] or 0)) for d in ST['drawone'] if d[0] >= 38_000_000][:800]
        m['drawone_late_word0'] = collections.Counter((hex(d[4]), hex(d[3] or 0), bool(d[5])) for d in ST['drawone'] if d[0] >= 38_000_000).most_common(20)
        m['drawone_late_by_caller_vt'] = collections.Counter((hex(d[4]), hex(d[3] or 0)) for d in ST['drawone'] if d[0] >= 38_000_000).most_common(30)
        m['events'] = [(t, task, what, hex(r4), hex(r5), hex(r6), hex(rp), extra) for t, task, what, r4, r5, r6, rp, extra in ST['events'] if t >= 30_000_000][:1200]
        m['event_counts'] = collections.Counter(e[2] for e in ST['events']).most_common()
        m['surf_total'] = len(ST['surf']); m['surf_by_sel_vt'] = collections.Counter((x[2], hex(x[4] or 0), bool(x[3])) for x in ST['surf'] if x[0] >= 38_000_000).most_common(40)
        m['surf_values'] = collections.Counter((x[2], hex(x[3])) for x in ST['surf']).most_common(12)
        m['session_go'] = ST.get('session_go')
        m['pin_reads'] = collections.Counter((p[1], hex(p[2]), hex(p[3] or 0), hex(p[4] or 0), hex(p[5])) for p in ST['pins']).most_common(60)
        m['pin_reads_timeline'] = [(p[0], p[1], hex(p[2]), hex(p[3] or 0), hex(p[4] or 0), hex(p[5])) for p in ST['pins'] if p[0] < 32_000_000][:300]
        m['gate_late'] = collections.Counter((hex(g[3] or 0), bool(g[2])) for g in ST['gate'] if g[0] >= 38_000_000).most_common(20)
        m['gate_total'] = len(ST['gate']); m['dentry_total'] = len(ST['dentry'])
        m['gate_fields'] = collections.Counter((hex(g[3] or 0), bool(g[2]), bool(g[4]), bool(g[5]), hex(g[6] or 0)) for g in ST['gate'] if g[0] >= 38_000_000).most_common(20)   # (node vt, result, comp+8 set, comp+0x24 set, comp word0)
        m['dentry_late'] = collections.Counter((hex(d[2]), d[3], hex(d[4] or 0)) for d in ST['dentry'] if d[0] >= 38_000_000).most_common(20)
        m['late_keys'] = [e for e in getattr(h, 'key_events', [])][:50]
    except Exception as e:
        m['report_error'] = repr(e)
    res['m38'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m38')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m38(ctx, budget=budget)), pre_hook=setup_m38)
    m = s.get('m26', {}).get('m38', {})
    print(json.dumps(R._hx(m), indent=1, default=str)[:60000])


if __name__ == '__main__': main()
