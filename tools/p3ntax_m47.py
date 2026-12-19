"""p3ntax_m47.py — M47: the firmware's own menu read page by page at every page flip, and OK on its items.
M46 left two open questions: why one pad key alone was invisible on plane A, and what clears the display server's byte +0x7e.
Both were the observer's fault (K5II_M47_REPORT.md, §33): +0x7e is the display ON state (atlas name of 0x104a8f0e:
display_on_impl; 0x104a8ff4 = display off), the apply bit 0x40040028.31 is written by display-on only, and every page is
presented by task 2 writing the plane base registers (0x400400c8 plane A, 0x40040018 layer 0 Y, 0x400408c8 OSD) with the
NEXT buffer of a pair (0xc1e1aa00 / 0xc1dcfa00) after each redraw — the M36 apply observer never saw these flips, and a
fixed-address read of plane A shows only every second page.  This module adds the page-flip observer: a frame per plane-A
base write (PNG m47_page{tag}_{n}_black.png, the display-on state, the glyph rows blitted since the previous flip, the
last key record before it), with a late-write check on the previous buffer.
Run (firmware-only navigation, camera time): P3NTAX_EDGE_REPORTS=1 P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_NO_UI_REQUEST=1
P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=75000000 P3NTAX_BLIT_CAP=20000 P3NTAX_KEY_SCRIPT="39000ms:0x07;39100ms:idle;40000ms:0x14;..."
P3NTAX_TAG=_m47a python3 p3ntax_m47.py"""
import os, json, collections, hashlib, pathlib
import p3ntax_m21 as R
import p3ntax_m45 as M45
import p3ntax_m37 as M37
import p3ntax_m38 as M38
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe

SERVER = 0xc005ca18                 # display server object (M45)
PLANE_A_BASE = 0x400400c8           # display controller: plane A base (physical; RAM at +0xc0000000)
COMPOSE = 0xc1b19e00                # compose buffer the glyph blits land in (M35/M37); pitch 640
PITCH, HEIGHT = 640, 480
KEY_BITS = R.KEY_BITS               # M47 pass: the shared key table lives in p3ntax_m21.KEYS
ST = {'frames': [], 'base_writes': [], 'last_t': 0, 'prev': None}

def _rows(blits, t_lo, t_hi):
    rows = collections.defaultdict(list)
    for b in blits:
        if not (t_lo < b['t'] <= t_hi): continue
        off = b['dst'] - COMPOSE
        if not (0 <= off < PITCH * HEIGHT): continue
        y, x = divmod(off, PITCH)
        try: gi = int(b['desc_bytes'][8:12], 16)
        except Exception: continue
        c = gi + 9
        rows[y].append((x, chr(c) if 32 <= c < 127 else '?'))
    return [(y, ''.join(ch for _, ch in sorted(cs))) for y, cs in sorted(rows.items())]

def _pressed(image):
    out = []
    for (byte, bit), name in KEY_BITS.items():
        if image and len(image) > byte and image[byte] is not None and not (image[byte] >> bit) & 1: out.append(name)
    return out

def setup_m47(ctx):
    M45.setup_m45(ctx)
    h, k = ctx['h'], ctx['k']
    tag = os.environ.get('P3NTAX_TAG', '_m47'); outdir = pathlib.Path(__file__).resolve().parent / 'm21_traces'
    t_from = int(os.environ.get('P3NTAX_M47_FROM', '30000000'), 0)
    owr = h.cpu.mem.wr
    def _snapshot(base):
        va = base + 0xc0000000
        if h.lcd is None: return None, None
        if va not in h.lcd.planes: h.lcd.add_plane(va, pitch=PITCH, height=HEIGHT, name=f'plane A base {va:#x} (page flip)')
        px = h.lcd.plane_bytes(va); return px, hashlib.sha1(bytes(px)).hexdigest()[:12]
    def wr(a, sz, v):
        r = owr(a, sz, v)
        if a == PLANE_A_BASE and sz == 4:
            t = k.t; task = k.current.id if k.current else None
            ST['base_writes'].append((t, task, v))
            if t >= t_from and len(ST['frames']) < 400:
                try:
                    px, hsh = _snapshot(v)
                    prev = ST['prev']; late = None
                    if prev is not None:
                        _, h2 = _snapshot(prev['base']); late = (h2 != prev['hash'])
                        ST['frames'][-1]['late_writes'] = late
                    rec = {'n': len(ST['frames']), 't': t, 'mono_ms': getattr(k, 'mono', None), 'task': task, 'base': hex(v), 'display_on': _safe(h, SERVER + 0x7e, 1),
                           'hash': hsh, 'rows': _rows(M37.STATE['blits'], ST['last_t'], t)}
                    keys = [(e[0], (e[7].get('image') if isinstance(e[7], dict) else None) or []) for e in M38.ST.get('events', []) if 'key handler' in e[2] and e[0] <= t]
                    pressed = [(t0, img) for t0, img in keys if _pressed(img)]          # the last PRESSED record (the release record usually precedes the redraw)
                    if pressed:
                        t0, img = pressed[-1]; rec['last_key'] = {'t': t0, 'image': img[:4], 'pressed': _pressed(img)}
                    if px is not None:
                        rec['hist'] = collections.Counter(px).most_common(4)
                        name = f'm47_page{tag}_{rec["n"]}_black.png'
                        try: h.lcd.write_colour_png(px, outdir / name, over_black=True, width=PITCH, height=HEIGHT); rec['png'] = name
                        except Exception as e: rec['png_error'] = repr(e)[:100]
                    ST['frames'].append(rec); ST['prev'] = {'base': v, 'hash': hsh}; ST['last_t'] = t
                    ctx['say'](f'm47: page flip #{rec["n"]} base {v:#x} on={rec["display_on"]} rows={len(rec["rows"])} key={rec.get("last_key", {}).get("pressed")}', {'t': t, 'rows': rec['rows'][:6]})
                except Exception as e:
                    ST['frames'].append({'t': t, 'base': hex(v), 'error': repr(e)[:160]})
        return r
    h.cpu.mem.wr = wr

def phase_m47(ctx, budget=20_000_000):
    if callable(ctx.get('host')): ctx['host']('page-flip observer', 'host READ-ONLY observer on writes to the plane A base register 0x400400c8 (snapshot of the buffer, glyph rows since the previous flip, last key record); no firmware state changed')
    res = M45.phase_m45(ctx, budget)
    m = {'label': 'M47: pages at every plane-A base write (page flip)'}
    try:
        m['frames'] = ST['frames'][:400]; m['frames_n'] = len(ST['frames']); m['base_writes_n'] = len(ST['base_writes'])
        m['base_writes'] = [(t, task, hex(v)) for t, task, v in ST['base_writes']][:400]
        m['bases_used'] = collections.Counter(hex(v) for _, _, v in ST['base_writes']).most_common(8)
        m['blits_total'] = len(M37.STATE['blits']); m['blit_cap'] = M37.BLIT_CAP
    except Exception as e:
        m['report_error'] = repr(e)
    res['m47'] = m
    return res

def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_BLIT_CAP', '20000')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m47')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m47(ctx, budget=budget)), pre_hook=setup_m47)
    m = s.get('m26', {}).get('m47', {})
    print(json.dumps(R._hx({kk: v for kk, v in m.items() if kk != 'base_writes'}), indent=1, default=str)[:60000])

if __name__ == '__main__': main()
