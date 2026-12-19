"""M61 items 1-3 (on top of p3ntax_m60 / m59 / m57 mode 2; observe-only unless the opt-in model below is enabled).

Item 1 — the image unit 0x40030000, STATIC reading that this module tests by execution:
  * three interrupt pairs, all read by the unit's handler 0x1051fe2e and forwarded to the driver's notify routine 0x10520542:
      A  +0xff4 enable / +0xff6 status, bits 12-15           -> notification 0x80000021
      B  +0x402 one halfword: high byte = enable, low byte = status (mask 0xbd), acknowledged by writing the low bits
                                                              -> notification 0x80000020
      C  +0xe enable byte / +0xf status byte (cleared by writing 0)  -> notification 0x80000022
    a job enables A 0x4000, B 0x81 (high byte of 0x8100), C 0xcc.
  * the driver's branches (0x10520542): A bit 14 + mode 2 -> event 0xe00004 code 0x10 (M60's constant); A bit 13 -> 0xe00002/12;
    B bit 7 -> mode 0: event 0xe00001 (value = +0xb..+0xd), else flag obj+0x40; C bit 2 -> 0xe00004/0x10; C bit 3 -> the HEADER:
    +0x7/+0x8 -> obj+0x3a, +0x9/+0xa -> obj+0x38, +0x0 & 7 -> class table 0x107c2000 -> obj+0x3c, event 0xe00005 (the callback
    0x104cb830 stores result 0 for it); C bit 5 -> 0xe00004/0xd; C bits 6/7 -> flags obj+0x41/+0x42; tail: obj+0x40 && (+0x41 || +0x42)
    -> event 0xe00003 with the code +0x10 & 0xf (0..14).  The caller 0x104cba32 stores the mapped code at record+0x1c, the dims at
    record+0x14/+0x16 and the class at +0x18 (M60's "0x104cbc80 accepts 0/1/2" was this class test, not the pass/fail decision).
  * three job commands set the driver mode obj+0x34: 0x10520d10 -> 2 (the five PLAY jobs: header parse), 0x10521008 -> 1 (decode;
    0x105219a2 programs +0xf28 source, +0xf10/+0xf14/+0xf18 three output addresses, +0xf24 length in 512-byte sectors), 0x10520852 -> 0.
  * +0xf28 = the SOURCE stream's physical address (CPU address & 0x1fffffff): the five PLAY jobs carry 0x10132450 = the card model's
    first streaming destination 0xd0132450; +0xf24 = the stream length in 512-byte sectors (0x47 = the 36 025-byte preview, 0x10 = the
    7 900-byte thumbnail, 0x5e03 = the 12 322 198-byte file).  M60's "ROM blob 0x10132450" was this address.
  Opt-in model P3NTAX_M61_IMG=1 (RECONSTRUCTED): a started mode-2 job completes with C bit 3 after the model has read the JPEG header
  (SOF) of the stream at +0xf28 and placed height/width into +0x7..+0xa; a mode-1/0 job completes with B bit 7 + C bit 6 and the code
  P3NTAX_IMG_CODE (default 0: the consumer 0x105aa59a accepts the record when record+0x1c < 1, the carry of `cmp #1`) in +0x10; the header bits
  and the done bits are raised in one interrupt.  Run _m61i1 (code 0, class 0) passed the header check but the decode request's validator
  0x104cc644 rejected format class 0 (only 1 = 4:2:2 and 2 = 4:2:0 are accepted; width multiple of 16, height multiple of 8/16): the unit's
  +0x0 bits 0-2 must report the sampling class -> P3NTAX_IMG_HDR_CLASS=1.  P3NTAX_IMG_PIXELS=1
  adds a RECONSTRUCTED output model for mode-1 jobs (PIL decode into planar Y/Cb/Cr at the three output addresses).
Item 2 — the verification loop 0x1064657a(out, ctx, obj): out+0 = obj+0x124 (the file-info object), out+4 = *(obj+0x2cc), out+8 =
  the serial-digest match flag; the owner-field handlers write the file-info fields +0x108 / +0x10c (0 = not applicable (types
  0x14-0x16), 2 = field present, 1 = verified).  This module watches the readers of those fields and of the out struct.
Item 3 — the M60 "switch image" blocks 0xc0424202 / 0xc04044d6 are the CPUCOM serial unit's receive frame buffers (ISR 0x106850ac ->
  0x1068589c copies the data register into *(obj+0x50) and obj+0x54..); the e-dial bytes live in the input record 0xc0454f88 (M52/M54).
  P3NTAX_M61_DIAL=1 watches the readers of the record bytes (the dial consumer) and the 0x45 completion 0x10492b4a.
Every record carries the executing task and pc; the firmware's data is not changed by the observers.
"""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m60 as M60
import p3ntax_hwmodels as HW
from p3ntax_m26 import ACTIONS

IMG = 0x40030000
HANDLER = 0x1051fe2e
JOB_MODE2, JOB_MODE1, JOB_MODE0, JOB1_REGS = 0x10520d10, 0x10521008, 0x10520852, 0x105219a2
REC_STORE = 0x104cbc50          # st r4,@(0x1c,r11): the mapped result code into the caller's record
VERIFY_LOOP = 0x1064657a
RECORD = 0xc0454f88             # the input task's record (M52)
CPL45 = 0x10492b4a              # the link request completion (matches the reply's command byte)
H25 = 0x10495286                # the information store's handler for unlisted message codes (index 25)
SWCOPY = 0x104b74ee             # input task: copies four 17-byte images into the switch record (r4 = destination; images at +4, +0x15, +0x26, +0x37)
CTRL_COPY = 0x105e5a64          # controller: copies the four images of the switch record into its own object at +0xbc (r4 = controller object)
FI_SET = 0x105a8f90             # playback info object setter (r4 obj, r5 index, r6 word): the file-info object is copied word by word (80 words)
ST = {'jobs': [], 'starts': [], 'completions': [], 'rec': [], 'rec_reads': collections.Counter(), 'rec_reads_first': [], 'ver': [],
      'fi_reads': collections.Counter(), 'fi_reads_first': [], 'fi_writes': [], 'out_reads': collections.Counter(), 'out_reads_first': [],
      'dial_reads': collections.Counter(), 'dial_reads_first': [], 'dial_writes': [], 'cpl45': [], 'h25': 0, 'w1c': collections.Counter(), 'sw_reads': collections.Counter(), 'sw_reads_first': [], 'fi_copy': [], 'pixels': [], 'ctrl_reads': collections.Counter(), 'ctrl_reads_first': []}
CAP = 300


def _alias(a):
    return (a & 0x7fffffff) | 0xc0000000 if 0x80000000 <= a < 0x90000000 else a


def _chain(pc, fn):
    prev = ACTIONS.get(pc)
    if prev is None: ACTIONS[pc] = fn; return
    def both(cpu, h, k):
        prev(cpu, h, k); fn(cpu, h, k)
    ACTIONS[pc] = both


def jpeg_header(rb, base, limit=0x200000):
    """SOF of the JPEG stream at `base` (rb(addr) -> byte): height, width, components, sampling; or why not"""
    if rb(base) != 0xff or rb(base + 1) != 0xd8: return {'ok': False, 'err': 'no SOI', 'first4': bytes(rb(base + i) for i in range(4)).hex()}
    p = base + 2; n = 0
    while p < base + limit and n < 64:
        if rb(p) != 0xff: return {'ok': False, 'err': 'marker', 'at': p - base}
        m = rb(p + 1)
        if m == 0xff: p += 1; continue
        if m in (0xd8, 0x01) or 0xd0 <= m <= 0xd7: p += 2; continue
        L = (rb(p + 2) << 8) | rb(p + 3)
        if m in (0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf):
            h_ = (rb(p + 5) << 8) | rb(p + 6); w = (rb(p + 7) << 8) | rb(p + 8); nc = rb(p + 9)
            return {'ok': True, 'sof': hex(m), 'off': p - base, 'h': h_, 'w': w, 'nc': nc, 'samp': [(rb(p + 10 + 3 * i), hex(rb(p + 11 + 3 * i))) for i in range(nc)]}
        if m == 0xda: return {'ok': False, 'err': 'SOS before SOF'}
        p += 2 + L; n += 1
    return {'ok': False, 'err': 'no SOF'}


def _pixels(ov, src_cpu, nbytes, hdr, f00, outs):
    """RECONSTRUCTED output model (opt-in P3NTAX_IMG_PIXELS=1): decode the JPEG stream with PIL and write planar Y / Cb / Cr into the three
    output addresses of the descriptor (+0xf10/+0xf14/+0xf18, physical -> CPU window | 0xc0000000); scale from +0xf00 bits 4-5 (0 = 1:1,
    1 = 1/2, 2 = 1/4, 3 = 1/8), chroma layout from bits 8-9 (1 = 4:2:2 horizontal halves, 2 = 4:2:0, else 4:2:2); stride = width.
    Jobs above 2.2 Mpixel are skipped (host memory)."""
    import io
    rec = {'f00': hex(f00), 'outs': [hex(o) for o in outs]}
    try:
        from PIL import Image
        scale = 1 << ((f00 >> 4) & 3); fmt = (f00 >> 8) & 3
        w, h_ = hdr['w'] // scale, hdr['h'] // scale; rec.update(w=w, h=h_, scale=scale, fmt=fmt)
        if w * h_ > 2_200_000 or not all(outs): rec['skipped'] = 'size or missing output address'; return rec
        data = bytes(ov.get(src_cpu + i, 0) for i in range(nbytes))
        im = Image.open(io.BytesIO(data)); im.draft('YCbCr', (w, h_)); im = im.convert('YCbCr').resize((w, h_), Image.BOX)
        Y, Cb, Cr = im.split()
        chroma = os.environ.get('P3NTAX_IMG_CHROMA', '420'); cw, ch = w // 2, (h_ if chroma == '422' else h_ // 2)     # _m61i6: the firmware's 2D copies take the chroma planes at half height (320x212 of 480/2): the unit's output is 4:2:0 planar
        rec['chroma'] = chroma
        planes = [Y.tobytes(), Cb.resize((cw, ch), Image.BOX).tobytes(), Cr.resize((cw, ch), Image.BOX).tobytes()]
        for addr, pl in zip(outs, planes):
            a = addr | 0xc0000000; ov.update(zip(range(a, a + len(pl)), pl))
        rec.update(written=[len(p) for p in planes], cpu_addrs=[hex(o | 0xc0000000) for o in outs], ok=True)
    except Exception as e: rec['error'] = repr(e)[:160]
    return rec


def setup_m61(ctx):
    M60.setup_m60(ctx)
    h, k = ctx['h'], ctx['k']
    def tid(): return k.current.id if k.current else None
    mem = h.cpu.mem; ov = mem.ov
    def ram(a, n): return bytes(ov.get(_alias(a) + i, 0) for i in range(n)).hex()
    # --- item 1: the job commands and their request structs
    def job(mode, reg):
        def f(cpu, h_, k_):
            s = _alias(cpu.r[reg]); ST['mode'] = mode
            if len(ST['jobs']) < 40: ST['jobs'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'mode': mode, 'drv': hex(cpu.r[4]), 'req': hex(s), 'req_bytes': ram(s, 0x40)}); print(f'[m61] job mode {mode} t={k.t} mono={k.mono} req={s:#x} {ram(s, 0x40)}', flush=True)
        return f
    _chain(JOB_MODE2, job(2, 5)); _chain(JOB_MODE1, job(1, 6)); _chain(JOB_MODE0, job(0, 6))
    def j1regs(cpu, h_, k_):
        s = _alias(cpu.r[5])
        if len(ST['jobs']) < 40: ST['jobs'].append({'t': k.t, 'task': tid(), 'mode': '1-regs', 'req': hex(s), 'req_bytes': ram(s, 0x20)})
    _chain(JOB1_REGS, j1regs)
    def recstore(cpu, h_, k_):
        rec = _alias(cpu.r[11]); ST['rec_cur'] = rec
        if len(ST['rec']) < 40: ST['rec'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'rec': hex(rec), 'code': cpu.r[4], 'rec_bytes_before': ram(rec, 0x24)})
    _chain(REC_STORE, recstore)
    # --- item 2: the verification loop's out struct and the file-info object
    def ver(cpu, h_, k_):
        out = _alias(cpu.r[4]); fi = _alias(cpu.r[6]) + 0x124
        ST['ver'].append({'t': k.t, 'task': tid(), 'out': hex(out), 'fileinfo': hex(fi), 'ctx': hex(cpu.r[5]), 'fi_108_10c_before': ram(fi + 0x108, 8), 'type_0x80': hex(mem.rd(fi + 0x80, 4))})
        ST['out_cur'] = out; ST['fi_cur'] = fi
    _chain(VERIFY_LOOP, ver)
    # --- item 3: the 0x45 completion and the unlisted-message handler
    def cpl(cpu, h_, k_):
        if len(ST['cpl45']) < 60:
            req = cpu.r[4]
            ST['cpl45'].append({'t': k.t, 'mono': k.mono, 'task': tid(), 'cmd': cpu.r[5] & 0xff, 'req': hex(req), 'req_1c': hex(mem.rd(req + 0x1c, 4)), 'reply_cmd': hex(mem.rd(mem.rd(req + 0x1c, 4) + 0xc, 4) & 0xff) if 0xc0000000 <= mem.rd(req + 0x1c, 4) < 0xc8000000 else None})
    _chain(CPL45, cpl)
    def h25(cpu, h_, k_): ST['h25'] += 1
    _chain(H25, h25)
    def swcopy(cpu, h_, k_): ST['swrec'] = _alias(cpu.r[4])
    _chain(SWCOPY, swcopy)
    def ctrlcopy(cpu, h_, k_): ST['ctrl'] = _alias(cpu.r[4])
    _chain(CTRL_COPY, ctrlcopy)
    def fiset(cpu, h_, k_):
        if cpu.r[5] in (66, 67) and len(ST['fi_copy']) < 40: ST['fi_copy'].append({'t': k.t, 'task': tid(), 'obj': hex(_alias(cpu.r[4])), 'index': cpu.r[5], 'value': cpu.r[6]})
    _chain(FI_SET, fiset)
    dial_on = bool(os.environ.get('P3NTAX_M61_DIAL'))
    img_on = bool(os.environ.get('P3NTAX_M61_IMG'))
    orig_rd, orig_wr = mem.rd, mem.wr
    stall = {'key': None, 'n': 0, 'seen': set()}
    def rd(a, sz=4):
        pc = h.cpu.pc; aa = _alias(a)
        if 0x40000000 <= a < 0x40200000 or a < 0x1000:                     # stall detector: the same pc re-reading the same register
            key = (pc, a)
            if key == stall['key']:
                stall['n'] += 1
                if stall['n'] in (200000, 2000000) and key not in stall['seen'] or stall['n'] == 200000:
                    stall['seen'].add(key); v = orig_rd(a, sz); ST.setdefault('stalls', []).append((k.t, k.mono, tid(), hex(pc), hex(a), sz, hex(v), stall['n']))
                    print(f'[m61] stall: pc {pc:#x} task {tid()} re-reads {a:#x} (sz {sz}) = {v:#x}, {stall["n"]} times', flush=True)
            else: stall['key'] = key; stall['n'] = 0
        rec = ST.get('rec_cur')
        if rec and rec + 0x14 <= aa < rec + 0x24 and not (0x104cba00 <= pc < 0x104cbd00):
            ST['rec_reads'][(hex(pc), tid(), hex(aa - rec))] += 1
            if len(ST['rec_reads_first']) < CAP: ST['rec_reads_first'].append((k.t, tid(), hex(pc), hex(aa - rec), sz))
        fi = ST.get('fi_cur'); out = ST.get('out_cur')
        if fi and fi + 0x108 <= aa < fi + 0x110 and not (0x10646570 <= pc < 0x10646900):
            ST['fi_reads'][(hex(pc), tid(), hex(aa - fi))] += 1
            if len(ST['fi_reads_first']) < CAP: ST['fi_reads_first'].append((k.t, tid(), hex(pc), hex(aa - fi), sz))
        if out and out <= aa < out + 0x24 and not (0x10646570 <= pc < 0x10646900):
            ST['out_reads'][(hex(pc), tid(), hex(aa - out))] += 1
            if len(ST['out_reads_first']) < CAP: ST['out_reads_first'].append((k.t, tid(), hex(pc), hex(aa - out), sz))
        sw = ST.get('swrec')
        if dial_on and sw and sw + 4 <= aa < sw + 0x48 and not (0x104b7000 <= pc < 0x104b8600):
            ST['sw_reads'][(hex(pc), tid(), aa - sw - 4)] += 1
            if len(ST['sw_reads_first']) < 3000: ST['sw_reads_first'].append((k.t, k.mono, tid(), hex(pc), aa - sw - 4, sz, orig_rd(a, sz)))
        ct = ST.get('ctrl')
        if dial_on and ct and ct + 0xbc <= aa < ct + 0x100 and not (0x105e5a64 <= pc < 0x105e5ade):
            off = aa - ct - 0xbc; ST['ctrl_reads'][(hex(pc), tid(), off)] += 1
            if off % 0x11 in (9, 10) and len(ST['ctrl_reads_first']) < 2000: ST['ctrl_reads_first'].append((k.t, k.mono, tid(), hex(pc), off, sz, orig_rd(a, sz)))
        if dial_on and RECORD <= aa < RECORD + 0x11 and not (0x104b7c00 <= pc < 0x104b8100):
            ST['dial_reads'][(hex(pc), tid(), aa - RECORD)] += 1
            if len(ST['dial_reads_first']) < 2000: ST['dial_reads_first'].append((k.t, k.mono, tid(), hex(pc), aa - RECORD, sz, orig_rd(a, sz)))
        return orig_rd(a, sz)
    def wr(a, sz, v):
        aa = _alias(a); pc = h.cpu.pc
        fi = ST.get('fi_cur')
        if fi and fi + 0x108 <= aa < fi + 0x110 and len(ST['fi_writes']) < CAP: ST['fi_writes'].append((k.t, tid(), hex(pc), hex(aa - fi), sz, v))
        if dial_on and RECORD + 9 <= aa < RECORD + 11 and len(ST['dial_writes']) < 400:
            old = ov.get(aa)
            if old != (v & 0xff) or sz != 1: ST['dial_writes'].append((k.t, k.mono, tid(), hex(pc), aa - RECORD, old, v))
        if img_on:
            # the status registers of pairs A/B are write-1-to-clear; pair C's +0xf is cleared by writing 0 (the firmware's accessors)
            if a == IMG + 0xff6 and sz == 2:
                old = orig_rd(a, 2); ST['w1c']['ff6'] += 1; return orig_wr(a, 2, old & ~v & 0xffff)
            if a == IMG + 0x402 and sz == 2:
                old = orig_rd(a, 2); ST['w1c']['402'] += 1; return orig_wr(a, 2, (v & 0xff00) | (old & ~v & 0xff))
            if a == IMG + 0xf and sz == 1:
                u = ST.get('unit')
                if u is not None and v == 0: u.status = 0
        return orig_wr(a, sz, v)
    if os.environ.get('P3NTAX_M61_LITE'):                # M62: observers off; only the model's write-1-to-clear semantics stay (needed by the image-unit model)
        def wr_lite(a, sz, v):
            if img_on and IMG <= a < IMG + 0x1000:
                if a == IMG + 0xff6 and sz == 2:
                    old = orig_rd(a, 2); ST['w1c']['ff6'] += 1; return orig_wr(a, 2, old & ~v & 0xffff)
                if a == IMG + 0x402 and sz == 2:
                    old = orig_rd(a, 2); ST['w1c']['402'] += 1; return orig_wr(a, 2, (v & 0xff00) | (old & ~v & 0xff))
                if a == IMG + 0xf and sz == 1:
                    u = ST.get('unit')
                    if u is not None and v == 0: u.status = 0
            return orig_wr(a, sz, v)
        mem.wr = wr_lite
    else: mem.rd, mem.wr = rd, wr
    if img_on:
        HW.DisplayUnitModel.UNITS[IMG] = (0xe, 0xf, 9, HANDLER)       # pair C as the model's status/enable pair (byte registers; the model's halfword intercepts do not fire)
        HW.DisplayUnitModel.START[IMG] = (0xf20, 0x4000)
        HW.DisplayUnitModel.DONE[IMG] = 0x08
        code = int(os.environ.get('P3NTAX_IMG_CODE', '0'), 0) & 0xf; pixels = bool(os.environ.get('P3NTAX_IMG_PIXELS')); swap = bool(os.environ.get('P3NTAX_IMG_HDR_SWAP')); cls = os.environ.get('P3NTAX_IMG_HDR_CLASS')
        def on_start(unit, urd):
            ST['unit'] = unit; unit.armed = True
            mode = ST.get('mode'); regs = {hex(o): hex(urd(IMG + o, 2)) for o in range(0xf00, 0xf10, 2)} | {hex(o): hex(urd(IMG + o, 4)) for o in (0xf10, 0xf14, 0xf18, 0xf24, 0xf28)} | {hex(o): hex(urd(IMG + o, 2)) for o in (0xf1c, 0xf20, 0xf2c, 0x402, 0xff4)} | {'0xe': hex(urd(IMG + 0xe, 1)), '0x0': hex(urd(IMG, 1)), '0x10': hex(urd(IMG + 0x10, 1))}
            src = urd(IMG + 0xf28, 4); sectors = urd(IMG + 0xf24, 4)
            rec = {'n': unit.started, 't': k.t, 'mono': k.mono, 'task': tid(), 'mode': mode, 'regs': regs, 'src_phys': hex(src), 'sectors': sectors}
            hdr = None
            for cand in (src | 0xc0000000, src | 0x80000000, src):
                hh = jpeg_header(lambda a: ov.get(a, 0), cand, min(max(sectors, 1) * 512, 0x200000))
                rec.setdefault('tries', []).append((hex(cand), hh.get('ok'), hh.get('err'), hh.get('first4')))
                if hh.get('ok'): hdr = hh; rec['src_cpu'] = hex(cand); break
            rec['header'] = hdr
            if mode == 2:
                if hdr:
                    hv, wv = (hdr['w'], hdr['h']) if swap else (hdr['h'], hdr['w'])
                    ov[IMG + 0x7], ov[IMG + 0x8] = (hv >> 8) & 0xff, hv & 0xff        # -> obj+0x3a -> record+0x16 (hypothesis: height)
                    ov[IMG + 0x9], ov[IMG + 0xa] = (wv >> 8) & 0xff, wv & 0xff        # -> obj+0x38 -> record+0x14 (hypothesis: width)
                for o in (0xb, 0xc, 0xd): ov[IMG + o] = 0
                if cls is not None: ov[IMG] = (ov.get(IMG, 0) & ~7) | (int(cls, 0) & 7)
                ov[IMG + 0x10] = (ov.get(IMG + 0x10, 0) & 0xf0) | code; rec['model'] = f'header: B bit 7 + C bits 3 and 6 in one interrupt, code {code}'
            else:
                ov[IMG + 0x10] = (ov.get(IMG + 0x10, 0) & 0xf0) | code; rec['model'] = f'done: B bit 7 + C bit 6, code {code}'
                if pixels and hdr and mode == 1:
                    f00 = urd(IMG + 0xf00, 2); outs = [urd(IMG + o, 4) for o in (0xf10, 0xf14, 0xf18)]
                    rec['pixels'] = _pixels(ov, int(rec['src_cpu'], 16), min(max(sectors, 1) * 512, 0x1000000), hdr, f00, outs)
            if len(ST['starts']) < 60: ST['starts'].append(rec)
            print(f'[m61] start {unit.started} mode {mode} src {src:#x} sectors {sectors} hdr {hdr} model {rec.get("model")} pixels {rec.get("pixels")}', flush=True)
            if not getattr(unit, '_m61', False):
                unit._m61 = True; orig_complete = unit.complete
                def complete():
                    st = orig_complete(); mode_ = ST.get('mode')
                    ov[IMG + 0xf] = ov.get(IMG + 0xf, 0) | (0x48 if mode_ == 2 else 0x40); ov[IMG + 0x403] = ov.get(IMG + 0x403, 0) | 0x80
                    if len(ST['completions']) < 60: ST['completions'].append((k.t, k.mono, mode_, hex(ov.get(IMG + 0xf, 0)), hex((ov.get(IMG + 0x402, 0) << 8) | ov.get(IMG + 0x403, 0))))
                    return st
                unit.complete = complete
        HW.DisplayUnitModel.ON_START[IMG] = on_start
        if callable(ctx.get('host')): ctx['host']('image unit 0x40030000 job completion (M61)', 'RECONSTRUCTED device model (opt-in P3NTAX_M61_IMG=1): a mode-2 job completes with pair C bit 3 after the model reads the SOF of the JPEG stream at +0xf28 and writes height/width into +0x7..+0xa; a mode-1/0 job completes with pair B bit 7 + pair C bit 6 and the code P3NTAX_IMG_CODE in +0x10; status registers emulate write-1-to-clear; no pixels are produced', '')
    if callable(ctx.get('host')): ctx['host']('M61 observers', 'observe-only (job request structs, result-record readers, verification struct / file-info field readers, input-record readers, link completion 0x45)', '')


def phase_m61(ctx, budget=20_000_000):
    res = M60.phase_m60(ctx, budget)
    m = {'label': 'M61: image-unit header/done model and request structs; verification consumers; input-record readers'}
    try:
        m['jobs'] = ST['jobs']; m['starts'] = ST['starts']; m['completions'] = ST['completions']; m['w1c'] = dict(ST['w1c'])
        m['rec'] = ST['rec']; m['rec_readers'] = [(pc, t, off, n) for (pc, t, off), n in ST['rec_reads'].most_common(40)]; m['rec_reads_first'] = ST['rec_reads_first'][:80]
        m['ver'] = ST['ver']; m['fi_readers'] = [(pc, t, off, n) for (pc, t, off), n in ST['fi_reads'].most_common(40)]; m['fi_reads_first'] = ST['fi_reads_first'][:80]; m['fi_writes'] = ST['fi_writes']
        m['out_readers'] = [(pc, t, off, n) for (pc, t, off), n in ST['out_reads'].most_common(40)]; m['out_reads_first'] = ST['out_reads_first'][:80]
        m['dial_readers'] = [(pc, t, off, n) for (pc, t, off), n in ST['dial_reads'].most_common(60)]; m['dial_reads_first'] = ST['dial_reads_first']; m['dial_writes'] = ST['dial_writes']
        dma = ctx.get('dma'); ops = list(getattr(dma, 'ops', []) or [])
        t_dec = next((j['t'] for j in ST['jobs'] if j.get('mode') == 1), None)
        after = [o for o in ops if o.get('src', '0x0') != '0x0' and 0xe000000 <= int(o['src'], 16) < 0xf000000] if ops else []
        m['ops_2d_from_planes'] = after[:12]; m['ops_2d_n'] = len(ops)
        if len(after) >= 3:
            try:
                from PIL import Image
                ov = ctx['h'].cpu.mem.ov
                def plane(o):
                    d = int(o['dst'], 16) | 0xc0000000; w, hh = o['w'], o['h']; dp = o.get('dp') or w
                    return Image.frombytes('L', (w, hh), bytes(ov.get(d + y * dp + x, 0) for y in range(hh) for x in range(w)))
                Y, Cb, Cr = plane(after[0]), plane(after[1]), plane(after[2])
                im = Image.merge('YCbCr', (Y, Cb.resize(Y.size), Cr.resize(Y.size))).convert('RGB')
                out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'm21_traces', f"m61_frame{os.environ.get('P3NTAX_TAG', '_m61')}.png"); im.save(out); m['frame_png'] = out; m['frame_size'] = Y.size
                Y.save(out.replace('frame', 'frameY'))
            except Exception as e: m['frame_error'] = repr(e)[:200]
        m['stalls'] = ST.get('stalls', []); m['cpl45'] = ST['cpl45']; m['h25'] = ST['h25']; m['img_model'] = bool(os.environ.get('P3NTAX_M61_IMG'))
        m['sw_readers'] = [(pc, t, off, n) for (pc, t, off), n in ST['sw_reads'].most_common(80)]; m['sw_reads_first'] = ST['sw_reads_first']; m['fi_copy'] = ST['fi_copy']; m['swrec'] = hex(ST['swrec']) if ST.get('swrec') else None; m['ctrl'] = hex(ST['ctrl']) if ST.get('ctrl') else None; m['ctrl_readers'] = [(pc, t, off, n) for (pc, t, off), n in ST['ctrl_reads'].most_common(120)]; m['ctrl_reads_first'] = ST['ctrl_reads_first']
    except Exception as e: m['report_error'] = repr(e)
    res['m61'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_BLIT_CAP', '20000'), ('P3NTAX_CARD_DIR', '../../test_footage_jpg'), ('P3NTAX_CARD_DMA', '2'), ('P3NTAX_UNIT_POLL', '1')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m61')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m61(ctx, budget=budget)), pre_hook=setup_m61)
    m = s.get('m26', {}).get('m61', {})
    print(json.dumps({kk: v for kk, v in m.items() if kk not in ('dial_reads_first', 'rec_reads_first', 'fi_reads_first', 'out_reads_first', 'sw_reads_first', 'ctrl_reads_first')}, indent=1, default=str)[:30000])


if __name__ == '__main__': main()
