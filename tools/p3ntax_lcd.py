#!/usr/bin/env python3
"""p3ntax_lcd.py — M16: emulated LCD memory backend for the firmware-driven UI runtime.

What the FIRMWARE does here (EXECUTED): its own module-init methods register the display's service
providers in the ID registry (0xc00094e8), build the display object's state/driver/surface objects,
configure the OSD surface (720x480, 8 bpp, buffer 0x19c800 — written by firmware at 0x1061b908..),
and draw the menu through the original renderer (0x10483544 / blit loop 0x104837da..) into VRAM.

What the HOST supplies (RECONSTRUCTED, all listed in BOUNDARIES): private RAM (VRAM is just emulated
memory at the addresses the firmware chose), the module-init ORDER (the firmware's boot sequence that
calls these inits was not located; the inits themselves are original code), a scratch instance for the
two modules whose static instance row was not found, the FR I/O model (0xa2 bit1 toggles; everything
else in the I/O window reads 0), the RTOS syscall model and allocator from M14/M15, and the one display
notify stub inherited from M14 (0x104a9486 — kept; see K5II_LCD_observer_analysis.md).

Pixel format: 8 bits per pixel at pitch 720; values seen {0,127,143,162,255}; the LUT/palette the LCD
controller applies is UNKNOWN, so PNG exports are INDEX MAPS (value -> gray), not colour conversions.
"""
import struct, zlib, hashlib, time, collections
import p3ntax_menu_show as M
import p3ntax_ui_runtime as R

ROM = range(0x10000000, 0x10b00000)
REG = 0xc00094e8                      # service-ID registry (256 x 12 bytes {used, id, obj})
DISPLAY = 0xc005ca18
# module inits (vtable slot1) that publish the services the display needs; (init, static instance, label)
CHAIN = [(0x1067d4c4, None, "hal-factory ids 0x11..0x93"), (0x10683122, 0xc006d440, "ids 0..0x10"),
         (0x10681a1a, 0xc006d40c, "ids 0xa7..0xae"), (0x10685c6a, 0xc006d4e8, "ids 0xc3..0xc7"),
         (0x10686654, 0xc006d504, "id 0xe7"), (0x106844dc, 0xc006d494, "ids 0x9b..0xa6"),
         (0x106804fe, 0xc006d3d4, "ids 0x95..0x9a"), (0x10680dc6, 0xc006d3f4, "id 0xb5"),
         (0x1068262c, 0xc006d434, "id 0xbf"), (0x10698272, None, "drivers 0xcb..0xe1"),
         (0x1061e242, 0xc006c6e8, "ids 0xe5,0xe6"), (0x1061c8a4, 0xc006c654, "id 0xe3"),
         (0x10699d10, 0xc006d58c, "LCD module id 0xb8"), (0x1069f2d8, 0xc006d598, "LCD driver ids 0xb1,0xb2,0xb3,0xe2"),
         (0x10621852, 0xc006c710, "display state id 0xe8")]
HOLDERS = [(0x104b00d2, 0xc005ccb0), (0x1048efd8, 0xc005c284), (0x10518f58, 0xc005e164), (0x1061b592, 0xc006c644)]
# order matters: 0xc006c644's init uses services created by 0xc005e164's init (EXECUTED: it faults otherwise)
DISPLAY_SLOT1 = 0x104a8b4c            # resolves the display's services from the registry
DISPLAY_SLOT2 = 0x104a8c44            # display init: drivers, LCD bring-up, surfaces
RENDERER = 0x10483544
IO_HANDSHAKE_ADDR = 0xa2              # FR I/O byte polled by 0x10685414 (bit 0x02) in the LCD module
BOUNDARIES = {
    "module-init order": "RECONSTRUCTED: CHAIN/HOLDERS order chosen by dependency (NULL-lookup logging); inits are original firmware",
    "scratch instances": "RECONSTRUCTED for 0x1067d4c4 and 0x10698272 (no static-instance row found)",
    "FR I/O model": "0x0..0xfff and 0x40000000..0x5fffffff read 0 except 0xa2 whose bit1 toggles per read (LCD handshake); writes logged",
    "VRAM": "plain emulated memory at the addresses the firmware programs (0x19c800.. for the OSD surface)",
    "inherited": "allocator 0x101f55ae, int #0x40 -> 0, display notify 0x104a9486 -> 0 (M14)",
}
PITCH, HEIGHT = 720, 480               # EXECUTED: renderer args passed by 0x1060c77c (stack +6 / +0xa)
# M17 — .data initial image (RECONSTRUCTED boundary): ROM 0x1000ac00..0x1000f800 is the initialised-data image
# of RAM 0xc0004588..0xc0009188 (RAM = ROM + 0xafff9988). Evidence: the image of every registry record
# {0,0,obj,installer,self} matches the firmware-written records (M13 rows) and the palette pointer table
# 0xc000876c <-> ROM 0x1000ede4 (256 pointers to the ROM colour records 0x107c0004..). The copier is the
# bootloader (outside this ROM), so the host performs the copy before bring-up.
DATA_IMAGE = (0x1000ac08, 0x1000fb60, 0xafff9988)   # M20 correction: the start-up code 0x100f248c copies 0x4f58 bytes ROM 0x1000ac08 -> RAM 0xc0004590 (M17 used 0x1000ac00..0x1000f800 and missed the last 0x360 bytes)
LUT_BANKS = (0x40040400, 0x40040c00, 0x40050400)   # 256 x 32-bit LUT registers written by 0x1069b28c/0x1069e120/0x1061ad54
PALETTE_PTRS = 0xc000876c             # 256 pointers -> 6-byte records {Y, Cb, Cr, type, alpha-mode, remap}
BOUNDARIES["data image"] = "RECONSTRUCTED: ROM 0x1000ac08..0x1000fb60 copied to RAM +0xafff9988 before bring-up — the copy the firmware's own start-up code 0x100f248c performs (EXECUTED in M20, atlas trace crt0); M17 had the bootloader doing it and a range 0x360 bytes short"
BOUNDARIES["YCbCr->RGB"] = "RECONSTRUCTED: BT.601 full-range matrix for colour exports; alpha mode 7/3/0 -> 255/128/0 (INFERRED from the LUT field 0x104af87a..)"


def restore_data_image(h):
    lo, hi, delta = DATA_IMAGE; rom = h.cpu.mem.rom
    for a in range(lo, hi): h.cpu.mem.ov[a + delta] = rom[a - 0x10000000]
    return hi - lo


def decode_lut_entry(v):
    """LUT register -> (R, G, B, A). Fields: bits 24-26 alpha mode (7 opaque, 3 half, 0 transparent — INFERRED),
    bit 27 flag, bits 16-23 Y, 8-15 Cb, 0-7 Cr (EXECUTED: assembled by 0x1069b28c from the record bytes)."""
    a = (v >> 24) & 7; Y = (v >> 16) & 255; Cb = (v >> 8) & 255; Cr = v & 255
    clamp = lambda x: max(0, min(255, int(round(x))))
    return (clamp(Y + 1.402 * (Cr - 128)), clamp(Y - 0.344136 * (Cb - 128) - 0.714136 * (Cr - 128)),
            clamp(Y + 1.772 * (Cb - 128)), {7: 255, 3: 128, 0: 0}.get(a, 255))


def _u32(rom, a): o = a - 0x10000000; return struct.unpack('>I', rom[o:o+4])[0]


class LCD:
    """Attach to a p3ntax_menu_show.Harness: brings the display up with firmware code and tracks VRAM."""
    def __init__(self, h):
        self.h = h; self.cpu = h.cpu; self.rom = h.cpu.mem.rom
        self.log = []; self.io_reads = collections.Counter(); self.io_writes = collections.Counter()
        self.planes = {}                 # base -> {'writes','pcs','dirty'}
        self.timings = {}
        self._tog = 0
        self.lut = {b: {} for b in LUT_BANKS}      # bank -> {index: register value}  (firmware writes)
        self.lut_pcs = collections.Counter()
        self.ctrl = {}                             # controller register -> (last value, size, writer pc)  (M18)
        self._install_io()
        self._install_fbwatch()

    # ---- host models -------------------------------------------------------------------------------
    def _install_io(self):
        ord_ = self.cpu.mem.rd; cpu = self.cpu
        def rd(a, sz):
            if a < 0x1000 or 0x40000000 <= a < 0x60000000:
                self.io_reads[(a, cpu.pc)] += 1
                if a == IO_HANDSHAKE_ADDR:
                    self._tog ^= 0x2; return self._tog
            return ord_(a, sz)
        self.cpu.mem.rd = rd
    def _install_fbwatch(self):
        ow = self.cpu.mem.wr; cpu = self.cpu
        def wr(a, sz, v):
            if a < 0x1000 or 0x40000000 <= a < 0x60000000:
                self.io_writes[(a, cpu.pc)] += 1
                if 0x40040000 <= a < 0x40051000: self.ctrl[a] = (v, sz, cpu.pc)
                for bank in LUT_BANKS:
                    if bank <= a < bank + 0x400: self.lut[bank][(a - bank) >> 2] = v; self.lut_pcs[cpu.pc] += 1
            else:                         # attribute to a registered plane (any address the firmware chose: M19 — pool buffers)
                for base, p in self.planes.items():
                    if base <= a < base + p['size']:
                        p['writes'] += 1; p['pcs'][cpu.pc] += 1
                        off = a - base; y, x = divmod(off, p['pitch'])
                        d = p['dirty']; d[0] = min(d[0], x); d[1] = min(d[1], y); d[2] = max(d[2], x); d[3] = max(d[3], y)
                        break
            return ow(a, sz, v)
        self.cpu.mem.wr = wr
    def add_plane(self, base, pitch=PITCH, height=HEIGHT, name=None):
        self.planes[base] = {'name': name or f"plane@0x{base:x}", 'pitch': pitch, 'height': height, 'size': pitch * height,
                             'writes': 0, 'pcs': collections.Counter(), 'dirty': [10**9, 10**9, -1, -1]}
    def reset_plane_stats(self):
        for p in self.planes.values(): p['writes'] = 0; p['pcs'] = collections.Counter(); p['dirty'] = [10**9, 10**9, -1, -1]

    # ---- firmware bring-up ----------------------------------------------------------------------------
    def _run(self, entry, r4=0, r5=0, label="", limit=2_000_000):
        t = time.time(); st, n, ret = self.h.call(entry, r4=r4, r5=r5, max_insns=limit)
        self.log.append({'step': label, 'entry': entry, 'status': st, 'insns': n, 'ret': ret, 'secs': round(time.time() - t, 3)})
        return st
    def registered_ids(self):
        return sorted(self.h.rd(REG + 12*i + 4) for i in range(256) if self.h.rd(REG + 12*i, 1))
    def bring_up(self):
        """Phase 1: providers (ctor slot0 then init slot1, firmware order per module); phase 2: service holders;
        phase 3: display slot1 (lookups) + slot2 (hardware bring-up + surfaces).
        The M14 display-notify stub (0x104a9486) is REMOVED: with the display state object present the
        firmware's notify path executes genuinely (observer targets are recorded in self.observer_calls)."""
        self.h.cpu.stubs.pop(M.DISPLAY_NOTIFY, None)
        self.data_image_bytes = restore_data_image(self.h)
        self.observer_calls = collections.Counter(); cpu = self.cpu; orig = cpu.step
        def st(delay=False):
            p = cpu.pc
            if p in (0x10621268, 0x106212a8): self.observer_calls[(p, cpu.r[12])] += 1
            return orig(delay)
        cpu.step = st
        t0 = time.time(); scratch = 0xc0900000
        for init, inst, lab in CHAIN:
            vt = None
            for o in range(0, len(self.rom) - 4, 4):
                if struct.unpack('>I', self.rom[o:o+4])[0] == init: vt = o + 0x10000000 - 20; break
            if inst is None: inst = scratch; scratch += 0x2000; lab += " (scratch inst)"
            self._run(_u32(self.rom, vt + 0xc), r4=inst, r5=0, label=f"ctor {lab}")
            self._run(init, r4=inst, label=f"init {lab}")
        for g, inst in HOLDERS:
            self._run(g, label=f"getter 0x{inst:x}")
            self._run(_u32(self.rom, self.h.rd(inst) + 0x14), r4=inst, label=f"holder-init 0x{inst:x}")
        self._run(DISPLAY_SLOT1, r4=DISPLAY, label="display slot1 (service lookups)")
        st = self._run(DISPLAY_SLOT2, r4=DISPLAY, label="display slot2 (bring-up + surfaces)", limit=4_000_000)
        self.timings['bring_up_secs'] = round(time.time() - t0, 2)
        self.surfaces = self.read_surfaces()
        return st == 'halt' and all(self.h.rd(DISPLAY + o) for o in (0xb8, 0xbc, 0xc0, 0xc4))
    def read_surfaces(self):
        out = {}
        for o in (0xb8, 0xbc, 0xc0, 0xc4):
            s = self.h.rd(DISPLAY + o)
            if not s: continue
            descs = []
            for k in (0, 0x20):
                d = s + k
                wh = self.h.rd(d + 0xc)
                descs.append({'addr': d, 'type': self.h.rd(d), 'fmt': self.h.rd(d + 4), 'base': self.h.rd(d + 8),
                              'width': wh >> 16, 'height': wh & 0xffff, 'vt': self.h.rd(d + 0x14), 'vt2': self.h.rd(d + 0x1c)})
            out[o] = {'object': s, 'current(+0x40)': self.h.rd(s + 0x40), 'descriptors': descs}
        return out

    # ---- capture -------------------------------------------------------------------------------------
    def plane_bytes(self, base):
        p = self.planes[base]; ov = self.cpu.mem.ov
        return bytes(ov.get(base + i, 0) for i in range(p['size']))
    def capture(self, base, name):
        p = self.planes[base]; t = time.time(); px = self.plane_bytes(base)
        info = {'name': name, 'base': base, 'size': p['size'], 'width': p['pitch'], 'height': p['height'], 'pitch': p['pitch'],
                'pixel_format': '8bpp index/OSD (LUT unknown)', 'sha256': hashlib.sha256(px).hexdigest(),
                'nonzero': sum(1 for x in px if x), 'distinct_values': sorted(set(px)),
                'firmware_writes': p['writes'], 'writer_pcs': sorted(p['pcs']), 'dirty_bbox': list(p['dirty']) if p['writes'] else None,
                'host_writes': p.get('host_writes', 0), 'export_secs': None}
        info['export_secs'] = round(time.time() - t, 3)
        return info, px
    def host_write(self, addr, data):
        """Host-side write into VRAM (for tests/negative controls). Counted separately from firmware writes."""
        for base, p in self.planes.items():
            if base <= addr < base + p['size']: p['host_writes'] = p.get('host_writes', 0) + len(data)
        for k, v in enumerate(data): self.cpu.mem.ov[addr + k] = v
    @staticmethod
    def verify_frame(info, status='halt'):
        """A frame counts as FIRMWARE-RENDERED only if: the run that produced it halted cleanly, the plane has
        nonzero geometry, firmware wrote pixels (>0 writes, every writer PC in ROM), the buffer is not all zero,
        and no host writes touched the plane."""
        why = []
        if status != 'halt': why.append(f"producing run status {status}")
        if not info.get('width') or not info.get('height'): why.append("zero geometry")
        if not info.get('firmware_writes'): why.append("no firmware pixel writes")
        if not info.get('writer_pcs') or any(pc not in ROM for pc in info.get('writer_pcs', [])): why.append("writer PCs not firmware")
        if not info.get('nonzero'): why.append("buffer entirely zero")
        if info.get('host_writes'): why.append("host wrote into the plane")
        return (not why), why
    def palette(self, bank=LUT_BANKS[0]):
        """256 x (R,G,B,A) decoded from the LUT the FIRMWARE programmed. Refuses an incomplete LUT."""
        d = self.lut[bank]
        if len(d) != 256 or not self.lut_pcs or any(pc not in ROM for pc in self.lut_pcs):
            raise RuntimeError(f"LUT bank 0x{bank:x} not fully programmed by firmware ({len(d)}/256 entries)")
        return [decode_lut_entry(d[i]) for i in range(256)]
    def write_colour_png(self, px, path, over_black=False, width=PITCH, height=HEIGHT):
        """Colour export through the firmware-programmed LUT: RGBA (alpha from the LUT alpha mode) or
        RGB composited over black (an LCD with no live-view image)."""
        pal = self.palette(); ct = 2 if over_black else 6
        rows = []
        for y in range(height):
            row = bytearray(b'\x00')
            for x in range(width):
                r, g, b, a = pal[px[y * width + x]]
                row += bytes((r * a // 255, g * a // 255, b * a // 255)) if over_black else bytes((r, g, b, a))
            rows.append(bytes(row))
        def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
        png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, ct, 0, 0, 0))
               + chunk(b'IDAT', zlib.compress(b''.join(rows), 6)) + chunk(b'IEND', b''))
        open(path, 'wb').write(png)
    # ---- M18: plane model from the controller registers the firmware wrote ---------------------------------
    BLOCKS = {'A': 0x40040000, 'B': 0x40040800, 'C': 0x40050000}
    def plane_registers(self, block='B'):
        """EXECUTED register values: image plane (YCbCr 4:2:0 planar: Y/Cb/Cr bases, pitches) and OSD plane
        (8-bpp LUT-indexed: base, width, pitch) of one controller block."""
        b = self.BLOCKS[block]; g = lambda off: self.ctrl.get(b + off, (None,))[0]
        return {'image': {'y_base': g(0x18), 'cb_base': g(0x1c), 'cr_base': g(0x20), 'y_pitch': g(0x24), 'c_pitch': g(0x26),
                          'width': g(0x14), 'height': g(0x16)},
                'osd': {'base': g(0xc8), 'width': g(0xc4), 'height': g(0xc6), 'pitch': g(0xcc)}}
    def compose_rgb(self, osd_px, image=None, width=PITCH, height=HEIGHT):
        """Composite = image plane (YCbCr 4:2:0 planar; black when absent) under the OSD plane blended with the
        per-index alpha from the firmware LUT. Returns RGB bytes (width*height*3). The blend rule
        (straight alpha over the image) is RECONSTRUCTED; the per-index colours/alpha are the firmware's."""
        pal = self.palette(); out = bytearray(width * height * 3)
        Y = Cb = Cr = None
        if image: Y, Cb, Cr, iw, ih = image
        for y in range(height):
            for x in range(width):
                if Y is not None and x < iw and y < ih:
                    yy = Y[y * iw + x]; cb = Cb[(y // 2) * (iw // 2) + x // 2]; cr = Cr[(y // 2) * (iw // 2) + x // 2]
                    r0, g0, b0 = decode_lut_entry((yy << 16) | (cb << 8) | cr)[:3]
                else: r0 = g0 = b0 = 0
                r, g, b, a = pal[osd_px[y * width + x]]
                i = (y * width + x) * 3
                out[i] = (r * a + r0 * (255 - a)) // 255; out[i + 1] = (g * a + g0 * (255 - a)) // 255; out[i + 2] = (b * a + b0 * (255 - a)) // 255
        return bytes(out)
    @staticmethod
    def write_raw(px, path): open(path, 'wb').write(px)
    @staticmethod
    def write_indexmap_png(px, path, width=PITCH, height=HEIGHT):
        """INDEX-MAP visualisation (value -> gray, 0..255 passthrough). Not a palette conversion."""
        raw = b''.join(b'\x00' + px[y*width:(y+1)*width] for y in range(height))
        def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
        png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 0, 0, 0, 0))
               + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))
        open(path, 'wb').write(png)
    @staticmethod
    def diff(px_a, px_b, width=PITCH):
        changed = [i for i, (a, b) in enumerate(zip(px_a, px_b)) if a != b]
        if not changed: return {'changed_bytes': 0, 'bbox': None}
        xs = [i % width for i in changed]; ys = [i // width for i in changed]
        return {'changed_bytes': len(changed), 'bbox': [min(xs), min(ys), max(xs), max(ys)]}


class LCDRuntime:
    """UIRuntime + LCD: the display is brought up by firmware before the session is created."""
    def __init__(self, mode=M.MODE_DEV):
        self.lcd = None
        def prepare(h):
            self.lcd = LCD(h)
            ok = self.lcd.bring_up()
            if not ok: raise RuntimeError("display bring-up failed: " + str(self.lcd.log[-1]))
            # the OSD surface the menu draws into is programmed by firmware at SHOW time (0x1061b908..);
            # register the buffer bases the firmware's descriptors hold now and the 720-pitch one it will program
            for o, s in self.lcd.surfaces.items():
                for d in s['descriptors']:
                    if d['base'] and d['base'] not in self.lcd.planes: self.lcd.add_plane(d['base'])
        self.rt = R.UIRuntime(mode=mode, prepare=prepare)
    @property
    def osd_base(self):
        return self.rt.h.rd(self.rt.sess + 0xac) if self.rt.sess else None   # session+0xac = draw surface base (M14)
    def frame(self, name):
        base = self.osd_base
        if base not in self.lcd.planes: self.lcd.add_plane(base)
        return self.lcd.capture(base, name)


def evidence_run(prefix="lcd_", trace_path="lcd_render_trace.txt", state_path="lcd_render_state.json"):
    """Firmware renders: DevMenu1 initial -> idle -> DOWN -> page2 -> back -> MENU close -> reopen.
    Writes raw + index-map PNG per frame, a trace and a machine-readable state file."""
    import json
    t_all = time.time(); lr = LCDRuntime(); rt = lr.rt; lcd = lr.lcd
    frames, order, steps = {}, [], []
    def grab(name, label):
        info, px = lr.frame(name); frames[name] = (info, px); order.append(name)
        LCD.write_raw(px, f"{prefix}{name}.raw"); LCD.write_indexmap_png(px, f"{prefix}{name}.png")
        lcd.write_colour_png(px, f"{prefix}{name}_rgba.png"); lcd.write_colour_png(px, f"{prefix}{name}_rgb.png", over_black=True)
        info['after'] = label; lcd.reset_plane_stats(); return info
    t = time.time(); rt.init_session(); steps.append(("create session", round(time.time() - t, 2)))
    t = time.time(); s = rt.open(); steps.append(("SHOW (DevMenu1 onOpen + draw)", round(time.time() - t, 2)))
    grab("devmenu1_initial", f"SHOW {s['status']} {s['insns']} insns")
    t = time.time(); e = rt.idle(); steps.append(("idle event", round(time.time() - t, 2))); grab("devmenu1_idle", f"idle {e['status']} {e['insns']} insns")
    t = time.time(); e = rt.press("DOWN"); steps.append(("DOWN (redraw)", round(time.time() - t, 2))); grab("devmenu1_down", f"DOWN {e['status']} sel={rt.selection}")
    for _ in range(5): rt.press("DOWN")
    t = time.time(); e = rt.press("DOWN"); steps.append(("page transition DevMenu1->page2", round(time.time() - t, 2)))
    ok, why = rt.verify_transition(e); grab("devmenu2", f"DOWN at boundary: transition verified={ok} {why}")
    t = time.time(); e = rt.press("UP"); steps.append(("page transition page2->DevMenu1", round(time.time() - t, 2)))
    ok2, why2 = rt.verify_transition(e); grab("devmenu1_return", f"UP at top: transition verified={ok2} {why2} sel={rt.selection}")
    e = rt.press("MENU"); closed = rt.active_screen == 0
    s2 = rt.open(); grab("devmenu1_reopen", f"MENU close (active=0:{closed}) then SHOW {s2['status']}")
    diffs = {}
    for a_, b_ in (("devmenu1_initial", "devmenu1_idle"), ("devmenu1_initial", "devmenu1_down"), ("devmenu1_initial", "devmenu2"),
                   ("devmenu1_initial", "devmenu1_return"), ("devmenu1_down", "devmenu1_return"), ("devmenu1_return", "devmenu1_reopen")):
        diffs[f"{a_} vs {b_}"] = LCD.diff(frames[a_][1], frames[b_][1])
    state = {'boundaries': BOUNDARIES, 'stubs_remaining': [hex(k) for k in rt.h.cpu.stubs],
             'bring_up': lcd.log, 'bring_up_secs': lcd.timings.get('bring_up_secs'), 'registered_ids': len(lcd.registered_ids()),
             'surfaces_after_bring_up': lcd.surfaces, 'osd_surface_base': lr.osd_base, 'pitch': PITCH, 'height': HEIGHT,
             'observer_calls': {f"0x{p:08x}": {'target': hex(t), 'count': n} for (p, t), n in lcd.observer_calls.items()},
             'data_image': {'rom': [hex(DATA_IMAGE[0]), hex(DATA_IMAGE[1])], 'delta': hex(DATA_IMAGE[2]), 'bytes': lcd.data_image_bytes},
             'lut': {hex(b): {'entries': len(d), 'writer_pcs': sorted(hex(p) for p in lcd.lut_pcs),
                              'used_by_menu': {str(i): {'reg': hex(d.get(i, 0)), 'rgba': decode_lut_entry(d.get(i, 0))} for i in (0, 127, 143, 162, 255)}}
                     for b, d in lcd.lut.items()},
             'io_reads_top': [(hex(a), hex(pc), n) for (a, pc), n in lcd.io_reads.most_common(12)],
             'frames': {k: v[0] for k, v in frames.items()}, 'frame_order': order, 'diffs': diffs, 'timings': steps,
             'total_secs': round(time.time() - t_all, 1)}
    def j(o):
        if isinstance(o, dict): return {str(k): j(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)): return [j(x) for x in o]
        if isinstance(o, bool): return o
        if isinstance(o, int): return hex(o) if abs(o) > 4095 else o
        return o
    json.dump(j(state), open(state_path, "w"), indent=1)
    lines = ["=== M16 LCD pipeline evidence (original firmware rendering into emulated VRAM) ===", "",
             f"stubs remaining: {state['stubs_remaining']}   registered service ids: {state['registered_ids']}", "",
             "[bring-up] step: status insns secs"]
    lines += [f"  {e['step']}: {e['status']} {e['insns']} {e['secs']}" for e in lcd.log]
    lines += ["", "[surfaces after bring-up]"]
    for o, s in lcd.surfaces.items():
        lines.append(f"  display+0x{o:x} obj 0x{s['object']:x} current(+0x40)=0x{s['current(+0x40)']:x}")
        for d in s['descriptors']:
            lines.append(f"     desc 0x{d['addr']:x}: type={d['type']} fmt=0x{d['fmt']:x} base=0x{d['base']:x} {d['width']}x{d['height']} vt=0x{d['vt']:x}")
    lines += ["", f"[OSD surface used by the menu] base=0x{lr.osd_base:x} pitch={PITCH} height={HEIGHT} (renderer args at 0x10483544: FB,[sp+6]=pitch,[sp+0xa]=height,[sp+0xe]=fg,[sp+0x12]=bg)", "",
              "[frames]"]
    for n in order:
        i = frames[n][0]
        lines.append(f"  {n}: after '{i['after']}' | firmware writes={i['firmware_writes']} nonzero={i['nonzero']} values={i['distinct_values']} "
                     f"dirty={i['dirty_bbox']} sha256={i['sha256'][:16]} writer PCs={[hex(p) for p in i['writer_pcs']]}")
    lines += ["", "[diffs]"] + [f"  {k}: {v}" for k, v in diffs.items()] + ["", "[timings]"] + [f"  {k}: {v}s" for k, v in steps]
    lines.append(f"  bring-up: {state['bring_up_secs']}s   total: {state['total_secs']}s")
    lines += ["", "[observer calls at former NULL sites]"] + [f"  {k}: {v}" for k, v in state['observer_calls'].items()]
    lines += ["", f"[.data image restored] ROM {state['data_image']['rom']} -> RAM +{state['data_image']['delta']} ({state['data_image']['bytes']} bytes)",
              "[LUT programmed by firmware]"]
    for b, d in state['lut'].items():
        lines.append(f"  bank {b}: {d['entries']} entries, writer PCs {d['writer_pcs']}")
        for i, e in d['used_by_menu'].items(): lines.append(f"     index {i}: reg {e['reg']} -> RGBA {e['rgba']}")
    open(trace_path, "w").write("\n".join(lines) + "\n")
    return state, frames


if __name__ == "__main__":
    st, fr = evidence_run()
    print(open("lcd_render_trace.txt").read())
