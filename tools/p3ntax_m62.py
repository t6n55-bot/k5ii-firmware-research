"""M62 items 1-3 (on top of p3ntax_m61; observe-only — the only models are the opt-in ones of M57/M61 and the 2D engine of M32).

Item 1 — the display frame to the panel.  The display controller 0x40040000 has two identical blocks (A at +0x000, B at +0x800); each has
  a YCbCr 4:2:0 planar IMAGE layer (Y/Cb/Cr bases +0x18/+0x1c/+0x20, pitches +0x24 (Y) / +0x26 (C); M36 "layer 0") and an 8-bpp
  LUT-indexed OSD plane (base +0xc8, control +0xc0/+0xc2; M17/M47 "plane A").  The firmware keeps a live and a standby buffer pair
  for both (M36).  This module watches, from the decode job on, every page flip (plane-A base write, m21's h.on_flip) and apply write
  (h.on_apply) and composes what the controller would show: the image layer (from the programmed bases/pitches, 640x480) under the OSD
  plane blended with the firmware's LUT alpha (p3ntax_lcd palette).  It also keeps every 2D-engine operation after the decode with the
  programming task/pc (m21 DmaIrqModel records them since M62) — the chain decoded planes -> display frame -> standby image buffer.
Item 2 — the unit's output format: read statically from the decode job command 0x10521008 (request +0x20 = source sampling class,
  +0x18 = requested output layout; 0x106900d8(regs, 0xc0) = the 4:2:2 -> 4:2:0 conversion bits 6-7 of +0xf00; 0x1069004c(regs, class)
  = bits 8-9 through the table 0x107c1fe0) and from the firmware's own 2D copies of the planes (Y pitch = width, chroma planes
  half width, Cr = Cb + (w/2)(h/2)).  See K5II_M62_REPORT.md.
Item 3 — the verified-owner indicator: the playback info object's words 66/67 (+0x250/+0x254) are read by exactly one ROM site each
  (0x102df974 / 0x102df98c in the screen builder 0x102df8b8, via the field getter 0x105a9002); the builder passes
  (field == 2) — "owner string present but NOT verified" — as two flags to the widget at this+0x188 (0x104040a4 / 0x104040d2) together with
  the two owner strings (obj+0x29c, obj+0x2bd).  This module probes those sites (values read, task, time) and the builder's entry.
Speed: P3NTAX_M59_LITE / P3NTAX_M60_LITE / P3NTAX_M61_LITE=1 (set by main) leave out the per-access observers of the earlier modules
  (the post-decode phase of M61 ran ~10x slower under their nested memory wrappers); the opt-in models are unchanged.
"""
import os, json, collections, threading, time
import p3ntax_m21 as R
import p3ntax_m61 as M61
import p3ntax_hwmodels as HW
from p3ntax_m26 import ACTIONS

DISP_A = 0x40040000
OWNER_BUILDER = 0x102df8b8        # screen element builder: reads info fields 0 / 57 / 66 / 67 and the two owner strings
OWNER_V66, OWNER_V67 = 0x102df978, 0x102df990     # after the getter returns: r4 = field 66 / field 67
ST = {'t_dec': None, 'frames': [], 'ops_after': [], 'owner': [], 'builder': [], 'progress': [], 'flips_after': 0, 'applies_after': 0}
W, H = 640, 480


def _regs(rd):
    g4 = lambda o: rd(DISP_A + o, 4); g2 = lambda o: rd(DISP_A + o, 2)
    return {'y': g4(0x18), 'cb': g4(0x1c), 'cr': g4(0x20), 'yp': g2(0x24), 'cp': g2(0x26), 'ctl10': g2(0x10), 'ctl12': g2(0x12),
            'osd': g4(0xc8), 'osd_c0': g2(0xc0), 'osd_c2': g2(0xc2), 'apply': g4(0x28),
            'b_y': g4(0x818), 'b_cb': g4(0x81c), 'b_cr': g4(0x820), 'b_osd': g4(0x8c8), 'b_apply': g4(0x828)}


def _plane(ov, base, w, h, pitch):
    va = base | 0xc0000000
    return bytes(ov.get(va + y * pitch + x, 0) for y in range(h) for x in range(w))


def compose(h, regs, out_path, osd_base=None):
    """RECONSTRUCTED composition: image layer (YCbCr 4:2:0 planar at the programmed bases) under the OSD plane (8bpp indexes blended
    with the per-index alpha of the firmware LUT).  Returns a small record (histograms, paths)."""
    from PIL import Image
    ov = h.cpu.mem.ov
    yp = regs['yp'] or W; cp = regs['cp'] or W // 2
    Y = _plane(ov, regs['y'], W, H, yp); Cb = _plane(ov, regs['cb'], W // 2, H // 2, cp); Cr = _plane(ov, regs['cr'], W // 2, H // 2, cp)
    yi = Image.frombytes('L', (W, H), Y); cbi = Image.frombytes('L', (W // 2, H // 2), Cb).resize((W, H)); cri = Image.frombytes('L', (W // 2, H // 2), Cr).resize((W, H))
    img = Image.merge('YCbCr', (yi, cbi, cri)).convert('RGB')
    rec = {'y_hist': collections.Counter(Y).most_common(4), 'cb_hist': collections.Counter(Cb).most_common(2), 'cr_hist': collections.Counter(Cr).most_common(2)}
    img.save(out_path.replace('.png', '_image.png')); rec['image_png'] = out_path.replace('.png', '_image.png')
    osd = osd_base if osd_base is not None else regs['osd']
    if osd:
        px = _plane(ov, osd, W, H, W); rec['osd_hist'] = collections.Counter(px).most_common(4)
        try:
            pal = h.lcd.palette()
            tabs = [bytes(pal[i][c] for i in range(256)) for c in range(4)]
            chans = [Image.frombytes('L', (W, H), px.translate(t)) for t in tabs]
            over = Image.merge('RGBA', chans)
            comp = Image.alpha_composite(img.convert('RGBA'), over).convert('RGB'); comp.save(out_path); rec['png'] = out_path; rec['osd_blend'] = 'LUT alpha (RECONSTRUCTED straight-alpha over the image layer)'
        except Exception as e:
            rec['osd_error'] = repr(e)[:160]; img.save(out_path); rec['png'] = out_path
    else:
        img.save(out_path); rec['png'] = out_path
    return rec


def setup_m62(ctx):
    M61.setup_m61(ctx)
    h, k = ctx['h'], ctx['k']
    def tid(): return k.current.id if k.current else None
    mem = h.cpu.mem; rd = mem.rd
    tag = os.environ.get('P3NTAX_TAG', '_m62')
    outdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'm21_traces')
    # --- the decode marks "from now on" (the mode-1 job start of the M61 model) ---
    prev_start = HW.DisplayUnitModel.ON_START.get(M61.IMG)
    def on_start(unit, urd):
        if prev_start: prev_start(unit, urd)
        if M61.ST.get('mode') == 1 and ST['t_dec'] is None:
            ST['t_dec'] = k.t; ST['dec_mono'] = k.mono; dma = ctx.get('dma'); ST['ops_at_dec'] = len(getattr(dma, 'ops', []) or [])
            print(f'[m62] decode job at t {k.t} mono {k.mono}', flush=True)
    if prev_start is not None: HW.DisplayUnitModel.ON_START[M61.IMG] = on_start
    # --- page flips / applies after the decode: compose the panel ---
    def snap(kind, t, extra):
        if ST['t_dec'] is None or len(ST['frames']) >= 40: return
        regs = _regs(rd); n = len(ST['frames'])
        rec = {'n': n, 'kind': kind, 't': t, 'mono': k.mono, 'task': tid(), 'regs': {kk: hex(v) for kk, v in regs.items()}} | extra
        try: rec |= compose(h, regs, os.path.join(outdir, f'm62_panel{tag}_{n}.png'), osd_base=extra.get('osd_base'))
        except Exception as e: rec['error'] = repr(e)[:200]
        ST['frames'].append(rec)
        print(f"[m62] {kind} #{n} t {t} mono {k.mono} task {tid()} image Y {regs['y']:#x} osd {regs['osd']:#x} apply {regs['apply']:#x} y_hist {rec.get('y_hist')} osd_hist {rec.get('osd_hist')}", flush=True)
    prev_flip = getattr(h, 'on_flip', None)
    def on_flip(t, base):
        if prev_flip: prev_flip(t, base)
        if ST['t_dec'] is not None: ST['flips_after'] += 1; snap('flip', t, {'osd_base': base})
    h.on_flip = on_flip
    prev_apply = getattr(h, 'on_apply', None)
    def on_apply(t, v, base, y0):
        if prev_apply: prev_apply(t, v, base, y0)
        if ST['t_dec'] is not None: ST['applies_after'] += 1; snap('apply', t, {'apply_value': hex(v)})
    h.on_apply = on_apply
    # --- the verified-owner indicator's reader (item 3) ---
    def a_builder(cpu, h_, k_):
        if len(ST['builder']) < 40: ST['builder'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'this': hex(cpu.r[4])})
    M61._chain(OWNER_BUILDER, a_builder)
    def a_v66(cpu, h_, k_):
        if len(ST['owner']) < 80: ST['owner'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'field': 66, 'value': cpu.r[4], 'flag_unverified': int(cpu.r[4] == 2)})
    def a_v67(cpu, h_, k_):
        if len(ST['owner']) < 80: ST['owner'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'field': 67, 'value': cpu.r[4], 'flag_unverified': int(cpu.r[4] == 2)})
    M61._chain(OWNER_V66, a_v66); M61._chain(OWNER_V67, a_v67)
    # --- opt-in observer P3NTAX_M62_MMIO=1: every hardware-register write after the decode (which unit takes the decoded planes?) and a
    #     register snapshot of every modelled transfer unit at its start (observe-only) ---
    if os.environ.get('P3NTAX_M62_MMIO'):
        ST['mmio_after'] = []; ST['unit_starts'] = []
        mem_ = h.cpu.mem; prev_wr = mem_.wr
        def wr_mmio(a, sz, v):
            if 0x40000000 <= a < 0x40200000 and ST['t_dec'] is not None and len(ST['mmio_after']) < 8000 and not (0x40040400 <= a < 0x40040800 or 0x40040c00 <= a < 0x40041000 or 0x40060100 <= a < 0x40060200):
                ST['mmio_after'].append((k.t, tid(), hex(h.cpu.pc), hex(a), sz, hex(v)))
            return prev_wr(a, sz, v)
        mem_.wr = wr_mmio
        for base in list(HW.DisplayUnitModel.UNITS):
            if base == M61.IMG: continue
            prev_cb = HW.DisplayUnitModel.ON_START.get(base)
            def mk(base, prev_cb):
                def cb(unit, urd):
                    if prev_cb: prev_cb(unit, urd)
                    if ST['t_dec'] is not None and len(ST['unit_starts']) < 200:
                        ST['unit_starts'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'pc': hex(h.cpu.pc), 'base': hex(base), 'regs': {hex(o): hex(urd(base + o, 4)) for o in range(0, 0x80, 4)}})
                return cb
            HW.DisplayUnitModel.ON_START[base] = mk(base, prev_cb)
        if callable(ctx.get('host')): ctx['host']('M62 MMIO observer', 'observe-only: hardware-register writes after the decode job (capped) and register snapshots of the modelled transfer units at their start', '')
    # --- opt-in RECONSTRUCTED device model P3NTAX_M62_RESIZE=1: the transfer / resize units 0x400f0000 and 0x40020000 (same accessor family,
    #     driver 0x105259ac programs them from a 0x70-byte descriptor).  Register semantics from the driver (STATIC) and the 12 jobs of
    #     `_m62p4/p5` (EXECUTED): +0x02 op code (table 0x1078df90; 0x410 = planar copy/scale, 0 = the OSD plane) | start 0x4000;
    #     +0x30 source plane address, +0x40 destination plane address (physical, & 0x3ffffff0; one plane per job — Y, Cb and Cr are three
    #     jobs); +0x18 / +0x1a DESTINATION width / height; +0x14 / +0x16 the source-to-destination ratio in 8.8 fixed point (0x100 = 1:1;
    #     the main image 4928x3264 -> 4672x3104 carries 0x10e / 0x10d = 1.055 / 1.051; the 640x480 compose buffer -> 576x432 of block B
    #     carries 0x11c = 1.109); +0x20 source pitch, +0x22 destination pitch; +0x10 / +0x12 and +0x50.. filter phases / coefficients (not
    #     modelled).  The model crops source = destination x ratio from the source plane, resizes it (PIL BOX) and writes the destination
    #     plane at its pitch.  Source planes come from (a) the planes this model produced earlier (a registry — the main image's
    #     intermediate planes, up to 14 Mpixel, are kept as PIL images and never materialised in emulated RAM), (b) the decode jobs of the
    #     M61 model (the main image, whose 24 MB of planes the M61 pixel model does not write: decoded from the job's JPEG stream at 1/4
    #     size, RECONSTRUCTED shortcut), or (c) emulated RAM.  Destinations of at most 1.2 Mpixel are written into emulated RAM.
    if os.environ.get('P3NTAX_M62_RESIZE'):
        ST['resize'] = []; ST['decoded'] = []; ST['buffers'] = []
        prev_start2 = HW.DisplayUnitModel.ON_START.get(M61.IMG)
        def on_start_dec(unit, urd):
            if prev_start2: prev_start2(unit, urd)
            if M61.ST.get('mode') == 1 and M61.ST['starts']:
                r = M61.ST['starts'][-1]; hdr = r.get('header') or {}
                if hdr.get('ok') and r.get('src_cpu'):
                    outs = [int(r['regs'][o], 16) for o in ('0xf10', '0xf14', '0xf18')]
                    ST['decoded'].append({'outs': outs, 'w': hdr['w'], 'h': hdr['h'], 'src_cpu': int(r['src_cpu'], 16), 'nbytes': min(max(r.get('sectors', 1), 1) * 512, 0x1000000), 'materialised': bool((r.get('pixels') or {}).get('ok')), 'img': None})
        HW.DisplayUnitModel.ON_START[M61.IMG] = on_start_dec
        def _dec_planes(d):
            """the decode job's three planes as PIL 'L' images at 1/4 size (scale 4) — RECONSTRUCTED shortcut for planes the M61 model skipped"""
            if d['img'] is None:
                from PIL import Image
                import io
                ov = h.cpu.mem.ov; data = bytes(ov.get(d['src_cpu'] + i, 0) for i in range(d['nbytes']))
                im = Image.open(io.BytesIO(data)); im.draft('YCbCr', (d['w'] // 4, d['h'] // 4)); im = im.convert('YCbCr')
                Y, Cb, Cr = im.split(); d['scale'] = d['w'] / Y.size[0]
                d['img'] = [Y, Cb.resize((max(1, Y.size[0] // 2), max(1, Y.size[1] // 2))), Cr.resize((max(1, Y.size[0] // 2), max(1, Y.size[1] // 2)))]
            return d['img'], d['scale']
        def source_region(src, sw, sh, sp, rec):
            from PIL import Image
            ov = h.cpu.mem.ov
            for b in ST['buffers']:                                          # (a) planes produced by this model
                if b['addr'] <= src < b['addr'] + b['h'] * b['pitch']:
                    off = src - b['addr']; row, col = divmod(off, b['pitch']); sc = b.get('scale', 1.0)
                    rec['source'] = f"model buffer {b['addr']:#x} ({b['w']}x{b['h']}) at ({col},{row})"
                    box = (int(col / sc), int(row / sc), int((col + sw) / sc + 0.999), int((row + sh) / sc + 0.999))
                    return b['img'].crop(box).resize((sw, sh), Image.BOX)
            for d in ST['decoded']:                                          # (b) the decode jobs' planes
                for i, o in enumerate(d['outs']):
                    pw, ph = (d['w'], d['h']) if i == 0 else (d['w'] // 2, d['h'] // 2)
                    if (o & 0x3ffffff0) <= src < (o & 0x3ffffff0) + pw * ph:
                        if d['materialised']: break
                        planes, sc = _dec_planes(d); off = src - (o & 0x3ffffff0); row, col = divmod(off, pw)
                        rec['source'] = f"decode job plane {i} ({pw}x{ph}, 1/4-size decode of its JPEG stream) at ({col},{row})"
                        box = (int(col / sc), int(row / sc), int((col + sw) / sc + 0.999), int((row + sh) / sc + 0.999))
                        return planes[i].crop(box).resize((sw, sh), Image.BOX)
            if sw * sh > 2_200_000: raise RuntimeError('source too large for emulated RAM and not a known plane')
            rec['source'] = 'emulated RAM'
            return Image.frombytes('L', (sw, sh), _plane(ov, src, sw, sh, sp or sw))
        def resize_cb_for(base, prev_cb):
            def cb(unit, urd):
                if prev_cb: prev_cb(unit, urd)
                if ST['t_dec'] is None or len(ST['resize']) >= 80: return
                B = base; g2 = lambda o: urd(B + o, 2); g4 = lambda o: urd(B + o, 4)
                dw, dh = g2(0x18) & 0x1fff, g2(0x1a) & 0x1fff; rh, rv = g2(0x14) & 0xfff, g2(0x16) & 0xfff; sp, dp = g2(0x20) & 0x7ff0, g2(0x22) & 0x7ff0
                src = g4(0x30) & 0x3ffffff0; dst = g4(0x40) & 0x3ffffff0
                sw, sh = (round(dw * rh / 256) if rh else dw), (round(dh * rv / 256) if rv else dh)
                rec = {'t': k.t, 'mono': k.mono, 'task': tid(), 'pc': hex(h.cpu.pc), 'base': hex(B), 'ctrl': hex(g2(0x02)), 'r04': hex(g2(0x04)), 'r06': hex(g2(0x06)), 'r0e': hex(g2(0x0e)), 'r10': g2(0x10), 'r12': g2(0x12),
                       'src': hex(src), 'dst': hex(dst), 'dw': dw, 'dh': dh, 'ratio': (hex(rh), hex(rv)), 'sw': sw, 'sh': sh, 'sp': sp, 'dp': dp, 'r2c': g2(0x2c), 'r2e': g2(0x2e), 'done': False}
                try:
                    from PIL import Image
                    if not (dw and dh and dst and src): rec['skipped'] = 'no geometry'; ST['resize'].append(rec); return
                    img = source_region(src, sw, sh, sp, rec)
                    out = img.resize((dw, dh), Image.NEAREST if g2(0x02) & 0x1fff == 0 else Image.BOX) if (sw, sh) != (dw, dh) else img     # op 0 = the 8-bpp OSD plane: indexes, not samples
                    ST['buffers'].append({'addr': dst, 'w': dw, 'h': dh, 'pitch': dp or dw, 'img': out, 'scale': 1.0})
                    if dw * dh <= 1_200_000:
                        ov = h.cpu.mem.ov; a = dst | 0xc0000000; pl = out.tobytes(); pitch = dp or dw
                        for y in range(dh): ov.update(zip(range(a + y * pitch, a + y * pitch + dw), pl[y * dw:(y + 1) * dw]))
                        rec['written'] = dw * dh
                    else: rec['written'] = 0; rec['kept'] = 'as a model buffer only (not materialised in emulated RAM)'
                    rec['done'] = True
                except Exception as e: rec['error'] = repr(e)[:200]
                ST['resize'].append(rec)
                print(f"[m62] resize {rec['base']} ctrl {rec['ctrl']} src {rec['src']} {sw}x{sh} (ratio {rec['ratio']}) -> dst {rec['dst']} {dw}x{dh} pitch {sp}->{dp} done={rec['done']} {rec.get('source') or rec.get('skipped') or rec.get('error')}", flush=True)
            return cb
        for base in (0x400f0000, 0x40020000):
            HW.DisplayUnitModel.ON_START[base] = resize_cb_for(base, HW.DisplayUnitModel.ON_START.get(base))
        if callable(ctx.get('host')): ctx['host']('transfer / resize units 0x400f0000 / 0x40020000 output model', 'RECONSTRUCTED device model (opt-in P3NTAX_M62_RESIZE=1): at the start write the source plane (+0x30; size = destination +0x18/+0x1a x ratio +0x14/+0x16) is resized into the destination plane (+0x40, pitch +0x22); sources come from planes this model produced, from the decode jobs (the main image decoded from its JPEG stream at 1/4 size instead of the 24 MB of planes the M61 pixel model skips) or from emulated RAM; destinations above 1.2 Mpixel are kept as model buffers only', '')
    # --- opt-in RECONSTRUCTED memory state: the saved playback display mode (settings id 0x12a; getter 0x102e66fa -> 0x1048e632, setter
    #     0x102e67be -> 0x1048e632(id 0x12a)); the playback screen restores it into this+0x1ec (0x102dd1a0): 2 = the detailed-information page
    #     whose builder 0x102de9fa -> 0x102df8b8 reads the verified-owner fields.  Same mechanism as M35's auto-power-off preset (byte at
    #     (obj+0x14)+0x108+(id-0x100), written when the getter is entered with that id). ---
    mode_env = os.environ.get('P3NTAX_PLAY_INFO_MODE')
    if mode_env:
        mode_val = int(mode_env, 0) & 0xff; ST['info_mode'] = []
        mode_id = int(os.environ.get('P3NTAX_PLAY_INFO_ID', '0x120'), 0)      # _m62p3: the screen's getter 0x102e66fa..0x102e672e reads id 0x120 (the 0x12a of the setter 0x102e67be is its neighbour); default corrected
        def a_getter(cpu, h_, k_):
            if cpu.r[5] == mode_id:
                a = cpu.r[4] + 0x14 + 0x108 + (mode_id - 0x100); was = h_.cpu.mem.rd(a, 1); h_.wr(a, 1, mode_val)
                if len(ST['info_mode']) < 8: ST['info_mode'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'addr': hex(a), 'was': was, 'now': mode_val})
        M61._chain(0x1048e632, a_getter)
        if callable(ctx.get('host')): ctx['host']('playback display mode preset', f'RECONSTRUCTED memory state: settings id {mode_id:#x} (playback information display) = {mode_val} at the byte the getter 0x1048e632 reads (P3NTAX_PLAY_INFO_MODE / P3NTAX_PLAY_INFO_ID)', '')
    # --- K-5 IIs hand-off (2026-11-22) §1.5: P3NTAX_SETTING_PRESET="0x19e=3;..." presets any settings id read through the getter
    #     0x1048e632 by the same mechanism (byte at (obj+0x14)+0x108+(id-0x100), written when the getter is entered with that id).
    #     0x19e = the status-screen Display Color theme index (M17: 0x1048e632(display+0x48, 0x19e)). RECONSTRUCTED memory state. ---
    preset_env = os.environ.get('P3NTAX_SETTING_PRESET')
    if preset_env:
        presets = {}
        for item in preset_env.split(';'):
            if '=' in item:
                i_, v_ = item.split('='); presets[int(i_, 0)] = int(v_, 0) & 0xff
        ST['setting_preset'] = []
        def a_preset(cpu, h_, k_):
            pid = cpu.r[5]
            if pid in presets:
                a = cpu.r[4] + 0x14 + 0x108 + (pid - 0x100); was = h_.cpu.mem.rd(a, 1); h_.wr(a, 1, presets[pid])
                if len(ST['setting_preset']) < 16: ST['setting_preset'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'id': hex(pid), 'obj': hex(cpu.r[4]), 'addr': hex(a), 'was': was, 'now': presets[pid]})
        M61._chain(0x1048e632, a_preset)
        if callable(ctx.get('host')): ctx['host']('settings preset', f'RECONSTRUCTED memory state: settings ids {sorted(hex(i) for i in presets)} preset at the byte the getter 0x1048e632 reads (P3NTAX_SETTING_PRESET)', '')
    # --- opt-in RECONSTRUCTED memory state P3NTAX_PLAY_INFO_SUBPAGE=1: the detailed-information page's sub-page selector this+0x1f5 of the
    #     playback screen (0x102de9fa: 0 = shooting information, else the copyright sub-page -> builder 0x102df8b8 / 0x102dfa02 for file type 6;
    #     toggled by the key handler 0x102de020).  Written at the dispatcher 0x102de198's entry, as if the page had been scrolled. ---
    sub_env = os.environ.get('P3NTAX_PLAY_INFO_SUBPAGE')
    if sub_env:
        sub_val = int(sub_env, 0) & 0xff; ST['subpage'] = []
        def a_dispatch(cpu, h_, k_):
            a = cpu.r[4] + 0x1f5; was = h_.cpu.mem.rd(a, 1)
            if was != sub_val:
                h_.wr(a, 1, sub_val)
                if len(ST['subpage']) < 8: ST['subpage'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'screen': hex(cpu.r[4]), 'addr': hex(a), 'was': was, 'now': sub_val})
        M61._chain(0x102de198, a_dispatch)
        if callable(ctx.get('host')): ctx['host']('playback information sub-page preset', f'RECONSTRUCTED memory state: the playback screen\'s sub-page selector (this+0x1f5) = {sub_val} at the page dispatcher 0x102de198 (P3NTAX_PLAY_INFO_SUBPAGE)', '')
    # --- M63: display-mode probes (observe-only): the page dispatcher 0x102de198 (this+0x1ec = mode, +0x1f5 = sub-page) and the mode
    #     transition 0x102de020 (key record = *(this+0x18): word +8 and the following words) ---
    ST['mode_log'] = []; ST['trans_log'] = []
    def a_mode(cpu, h_, k_):
        t_ = cpu.r[4]; rd_ = h_.cpu.mem.rd
        if len(ST['mode_log']) < 200: ST['mode_log'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'mode': rd_(t_ + 0x1ec, 4), 'sub': rd_(t_ + 0x1f5, 1), 'f1f0': rd_(t_ + 0x1f0, 4)})
    M61._chain(0x102de198, a_mode)
    def a_trans(cpu, h_, k_):
        t_ = cpu.r[4]; rd_ = h_.cpu.mem.rd; rec = rd_(t_ + 0x18, 4)
        if len(ST['trans_log']) < 200: ST['trans_log'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'mode': rd_(t_ + 0x1ec, 4), 'f1f0': rd_(t_ + 0x1f0, 4), 'sub': rd_(t_ + 0x1f5, 1), 'rec': hex(rec), 'rec_words': [hex(rd_(rec + 4 * i, 4)) for i in range(8)] if 0xc0000000 <= rec < 0xd0000000 else None})
    M61._chain(0x102de020, a_trans)
    # --- M63: the owner-mark setters' virtual calls (0x104040a4 / 0x104040d2 -> child element by id -> *(vt+0xc)(child, flag)) ---
    ST['vslot_log'] = []
    def a_vslot(cpu, h_, k_):
        if len(ST['vslot_log']) < 40: ST['vslot_log'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'site': hex(cpu.pc), 'target': hex(cpu.r[12]), 'child': hex(cpu.r[4]), 'flag': cpu.r[5] if cpu.pc == 0x104040c8 else cpu.r[8], 'r8': cpu.r[8]})
    M61._chain(0x104040c8, a_vslot); M61._chain(0x104040f6, a_vslot)
    # --- M65: the KeyEvent value slot 0x104b7480 entered with a dial id (0x2a / 0x2b): who reads the e-dial values ---
    ST['dialval_log'] = []
    def a_dialval(cpu, h_, k_):
        if cpu.r[5] in (0x2a, 0x2b) and len(ST['dialval_log']) < 400:
            ev = cpu.r[4]; rd_ = h_.cpu.mem.rd
            ST['dialval_log'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'id': cpu.r[5], 'rp': hex(cpu.rp if hasattr(cpu, 'rp') else 0), 'event': hex(ev), 'img': [rd_(ev + 4 + 9, 1), rd_(ev + 4 + 10, 1)], 'prev': [rd_(ev + 0x15 + 9, 1), rd_(ev + 0x15 + 10, 1)]})
    M61._chain(0x104b7480, a_dialval)
    # --- M65 (2nd run): every KeyEvent accessor slot entered with a dial id -> which slot/image the page-flip consumer reads ---
    ST['dialslot_log'] = []
    def a_dialslot(cpu, h_, k_):
        if cpu.r[5] in (0x2a, 0x2b) and len(ST['dialslot_log']) < 400:
            ev = cpu.r[4]; rd_ = h_.cpu.mem.rd
            ST['dialslot_log'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'pc': hex(cpu.pc), 'id': cpu.r[5], 'rp': hex(cpu.rp if hasattr(cpu, 'rp') else 0), 'event': hex(ev),
                                       'imgs': [[rd_(ev + o + 9, 1), rd_(ev + o + 10, 1)] for o in (4, 0x15, 0x26, 0x37)]})
    for pc_ in (0x104b734a, 0x104b739e, 0x104b73f6, 0x104b7424, 0x104b7452):
        M61._chain(pc_, a_dialslot)
    # --- M66 #2: read watch for the menu's dial consumer — every memory read whose value carries one of the scripted dial bytes,
    #     inside a window after each scripted dial time (P3NTAX_M66_WATCH="0xf9,0x73,0x8b,0x75"; windows from P3NTAX_DIAL_SCRIPT) ---
    if os.environ.get('P3NTAX_M66_WATCH'):
        vals = {int(x, 0) & 0xff for x in os.environ['P3NTAX_M66_WATCH'].split(',')}
        wins = []
        for part in os.environ.get('P3NTAX_DIAL_SCRIPT', '').split(';'):
            if ':' in part:
                t_ = part.split(':')[0].strip(); ms = int(t_[:-2], 0) if t_.endswith('ms') else int(t_, 0); wins.append((ms + 2367, ms + 2367 + 600))   # k.mono = script ms + the 2367 ms anchor (M48; p3ntax_m58.dial_pages subtracts it)
        ST['rdwatch_log'] = []; mem_ = h.cpu.mem
        ST['rdwatch_stats'] = {'calls': 0, 'in_window': 0, 'mono_min': None, 'mono_max': None}
        def rd_watch(a, sz, _rd=None, _k=k, _vals=vals, _wins=wins, _log=ST['rdwatch_log'], _st=ST['rdwatch_stats']):
            v = _rd(a, sz)
            _st['calls'] += 1
            if (_st['calls'] & 0xffff) == 0:
                m0 = _k.mono; _st['mono_min'] = m0 if _st['mono_min'] is None else min(_st['mono_min'], m0); _st['mono_max'] = m0 if _st['mono_max'] is None else max(_st['mono_max'], m0)
            if len(_log) < 3000:
                m_ = _k.mono
                for lo, hi in _wins:
                    if lo <= m_ <= hi:
                        _st['in_window'] += 1; vv = v
                        if _st['in_window'] <= 40: _log.append({'mono': m_, 'pc': hex(h.cpu.pc), 'task': tid(), 'addr': hex(a), 'sz': sz, 'v': hex(v), 'any': True})
                        for _ in range(sz):
                            if (vv & 0xff) in _vals:
                                _log.append({'mono': m_, 'pc': hex(h.cpu.pc), 'task': tid(), 'addr': hex(a), 'sz': sz, 'v': hex(v)}); break
                            vv >>= 8
                        break
            return v
        def _install_rdwatch(mem__=mem_, f=rd_watch):                  # installed at the experiment phase: later set-up stages (m21 rd_forced, m26, m59..m61) replace mem.rd
            cur = mem__.rd; mem__.rd = (lambda a, sz, _c=cur, _f=f: _f(a, sz, _rd=_c))
        ST['install_rdwatch'] = _install_rdwatch
        ST['rdwatch_cfg'] = {'values': os.environ['P3NTAX_M66_WATCH'], 'windows_ms': wins, 'evidence': 'host observation only: reads of the scripted dial byte values inside 600 ms windows after each scripted dial time (no state changed)'}
    # --- M67 #1/#4: every indirect call (call @ri / call:d @ri) executed in tasks 48 / 58 inside the dial windows, with its target;
    #     and the input task's two state-object arrays (record base + 0x10c / + 0x144) dumped once per window (P3NTAX_M67_CALLS=1) ---
    if os.environ.get('P3NTAX_M67_CALLS'):
        wins7 = []
        for part in os.environ.get('P3NTAX_DIAL_SCRIPT', '').split(';'):
            if ':' in part:
                t_ = part.split(':')[0].strip(); ms = int(t_[:-2], 0) if t_.endswith('ms') else int(t_, 0); wins7.append((ms + 2367, ms + 2367 + 400))
        ST['calls_log'] = []; ST['stateobj_dump'] = []
        TASKS7 = {int(x, 0) for x in os.environ.get('P3NTAX_M67_TASKS', '48,58,2,5').split(',')}; CAP7 = int(os.environ.get('P3NTAX_M67_CAP', '6000'), 0)
        def _install_callprobe(h_=h, k_=k, wins_=wins7):
            cpu_ = h_.cpu; orig = cpu_.step; rb = cpu_.mem._rb; st_ = ST['calls_log']; dumped = set(); pend = [None]
            def step7(delay=False, _o=orig):
                if pend[0] is not None:                                  # the previous step was a call(:d): the delay slot has run, record the final argument registers
                    pend[0]['r4b'] = hex(cpu_.r[4]); pend[0]['r5b'] = hex(cpu_.r[5]); pend[0]['r6b'] = hex(cpu_.r[6]); pend[0] = None
                m_ = k_.mono
                for lo, hi in wins_:
                    if lo <= m_ <= hi:
                        t = tid()
                        if t in TASKS7:
                            pc = cpu_.pc; hw = (rb(pc) << 8) | rb(pc + 1)
                            if (hw & 0xfff0) in (0x9710, 0x9f10) and len(st_) < CAP7:
                                rec7 = {'mono': m_, 'task': t, 'pc': hex(pc), 'target': hex(cpu_.r[hw & 0xf]), 'r4': hex(cpu_.r[4]), 'r5': hex(cpu_.r[5])}; st_.append(rec7); pend[0] = rec7
                            if lo not in dumped and t == 48:
                                dumped.add(lo); rd_ = h_.cpu.mem.rd; base = 0xc0454f88
                                objs = {}
                                for off, n, stride in ((0x10c, 2, 0x1c), (0x144, 2, 0x60)):
                                    for i in range(n):
                                        a_ = base + off + i * stride; p_ = rd_(a_, 4)
                                        objs[hex(a_)] = {'ptr': hex(p_), 'vt': hex(rd_(p_, 4)) if 0xc0000000 <= p_ < 0xc1000000 else None,
                                                         'bytes': rd_(p_, 4) and bytes(rd_(p_ + j, 1) for j in range(0x40)).hex() if 0xc0000000 <= p_ < 0xc1000000 else None,
                                                         'slot_words': [hex(rd_(a_ + 4 * j, 4)) for j in range(1, 7)]}
                                ST['stateobj_dump'].append({'mono': m_, 'objs': objs, 'record': bytes(rd_(base + j, 1) for j in range(17)).hex(), 'copy_c0455004': bytes(rd_(0xc0455004 + j, 1) for j in range(17)).hex()})
                        break
                return _o(delay)
            cpu_.step = step7
        ST['install_callprobe'] = _install_callprobe
    # --- M68 #1/#3/#4 (P3NTAX_M68=1): the KeyEvent->UI-event dispatcher entered with a dial id, its sub-code sites; a write watch on the
    #     record's bytes 12/13 (record 0xc0454f88 and its copy 0xc0455004); the report-field getter entered with the dial field ids 0x1f..0x23 (and 1) ---
    if os.environ.get('P3NTAX_M68'):
        ST['m68_disp'] = []; ST['m68_subcode'] = []; ST['m68_wr1213'] = []; ST['m68_fields'] = []
        def a_disp(cpu, h_, k_):
            if cpu.r[5] in (0x2a, 0x2b) and len(ST['m68_disp']) < 400:
                ST['m68_disp'].append({'mono': k.mono, 'task': tid(), 'pc': hex(cpu.pc), 'rp': hex(cpu.rp), 'this': hex(cpu.r[4]), 'id': cpu.r[5]})
        M61._chain(0x1059670a, a_disp); M61._chain(0x105969a4, a_disp)
        def a_sub(cpu, h_, k_):
            if len(ST['m68_subcode']) < 400:
                ST['m68_subcode'].append({'mono': k.mono, 'task': tid(), 'pc': hex(cpu.pc), 'r4': hex(cpu.r[4]), 'r5': hex(cpu.r[5]), 'r6': hex(cpu.r[6]), 'r8': hex(cpu.r[8]), 'r9': hex(cpu.r[9]), 'r10': hex(cpu.r[10])})
        for pc_ in (0x10596814, 0x10596904, 0x1059681e, 0x1059690e): M61._chain(pc_, a_sub)
        def a_field(cpu, h_, k_):
            fid = cpu.r[5]
            if fid in (1, 0xa, 0xb, 0xc, 0xd, 0xe, 0x1f, 0x20, 0x21, 0x22, 0x23) and len(ST['m68_fields']) < 3000:
                rd_ = h_.cpu.mem.rd; rom_ = h_.cpu.mem.rom; e = 0x1077c078 + 8 * fid - 0x10000000
                b_, m_, sh_ = rom_[e + 3], rom_[e + 4], rom_[e + 5]; raw = rd_(cpu.r[4] + 4 + b_, 1)
                ST['m68_fields'].append({'mono': k.mono, 'task': tid(), 'rp': hex(cpu.rp), 'this': hex(cpu.r[4]), 'id': fid, 'byte': b_, 'raw': raw, 'value': (raw & m_) >> sh_})
        M61._chain(0x10496462, a_field)
        def _install_wrwatch(h_=h, k_=k):
            mem__ = h_.cpu.mem; cur = mem__.wr; watch = {0xc0454f88 + 12, 0xc0454f88 + 13, 0xc0455004 + 12, 0xc0455004 + 13}
            def wr_w(a, sz, v, _c=cur):
                if any((a + i) in watch for i in range(sz)) and len(ST['m68_wr1213']) < 400:
                    ST['m68_wr1213'].append({'mono': k_.mono, 'task': tid(), 'pc': hex(h_.cpu.pc), 'addr': hex(a), 'sz': sz, 'v': hex(v)})
                return _c(a, sz, v)
            mem__.wr = wr_w
        ST['install_wrwatch'] = _install_wrwatch
    # --- M65: the zoom descriptor builder 0x1059d3ea: request fields, the two operands A / B of desc+0x54 = (A << 8) / B ---
    ST['zoomab_log'] = []
    def a_zoom_entry(cpu, h_, k_):
        if len(ST['zoomab_log']) < 200:
            d, rq = cpu.r[4], cpu.r[5]; rd_ = h_.cpu.mem.rd
            ST['zoomab_log'].append({'mono': k.mono, 'task': tid(), 'what': 'entry', 'desc': hex(d), 'req': hex(rq),
                                     'req_h': [hex(rd_(rq + o, 2)) for o in range(0x20, 0x50, 2)], 'desc_h': [hex(rd_(d + o, 2)) for o in range(0x2c, 0x3c, 2)]})
    def a_zoom_A(cpu, h_, k_):
        if len(ST['zoomab_log']) < 200: ST['zoomab_log'].append({'mono': k.mono, 'what': 'A', 'v': hex(cpu.r[4])})
    def a_zoom_B(cpu, h_, k_):
        if len(ST['zoomab_log']) < 200: ST['zoomab_log'].append({'mono': k.mono, 'what': 'B', 'v': hex(cpu.r[4])})
    def a_zoom_R(cpu, h_, k_):
        if len(ST['zoomab_log']) < 200: ST['zoomab_log'].append({'mono': k.mono, 'what': 'R', 'v': hex(cpu.r[0])})
    M61._chain(0x1059d3ea, a_zoom_entry); M61._chain(0x1059d422, a_zoom_A); M61._chain(0x1059d446, a_zoom_B); M61._chain(0x1059d490, a_zoom_R)
    # --- M65: the transfer-unit driver's descriptor (0x105259ac entry: r7 = the 0x70-byte descriptor) for every job after the decode ---
    ST['desc_log'] = []
    def a_desc(cpu, h_, k_):
        if ST['t_dec'] is not None and len(ST['desc_log']) < 120:
            d = cpu.r[7]; rd_ = h_.cpu.mem.rd
            ST['desc_log'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'desc': hex(d), 'words': [hex(rd_(d + 4 * i, 4)) for i in range(0x1c)]})
    M61._chain(0x105259ac, a_desc)
    # --- progress line every 2 minutes of host time (read-only) ---
    t0 = time.time()
    def progress():
        while True:
            time.sleep(120)
            try:
                dma = ctx.get('dma'); line = (round(time.time() - t0), k.t, getattr(k, 'mono', None), getattr(k, 'insns', None), len(getattr(dma, 'ops', []) or []), len(ST['frames']))
                ST['progress'].append(line); print(f'[m62] progress wall {line[0]} s: t {line[1]} mono {line[2]} insns {line[3]} 2d-ops {line[4]} frames {line[5]}', flush=True)
            except Exception: pass
    threading.Thread(target=progress, daemon=True).start()
    if callable(ctx.get('host')):
        ctx['host']('M62 observers', 'observe-only: display-controller register snapshot + composed panel image at every page flip / apply after the decode job; 2D operations with their programming task; probes on the verified-owner reader 0x102df8b8/0x102df978/0x102df990', '')


def phase_m62(ctx, budget=20_000_000):
    if ST.get('install_rdwatch'): ST['install_rdwatch']()
    if ST.get('install_callprobe'): ST['install_callprobe']()
    if ST.get('install_wrwatch'): ST['install_wrwatch']()
    res = M61.phase_m61(ctx, budget)
    m = {'label': 'M62: panel composition after the decode; 2D chain; verified-owner reader'}
    try:
        h = ctx['h']; k = ctx['k']
        m['setting_preset'] = ST.get('setting_preset')
        try:    # K-5 IIs hand-off §1.5: the firmware-programmed LUT of block A, entries 200..222 (the 19 theme-remapped indices 203..221 lie inside)
            _lut = ctx['lcd'].lut[0x40040400]; m['lut_bank0_200_222'] = {i: hex(_lut[i]) for i in range(200, 223) if i in _lut}; m['lut_bank0_count'] = len(_lut)
        except Exception as e_: m['lut_bank0_200_222'] = f'unavailable: {e_}'
        m['t_dec'] = ST['t_dec']; m['dec_mono'] = ST.get('dec_mono'); m['frames'] = ST['frames']; m['flips_after'] = ST['flips_after']; m['applies_after'] = ST['applies_after']
        dma = ctx.get('dma'); ops = list(getattr(dma, 'ops', []) or [])
        n0 = ST.get('ops_at_dec'); m['ops_after'] = ops[n0:][:200] if n0 is not None else []; m['ops_total'] = len(ops)
        log = getattr(h, 'lcd_ctrl_log', []) or []
        if ST['t_dec'] is not None: m['lcd_after'] = [(t, tt, hex(a), sz, hex(v), hex(pc)) for t, tt, a, sz, v, pc in log if t >= ST['t_dec']][:400]
        m['owner'] = ST['owner']; m['builder'] = ST['builder']; m['progress'] = ST['progress']; m['info_mode'] = ST.get('info_mode'); m['subpage'] = ST.get('subpage'); m['mode_log'] = ST.get('mode_log'); m['trans_log'] = ST.get('trans_log'); m['vslot_log'] = ST.get('vslot_log'); m['dialval_log'] = ST.get('dialval_log'); m['desc_log'] = ST.get('desc_log'); m['dialslot_log'] = ST.get('dialslot_log'); m['zoomab_log'] = ST.get('zoomab_log'); m['rdwatch_log'] = ST.get('rdwatch_log'); m['rdwatch_cfg'] = ST.get('rdwatch_cfg'); m['rdwatch_stats'] = ST.get('rdwatch_stats'); m['calls_log'] = ST.get('calls_log'); m['stateobj_dump'] = ST.get('stateobj_dump'); m['m68'] = {k_: ST.get(k_) for k_ in ('m68_disp', 'm68_subcode', 'm68_wr1213', 'm68_fields')}
        m['mmio_after'] = ST.get('mmio_after'); m['unit_starts'] = ST.get('unit_starts'); m['resize'] = ST.get('resize'); m['decoded'] = [{kk: (hex(v) if isinstance(v, int) else v) for kk, v in d.items() if kk in ('w', 'h', 'src_cpu', 'nbytes', 'materialised', 'scale')} | {'outs': [hex(o) for o in d['outs']]} for d in ST.get('decoded', [])]     # no PIL objects in the summary (the _m62p7 dump was cut short by one)
        m['final_tasks'] = {t.id: (t.state, (t.wait or {}).get('kind'), (t.wait or {}).get('fid'), (t.wait or {}).get('ptn'), (t.wait or {}).get('bid')) for t in k.tasks.values() if t.id in (2, 20, 23, 26, 50, 58, 60, 61, 66, 67, 68)}
        m['final_regs'] = {kk: hex(v) for kk, v in _regs(h.cpu.mem.rd).items()}
        if ST['t_dec'] is not None and not ST['frames']:
            # no flip after the decode: still record what the controller shows now
            try: m['final_compose'] = compose(h, _regs(h.cpu.mem.rd), os.path.join(os.path.dirname(os.path.abspath(__file__)), 'm21_traces', f"m62_panel{os.environ.get('P3NTAX_TAG', '_m62')}_final.png"))
            except Exception as e: m['final_compose_error'] = repr(e)[:200]
    except Exception as e: m['report_error'] = repr(e)
    res['m62'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_BLIT_CAP', '20000'), ('P3NTAX_CARD_DIR', '../../test_footage_jpg'), ('P3NTAX_CARD_DMA', '2'), ('P3NTAX_UNIT_POLL', '1'),
                  ('P3NTAX_M59_LITE', '1'), ('P3NTAX_M60_LITE', '1'), ('P3NTAX_M61_LITE', '1'), ('P3NTAX_M61_IMG', '1'), ('P3NTAX_IMG_PIXELS', '1'), ('P3NTAX_IMG_CODE', '0'), ('P3NTAX_IMG_HDR_CLASS', '1')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m62')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '120000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m62(ctx, budget=budget)), pre_hook=setup_m62)
    m = s.get('m26', {}).get('m62', {})
    print(json.dumps({kk: v for kk, v in m.items() if kk not in ('lcd_after',)}, indent=1, default=str)[:30000])


if __name__ == '__main__': main()
