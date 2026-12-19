#!/usr/bin/env python3
"""p3ntax_m32.py — M32 items 1-2 (K5II_M32_RESEARCH_BACKLOG.md) on top of the M31 pipeline: (1) the draw path — after the display
manager's go a render pipeline runs (manager -> mailbox 1: display server task 2 -> mailbox 22: 2D-engine task 26 (unit 0x40060100..)
and mailbox 11: transfer task 15 (unit 0x40090000)); the M22 DMA model completes operations without moving data.  This module dumps the
complete register sequences of those tasks, tracks the work buffers and planes they name, and (optionally, P3NTAX_2D_MODEL=1) models the
2D engine's fill/blit so that the first firmware-drawn frame can appear; (2) the periodic switch-report model of the sub-CPU
(P3NTAX_SWITCH_PERIOD_MS, p3ntax_hwmodels.SubCpuModel.periodic) replaces the M31 experiment knob.  Run:
  P3NTAX_SWITCH_PERIOD_MS=500 P3NTAX_TAG=_m32a python3 p3ntax_m32.py"""
import os, json, collections, pathlib
import p3ntax_m21 as R
import p3ntax_m26 as M26
import p3ntax_m31 as M31
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS, MMIO_WRITES, MMIO_READS
from p3ntax_m28 import _safe

# work buffers and planes named by the register writes of run _m31f (RECONSTRUCTED knowledge of this run's deterministic allocation)
BUFFERS = {0xc1b64e00: (640, 480, '2D fill 640x480 (op 0)'), 0xc1bafe00: (320, 240, '2D fill 320x240 (op 1)'), 0xc1bc2a00: (320, 240, '2D fill 320x240 (op 2)'),
           0xc1bd5600: (720, 480, 'display block B buffer 0 (0x40040818)'), 0xc1c20600: (720, 480, 'block B buffer 1'), 0xc1c33200: (720, 480, 'block B buffer 2'),
           0xc1d5f200: (720, 480, 'block A buffer 0 (0x40040018)'), 0xc1daa200: (720, 480, 'block A buffer 1'), 0xc1dbce00: (720, 480, 'block A buffer 2'),
           0xc1e1aa00: (640, 480, 'plane A base (0x400400c8); 640 wide (copy pitch)'), 0xc1c9a400: (720, 480, 'plane B base (0x400408c8)'), 0xc0fbc980: (640, 700, 'transfer-unit source staging area (0x40090000 +0x10)'),
           0xc110f6c0: (640, 700, 'transfer-unit destination 0x110f6c0 (0x6ae00 bytes)'),
           0xc1aa9600: (640, 720, 'compose set 2: 640x480 + 2 x 320x240 (blit source)'), 0xc1b19e00: (640, 480, 'compose buffer (blit source -> plane A)'),
           0xc1ceea00: (640, 720, 'compose set 3'), 0xc1dcfa00: (640, 480, 'blit destination (block A)'), 0xc1b44600: (640, 8, 'strip 1'), 0xc1b58600: (640, 8, 'strip 2'), 0xc1c45e00: (720, 480, 'block B OSD 2')}
STATE = {'ops': [], 'planes_added': []}


def setup_m32(ctx):
    M31.register(); M26.setup_m26(ctx)
    ACTIONS[0x102b041c] = M31._early_images                      # still available (P3NTAX_EARLY_IMAGES); the periodic model is the default path
    h, k = ctx['h'], ctx['k']; lcd = getattr(h, 'lcd', None); dma = getattr(h, 'dma', None)
    if lcd is not None:                                          # track the render pipeline's buffers from the start (CPU writes are then attributed)
        for base, (w, hh, name) in BUFFERS.items():
            if base not in lcd.planes: lcd.add_plane(base, pitch=w, height=hh, name=name); STATE['planes_added'].append(hex(base))
    if os.environ.get('P3NTAX_2D_MODEL') and lcd is not None:    # the DMA model is created after the pre-hook: the runner attaches h.dma_on_op to it
        tag = os.environ.get('P3NTAX_TAG', '_m32'); out = pathlib.Path(__file__).resolve().parent / 'm21_traces'; STATE['snaps'] = []
        def on_op(rec):                                          # after every copy into plane A: snapshot the displayed plane (the shooting screen as composed)
            if rec.get('op') == 'copy' and rec.get('dst') == '0x1e1aa00' and rec.get('done') and len(STATE['snaps']) < 12:
                n = len(STATE['snaps']); px = lcd.plane_bytes(0xc1e1aa00); hist = collections.Counter(px).most_common(6)
                lcd.write_indexmap_png(px, out / f'm32_planeA{tag}_{n}.png', width=640, height=480); lcd.write_raw(px, out / f'm32_planeA{tag}_{n}.raw')
                try: lcd.write_colour_png(px, out / f'm32_planeA{tag}_{n}_rgb.png', width=640, height=480)
                except Exception: pass
                try: lcd.write_colour_png(px, out / f'm32_planeA{tag}_{n}_black.png', over_black=True, width=640, height=480)
                except Exception: pass
                try:
                    pal = lcd.palette(); used = {i: pal[i] for i, _ in hist}
                except Exception as e: pal = None; used = repr(e)[:80]
                STATE['snaps'].append({'n': n, 't': k.t, 'hist': hist, 'src': rec.get('src'), 'lut_entries': len(lcd.lut.get(0x40040400, {})), 'lut_writer_pcs': sorted(hex(p_) for p_ in lcd.lut_pcs)[:6], 'palette_used': used})
        h.dma_on_op = on_op


def phase_m32(ctx, budget=30_000_000):
    k, h, say, lcd = ctx['k'], ctx['h'], ctx['say'], ctx.get('lcd')
    if lcd is not None:
        for base, (w, hh, name) in BUFFERS.items():
            if base not in lcd.planes: lcd.add_plane(base, pitch=w, height=hh, name=name); STATE['planes_added'].append(hex(base))
    res = M31.phase_m31(ctx, budget)
    m = {'label': 'M32 items 1-2: the render pipeline registers and buffers; the periodic switch-report model'}
    try:
        tag = os.environ.get('P3NTAX_TAG', '_m32')
        by_task = collections.defaultdict(list)
        for (t, tid, pc, a, sz, v) in MMIO_WRITES:
            if tid in (2, 15, 26) or 0x40060000 <= a < 0x40060200 or 0x40090000 <= a < 0x400a0000 or 0x40040000 <= a < 0x40041000:
                by_task[tid].append((t, hex(pc), hex(a), sz, hex(v)))
        raw = {'writes_by_task': {str(kk): v for kk, v in by_task.items()}, 'reads': sorted(((tt, hex(a), n) for (tt, a), n in MMIO_READS.items() if 0x40060000 <= a < 0x40060200 or 0x40090000 <= a < 0x400a0000), key=lambda x: -x[2])[:80]}
        (pathlib.Path('m21_traces') / f"m32_raw{tag}.json").write_text(json.dumps(raw, default=str))
        m['writes_n'] = {str(kk): len(v) for kk, v in by_task.items()}
        # 2D engine operations: split task 26's writes at the start bit (0x40060100 with bit 14) and summarise the registers
        ops = []; cur = {}
        for (t, pc, a, sz, v) in by_task.get(26, []):
            ai = int(a, 16); vi = int(v, 16)
            if 0x40060100 <= ai < 0x40060120: cur[hex(ai)] = vi
            if ai == 0x40060100 and vi & 0x4000:
                ops.append({'t': t, 'ctrl': hex(cur.get('0x40060100', 0)), 'mode': hex(cur.get('0x40060102', 0)), 'c0': hex(cur.get('0x40060104', 0)), 'c1': hex(cur.get('0x40060108', 0)), 'x10c': cur.get('0x4006010c'), 'w': cur.get('0x4006010e'), 'pitch': cur.get('0x40060110'), 'h': cur.get('0x40060112'), 'src': hex(cur.get('0x40060114', 0)), 'dst': hex(cur.get('0x40060118', 0)), 'x11c': cur.get('0x4006011c')})
        m['ops_2d'] = ops[:80]; m['ops_2d_n'] = len(ops)
        m['ops_2d_hist'] = collections.Counter((o['mode'], o['w'], o['h'], o['src'] != '0x0') for o in ops).most_common(12)
        m['dst_hist'] = collections.Counter(o['dst'] for o in ops).most_common(12); m['src_hist'] = collections.Counter(o['src'] for o in ops).most_common(12)
        m['planes'] = {hex(b): {'name': p.get('name'), 'writes': p.get('writes'), 'pcs': len(p.get('pcs') or {})} for b, p in lcd.planes.items()} if lcd is not None else None
        sub = ctx.get('sub'); m['switch_reports'] = {'period_ms': getattr(sub, 'switch_period_ms', 0), 'sent': getattr(sub, 'reports_sent', 0)} if sub is not None else None
        m['planes_added'] = STATE['planes_added']
        k_ = k; m['task_insns'] = {t.id: t.insns for t in k_.tasks.values() if t.id in (2, 15, 26, 58, 45, 48)}
        m['mailbox_sends_after_go'] = collections.Counter((x.get('task'), x['bid']) for x in k_.trace if x['ev'] == 'snd_mbx' and x['t'] > 28_900_000).most_common(16)
        m['console_tail'] = ctx['uart'].console()[-600:] if ctx.get('uart') else None
        dma = ctx.get('dma'); m['engine_2d'] = {'model': bool(getattr(dma, 'model_2d', False)), 'ops': len(getattr(dma, 'ops', [])), 'done': sum(1 for o in getattr(dma, 'ops', []) if o.get('done')), 'bytes': getattr(dma, 'bytes_written', 0), 'first_ops': getattr(dma, 'ops', [])[:8]} if dma is not None else None
        imgd = ctx.get('img'); m['unit_copies'] = {hex(u.base): u.summary().get('copies') for u in imgd.units if getattr(u, 'copy_model', False)} if imgd is not None else None
        frames = {}
        if lcd is not None:
            ov = h.cpu.mem.ov
            for base, p in list(lcd.planes.items()):
                px = lcd.plane_bytes(base); nz = sum(1 for b in px if b); 
                if nz == 0: continue
                info, _ = lcd.capture(base, f'm32{tag}'); hist = collections.Counter(px).most_common(6)
                lcd.write_raw(px, ctx['OUT'] / f'm32_frame{tag}_{base:x}.raw'); lcd.write_indexmap_png(px, ctx['OUT'] / f'm32_frame{tag}_{base:x}.png', width=p['pitch'], height=p['height'])
                try: lcd.write_colour_png(px, ctx['OUT'] / f'm32_frame{tag}_{base:x}_rgb.png', width=p['pitch'], height=p['height'])
                except Exception as e: frames.setdefault('colour_errors', []).append(repr(e))
                frames[hex(base)] = {'name': p.get('name'), 'nonzero': nz, 'size': len(px), 'sha256': info['sha256'], 'cpu_writes': p.get('writes'), 'index_hist': hist}
        m['frames'] = frames; m['planeA_snapshots'] = STATE.get('snaps')
        m['cpu_writers'] = {hex(b): [(hex(pc), n) for pc, n in (p.get('pcs') or collections.Counter()).most_common(8)] for b, p in lcd.planes.items() if p.get('writes')} if lcd is not None else None
    except Exception as e:
        m['report_error'] = repr(e)
    res['m32'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m32')
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=phase_m32, pre_hook=setup_m32)
    m = s.get('m26', {}).get('m32', {})
    print(json.dumps(R._hx({kk: v for kk, v in m.items() if kk not in ('console_tail',)}), indent=1, default=str)[:20000])


if __name__ == '__main__': main()
