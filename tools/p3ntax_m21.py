#!/usr/bin/env python3
"""p3ntax_m21.py — M21 runner: ORIGINAL firmware tasks under the strict multi-task kernel (p3ntax_rtos.Kernel).

Phases (each host action is listed in summary['host_steps'] with its evidence label):
  1. crt0        EXECUTED  the firmware's BSS clear + .data copy (0x100f2462..0x100f24c8) — no host restore
  2. init hook   EXECUTED  0x100f24e0 (the kernel's initialisation hook: 40 init routines) — called as the kernel start would
  3. boot task   EXECUTED  the static task 0x10481cf8 (kernel config 0x100fdf48) scheduled by the kernel model (pri 1);
                           it creates the firmware's tasks/flags/… and registers the services, then polls MMIO 0x67000024
     park        RECONSTRUCTED  the host SUSPENDs the boot task at the poll (nothing is forced into the register)
  4. activation  RECONSTRUCTED  the host issues sta_tsk for the tasks the boot task created (the firmware's own
                           start calls lie beyond the hardware poll); the task BODIES that then run are original code
  5. UI session  host call (as M14) screen-manager open + create-session; the session task is STARTED by the host
                           (RECONSTRUCTED) and runs SHOW / wait / DISPATCH itself; key records are posted by the host
                           through the firmware's post_event (the input task's job — U-12)
Strict mode throughout: no acknowledgement is synthesised; an unsatisfied wait suspends the task.
Outputs: m21_traces/m21_kernel.json (full event trace + state), m21_traces/m21_summary.json, m21_traces/m21_frame_*.raw/.png
"""
import json, time, hashlib, collections, sys, os
from pathlib import Path
import fr_emu, p3ntax_menu_show as M, p3ntax_lcd as L, p3ntax_rtos as RT, p3ntax_hwmodels as HW

HERE = Path(__file__).resolve().parent
OUT = HERE / 'm21_traces'
BOOT_TASK, INIT_HOOK = 0x10481cf8, 0x100f24e0
POLL_RANGE = (0x104a00c8, 0x104a00da)        # the boot task's hardware poll loop (M20)
M16_INITIAL = HERE / 'lcd_devmenu1_initial.raw'; M16_DOWN = HERE / 'lcd_devmenu1_down.raw'
OSD_BASE = 0xc0980000 + 0x19c800


class DmaIrqModel:
    """RECONSTRUCTED device model (M22): the display DMA unit at 0x40060000.
    STATIC facts (0x1068eee8/0x1068eef6/0x1068ef06/0x1068ef16, ISR 0x1051f594): +0x10 = interrupt ENABLE mask (bits 0x37),
    +0x12 = interrupt STATUS (read; cleared by writing the bits back); the ISR (vector 22) signals status & enable.
    HYPOTHESIS (INFERRED): a transfer programmed through the channel registers +0x100..+0x11c completes after the task
    that programmed it blocks or is preempted; completion asserts the enabled channel bits in STATUS and raises vector 22.
    Nothing else is modelled; reads of +0x12 return the model's status."""
    BASE = 0x40060000; VECTOR = 22
    # M32 (opt-in, P3NTAX_2D_MODEL=1): the channel block +0x100..+0x11c is a 2D engine.  From the driver's job programming routine
    # 0x10526b3c (job descriptor -> register setters 0x106963ea..0x10696656) and the register sequences of the render worker (task 26):
    # +0x100 control: bits 8-10 = operation (7 = fill, 6 = copy), bits 0-7 = the fill index (8bpp palette index; 0x7f = the OSD
    # transparent index of M17), bit 14 = start; +0x102 = mode (0x808 seen); +0x104/+0x108 = colour words (0xff000000; unused here);
    # +0x10c = source pitch, +0x10e = destination pitch, +0x110 = width, +0x112 = height (bytes = pixels, 8bpp), +0x114 = source
    # address, +0x118 = destination address (physical; RAM at +0xc0000000) — address = base + y*pitch + x computed by the driver.
    # HYPOTHESIS: a start performs the fill (index into w x h at dst) or the copy (w x h bytes, both pitches) at once.
    OPS = {7: 'fill', 6: 'copy'}
    def __init__(self, h, model_2d=False):
        self.h = h; self.enable = 0; self.status = 0; self.armed = False; self.programmed = 0; self.fired = 0; self.log = []
        self.model_2d = model_2d; self.regs = {}; self.ops = []; self.bytes_written = 0; self.on_op = None   # on_op(rec): optional observer (M32 snapshots)
        orig_rd = h.cpu.mem.rd; orig_wr = h.cpu.mem.wr; m = self
        def rd(a, sz):
            if a == m.BASE + 0x12: return m.status & ((1 << (8 * sz)) - 1)
            if a == m.BASE + 0x10: return m.enable & ((1 << (8 * sz)) - 1)
            return orig_rd(a, sz)
        def wr(a, sz, v):
            if a == m.BASE + 0x10: m.enable = v & 0xffff; m.log.append(('enable', v, h.cpu.pc))
            elif a == m.BASE + 0x12: m.status &= ~v & 0xffff; m.log.append(('clear', v, h.cpu.pc))
            elif m.BASE + 0x100 <= a < m.BASE + 0x200:
                m.programmed += 1
                if m.enable: m.armed = True
                if m.model_2d:
                    m.regs[a - m.BASE] = v & ((1 << (8 * sz)) - 1)
                    if a == m.BASE + 0x100 and (v & 0x4000): m.perform()
            return orig_wr(a, sz, v)
        h.cpu.mem.rd = rd; h.cpu.mem.wr = wr
    def perform(self):
        """M32 model: execute the programmed 2D operation on the emulated memory (see the class notes; RECONSTRUCTED)"""
        r = self.regs; ctrl = r.get(0x100, 0); op = (ctrl >> 8) & 7; w = r.get(0x110, 0); hgt = r.get(0x112, 0)
        sp = r.get(0x10c, 0); dp = r.get(0x10e, 0) or w; src = r.get(0x114, 0); dst = r.get(0x118, 0)
        mem = self.h.cpu.mem; ov = mem.ov; rom = mem.rom
        def virt(pa): return (pa | 0xc0000000) if pa < 0x40000000 else pa     # M61: physical 0x0xxxxxxx / 0x1xxxxxxx = the CPU's 0xc0 / 0xd0 windows (the decode frame at 0x1013b120 is RAM, not ROM)
        kk = getattr(self.h, '_kernel', None)
        rec = {'t': self.programmed, 'op': self.OPS.get(op, hex(op)), 'ctrl': hex(ctrl), 'w': w, 'h': hgt, 'sp': sp, 'dp': dp, 'src': hex(src), 'dst': hex(dst), 'index': ctrl & 0xff, 'done': False,
               'pc': hex(self.h.cpu.pc), 'task': (kk.current.id if (kk and kk.current) else None), 'kt': (kk.t if kk else None)}     # M62: who programmed the operation
        if w <= 0 or hgt <= 0 or w > 4096 or hgt > 4096 or dst == 0: self.ops.append(rec); return
        d = virt(dst)
        if op == 7:
            fill = ctrl & 0xff
            for y in range(hgt):
                a = d + y * dp; ov.update(dict.fromkeys(range(a, a + w), fill))
            self.bytes_written += w * hgt; rec['done'] = True
        elif op == 6 and src:
            s_ = virt(src)
            for y in range(hgt):
                sa = s_ + y * (sp or w); da = d + y * dp
                if 0x10000000 <= sa < 0x10000000 + len(rom): row = rom[sa - 0x10000000: sa - 0x10000000 + w]; ov.update(zip(range(da, da + w), row))
                else: ov.update({da + i: ov.get(sa + i, 0) for i in range(w)})
            self.bytes_written += w * hgt; rec['done'] = True
        self.ops.append(rec)
        if __import__('os').environ.get('P3NTAX_UNIT_DEBUG') and (w * hgt >= 65536 or not rec['done']): print(f"[2d] op {rec['op']} ctrl={rec['ctrl']} {w}x{hgt} src={rec['src']} dst={rec['dst']} done={rec['done']}", flush=True)
        if self.on_op is not None: self.on_op(rec)
    def complete(self):
        """the modelled completion: assert the enabled bits; the firmware's ISR does the rest"""
        self.status |= self.enable; self.armed = False; self.fired += 1; self.log.append(('complete', self.status, None))
        return self.status


class PCRecorder:
    def __init__(self, h, kernel):
        self.h = h; self.k = kernel; self.per_task = collections.defaultdict(set); self.all = set()
        cpu = h.cpu; orig = cpu.step
        def step(delay=False):
            p = cpu.pc; self.all.add(p)
            if kernel.current: self.per_task[kernel.current.id].add(p)
            return orig(delay)
        cpu.step = step


def frame_diff(px, ref_path, width=720):
    """pixels where the rendered frame differs from a reference frame, with their bounding box (None if no reference)"""
    if not ref_path.exists(): return None
    ref = ref_path.read_bytes(); n = min(len(px), len(ref)); d = [i for i in range(n) if px[i] != ref[i]]
    if not d: return {'pixels': 0, 'bbox': None}
    xs = [i % width for i in d]; ys = [i // width for i in d]
    return {'pixels': len(d), 'bbox': [min(xs), min(ys), max(xs), max(ys)]}

# M47 pass: ONE key table (KEY_TABLE) for every module and test.  code -> (name, GPIO 0x5a0 bit driven low by the key script (None = sub-CPU switch), (record byte, bit) in the
# 17-byte switch image at record+4; a pressed key = the bit cleared).  Names EXECUTED by the menu (M47) and the K-5 manual layout: UP Drive / DOWN Flash / LEFT WB / RIGHT Custom Image.
KEY_TABLE = {0x07: ('MENU', None, (0, 7)), 0x06: ('OK', 0x01, (0, 6)), 0x11: ('UP', 0x10, (3, 0)), 0x12: ('DOWN', 0x08, (3, 1)), 0x13: ('RIGHT', 0x04, (3, 2)), 0x14: ('LEFT', 0x02, (3, 3)),
        0x00: ('S1', None, (0, 0)), 0x01: ('S2', None, (0, 1)), 0x05: ('AF', None, (0, 5)),
        0x0a: ('PLAY', None, (2, 1))}   # M56 (EXECUTED, sweeps _m56k1/_m56f3): the playback button — 'No image' on an empty card; 0x0b opens the Custom Image overlay, 0x16/0x19/0x1b-0x20 wake the status screen, 0x22 parks the display
KEY_BITS = {rb: n for c, (n, g, rb) in KEY_TABLE.items()}
def pressed_keys(image):
    """names of the keys pressed in a switch image (bit cleared)"""
    return [n for (b, i), n in KEY_BITS.items() if image and len(image) > b and image[b] is not None and not (image[b] >> i) & 1]

def run_m21(strict=True, budget_activation=25_000_000, budget_ui=40_000_000, verbose=True, force_irq_status=False, tag='', dma_model=True, reset_hw=True, console=True, alarms=True, park_devinit=True, subcpu=True, experiment=None, pre_hook=None, imgdma=True, m26=True):
    for _k, _v in os.environ.items():                      # M50 guard: a zsh launch with an unquoted "$E" passes several VAR=value pairs as ONE variable — refuse to run
        if _k.startswith('P3NTAX_') and ' P3NTAX_' in _v: raise SystemExit(f'P3NTAX environment quoting error: {_k} = {_v!r} (write the variables literally, see memory zsh-env-quoting-runs)')
    if m26 and experiment is None and pre_hook is None:        # M26: the controller-completion phase and its watch points are part of the standard run
        import p3ntax_m26; pre_hook = p3ntax_m26.setup_m26; experiment = p3ntax_m26.phase_m26
    OUT.mkdir(exist_ok=True); t0 = time.time(); summary = {'strict': strict, 'host_steps': [], 'force_irq_status': force_irq_status, 'dma_model': dma_model, 'reset_hw': reset_hw}
    def say(*a):
        if verbose: print(f"[{time.time()-t0:6.1f}s]", *a, file=sys.stderr)
    def host(label, evidence, detail=''): summary['host_steps'].append({'step': label, 'evidence': evidence, 'detail': detail})

    h = M.Harness(rtos_model=False); h.cpu.stubs.pop(M.DISPLAY_NOTIFY, None)
    if os.environ.get('P3NTAX_RAM_ALIAS'):               # M33: 0x80000000.. = uncached alias of the 0xc0000000.. RAM (opt-in)
        h.cpu.mem.ALIAS_80 = True; host('RAM alias 0x80000000 = 0xc0000000', 'RECONSTRUCTED memory map (hypothesis: uncached window of the same SDRAM; evidence: hardware-written buffers read via 0x81xxxxxx, M33)', 'fr_emu.Mem.ALIAS_80')
    lcd = L.LCD(h); lcd.add_plane(OSD_BASE)              # I/O model (reads 0 except 0xa2 toggle) + pixel attribution
    h.lcd = lcd                                           # M32: early instrumentation may track planes from the start
    host('FR I/O model', 'RECONSTRUCTED', 'reads 0 except the LCD handshake byte 0xa2 toggling (M16); writes logged')
    host('allocator 0x101f55ae', 'RECONSTRUCTED', 'operator-new-like bump allocation (M14)')
    k = RT.Kernel(h, strict=strict); rec = PCRecorder(h, k); k.run_alarms = bool(alarms); h._kernel = k   # M36: for the timestamped display-controller log
    k.idle_class_pri = 22; host('idle-class scheduling', 'RECONSTRUCTED (virtual clock)', 'when only tasks of priority >= 22 are runnable (the firmware\'s lowest-priority pollers, e.g. the UI pump task created by the controller) the kernel runs them for a few quanta and then advances virtual time to the next deadline, as it does when nothing is runnable')
    if pre_hook is not None: pre_hook({'k': k, 'h': h, 'rec': rec, 'say': say})   # M26: early instrumentation (watch points) installed before the boot
    if alarms: host('alarm handlers on the virtual clock', 'EXECUTED (firmware handlers; the clock is the RECONSTRUCTED instruction-driven one)', 'M24: alarms started by the firmware run their handler when their virtual time expires')
    dma = DmaIrqModel(h, model_2d=bool(os.environ.get('P3NTAX_2D_MODEL'))) if dma_model else None
    h.dma = dma
    if dma is not None and getattr(h, 'dma_on_op', None): dma.on_op = h.dma_on_op      # M32: observer installed by the pre-hook
    if dma is not None and dma.model_2d: host('2D engine model (unit 0x40060100)', 'RECONSTRUCTED device model (hypothesis stated in DmaIrqModel: fill/copy executed at the start bit)', 'fill index = control bits 0-7, op = bits 8-10 (7 fill, 6 copy), pitches +0x10c/+0x10e, size +0x110/+0x112, src +0x114, dst +0x118')
    imgd = HW.ImageDmaModel(h) if (dma_model and imgdma) else None
    k.hold_time = (lambda: (dma is not None and dma.armed) or (imgd is not None and imgd.armed))      # M48: no idle time jump while a modelled transfer is armed
    host('idle fast-forward held while a transfer is armed', 'RECONSTRUCTED (M48: a DMA / display-unit completion costs no virtual time; the kernel does not jump to a deadline or a scripted key while one is pending)')
    if imgd is not None and os.environ.get('P3NTAX_UNIT_COPY'): host('transfer unit 0x40090000 copy model', 'RECONSTRUCTED device model (hypothesis in DisplayUnitModel.perform_copy: linear byte copy src +0x10 -> dst +0x14, count +0x0c, at the start bit)', 'M32')
    if imgd: host('display-class transfer units model', 'RECONSTRUCTED device model (p3ntax_hwmodels.DisplayUnitsModel, hypotheses stated)', f'units {sorted(hex(u.base) for u in imgd.units)}: completion = status bit 15 + group status bit (I/O 0x580) + vector 24 after the firmware starts the transfer with its interrupt enabled')
    uart = HW.UartConsoleModel(h) if console else None
    sub = HW.SubCpuModel(h) if subcpu else None
    h.sub = sub                                          # M31: early instrumentation (pre_hook actions) may post sub-CPU messages
    if sub is not None and (os.environ.get('P3NTAX_SUB_REPLY_FRAMES') or os.environ.get('P3NTAX_SUB_ACK_ECHO')): host('sub-CPU immediate reply contents', 'RECONSTRUCTED device model (1-byte acknowledgements echo the command byte and/or scripted reply payloads for given commands)', f"frames={os.environ.get('P3NTAX_SUB_REPLY_FRAMES')} ack_echo={os.environ.get('P3NTAX_SUB_ACK_ECHO')}")
    if sub is not None and os.environ.get('P3NTAX_SUB_REPLY_MSGS'): host('sub-CPU message replies to commands', 'RECONSTRUCTED device model (a command answered later by a sub-CPU message of the fixed length; contents as scripted)', os.environ['P3NTAX_SUB_REPLY_MSGS'])
    if sub is not None and os.environ.get('P3NTAX_SWITCH_PERIOD_MS'):      # M32: periodic switch reports from the sub-CPU model (hypothesis)
        sub.switch_period_ms = int(os.environ['P3NTAX_SWITCH_PERIOD_MS'])
        if os.environ.get('P3NTAX_SWITCH_IMAGE'): sub.switch_image = [int(x, 16) & 0xff for x in os.environ['P3NTAX_SWITCH_IMAGE'].split(',')]
        host('sub-CPU periodic switch report', 'RECONSTRUCTED device model (hypothesis: the sub-CPU reports its switch image periodically; bytes = all switches open unless P3NTAX_SWITCH_IMAGE)', f'message 0x41 every {sub.switch_period_ms} ms of the virtual clock after the power-up reports')
        if os.environ.get('P3NTAX_KEY_SCRIPT'):                # M34: "t:code[+code];t:idle;..." — key codes of the switch table 0x1077bf18 (byte/mask), pressed = bit clear; M38: codes 0x06/0x11..0x14 drive GPIO 0x5a0 pins; M46: "Nms:code" = camera milliseconds after the 32 M power-on point on Kernel.mono (with P3NTAX_EDGE_REPORTS=1 for immediate edge reports)
            KEYS = {c: (int.from_bytes(h.cpu.mem.rom[0x77bf18 + 8 * c:0x77bf1c + 8 * c], 'big'), h.cpu.mem.rom[0x77bf1c + 8 * c]) for c in range(0x2c)}
            GPIO_KEYS = {c: g for c, (n, g, rb) in KEY_TABLE.items() if g is not None}   # M38 (EXECUTED, runs _m38g06..g14): GPIO 0x5a0 bit 0 -> record byte 0 bit 6 (key 0x06), bit 1 -> byte 3 bit 3 (0x14), bit 2 -> byte 3 bit 2 (0x13), bit 3 -> byte 3 bit 1 (0x12), bit 4 -> byte 3 bit 0 (0x11); the input task's builder overwrites the sub-CPU image bits for these keys (a pressed sub-CPU byte 3 reached the record as 0xff)
            script = []; gscript = []
            for part in os.environ['P3NTAX_KEY_SCRIPT'].split(';'):
                t_, keys = part.split(':'); img = [0xff] * 11; gmask = 0
                if t_.strip().endswith('ms'): t_ = ('ms', int(t_.strip()[:-2], 0))   # M45: virtual milliseconds since the kernel start (camera time), not executed instructions
                if keys.strip() != 'idle':
                    for kc in keys.split('+'):
                        if int(kc, 0) in GPIO_KEYS: gmask |= GPIO_KEYS[int(kc, 0)]; continue
                        if int(kc, 0) not in KEYS: raise SystemExit(f'P3NTAX_KEY_SCRIPT: key {kc} is not a sub-CPU switch (codes >= 0x2c are GPIO lever pins, M27)')
                        by, mask = KEYS[int(kc, 0)]
                        if by < 11: img[by] &= ~mask & 0xff
                tv = t_ if isinstance(t_, tuple) else int(t_, 0)
                script.append((tv, img)); gscript.append((tv, gmask))
            sub.switch_script = script
            k.now0 = None; MS_ANCHOR_T = int(os.environ.get('P3NTAX_MS_ANCHOR_T', '32000000'), 0)   # M46: 'ms' entries count on the kernel's monotonic camera clock (k.mono) from the instruction count MS_ANCHOR_T (the power-on completion point)
            def _anchor(kern):
                if kern.now0 is None and kern.t >= MS_ANCHOR_T: kern.now0 = kern.mono
                return kern.now0
            def _due(tv, kern):                            # a script time is due — instructions (int) or ('ms', v) camera milliseconds after the anchor
                if isinstance(tv, tuple):
                    n0 = _anchor(kern); return n0 is not None and kern.mono >= n0 + tv[1]
                return kern.t >= tv
            k.script_due = _due
            def _idle_limit(script=script):                # the kernel's idle fast-forward stops at the next 'ms' key (camera ms); instruction-timed keys keep the old behaviour
                n0 = _anchor(k)
                if n0 is None: return None
                ts = [n0 + tv[1] for tv, _img in script if isinstance(tv, tuple) and n0 + tv[1] > k.mono]
                return min(ts) if ts else None
            k.idle_limit = _idle_limit
            host('idle fast-forward bounded by the key script', 'RECONSTRUCTED (the kernel idle jump to the earliest alarm deadline never passes the next scripted key; M45: a 3-minute screen timeout expired 2 500 instructions after a present)', '')
            if any(mk for _t, mk in gscript):
                h._gpio_script = gscript; host('scripted main-CPU key pins', 'RECONSTRUCTED (GPIO 0x5a0 bits read low from instruction count t on; the input task merges them into the record)', str([(t_, hex(mk)) for t_, mk in gscript]))
            host('scripted key presses', 'RECONSTRUCTED (switch images with the key bits cleared; delivered by the periodic report model)', str([(t_, [hex(b) for b in img]) for t_, img in script]))
        if os.environ.get('P3NTAX_DIAL_SCRIPT'):             # M55: "Nms:9=0xfe,10=0xff;..." — switch-image bytes carried by the periodic/edge report model from camera time N on (e-dial counters = bytes 9/10, codes 0x2a/0x2b)
            dscript = []
            for part in os.environ['P3NTAX_DIAL_SCRIPT'].split(';'):
                t_, kv = part.split(':'); tv = ('ms', int(t_.strip()[:-2], 0)) if t_.strip().endswith('ms') else int(t_, 0)
                dscript.append((tv, {int(a, 0): int(b, 0) & 0xff for a, b in (x.split('=') for x in kv.split(',') if '=' in x)}))
            sub.dial_script = dscript
            if not hasattr(k, 'script_due'):
                k.now0 = None; MS_ANCHOR_T = int(os.environ.get('P3NTAX_MS_ANCHOR_T', '32000000'), 0)
                def _due2(tv, kern):
                    if isinstance(tv, tuple):
                        if kern.now0 is None and kern.t >= MS_ANCHOR_T: kern.now0 = kern.mono
                        return kern.now0 is not None and kern.mono >= kern.now0 + tv[1]
                    return kern.t >= tv
                k.script_due = _due2
            prev_lim = getattr(k, 'idle_limit', None)          # the idle fast-forward must stop at each dial time too (M31/M45 lesson: otherwise the kernel jumps to the next key)
            def _dial_limit(dscript=dscript, prev_lim=prev_lim):
                v = prev_lim() if prev_lim is not None else None; n0 = getattr(k, 'now0', None); cands = [v] if v is not None else []
                if n0 is not None: cands += [n0 + tv[1] for tv, _ov in dscript if isinstance(tv, tuple) and n0 + tv[1] > k.mono]
                return min(cands) if cands else None
            k.idle_limit = _dial_limit
            host('scripted e-dial bytes', 'RECONSTRUCTED (switch-image bytes 9/10 set in every report the sub-CPU model posts from the given camera time; the idle fast-forward stops at each dial time)', os.environ['P3NTAX_DIAL_SCRIPT'])
        if os.environ.get('P3NTAX_SWITCH_STOP_T'):                # M35: stop the periodic reports at this t (scripted presses are then reported once, on change)
            sub.switch_stop_t = int(os.environ['P3NTAX_SWITCH_STOP_T']); host('sub-CPU periodic reports stop', 'RECONSTRUCTED', f'no periodic switch image after t={sub.switch_stop_t}; scripted key changes reported once')
    if sub: host('sub-CPU link model (serial unit 0x80, GPIO 0x5a7)', 'RECONSTRUCTED device model (p3ntax_hwmodels.SubCpuModel, hypotheses stated)', 'alive pulse on bit 0; transfer complete = status 0x82 bit 2 + vector 13; ACK bit 2 follows REQUEST bit 6; reply frames [cmd][data][byte-sum]: idle 0xee unless a message is queued')
    if uart: host('debug console UART model (I/O 0x60)', 'RECONSTRUCTED device model (p3ntax_hwmodels.UartConsoleModel)', 'status 0x6c bit 10 = transmitter ready; data 0x64 captured as console text')
    if dma: host('DMA interrupt model 0x40060000', 'RECONSTRUCTED device model (hypothesis stated in DmaIrqModel)', 'enable +0x10, status +0x12, completion -> vector 22')
    owr0 = h.cpu.mem.wr
    h.lcd_ctrl_log = []                                       # M36: timestamped display-controller register writes (t, task, addr, size, value, pc)
    def wr_plane(a, sz, v):                                   # register the OSD surface for pixel attribution when the firmware programs it
        if a == 0x400408c8 and v and (v + 0xc0000000) not in lcd.planes: lcd.add_plane(v + 0xc0000000)
        if 0x40040000 <= a < 0x40051000 and not (0x40040400 <= a < 0x40040800 or 0x40040c00 <= a < 0x40041000 or 0x40050400 <= a < 0x40050800) and len(h.lcd_ctrl_log) < 20000:   # M36: LUT banks excluded
            kk = getattr(h, '_kernel', None); h.lcd_ctrl_log.append((kk.t if kk else -1, (kk.current.id if (kk and kk.current) else None), a, sz, v, h.cpu.pc))
        if a == 0x400400c8 and sz == 4 and getattr(h, 'on_flip', None) is not None:       # M47: plane A base write = the page flip (the firmware alternates a buffer pair after every redraw)
            kk = getattr(h, '_kernel', None)
            try: h.on_flip(kk.t if kk else -1, v)
            except Exception as e: print('[on_flip]', repr(e)[:120], flush=True)
        if a == 0x40040028 and sz == 4 and getattr(h, 'on_apply', None) is not None:      # M36: block A apply register — bit 31 presents the programmed bases (page flip)
            kk = getattr(h, '_kernel', None); base = owr0.__self__.rd(0x400400c8, 4) if hasattr(owr0, '__self__') else h.cpu.mem.rd(0x400400c8, 4)
            try: h.on_apply(kk.t if kk else -1, v, base, h.cpu.mem.rd(0x40040018, 4))
            except Exception as e: print('[on_apply]', repr(e)[:120], flush=True)
        return owr0(a, sz, v)
    h.cpu.mem.wr = wr_plane
    def drive(stop, budget, log):
        """run the kernel; whenever the DMA model has an armed transfer and no task is running, complete it (model) and let
        the firmware's ISR run; returns the last run result"""
        r = None; t0 = k.t
        cumulative = bool(sub is not None and getattr(sub, 'switch_period_ms', 0))   # M32: with periodic sub-CPU reports every injection would restart the budget; count it once
        acts = getattr(h, 'boundary_actions', None) or []
        jumps = []      # M35: host actions run between kernel slices when their predicate holds (recorded as host steps by the caller)
        for rnd in range(2000):   # M35: was 200 (periodic reports + DMA stops exhausted the rounds before the budget)
            left = budget - (k.t - t0) if cumulative else budget
            if left <= 0: r = 'budget'; break
            r = k.run(left, stop_when=(lambda kern: (dma is not None and dma.armed) or (imgd is not None and imgd.armed) or (sub is not None and (sub.periodic(kern) or sub.irq_pending)) or any((not a['done']) and a['pred'](kern) for a in acts) or stop(kern)))
            due = [a for a in acts if not a['done'] and a['pred'](k)]
            if due and not stop(k):
                for a in due: a['done'] = True; a['action'](k, h)
                continue
            if sub is not None and sub.irq_pending and not stop(k):
                for v in sub.take_irq():
                    st_i, hobj, n_i = k.inject_irq(v, reason=f'sub-CPU model: {"serial transfer complete (status bit 2)" if v == HW.SubCpuModel.VECTOR else "ACK line attention"} after the request line rose')
                    log.append({'subcpu_vector': v, 'isr': st_i, 'isr_insns': n_i})
                continue
            if dma is not None and dma.armed and not stop(k):
                status = dma.complete(); n0 = len(k.trace); s0 = len(k.sync_log)
                st_i, hobj, n_i = k.inject_irq(DmaIrqModel.VECTOR, reason=f'DMA model: channel completion (status 0x{status:x}) after the firmware programmed the channel with interrupts enabled')
                log.append({'status': status, 'isr': st_i, 'isr_insns': n_i, 'woken': [(x['tid'], (x.get('was') or {}).get('fid')) for x in k.sync_log[s0:] if x['ev'] == 'wake']})
                continue
            if r == 'idle' and sub is not None and not stop(k):                 # M35: everything blocked without a deadline, but a scripted key lies ahead: jump the clock to it
                nxt = [t0 for t0, _img in getattr(sub, 'switch_script', ()) if not isinstance(t0, tuple) and t0 > k.t]
                n0 = getattr(k, 'now0', None)
                nms = [n0 + tv[1] for tv, _img in getattr(sub, 'switch_script', ()) if isinstance(tv, tuple) and n0 is not None and n0 + tv[1] > k.mono]   # M46: 'ms' keys: jump the camera clock (mono), not the instruction count
                if nms and not nxt and not (imgd is not None and imgd.armed) and not (dma is not None and dma.armed):   # M46: no camera-time jump while a modelled transfer is still armed (its completion comes first; a key must not land inside a present)
                    sub.periodic(k)                                   # M46: a scripted edge that is due now is posted first; the jump to the next one waits until it was announced
                    if sub.irq_pending: continue
                    d = min(nms) - k.mono; k.time_base += d; k.now += d; k.idle_ms += d
                    k.ev('time', now=k.now, mono=k.mono, note='virtual time advanced to the next scripted key in camera time (idle kernel; RECONSTRUCTED)')
                    if not jumps: host('idle clock jump (ms keys)', 'RECONSTRUCTED', 'kernel idle (no earlier deadline); virtual time advanced to the next scripted key given in milliseconds')
                    jumps.append(0); continue
                if getattr(sub, 'switch_period_ms', 0) and sub._next_report is not None and not (sub.switch_stop_t and k.t >= sub.switch_stop_t):
                    nxt.append(k.t + max(1, (sub._next_report - k.now)) * k.INSNS_PER_TICK)      # M36: the next periodic switch report (ms -> instructions)
                if nxt:
                    dt = min(nxt) - k.t; k.t += dt; k.now = k.time_base + k.t // k.INSNS_PER_TICK     # now follows t (kernel _tick)
                    k.ev('time', now=k.now, note=f'virtual time advanced {dt} instructions to the next scripted key / periodic switch report (idle kernel; RECONSTRUCTED)')
                    if not jumps: host('idle clock jump', 'RECONSTRUCTED', 'kernel idle (no deadline); t/now advanced to the next scripted key or periodic switch report')
                    jumps.append(dt); continue
            if imgd is not None and imgd.armed and not stop(k):                 # M26: the second display-class DMA unit (image transfer)
                status = imgd.complete(); s0 = len(k.sync_log)
                st_i, hobj, n_i = k.inject_irq(HW.ImageDmaModel.VECTOR, reason=f'display-unit model: unit 0x{imgd.last.base:08x} transfer complete (status 0x{status:x}, group status bit {imgd.last.group_bit}) after the firmware started it with its interrupt enabled')
                log.append({'imgdma_status': status, 'isr': st_i, 'isr_insns': n_i, 'woken': [(x['tid'], (x.get('was') or {}).get('fid')) for x in k.sync_log[s0:] if x['ev'] == 'wake']})
                continue
            break
        return r
    forcing = {'on': False}
    if force_irq_status:
        # SEPARATE EXPERIMENT (RECONSTRUCTED hardware state): while an injected interrupt handler runs, the DMA/LCD interrupt
        # status registers it polls (0x40000000..0x4000ffff, 0x40060010/12, I/O 0x580..0x59f) read as all-ones ("every request pending")
        orig_rd = h.cpu.mem.rd
        def rd_forced(a, sz):
            if forcing['on'] and (0x40000000 <= a < 0x40010000 or 0x580 <= a < 0x5a0 or a in (0x40060010, 0x40060012)): return (1 << (8 * sz)) - 1
            return orig_rd(a, sz)
        h.cpu.mem.rd = rd_forced
        host('forced interrupt status', 'RECONSTRUCTED (experiment only)', 'DMA/LCD interrupt status registers read all-ones during injected handlers')
    irq_regs = []; cpu0 = h.cpu; orig_step = cpu0.step
    def step_probe(delay=False):
        if cpu0.pc == 0x101f46f6: irq_regs.append({'vector': cpu0.r[5], 'handler_obj': cpu0.r[6], 'caller': cpu0.rp, 'task': k.current.id if k.current else None})
        return orig_step(delay)
    cpu0.step = step_probe

    # 0. M23: the firmware's reset-time hardware init (reset handler 0x100f04ae calls 0x100f0000, 0x100f00c4, 0x100f0ca4 before crt0)
    #    with the labelled handshake models of p3ntax_hwmodels.ResetHwModel (I/O blocks +0xe, GPIO 0x5a8, memory-controller echo, timer status)
    cpu = h.cpu; hw = None; reset = {}
    if reset_hw:
        hw = HW.ResetHwModel(h)
        if getattr(h, '_gpio_script', None): hw.gpio_script = h._gpio_script      # M38: scripted GPIO 0x5a0 key pins (parsed with P3NTAX_KEY_SCRIPT above)
        host('reset-path hardware models', 'RECONSTRUCTED device models (p3ntax_hwmodels.ResetHwModel, hypotheses stated)', 'I/O command blocks +0xe bit 2, GPIO 0x5a8 bit 0, units 0x40070000/0x400e0000 status echo, timer 0x67000024 bit 17 = control +0x2c bit 0')
        for fn in (0x100f0000, 0x100f00c4, 0x100f0ca4):
            st_r, n_r, _ = h.call(fn, max_insns=5_000_000); reset[hex(fn)] = {'status': st_r, 'insns': n_r}
        reset['timer_control'] = h.rd(0x6700002c, 2); reset['timer_bit17_test'] = h.call(0x100f222e, max_insns=100)[2]; reset['models_answered'] = hw.summary()
        say("reset init:", reset)
    summary['reset_init'] = reset
    # 1. crt0 (EXECUTED)
    cpu.r[15] = M.STACK; cpu.icount = 0
    st = cpu.run(0x100f2462, max_insns=6_000_000, breakpoints={0x100f24c8})
    rom = cpu.mem.rom; img = rom[0x1000ac08 - 0x10000000:0x1000fb60 - 0x10000000]
    crt0_ok = st == 'bp@0x100f24c8' and bytes(h.rd(0xc0004590 + i, 1) for i in range(len(img))) == img
    say("crt0", st, "data copy ok" if crt0_ok else "DATA COPY MISMATCH")
    # 2. init hook (EXECUTED, kernel-start context: no current task)
    st_hook, n_hook, _ = h.call(INIT_HOOK, max_insns=20_000_000); say("init hook", st_hook, n_hook)
    host('init hook call', 'EXECUTED (hook named by kernel config 0x100fdf1c; the kernel start that calls it is kernel code not emulated)', f'status {st_hook}')
    if getattr(h, 'pre_boot', None) is not None: h.pre_boot(h, host)      # M39: a host step between the init routines and the boot task (e.g. the virtual card registered as media service 0xb0)
    # 3. boot task under the kernel
    bt = k.create_task(BOOT_TASK, None, 1, 0x6a014720, 0x1000, origin='kernel config 0x100fdf48 (static task)', name='boot_task')
    k.start_task(bt.id, origin='kernel start (static task activation: TA_ACT attribute UNKNOWN -> started by the model)')
    host('boot task start', 'RECONSTRUCTED (static task; whether the kernel auto-activates it is UNKNOWN)', 'entry 0x10481cf8 pri 1 stack 0x6a014720')
    sta_calls = []; orig_step2 = cpu.step
    def step_sta(delay=False):
        if cpu.pc == 0x101f5844: sta_calls.append({'task_obj': cpu.r[4], 'rp': cpu.rp, 'by_task': k.current.id if k.current else None, 'kernel_id': h.rd(cpu.r[4]) if cpu.r[4] else None})
        return orig_step2(delay)
    cpu.step = step_sta
    def at_poll(kern):
        t = kern.tasks[bt.id]
        return t.state == 'READY' and t.ctx and POLL_RANGE[0] <= t.ctx['pc'] <= POLL_RANGE[1]
    dly_loop = {'n': 0, 'pcs': collections.Counter()}
    def boot_stopped(kern):
        t = kern.tasks[bt.id]      # stop at the poll, at a wait without timeout (nobody else runnable), at exit/fault, or in a dly_tsk polling loop
        if t.state == 'WAITING' and t.wait and t.wait.get('kind') == 'dly_tsk':
            dly_loop['n'] += 1; dly_loop['pcs'][t.ctx['rp'] if t.ctx else 0] += 1
            if dly_loop['n'] >= 400 and all(x.state != 'READY' for x in kern.tasks.values()): return True
        return at_poll(kern) or t.state in ('TERMINATED', 'FAULT') or (t.state == 'WAITING' and t.deadline is None and all(x.state != 'READY' for x in kern.tasks.values()))
    r = k.run(60_000_000, stop_when=boot_stopped); say("boot task run:", r, "state", bt.state, "insns", bt.insns, "sta_tsk calls", len(sta_calls))
    services = sorted(h.rd(L.REG + 12 * i + 4) for i in range(256) if h.rd(L.REG + 12 * i, 1))
    fw_tasks = [t for t in k.tasks.values() if t.origin == 'firmware acre_tsk']
    if at_poll(k): stop_reason = 'hw-poll 0x104a00c8 (MMIO 0x67000024 bit 0x20000)'
    elif bt.state == 'WAITING' and dly_loop['n'] >= 400: stop_reason = f"boot task polling with dly_tsk (return sites {[hex(a) for a, c in dly_loop['pcs'].most_common(3)]})"
    elif bt.state == 'WAITING': stop_reason = f"boot task blocked: {bt.wait}"
    else: stop_reason = f"{r}: boot task {bt.state}"
    if at_poll(k) or (bt.state == 'WAITING' and dly_loop['n'] >= 400):
        k.suspend_task(bt.id, origin='host: boot task parked (RECONSTRUCTED): ' + stop_reason)
        host('park boot task', 'RECONSTRUCTED', stop_reason)
    summary['boot'] = {'crt0_ok': crt0_ok, 'init_hook': st_hook, 'boot_task_state': bt.state, 'boot_task_insns': bt.insns, 'stop_reason': stop_reason,
                       'firmware_tasks': len(fw_tasks), 'services': len(services), 'flags': len(k.flags), 'sems': len(k.sems), 'mtxs': len(k.mtxs), 'mbxs': len(k.mbxs),
                       'pools': len(k.pools), 'alarms': len(k.alms), 'cyclics': len(k.cycs), 'kernel_events': dict(k.stats),
                       'firmware_sta_tsk_calls': sta_calls[:80], 'tasks_started_by_firmware': sum(1 for t in fw_tasks if t.state != 'DORMANT'), 'boot_task_wait': bt.wait}
    say("boot:", {kk: v for kk, v in summary['boot'].items() if kk != 'kernel_events'})

    # 4. activation of the firmware's tasks (RECONSTRUCTED)
    n_act = len(k.trace)
    if park_devinit:
        # M24: the device-init task (class slot1 0x1052a104, pri 6) waits on serial unit 0x90 status (hardware) and, with no sub-CPU present,
        # its immediate alarm stop on the shared timer helper would cancel the CPUCOM task's pending link timeout: parked before activation
        for t in fw_tasks:
            vt_ = h.rd(t.exinf + 0x10)
            if 0x10000000 <= vt_ < 0x10b00000 and h.rd(vt_ + 0x14) == 0x1052a104 and t.state != 'DORMANT':
                k.suspend_task(t.id, origin='host: device-init task parked before activation (RECONSTRUCTED): serial unit 0x90 wait is hardware; its alarm stop would cancel the CPUCOM link timeout')
                host('park device-init task', 'RECONSTRUCTED', f'task {t.id} (slot1 0x1052a104): spins on serial unit 0x90 status; its sta_alm/stp_alm on the shared timer helper would cancel the CPUCOM task link timeout (no sub-CPU)')
    dormant = [t for t in fw_tasks if t.state == 'DORMANT']
    for t in dormant: k.start_task(t.id, stacd=t.exinf, origin='host sta_tsk (RECONSTRUCTED: not started by the firmware within the executed boot)')
    if dormant: host('start firmware tasks', 'RECONSTRUCTED', f'{len(dormant)} of {len(fw_tasks)} tasks created by the boot task were still dormant and are started by the host; {len(fw_tasks)-len(dormant)} were started by firmware sta_tsk')
    else: host('firmware task start', 'EXECUTED', f'all {len(fw_tasks)} tasks were started by the firmware boot task (sta_tsk)')
    act_dma = []
    n_go0 = len(k.trace); r = drive(lambda kern: False, budget_activation, act_dma); say("activation run:", r, "dma completions", len(act_dma))
    def firmware_go():
        return [(x.get('task'), x.get('fid')) for x in k.trace[n_go0:] if x['ev'] == 'set_flg' and x.get('ptn') == 2 and x.get('task') is not None]
    fw_go = firmware_go(); summary['firmware_go_signals'] = fw_go; say("firmware go signals:", len(fw_go), "controller go path 0x101f41ce executed by:", [tid for tid, p_ in rec.per_task.items() if 0x101f41ce in p_])
    # The firmware's Task::run (0x101f3802, slot 8 of every task object) signals bit 0 of the task's private flag and then
    # WAITS for bit 1 ("go"), which in the camera is set by the controller's command path 0x105e4ed0 -> 0x101f41ce(task, 1)
    # (STATIC).  That controller path is not executed here: the host sets the single "go" bit (RECONSTRUCTED, recorded as
    # the producer); everything the task then does (prepare slot, acknowledgement bit 2, main body) is original code.
    go = 0
    for rnd in range(3):
        waiting_go = [t for t in fw_tasks if t.state == 'WAITING' and t.wait and t.wait['kind'] == 'twai_flg' and t.wait['ptn'] == 2 and t.wait['tmout'] == -1]
        if os.environ.get('P3NTAX_NO_GO'):                       # M30: leave the go bit to the firmware controller (0x105e4ed0 -> 0x101f41ce)
            host('task go signals', 'EXECUTED only (P3NTAX_NO_GO: no host go signal)', f'{len(waiting_go)} tasks still waiting for bit 1 of their private flag: {[t.id for t in waiting_go]}'); break
        if not waiting_go: break
        for t in waiting_go: k.host_set_flg(t.wait['fid'], 0x2, origin='host go signal (RECONSTRUCTED: the controller had not issued it within the activation budget)'); go += 1
        r = drive(lambda kern: False, budget_activation, act_dma); say(f"go round {rnd}: {len(waiting_go)} tasks signalled; run {r}")
    if not os.environ.get('P3NTAX_NO_GO'): host('task go signals', 'RECONSTRUCTED', f'{go} tasks given bit 1 of their private flag (the firmware controller path 0x105e4ed0 -> 0x101f41ce is STATIC only)')
    for t in fw_tasks:                                       # name the firmware tasks by the body their object's vtable names (slot 12 via Task::run)
        try:
            vt = h.rd(t.exinf + 0x10); t.obj_vtable = vt
            run_fn = h.rd(vt + 0x14) if 0x10000000 <= vt < 0x10b00000 else None       # what the trampoline 0x101f5944 calls (slot 1)
            if run_fn == 0x101f3802:                                                      # generic Task::run -> long body = slot 12 of the primary vtable
                pvt = h.rd(t.exinf); body = h.rd(pvt + 0x6c) if 0x10000000 <= pvt < 0x10b00000 else None
            else: body = run_fn                                                           # class with its own run loop (e.g. the input task 0x104b7c8c)
            t.body = body; t.run_fn = run_fn; t.name = f"tsk{t.id}@body_0x{body:08x}" if body else t.name
        except Exception: t.body = None; t.obj_vtable = None
    # tasks that consumed a large share of the budget without ever blocking are pollers/spinners: park them (recorded);
    # READY tasks that merely starved behind them are NOT spinners — they get the CPU once the spinners are parked
    spinners = []
    for rnd in range(3):
        new_sp = [t for t in fw_tasks if t.state in ('READY', 'RUNNING') and t.insns - getattr(t, 'insns_at_block', 0) >= 3_000_000 and t.id not in [x.id for x in spinners]]   # M46: 3 M instructions SINCE THE LAST BLOCK (a drawing task that blocked 400 k instructions ago is busy, not spinning)
        for t in new_sp: k.suspend_task(t.id, origin='host: polling task (>=3M instructions without blocking) parked (RECONSTRUCTED)')
        spinners += new_sp
        if not new_sp: break
        r = drive(lambda kern: False, budget_activation // 2, act_dma); say(f"after parking {len(new_sp)}: run {r}")
    states = collections.Counter(t.state for t in fw_tasks)
    waits = collections.Counter((t.wait or {}).get('kind') for t in fw_tasks if t.state == 'WAITING')
    faults = {t.id: t.fault for t in fw_tasks if t.state == 'FAULT'}
    fw_go = firmware_go(); summary['firmware_go_signals'] = fw_go
    summary['controller'] = {'go_signals_by_firmware': fw_go, 'go_path_executed_by': [tid for tid, p_ in rec.per_task.items() if 0x101f41ce in p_],
                             'transition_dispatcher_executed_by': [tid for tid, p_ in rec.per_task.items() if 0x105e4e0c in p_],
                             'screen_manager_open_by': [tid for tid, p_ in rec.per_task.items() if 0x1060c428 in p_], 'create_session_by': [tid for tid, p_ in rec.per_task.items() if 0x1060c45a in p_],
                             'cpucom_notify_ids': 'see console', 'alarms_fired': k.stats.get('alarm', 0), 'dma_completions_during_activation': len(act_dma),
                             'startup_command_executed_by': [tid for tid, p_ in rec.per_task.items() if 0x105e5bb2 in p_], 'board_test_handover_by': [tid for tid, p_ in rec.per_task.items() if 0x105d2560 in p_],
                             'controller_task': next((t.id for t in fw_tasks if getattr(t, 'body', None) == 0x105e58d2), None),
                             'controller_wait': next((t.wait for t in fw_tasks if getattr(t, 'body', None) == 0x105e58d2), None),
                             'controller_lock_waiters': [t.id for t in fw_tasks if t.state == 'WAITING' and (t.wait or {}).get('kind') == 'twai_sem' and (t.wait or {}).get('sid') == 50]}
    say('controller:', summary['controller'])
    summary['activation'] = {'label': 'RECONSTRUCTED', 'started': len(fw_tasks), 'go_signals': go, 'run_result': r, 'states': dict(states), 'waits': dict(waits), 'faults': faults,
                             'task_table': [{'id': t.id, 'body': getattr(t, 'body', None), 'vtable': getattr(t, 'obj_vtable', None), 'pri': t.pri, 'state': t.state, 'wait': t.wait, 'insns': t.insns} for t in fw_tasks],
                             'spinners_parked': [t.id for t in spinners], 'running': sum(1 for t in fw_tasks if t.state in ('READY', 'RUNNING')),
                             'tasks_executed': sum(1 for t in fw_tasks if t.insns > 0), 'insns': sum(t.insns for t in fw_tasks),
                             'mbx_waiters': {str(t.wait['bid']): t.id for t in fw_tasks if t.state == 'WAITING' and t.wait and t.wait['kind'] == 'trcv_mbx'}}
    say("activation:", {kk: v for kk, v in summary['activation'].items() if kk not in ('faults', 'mbx_waiters')})

    # 5. UI session task
    sess_fw = h.rd(M.MGR + 4)
    if sess_fw and 0xc0000000 <= sess_fw < 0xe0000000:
        sess = sess_fw; host('screen session', 'EXECUTED', f'created by firmware tasks during boot/activation: session 0x{sess:08x} (screen manager slot1 ran in a firmware task)')
    elif os.environ.get('P3NTAX_NO_SESSION'):                   # M30: no host UI step at all — the firmware's own UI start (or its absence) is observed
        sess = None; host('no host UI session', 'EXECUTED only (P3NTAX_NO_SESSION)', 'screen manager open / create session / session mode / session task start / go signal are left to the firmware controller')
    else:
        sess_info = M.stage_create_session(h); sess = sess_info['session']
        host('screen manager open + create session', 'host call of the firmware routines 0x1060c428 / 0x1060c45a (as M14); the command that does this in the camera is not executed',
             f'session 0x{sess:08x}')
    stask = next((t for t in k.tasks.values() if t.origin == 'firmware acre_tsk' and t.exinf == sess + 0x1c), None) if sess else None
    mode = h.rd(sess + 8) if sess else None; fw_session = bool(sess_fw and 0xc0000000 <= sess_fw < 0xe0000000)
    if sess is None: pass
    elif mode != M.MODE_DEV and not fw_session:
        h.wr(sess + 8, 4, M.MODE_DEV); host('session mode', 'RECONSTRUCTED', f'session+8 was {mode}; set to 3 (Development menu) — in the camera a command sets it')
    elif fw_session: host('session mode', 'EXECUTED', f'session+8 = {mode} as set by the firmware (left untouched)')
    show_ran = False; ui = {'session': sess, 'session_task': stask.id if stask else None, 'session_mode_was': mode, 'session_by_firmware': fw_session}
    if stask is None:
        ui['boundary'] = 'no host session (P3NTAX_NO_SESSION)' if sess is None else 'session task object not found among created tasks'
    else:
        stask.name = 'screen_session_task'
        if stask.state == 'DORMANT':
            k.start_task(stask.id, stacd=stask.exinf, origin='host sta_tsk (RECONSTRUCTED: the firmware start call for the session task was not executed)')
            host('start session task', 'RECONSTRUCTED', 'body 0x1060c14a via trampoline; it runs SHOW(mode) then waits on its flag')
        else: host('session task start', 'EXECUTED', f'started by firmware (state {stask.state})')
        def session_waiting(kern):
            return stask.state == 'WAITING' and stask.wait and stask.wait['kind'] == 'twai_flg' and h.rd(sess + 0xa9, 1) == 1
        n0 = len(k.trace); s0u = len(k.sync_log); r = k.run(budget_ui, stop_when=lambda kern: stask.state == 'WAITING' and stask.wait and stask.wait['ptn'] == 2)
        if stask.state == 'WAITING' and stask.wait and stask.wait['ptn'] == 2:
            k.host_set_flg(stask.wait['fid'], 0x2, origin='host go signal for the session task (RECONSTRUCTED)'); host('session task go signal', 'RECONSTRUCTED', 'bit 1 of the session task flag')
        dma_log = []; r = drive(session_waiting, budget_ui, dma_log); say("session run:", r, stask.state, stask.wait, "dma completions", len(dma_log))
        show_ran = 0x1060c212 in rec.per_task.get(stask.id, set())
        wakes_s = [x for x in k.sync_log[s0u:] if x['ev'] == 'wake' and x['tid'] == stask.id]
        sess_flags = set(x['wait']['fid'] for x in k.sync_log[s0u:] if x['ev'] == 'block' and x['tid'] == stask.id and x['wait'].get('kind') == 'twai_flg') | \
                     set(x['fid'] for x in k.trace[n0:] if x['ev'] == 'twai_flg' and x.get('task') == stask.id)
        acks = [w for w in wakes_s if w['producer'].get('kind') == 'firmware' and w['producer'].get('task') not in (None, stask.id)] + \
               [{'producer': {'kind': 'firmware', 'task': x['task'], 'pc': x['pc']}, 'was': {'fid': x['fid'], 'set_flg': True}} for x in k.trace[n0:]
                if x['ev'] == 'set_flg' and x.get('fid') in sess_flags and x.get('task') not in (None, stask.id)]
        ui.update({'run_result': r, 'session_task_state': stask.state, 'session_wait': stask.wait, 'opened_flag': h.rd(sess + 0xa9, 1), 'active_screen': h.rd(sess + 0x50),
                   'show_ran_in_task': show_ran, 'session_task_blocked_on_flag': bool(stask.state == 'WAITING' and stask.wait and stask.wait['kind'] == 'twai_flg'),
                   'session_wakes': len(wakes_s), 'acks_by_firmware': len(acks), 'ack_producer_task': acks[0]['producer']['task'] if acks else None,
                   'ack_producers': sorted(set((w['producer']['task'], w['producer']['pc']) for w in acks)),
                   'tasks_run_during_show': sorted(tid for tid in rec.per_task if any(x['ev'] == 'dispatch' and x['tid'] == tid for x in k.trace[n0:])),
                   'dma_completions': len(dma_log), 'dma_log': dma_log[:40]})
        # frame after SHOW
        base = h.rd(sess + 0xac) or OSD_BASE
        if base not in lcd.planes: lcd.add_plane(base)
        info, px = lcd.capture(base, 'm21_initial'); ui['frame_initial'] = {kk: info[kk] for kk in ('sha256', 'firmware_writes', 'nonzero', 'writer_pcs')}
        ui['frame_diff_vs_m16'] = frame_diff(bytes(px) if not isinstance(px, (bytes, bytearray)) else px, M16_INITIAL)
        if fw_session:                                           # M25: the firmware's own power-on screen (controller -> screen manager -> session -> SHOW)
            lcd.write_raw(px, OUT / f'm25_frame_poweron{tag}.raw'); lcd.write_indexmap_png(px, OUT / f'm25_frame_poweron{tag}.png')
            ui['frame_poweron'] = {'sha256': info['sha256'], 'nonzero': info['nonzero'], 'matches_reference': (HERE / 'lcd_poweron_version.raw').exists() and hashlib.sha256((HERE / 'lcd_poweron_version.raw').read_bytes()).hexdigest() == info['sha256']}
        ref = hashlib.sha256(M16_INITIAL.read_bytes()).hexdigest() if M16_INITIAL.exists() else None
        ui['frame_matches_m16'] = (info['sha256'] == ref) if ref else None; ui['m16_initial_sha256'] = ref
        lcd.write_raw(px, OUT / 'm21_frame_initial.raw'); lcd.write_indexmap_png(px, OUT / 'm21_frame_initial.png')
        # a key press through the firmware's post_event (host plays the input task)
        if stask.state == 'WAITING' and not os.environ.get('P3NTAX_NO_KEYS'):   # M29: P3NTAX_NO_KEYS=1 skips the legacy M21/M23 key injections (they make the controller request state 0 in the normal branch)
            recd = M.make_key_record(h, [M.KEY_DOWN]); st_post, _, _ = h.call(M.POST_EVENT, r4=sess, r5=recd)
            host('post DOWN key record', 'RECONSTRUCTED (the input task U-12 is not executed; the firmware post_event 0x1060c06a copies the record and sets flag bit 4)', st_post)
            n1 = len(k.trace); s1 = len(k.sync_log); dma_log2 = []; r2 = drive(session_waiting, budget_ui, dma_log2); say("DOWN run:", r2, stask.state, "dma completions", len(dma_log2))
            sel = h.rd(h.rd(sess + 0x50) + 0x54) if h.rd(sess + 0x50) else None
            info2, px2 = lcd.capture(base, 'm21_down'); ref2 = hashlib.sha256(M16_DOWN.read_bytes()).hexdigest() if M16_DOWN.exists() else None
            wakes2 = [x for x in k.sync_log[s1:] if x['ev'] == 'wake' and x['tid'] == stask.id]
            ui['down'] = {'run_result': r2, 'selection_after': sel, 'frame_sha256': info2['sha256'], 'matches_m16_down': info2['sha256'] == ref2, 'session_wakes': len(wakes2), 'dma_completions': len(dma_log2),
                          'frame_writes': info2['firmware_writes'], 'writer_pcs': info2['writer_pcs'][:12], 'frame_diff_vs_m16_down': frame_diff(bytes(px2) if not isinstance(px2, (bytes, bytearray)) else px2, M16_DOWN),
                          'acks_by_firmware': sum(1 for w in wakes2 if w['producer'].get('kind') == 'firmware' and w['producer'].get('task') not in (None, stask.id)),
                          'dispatch_ran': 0x1060c332 in rec.per_task.get(stask.id, set())}
            lcd.write_raw(px2, OUT / 'm21_frame_down.raw'); lcd.write_indexmap_png(px2, OUT / 'm21_frame_down.png')
        if not acks: ui['boundary'] = ui.get('boundary') or ('no display acknowledgement produced by another task: see session_wait and the display-task report' if stask.state == 'WAITING' else f'session task {stask.state}')
        else: ui['boundary'] = None
    summary['ui'] = ui
    # ---- M23: virtual input event at the CPUCOM boundary --------------------------------------------------------------
    # The sub-CPU's switch state reaches the main CPU as InformationData id 0x000a0015 through the dispatcher
    # 0x10495462(store, index, data) (STATIC: table 0x1077bd84[index] = id; index 18 = 0xa0015).  The host plays the CPUCOM
    # receiver (RECONSTRUCTED boundary: the serial frame); everything after the dispatcher — store, listener notification,
    # input task 0x104b7c8c, key record, post_event, session DISPATCH, screen handler, redraw — is original firmware code.
    inp = {'label': 'RECONSTRUCTED CPUCOM frame; firmware path EXECUTED from the InformationData dispatcher onward'}
    inp['gate'] = {'session_task': stask is not None, 'opened_flag': h.rd(sess + 0xa9, 1) if sess else None, 'session_state': stask.state if stask else None, 'session_wait': stask.wait if stask else None}
    if stask is not None and stask.state == 'WAITING' and (h.rd(sess + 0xa9, 1) == 1 or fw_session) and not os.environ.get('P3NTAX_NO_KEYS'):
        store = next((a for a in range(0xc0400000, 0xc0480000, 4) if h.rd(a) == 0x1077d674), None)     # InformationData store (class vtable 0x1077d674)
        inp['store'] = store
        itask = next((t for t in k.tasks.values() if getattr(t, 'body', None) == 0x104b7c8c), None)
        inp['input_task'] = itask.id if itask else None; inp['input_task_wait_before'] = itask.wait if itask else None
        if store and itask:
            # the command layer the input task talks to is served by the polling controller task(s) parked during activation
            # (dly_tsk(1) loops); resume them for this phase (recorded) so the firmware can answer the request
            blocked_once = set(x['tid'] for x in k.trace if x['ev'] == 'block')
            resumed = [t.id for t in k.tasks.values() if t.state == 'SUSPENDED' and t.origin == 'firmware acre_tsk' and t.id in blocked_once and t.pri > 10
                       and k.resume_task(t.id, origin='host: parked task that does block (dly_tsk loop) resumed for the input phase (RECONSTRUCTED)') == RT.E_OK]
            inp['resumed_tasks'] = resumed; host('resume polling tasks', 'RECONSTRUCTED', f'{resumed}')
            IDX = 18; inp['handler_obj'] = h.rd(store + 0x2e8 + IDX * 16)
            frame = 0xc001e000                                   # host buffer for the 16-byte switch image (bit set = switch open / key up)
            def inject(image, label):
                for i, b in enumerate(image): h.wr(frame + i, 1, b)
                before = h.rd(h.rd(sess + 0x50) + 0x54) if h.rd(sess + 0x50) else None
                n0 = len(k.trace); s0i = len(k.sync_log); st_c, n_c, rv = h.call(0x10495462, r4=store, r5=IDX, r6=frame, max_insns=400_000)
                host('CPUCOM frame ' + label, 'RECONSTRUCTED', f'dispatcher 0x10495462(store, 18, frame) status {st_c}')
                def settled(kern): return itask.state == 'WAITING' and (itask.wait or {}).get('kind') == 'twai_flg' and session_waiting(kern) and not (dma is not None and dma.armed)
                dl = []; r_ = drive(settled, 8_000_000, dl)
                wk = [x for x in k.sync_log[s0i:] if x['ev'] == 'wake']
                return {'label': label, 'dispatcher': st_c, 'run': r_, 'input_task_woken': any(w['tid'] == itask.id for w in wk),
                        'session_woken_by': [(w['producer'].get('kind'), w['producer'].get('task')) for w in wk if w['tid'] == stask.id],
                        'post_event_by_input_task': 0x1060c06a in rec.per_task.get(itask.id, set()),
                        'selection_before': before, 'selection_after': h.rd(h.rd(sess + 0x50) + 0x54) if h.rd(sess + 0x50) else None, 'dma_completions': len(dl),
                        'input_task_insns': itask.insns, 'input_task_state': itask.state, 'input_task_wait': itask.wait,
                        'session_flag_set_by': [(x.get('task'), hex(x['pc'])) for x in k.trace[n0:] if x['ev'] == 'set_flg' and x.get('fid') == (stask.wait or {}).get('fid')]}
            idle = [0xff] * 16; down = list(idle); down[3] &= ~0x02         # M14 key table: UP/DOWN/RIGHT/LEFT = byte 3 bits 01/02/04/08 (M47 names), bit set = up
            inp['events'] = [inject(idle, 'idle (all switches open)'), inject(down, 'DOWN pressed (byte 3 bit 1 cleared)'), inject(idle, 'DOWN released')]
            info6, px6 = lcd.capture(h.rd(sess + 0xac) or OSD_BASE, 'm23_cpucom_down')
            inp['frame_after'] = {'sha256': info6['sha256'], 'writes': info6['firmware_writes']}
            inp['input_task_pcs'] = len(rec.per_task.get(itask.id, set())); inp['input_task_state'] = itask.state; inp['input_task_wait'] = itask.wait
            lcd.write_raw(px6, OUT / f'm23_frame_cpucom{tag}.raw'); lcd.write_indexmap_png(px6, OUT / f'm23_frame_cpucom{tag}.png')
    summary['cpucom_input'] = inp
    summary['irq_registrations'] = irq_regs
    # ---- M22 device-model phase: let the modelled DMA completion drive the firmware's own ISR and tasks
    if False and dma is not None and stask is not None:
        dm = {'label': 'RECONSTRUCTED device model + EXECUTED firmware ISR/tasks', 'rounds': []}
        def armed(kern): return dma.armed and kern.current is None
        for rnd in range(40):
            if not dma.armed:
                r4 = k.run(budget_ui, stop_when=lambda kern: dma.armed or session_waiting(kern))
                if not dma.armed:
                    dm['rounds'].append({'round': rnd, 'run': r4, 'note': 'no armed transfer', 'session_state': stask.state, 'session_wait': stask.wait}); break
            status = dma.complete(); n0 = len(k.trace); s0d = len(k.sync_log)
            st_i, hobj, n_i = k.inject_irq(DmaIrqModel.VECTOR, reason=f'DMA model: channel completion (status 0x{status:x}) after the firmware programmed the channel with interrupts enabled')
            woken = [x for x in k.sync_log[s0d:] if x['ev'] == 'wake']
            dm['rounds'].append({'round': rnd, 'status': status, 'isr': st_i, 'isr_insns': n_i, 'woken': [(w['tid'], w['was'].get('fid')) for w in woken],
                                 'session_state': stask.state, 'session_wait': stask.wait, 'opened': h.rd(sess + 0xa9, 1)})
            if session_waiting(k): break
        r5 = k.run(budget_ui, stop_when=session_waiting)
        base = h.rd(sess + 0xac) or OSD_BASE
        if base not in lcd.planes: lcd.add_plane(base)
        info4, px4 = lcd.capture(base, 'm21_dma_initial'); ref = hashlib.sha256(M16_INITIAL.read_bytes()).hexdigest() if M16_INITIAL.exists() else None
        dm.update({'final_run': r5, 'session_state': stask.state, 'session_wait': stask.wait, 'opened_flag': h.rd(sess + 0xa9, 1), 'active_screen': h.rd(sess + 0x50),
                   'dma_fired': dma.fired, 'dma_log_tail': dma.log[-12:], 'frame': {'sha256': info4['sha256'], 'matches_m16': info4['sha256'] == ref, 'firmware_writes': info4['firmware_writes'], 'nonzero': info4['nonzero'], 'writer_pcs': info4['writer_pcs'][:12]},
                   'session_wakes': [{'producer': x['producer'], 'was': x['was']} for x in k.sync_log if x['ev'] == 'wake' and x['tid'] == stask.id],
                   'acks_by_firmware': sum(1 for x in k.sync_log if x['ev'] == 'wake' and x['tid'] == stask.id and x['producer'].get('kind') in ('firmware', 'firmware-isr'))})
        lcd.write_raw(px4, OUT / f'm21_frame_dma_initial{tag}.raw'); lcd.write_indexmap_png(px4, OUT / f'm21_frame_dma_initial{tag}.png')
        if stask.state == 'WAITING' and stask.wait and stask.wait['kind'] == 'twai_flg' and h.rd(sess + 0xa9, 1) == 1:
            recd = M.make_key_record(h, [M.KEY_DOWN]); h.call(M.POST_EVENT, r4=sess, r5=recd)
            for rnd in range(20):
                r6 = k.run(budget_ui, stop_when=lambda kern: dma.armed or session_waiting(kern))
                if session_waiting(k) and not dma.armed: break
                if dma.armed:
                    status = dma.complete(); k.inject_irq(DmaIrqModel.VECTOR, reason=f'DMA model: completion (status 0x{status:x})')
            info5, px5 = lcd.capture(base, 'm21_dma_down'); ref2 = hashlib.sha256(M16_DOWN.read_bytes()).hexdigest() if M16_DOWN.exists() else None
            dm['down'] = {'run': r6, 'selection_after': h.rd(h.rd(sess + 0x50) + 0x54) if h.rd(sess + 0x50) else None, 'frame_sha256': info5['sha256'], 'matches_m16_down': info5['sha256'] == ref2, 'dispatch_ran': 0x1060c332 in rec.per_task.get(stask.id, set())}
            lcd.write_raw(px5, OUT / f'm21_frame_dma_down{tag}.raw'); lcd.write_indexmap_png(px5, OUT / f'm21_frame_dma_down{tag}.png')
        summary['dma_experiment'] = dm
    # ---- hardware-event experiment (separately labelled): the display worker blocks on a flag that only an interrupt
    # handler can set.  Inject the interrupt registered by the display DMA driver and let the FIRMWARE's handler run.
    exp = {'label': 'RECONSTRUCTED hardware event; handler code EXECUTED', 'injections': [], 'enabled': False}
    if dma is None and stask is not None and stask.state == 'WAITING' and stask.wait and stask.wait['kind'] == 'tloc_mtx':
        # the chain: session (mutex) <- holder task waits a flag <- worker task waits a flag set by an ISR
        holder = k.tasks.get(stask.wait['owner'])
        workers = [t for t in k.tasks.values() if t.state == 'WAITING' and t.wait and t.wait['kind'] == 'twai_flg' and t.origin == 'firmware acre_tsk' and t.id not in (holder.id if holder else None, stask.id)
                   and any(x['ev'] == 'snd_mbx' and x.get('task') == (holder.id if holder else -1) for x in k.trace)]
        regs_by_caller = {}
        for rg in irq_regs: regs_by_caller.setdefault(rg['caller'], []).append(rg)
        exp['holder'] = holder.id if holder else None; exp['holder_wait'] = holder.wait if holder else None
        exp['candidates'] = [{'task': t.id, 'wait': t.wait} for t in workers]
        # vectors registered from the display DMA driver (0x1051e0c4 registers, M21 static) — all registrations are listed for the report
        dma_vectors = sorted(set(rg['vector'] for rg in irq_regs if 0x1051e000 <= rg['caller'] <= 0x1051e200))
        exp['dma_vectors'] = dma_vectors; exp['enabled'] = bool(dma_vectors)
        for rnd in range(12):
            if not exp['enabled']: break
            if stask.state != 'WAITING' or not (stask.wait and stask.wait['kind'] == 'tloc_mtx'): break
            waiting_workers = [t for t in k.tasks.values() if t.state == 'WAITING' and t.wait and t.wait['kind'] == 'twai_flg' and t.id not in (stask.id,) and t.origin == 'firmware acre_tsk' and t.wait['tmout'] == -1 and t.pri == 14]
            fired = []
            for v in dma_vectors:
                rd0 = dict(lcd.io_reads); wr0 = dict(lcd.io_writes); pcs0 = set(rec.all)
                forcing['on'] = True
                st_i, hobj, n_i = k.inject_irq(v, reason=f'display DMA/LCD completion interrupt vector {v} (fired by the host after the worker blocked; the real trigger register is UNKNOWN)' + (' + forced all-ones status registers' if force_irq_status else ''))
                forcing['on'] = False
                reads = sorted(set(a for (a, pc), c in lcd.io_reads.items() if c > rd0.get((a, pc), 0)))
                writes = sorted(set(a for (a, pc), c in lcd.io_writes.items() if c > wr0.get((a, pc), 0)))
                newpcs = sorted(rec.all - pcs0)
                fired.append({'vector': v, 'status': st_i, 'handler_obj': hobj, 'insns': n_i, 'woken': k.trace[-1].get('woken'), 'io_reads': reads[:12], 'io_writes': writes[:12],
                              'handler_pcs': [newpcs[0], newpcs[-1]] if newpcs else [], 'n_new_pcs': len(newpcs)})
            r3 = k.run(budget_ui, stop_when=session_waiting)
            exp['injections'].append({'round': rnd, 'fired': fired, 'run': r3, 'session_state': stask.state, 'session_wait': stask.wait, 'opened': h.rd(sess + 0xa9, 1)})
            if r3 == 'stop_when' or stask.state != 'WAITING': break
            if not any(f['woken'] for f in fired): break      # the interrupt woke nobody: stop, do not keep hammering
        if exp['injections']:
            info3, px3 = lcd.capture(h.rd(sess + 0xac) or OSD_BASE, 'm21_irq_initial'); ref = hashlib.sha256(M16_INITIAL.read_bytes()).hexdigest()
            exp['frame'] = {'sha256': info3['sha256'], 'matches_m16': info3['sha256'] == ref, 'firmware_writes': info3['firmware_writes'], 'nonzero': info3['nonzero']}
            lcd.write_raw(px3, OUT / f'm21_frame_irq_initial{tag}.raw'); lcd.write_indexmap_png(px3, OUT / f'm21_frame_irq_initial{tag}.png')
            wk = [x for x in k.sync_log if x['ev'] == 'wake' and x['tid'] == stask.id and x['producer'].get('kind') in ('firmware', 'firmware-isr')]
            exp['session_wakes_by_firmware'] = [{'producer': w['producer'], 'was': w['was']} for w in wk]
            exp['session_state'] = stask.state; exp['session_wait'] = stask.wait; exp['opened_flag'] = h.rd(sess + 0xa9, 1)
    summary['irq_experiment'] = exp
    # ---- M26: optional experiment phase run inside the live pipeline (the callable receives the live objects; it records its own host steps)
    if experiment is not None:
        summary['m26'] = experiment({'k': k, 'h': h, 'rec': rec, 'sub': sub, 'dma': dma, 'uart': uart, 'lcd': lcd, 'drive': drive, 'host': host, 'say': say, 'summary': summary,
                                    'stask': stask, 'sess': sess, 'fw_tasks': fw_tasks, 'OUT': OUT, 'tag': tag, 'HW': HW, 'M': M, 'img': imgd})
    # evidence accounting
    if uart is not None:
        summary['console'] = {'model': uart.summary(), 'text': uart.console()[:30000]}
        (OUT / f'm24_console{tag}.txt').write_text(uart.console())
    if sub is not None: summary['subcpu'] = sub.summary() | {'delivered': sub.delivered[:40]}
    if imgd is not None: summary['imgdma'] = imgd.summary()
    summary['compat_events'] = len(k.compat); summary['trace_events'] = len(k.trace)
    summary['wakes_without_producer'] = sum(1 for x in k.trace if x['ev'] == 'wake' and not x.get('producer'))
    summary['unsupported_kernel_entries'] = {hex(kk): v for kk, v in k.unsupported.items()}
    if getattr(k, 'auto_off_skipped', 0): host('auto power-off alarm not armed', 'RECONSTRUCTED camera setting (Auto Power Off = Off): sta_alm(22) ignored at the firmware arming site', f'{k.auto_off_skipped} arming calls')
    summary['kernel'] = k.summary(); summary['executed_pcs'] = len(rec.all); summary['seconds'] = round(time.time() - t0, 1)
    k.dump(OUT / f'm21_kernel{tag}.json')
    json.dump(_hx(summary), open(OUT / f'm21_summary{tag}.json', 'w'), indent=1)
    json.dump({str(tid): sorted(pcs) for tid, pcs in rec.per_task.items()}, open(OUT / f'm21_task_pcs{tag}.json', 'w'))
    say("done", summary['seconds'], "s")
    return summary, k, h, lcd, rec


def _hx(o):
    if isinstance(o, dict): return {str(kk): _hx(v) for kk, v in o.items()}
    if isinstance(o, (list, tuple, set)): return [_hx(x) for x in o]
    if isinstance(o, (bytes, bytearray)): return {'bytes': len(o)}
    return o


if __name__ == '__main__':
    forced = '--force-irq-status' in sys.argv; dma = '--no-dma-model' not in sys.argv; rhw = '--no-reset-hw' not in sys.argv
    s, *_ = run_m21(strict='--permissive' not in sys.argv, force_irq_status=forced, dma_model=dma, reset_hw=rhw, tag='_forced' if forced else ('' if (dma and rhw) else ('_nodma' if not dma else '_noreset')))
    print(json.dumps({'reset_init': s.get('reset_init'), 'boot': {k_: v for k_, v in s['boot'].items() if k_ not in ('kernel_events',)}}, indent=1, default=str)[:4000])
    print(json.dumps({kk: s[kk] for kk in ('boot', 'activation', 'ui', 'compat_events', 'trace_events', 'unsupported_kernel_entries', 'seconds')}, indent=1, default=str)[:6000])
