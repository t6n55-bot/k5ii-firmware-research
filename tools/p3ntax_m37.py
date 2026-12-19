#!/usr/bin/env python3
"""p3ntax_m37.py — M37 item 1: why the consumer menu (display-manager mode 0x30011, screen 0x1) draws its text as boxes.
Instruments the UI framework's component factory 0x101fb9ba (looks a component id up in the screen's component table — records of 0x14
bytes: id, type 1..28, flags, parent/visibility word, x/y — and switches on the type through the jump table 0x106f37fc; its two
assert strings 0x106f3784/0x106f37c4 say "creating a component with an unregistered id" / "of an unrecognised type"), the 28 type
creators, the text setter 0x101f756e (component, C string) and the draw entry points, in a menu run and in the Language-screen run.
Everything executed is firmware; the host steps are those of p3ntax_m35.py.
Findings (K5II_M37_REPORT.md): the menu's 46 text components stay empty and are never drawn; the labels are drawn by the list widget's
draw 0x10203a28 -> string renderer 0x102012f2 -> glyph wrapper 0x10201810 -> glyph blit 0x1020190a, which reads the decoded UI font
atlas (190 cells of 48x48, levels 0/1/2) and expects 0x7f / 0xff / other -> the black boxes.  p3ntax_hwmodels scales the font job's
output (RECONSTRUCTED); with it the screens render with text (runs _m37e2 menu, _m37f2 = the Destination Name editor).
Run (menu):      P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=20000000 P3NTAX_UI_REQUEST_VALUE=0x30011 P3NTAX_TAG=_m37a python3 p3ntax_m37.py
Run (Language):  P3NTAX_MARKERS= P3NTAX_NO_SESSION= P3NTAX_NO_UI_REQUEST=1 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_KEY_SCRIPT="34500000:0x12;35100000:idle" P3NTAX_TAG=_m37L python3 p3ntax_m37.py"""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m35 as M35
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT
from p3ntax_m28 import _safe

CREATE = 0x101fb9ba          # component factory (screen ctx, id, r6, r7)
CREATE_EXIT = 0x101fbd70     # after the type switch: r9 = the new component (0 -> assert "unrecognised type")
SET_TEXT = 0x101f756e        # ui_set_text(component, C string)
STATE = {'components': [], 'texts': [], 'pending': None, 'draws': [], 'textobjs': [], 'blits': [], 'strdraws': []}
BLIT_CAP = int(os.environ.get('P3NTAX_BLIT_CAP', '3000'))      # M47: long key walks need more glyph blits than the M37 census
BLIT_A = 0x1020190a          # glyph blit: (surface, descriptor, src, dst): src byte 0x7f = transparent, 0xff = colour r3 (desc+0xf ? 1 : 0), else colour desc+0xe (or 0xfe)
GLYPH_WRAP = 0x10201810      # one glyph: font lookup 0x106a1d7c/0x106a1ef6, then blit A at 0x102018f2
STR_DRAW = 0x102012f2        # string draw (called by the list draw 0x10203a28 via 0x102012ba)
DRAW_ENTRY = 0x101fcf14      # draw one component: surface lookup (+0x1c byte picks the surface getter), then vtable slot +0x1c at 0x101fcfa4
DRAW_CALL = 0x101fcfa4
TEXT_CTOR = 0x101fc50a       # (ctx, text object of 0x44 bytes, vtable 0x106f3e64, inline string at +0x2c)
TYPE_CREATORS = {0x101fbdf6: 1, 0x101fbddc: 2, 0x101fbe2a: 3, 0x101fbe58: 4, 0x101fbdc2: 5, 0x101fbda8: 6, 0x101fbee2: 7, 0x101fbeb4: 8, 0x101fbf10: 9, 0x101fbf38: 10, 0x101fbf60: 11, 0x101fbe10: 12, 0x101fbe86: 24}


def _cstr(h, a, n=48):
    out = bytearray()
    for i in range(n):
        b = _safe(h, a + i, 1)
        if not b: break
        out.append(b)
    return bytes(out).decode('latin-1')


def _lookup(h, ctx, cid):
    """the factory's own lookup: records of 0x14 bytes from *(ctx+4) to *(ctx), word 0 = id (its class half masked 0xffff0000 picks a group first)"""
    start, end = _safe(h, ctx + 4), _safe(h, ctx)
    if start is None or end is None or end < start or end - start > 0x4000: return None
    for a in range(start, end, 0x14):
        if _safe(h, a) == cid:
            return {'rec': a, 'type': _safe(h, a + 4), 'w8': _safe(h, a + 8), 'wc': _safe(h, a + 0xc), 'x': _safe(h, a + 0x10, 2), 'y': _safe(h, a + 0x12, 2)}
    return None


def setup_m37(ctx):
    M35.setup_m35(ctx)
    h, k = ctx['h'], ctx['k']
    WATCH[CREATE] = 'ui: component factory (type switch)'; LIMIT[CREATE] = 600
    WATCH[SET_TEXT] = 'ui_set_text(component, string)'; LIMIT[SET_TEXT] = 600
    for pc, ty in TYPE_CREATORS.items(): WATCH[pc] = f'ui: create component type {ty}'; LIMIT[pc] = 200
    for pc, what in ((0x101fc50a, 'text component ctor (type 4)'), (0x101fc530, 'type-24 component ctor'), (0x10200538, 'glyph element method (vt 0x1070e6e4 slot 2)'), (0x101fc7a8, 'type-4 object alloc'), (0x101fc82c, 'type-24 object alloc')):
        WATCH[pc] = what; LIMIT[pc] = 200
    def x_create(cpu, h_, k_):
        info = _lookup(h_, cpu.r[4], cpu.r[5]); STATE['pending'] = (k_.t, cpu.r[4], cpu.r[5], info); return {'ctx': cpu.r[4], 'id': cpu.r[5], 'rec': info}
    EXTRA[CREATE] = x_create
    def x_text(cpu, h_, k_):
        s = _cstr(h_, cpu.r[5]); vt = _safe(h_, cpu.r[4]); cid = _safe(h_, cpu.r[4] + 0x2c)
        if len(STATE['texts']) < 2000: STATE['texts'].append({'t': k_.t, 'task': k_.current.id if k_.current else None, 'comp': cpu.r[4], 'vt': vt, 'str': s, 'ptr': cpu.r[5]})
        return {'str': s, 'vt': vt}
    EXTRA[SET_TEXT] = x_text
    def a_exit(cpu, h_, k_):
        p = STATE['pending']; obj = cpu.r[9]; vt = _safe(h_, obj) if obj else None
        if len(STATE['components']) < 4000:
            STATE['components'].append({'t': k_.t, 'task': k_.current.id if k_.current else None, 'ctx': p and p[1], 'id': p and p[2], 'type': (p and p[3] or {}).get('type'), 'rec': p and p[3], 'obj': obj, 'vt': vt})
        STATE['pending'] = None
    ACTIONS[CREATE_EXIT] = a_exit
    def a_draw(cpu, h_, k_):
        comp = cpu.r[8]; vt = _safe(h_, comp)
        if len(STATE['draws']) < 20000: STATE['draws'].append((k_.t, comp, vt, cpu.r[12], _safe(h_, comp + 0x1c, 1)))
    ACTIONS[DRAW_CALL] = a_draw
    def a_textctor(cpu, h_, k_):
        if len(STATE['textobjs']) < 2000: STATE['textobjs'].append((k_.t, cpu.r[4], cpu.r[5]))
    ACTIONS[TEXT_CTOR] = a_textctor
    def _bytes(h_, a, n):
        return bytes((_safe(h_, a + i, 1) or 0) for i in range(n)) if a and (0x10000000 <= a < 0x10800000 or 0xc0000000 <= a < 0xc4000000 or 0x80000000 <= a < 0x84000000) else b''
    def a_blit(cpu, h_, k_):
        if len(STATE['blits']) >= BLIT_CAP: return
        desc = cpu.r[5]; src = cpu.r[6]; w = _safe(h_, desc + 4, 2) or 0; hgt = _safe(h_, desc + 6, 2) or 0
        sb = _bytes(h_, src, min(4096, max(64, w * hgt)))
        hist = collections.Counter(sb).most_common(4)
        STATE['blits'].append({'t': k_.t, 'task': k_.current.id if k_.current else None, 'rp': cpu.rp, 'surf': cpu.r[4], 'desc': desc, 'src': src, 'dst': cpu.r[7], 'desc_bytes': _bytes(h_, desc, 0x20).hex(), 'w': w, 'h': hgt, 'src_hist': hist, 'src_head': sb[:48].hex()})
    ACTIONS[BLIT_A] = a_blit
    def a_strdraw(cpu, h_, k_):
        if len(STATE['strdraws']) >= 2000: return
        STATE['strdraws'].append({'t': k_.t, 'task': k_.current.id if k_.current else None, 'rp': cpu.rp, 'r4': cpu.r[4], 'r5': cpu.r[5], 'r6': cpu.r[6], 'r7': cpu.r[7], 'sp': [_safe(h_, cpu.r[15] + 4 * i) for i in range(4)], 'r5_bytes': _bytes(h_, cpu.r[5], 48).hex(), 'r4_bytes': _bytes(h_, cpu.r[4], 48).hex()})
    ACTIONS[STR_DRAW] = a_strdraw
    def a_glyph(cpu, h_, k_):
        if len(STATE['strdraws']) >= 2000: return
        STATE['strdraws'].append({'t': k_.t, 'glyph': True, 'rp': cpu.rp, 'r4': cpu.r[4], 'r5': cpu.r[5], 'r6': cpu.r[6], 'r7': cpu.r[7], 'sp': [_safe(h_, cpu.r[15] + 4 * i) for i in range(4)]})
    ACTIONS[GLYPH_WRAP] = a_glyph


def phase_m37(ctx, budget=20_000_000):
    res = M35.phase_m35(ctx, budget)
    k, h = ctx['k'], ctx['h']
    m = {'label': 'M37 item 1: component types of the menu screens and the text path'}
    try:
        comps = STATE['components']; texts = STATE['texts']
        m['components_total'] = len(comps); m['texts_total'] = len(texts)
        m['types_by_time'] = collections.Counter((c['t'] // 1_000_000, c['type']) for c in comps).most_common(60)
        m['type_vtables'] = {str(ty): sorted({hex(c['vt']) for c in comps if c['type'] == ty and c['vt']}) for ty in sorted({c['type'] for c in comps if c['type'] is not None})}
        m['ctx_counts'] = collections.Counter(hex(c['ctx']) for c in comps if c['ctx']).most_common(20)
        m['components_after_30M'] = [(c['t'], c['task'], hex(c['ctx'] or 0), hex(c['id'] or 0), c['type'], hex(c['obj'] or 0), hex(c['vt'] or 0), (c['rec'] or {}).get('x'), (c['rec'] or {}).get('y'), hex((c['rec'] or {}).get('w8') or 0), hex((c['rec'] or {}).get('wc') or 0)) for c in comps if c['t'] >= 30_000_000][:400]
        m['texts_after_30M'] = [(x['t'], x['task'], hex(x['comp']), hex(x['vt'] or 0), x['str']) for x in texts if x['t'] >= 30_000_000][:400]
        m['text_vtables'] = collections.Counter(hex(x['vt'] or 0) for x in texts).most_common(10)
        m['creator_hits'] = {hex(pc): sum(1 for c in CALLS if c['pc'] == pc) for pc in list(TYPE_CREATORS) + [0x101fc50a, 0x101fc530, 0x10200538, 0x101fc7a8, 0x101fc82c]}
        draws = STATE['draws']; m['draws_total'] = len(draws)
        m['draw_targets'] = collections.Counter((hex(d[2] or 0), hex(d[3])) for d in draws).most_common(40)
        m['draw_targets_after_30M'] = collections.Counter((d[0] // 1_000_000, hex(d[3])) for d in draws if d[0] >= 30_000_000).most_common(60)
        tos = STATE['textobjs']; m['textobjs_total'] = len(tos)
        def tobj(a):
            b = [(_safe(h, a + i, 1) or 0) for i in range(0x44)]
            return {'vt': hex(int.from_bytes(bytes(b[:4]), 'big')), 'flag1c': b[0x1c], 'surf24': hex(int.from_bytes(bytes(b[0x24:0x28]), 'big')), 'str2c': bytes(b[0x2c:0x44]).split(b'\0')[0].decode('latin-1'), 'w2e': int.from_bytes(bytes(b[0x2e:0x30]), 'big'), 'w30': int.from_bytes(bytes(b[0x30:0x32]), 'big'), 'bytes': bytes(b).hex()}
        m['textobjs'] = [(t, hex(ctx), hex(a), tobj(a)) for t, ctx, a in tos][:200]
        m['blits_total'] = len(STATE['blits']); m['blits'] = [b for b in STATE['blits'] if b['t'] >= 30_000_000][:300]
        m['blit_src_hist'] = collections.Counter(tuple(x[0] for x in b['src_hist']) for b in STATE['blits']).most_common(10)
        m['blit_callers'] = collections.Counter(hex(b['rp']) for b in STATE['blits']).most_common(10)
        m['strdraws_total'] = len(STATE['strdraws']); m['strdraws'] = [x for x in STATE['strdraws'] if x['t'] >= 30_000_000][:300]
        m['strdraw_callers'] = collections.Counter((hex(x['rp']), bool(x.get('glyph'))) for x in STATE['strdraws']).most_common(12)
        m['unresolved_ids'] = [(c['t'], hex(c['id'] or 0)) for c in comps if c['rec'] is None][:20]
    except Exception as e:
        m['report_error'] = repr(e)
    res['m37'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m37')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m37(ctx, budget=budget)), pre_hook=setup_m37)
    m = s.get('m26', {}).get('m37', {})
    print(json.dumps(R._hx(m), indent=1, default=str)[:60000])


if __name__ == '__main__': main()
