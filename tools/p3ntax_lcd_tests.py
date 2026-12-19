#!/usr/bin/env python3
"""p3ntax_lcd_tests.py — M16: firmware rendering into emulated VRAM. One shared LCDRuntime (≈2 min).
Positive tests prove pixels come from firmware instructions; negative controls N1..N10 show the
verifier rejects host-made, empty, zero-geometry, non-halting or unlabelled results."""
import sys, zlib, struct, random, os
import tempfile
import fr_emu, p3ntax_menu_show as M, p3ntax_lcd as L

ROM = L.ROM; results = []
def check(name, cond, detail=""):
    results.append((name, bool(cond))); print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))

print("== bring-up (firmware module inits) ==")
lr = L.LCDRuntime(); lcd = lr.lcd; rt = lr.rt
check("B1 every bring-up step halts (providers, holders, display slot1/slot2)", all(e['status'] == 'halt' for e in lcd.log), f"{len(lcd.log)} steps, {lcd.timings['bring_up_secs']}s")
check("B2 service registry populated by firmware inits (>=200 ids incl. display deps)", len(lcd.registered_ids()) >= 200 and {0xe8, 0xb8, 0xb1, 0xb2, 0xb3, 0xe2, 0x29} <= set(lcd.registered_ids()))
check("B3 firmware installed four surface objects on the display (+0xb8..+0xc4) with 640x480 descriptors",
      set(lcd.surfaces) == {0xb8, 0xbc, 0xc0, 0xc4} and all(d['width'] == 640 and d['height'] == 480 for d in lcd.surfaces[0xc4]['descriptors']))
check("B4 only the allocator is stubbed (no display-notify / observer / renderer stubs)", set(rt.h.cpu.stubs) == {M.ALLOC})
check("B5 I/O model: handshake byte 0xa2 bit1 toggles per read; other I/O reads logged", (rt.h.rd(0xa2, 1) ^ rt.h.rd(0xa2, 1)) & 2 == 2 and len(lcd.io_reads) > 5)

print("== framebuffer memory ==")
rt.init_session()
args = {}
orig = rt.h.cpu.step
def st(delay=False):
    if rt.h.cpu.pc == L.RENDERER and not args:
        sp = rt.h.cpu.r[15]; args.update(FB=rt.h.rd(sp), pitch=rt.h.rd(sp + 6, 2), height=rt.h.rd(sp + 0xa, 2), fg=rt.h.rd(sp + 0xe, 2), bg=rt.h.rd(sp + 0x12, 2))
    return orig(delay)
rt.h.cpu.step = st
s = rt.open(); rt.h.cpu.step = orig
check("F1 SHOW halts with the display present", s['status'] == 'halt', f"{s['insns']} insns")
check("F2 the firmware passes the renderer FB=0x19c800, pitch 720, height 480 (captured at 0x10483544 entry)",
      args.get('FB') == 0x19c800 and args.get('pitch') == 720 and args.get('height') == 480, str({k: hex(v) for k, v in args.items()}))
check("F3 OSD surface base recorded by firmware in session+0xac equals the renderer FB", lr.osd_base == args.get('FB'))
desc = lcd.surfaces[0xc4]['descriptors'][0]['addr']
check("F4 firmware reprogrammed the surface descriptor to 720x480 before drawing (writer 0x1061b90e)",
      rt.h.rd(desc + 0xc, 2) == 720 and any(pc == 0x1061b90e and a == desc + 0xc for pc, a, s_, v in rt.h.writes))
base = lr.osd_base; lcd.add_plane(base) if base not in lcd.planes else None
px_probe = lcd.plane_bytes(base)
check("F5 plane memory is plain emulated RAM: size pitch*height, readable, host write/read round-trip (counted as host write)",
      len(px_probe) == 720 * 480 and (lcd.host_write(base + 720 * 479 + 700, b'\x55') or rt.h.rd(base + 720 * 479 + 700, 1) == 0x55))
lcd.host_write(base + 720 * 479 + 700, bytes([px_probe[720 * 479 + 700]]))   # restore
lcd.planes[base]['host_writes'] = 0

print("== frame capture (initial) ==")
info0, px0 = lcd.capture(base, "initial"); lcd.reset_plane_stats()
ok0, why0 = L.LCD.verify_frame(info0, s['status'])
check("C1 initial frame verified as firmware-rendered", ok0, "; ".join(why0))
check("C2 all writer PCs are inside the original renderer's blit loop (0x10483544 family)", info0['writer_pcs'] and all(0x10483544 <= pc < 0x10483900 for pc in info0['writer_pcs']), f"{len(info0['writer_pcs'])} PCs")
check("C3 >100k nonzero pixels, values ⊆ {0,127,143,162,255}, dirty bbox inside 720x480", info0['nonzero'] > 100000 and set(info0['distinct_values']) <= {0, 127, 143, 162, 255} and info0['dirty_bbox'][2] < 720 and info0['dirty_bbox'][3] < 480)
L.LCD.write_raw(px0, os.path.join(tempfile.gettempdir(), "p3ntax_lcd_test.raw")); L.LCD.write_indexmap_png(px0, os.path.join(tempfile.gettempdir(), "p3ntax_lcd_test.png"))
png = open(os.path.join(tempfile.gettempdir(), "p3ntax_lcd_test.png"), "rb").read(); w_, h_, bd, ct = struct.unpack('>IIBB', png[16:26])
check("E1 raw export is pitch*height bytes with the frame's sha256", os.path.getsize(os.path.join(tempfile.gettempdir(), "p3ntax_lcd_test.raw")) == 720 * 480 and __import__('hashlib').sha256(px0).hexdigest() == info0['sha256'])
check("E2 PNG export is 720x480 8-bit grayscale (index map), IDAT decompresses to the raw rows", (w_, h_, bd, ct) == (720, 480, 8, 0) and len(zlib.decompress(png[png.index(b'IDAT') + 4:png.index(b'IEND') - 4])) == 480 * 721)

print("== frame differences ==")
e = rt.idle(); info_i, px_i = lcd.capture(base, "idle"); lcd.reset_plane_stats()
check("A idle event: zero firmware pixel writes, identical buffer", info_i['firmware_writes'] == 0 and px_i == px0)
e = rt.press("DOWN"); info_d, px_d = lcd.capture(base, "down"); lcd.reset_plane_stats(); dd = L.LCD.diff(px0, px_d)
check("B DOWN: firmware redraw (writes>0), buffer changed only within the two affected menu rows (y 96..191)",
      info_d['firmware_writes'] > 0 and dd['changed_bytes'] > 1000 and dd['bbox'][1] >= 90 and dd['bbox'][3] <= 200, str(dd))
check("N10 a meaningful navigation that left the frame unchanged would fail here (frame did change)", dd['changed_bytes'] > 0)
for _ in range(5): rt.press("DOWN")
e = rt.press("DOWN"); okT, whyT = rt.verify_transition(e); info_2, px_2 = lcd.capture(base, "page2"); lcd.reset_plane_stats(); d2 = L.LCD.diff(px0, px_2)
check("C DevMenu1 vs page2: firmware transition verified AND different firmware-written content", okT and L.LCD.verify_frame(info_2, e['status'])[0] and d2['changed_bytes'] > 50000, str(d2))
e = rt.press("UP"); okR, whyR = rt.verify_transition(e); info_r, px_r = lcd.capture(base, "return"); lcd.reset_plane_stats(); dr = L.LCD.diff(px0, px_r)
check("D return to DevMenu1: verified transition; differs from the initial frame only in the selection rows (y>=96), title/footer identical",
      okR and dr['changed_bytes'] > 0 and dr['bbox'][1] >= 90 and px_r[:720 * 90] == px0[:720 * 90] and px_r[720 * 440:] == px0[720 * 440:], str(dr))
rt.press("MENU"); closed = rt.active_screen == 0
s2 = rt.open(); info_o, px_o = lcd.capture(base, "reopen"); lcd.reset_plane_stats()
check("E close + reopen: menu closed by firmware, reopened SHOW halts, frame identical to the pre-close frame (same selection)", closed and s2['status'] == 'halt' and px_o == px_r and L.LCD.verify_frame(info_o, s2['status'])[0])

print("== negative controls ==")
V = L.LCD.verify_frame
check("N1 a host-generated screenshot (no firmware writes, no writer PCs) is rejected", not V(dict(info0, firmware_writes=0, writer_pcs=[]))[0])
check("N2 an all-zero framebuffer is rejected", not V(dict(info0, nonzero=0))[0])
lcd.host_write(base, b'\x7f' * 64); info_h, _ = lcd.capture(base, "hostinit"); lcd.host_write(base, px0[:64]); lcd.reset_plane_stats(); lcd.planes[base]['host_writes'] = 0
check("N3 a buffer changed by Python initialisation is rejected (host writes counted)", not V(info_h)[0] and info_h['host_writes'] == 64)
check("N4 a draw that stopped on an unsupported opcode is rejected", not V(info0, status='stop')[0])
check("N5 a draw that exhausted its instruction budget is rejected", not V(info0, status='limit')[0])
check("N6 zero width/height is rejected", not V(dict(info0, width=0))[0] and not V(dict(info0, height=0))[0])
check("N7 invented text: a frame whose writer PCs are not ROM is rejected", not V(dict(info0, writer_pcs=[0xc0400000]))[0])
check("N8 pixel-format conversion is labelled unverified (index map), never 'accurate colour'", 'LUT unknown' in info0['pixel_format'] and 'INDEX-MAP' in L.LCD.write_indexmap_png.__doc__)
check("N9 no display stub conceals dependencies: observer sites call ROM targets, every I/O read is logged", all(t in ROM for (p, t) in lcd.observer_calls) and len(lcd.observer_calls) == 2 and all(a < 0x1000 or 0x40000000 <= a < 0x60000000 for (a, pc) in lcd.io_reads))

print("== emulator ISA additions ==")
MASK = 0xffffffff
def s32(x): x &= MASK; return x - (1 << 32) if x & 0x80000000 else x
def divseq(a, b, signed):
    cpu = fr_emu.load(); code = 0xc0600000
    words = [0xb355, (0x9740 if signed else 0x9750) | 6] + [0x9766] * 32 + ([0x9776, 0x9f60, 0x9f70] if signed else []) + [0xb750, 0xb741, 0x9720]
    for k, hw in enumerate(words): cpu.mem.wr(code + 2 * k, 2, hw)
    cpu.r[5] = a & MASK; cpu.r[6] = b & MASK; cpu.r[15] = 0xc0020000
    return cpu.run(code, max_insns=200), cpu.r[0], cpu.r[1]
random.seed(7); bad = 0
for _ in range(300):
    a = random.randint(0, MASK); b = random.choice([random.randint(1, MASK), random.randint(1, 50), random.randint(-50, -1) & MASK])
    sa, sb = s32(a), s32(b)
    st_, q, r = divseq(a, b, True); eq = abs(sa) // abs(sb); eq = -eq if (sa < 0) != (sb < 0) else eq
    if (q, r) != (eq & MASK, (sa - eq * sb) & MASK) or st_ != 'halt': bad += 1
    st_, q, r = divseq(a, b, False)
    if (q, r) != (a // b, a % b) or st_ != 'halt': bad += 1
check("I1 div0s/div0u + 32xdiv1 (+div2/div3/div4s) match truncating integer division (600 cases)", bad == 0, f"{bad} failures")
cpu = fr_emu.load(); cpu.md = 0; cpu.r[1] = 0x12345678; cpu.r[2] = 0x9abcdef0
for k, hw in enumerate([0xb341, 0xb352, 0xb743, 0xb754, 0x9720]): cpu.mem.wr(0xc0600000 + 2 * k, 2, hw)   # mov r1,dr4 ; mov r2,dr5 ; mov dr4,r3 ; mov dr5,r4 ; ret
cpu.r[15] = 0xc0020000; cpu.run(0xc0600000, max_insns=10)
check("I2 mov to/from dr4 (MDH) and dr5 (MDL) address the right halves", cpu.r[3] == 0x12345678 and cpu.r[4] == 0x9abcdef0)

print("== M17: .data image, LUT provenance, colour export ==")
rom = rt.h.cpu.mem.rom; lo, hi, delta = L.DATA_IMAGE
def romw(a): return struct.unpack('>I', rom[a-0x10000000:a-0x10000000+4])[0]
recs = [(0xc0006ea4, 0xc006c090, 0x1060f464), (0xc0005594, 0xc005ca0c, 0x104a8adc), (0xc0006e90, 0xc006c01c, 0x1060ec78)]
check("D1 .data image evidence: the ROM image of three registry records is {0,0,obj,installer,self}",
      all([romw(r-delta+4*k) for k in range(5)] == [0, 0, obj, inst, r] for r, obj, inst in recs))
same = [i for i in range(256) if rt.h.rd(L.PALETTE_PTRS+4*i) == romw(0x1000ede4+4*i)]
check("D2 palette pointer table restored from the image (0xc000876c <-> ROM 0x1000ede4); the firmware then remaps 19 entries (203..221) into the theme records",
      len(same) == 237 and set(range(256)) - set(same) == set(range(203, 222)) and all(0x107c0000 <= rt.h.rd(L.PALETTE_PTRS+4*i) < 0x107c0800 for i in range(256)))
bank = lcd.lut[L.LUT_BANKS[0]]
check("L1 LUT: all 256 entries of every bank written by firmware (writer PCs in ROM, LCD driver routines)",
      all(len(lcd.lut[b]) == 256 for b in L.LUT_BANKS) and lcd.lut_pcs and all(pc in ROM for pc in lcd.lut_pcs))
def rec6(i):
    a = rt.h.rd(L.PALETTE_PTRS+4*i); return bytes(rt.h.rd(a+k, 1) for k in range(6))
direct = [i for i in range(256) if rec6(i)[5] == 0xff]
ok_eq = all((bank[i] & 0xffffff) == int.from_bytes(rec6(i)[:3], 'big') for i in direct)
check("L2 LUT entry Y/Cb/Cr bytes equal the ROM colour record the firmware's pointer table names (direct entries)", ok_eq and len(direct) > 200, f"{len(direct)} direct entries")
check("L3 alpha-mode field (EXECUTED values): index 127 (menu background) = 0, text 255 / highlight 162 / marker 143 = 7",
      (bank[127] >> 24) & 7 == 0 and all((bank[i] >> 24) & 7 == 7 for i in (255, 162, 143)))
lcd.write_colour_png(px0, os.path.join(tempfile.gettempdir(), "p3ntax_lcd_test_rgba.png")); lcd.write_colour_png(px0, os.path.join(tempfile.gettempdir(), "p3ntax_lcd_test_rgb.png"), over_black=True)
pa = open(os.path.join(tempfile.gettempdir(), "p3ntax_lcd_test_rgba.png"), "rb").read(); pb = open(os.path.join(tempfile.gettempdir(), "p3ntax_lcd_test_rgb.png"), "rb").read()
check("E3 colour exports: RGBA (type 6) and RGB-over-black (type 2) 720x480 through the firmware LUT",
      struct.unpack('>IIBB', pa[16:26]) == (720, 480, 8, 6) and struct.unpack('>IIBB', pb[16:26]) == (720, 480, 8, 2))
pal = lcd.palette()
check("E4 decoded colours: white text (255), blue bar (162), red marker (143), transparent background (127)",
      pal[255][:3] == (255, 255, 253) and pal[162] == (0, 0, 126, 255) and pal[143] == (254, 0, 0, 255) and pal[127][3] == 0)
empty = L.LCD(M.Harness())
try: empty.palette(); refused = False
except RuntimeError: refused = True
check("N11 colour export is refused when no firmware-programmed LUT exists", refused)

print("== M18: plane composition from controller registers ==")
rA = lcd.plane_registers('A'); rB = lcd.plane_registers('B')
yb = rA['image']['y_base']
check("P1 image plane registers (block A, LCD 640x480): YCbCr 4:2:0 planar — Y base is one of the two image buffers (0xbb800/0x12c000, flipped per redraw), Cb = Y+640*480, Cr = Cb+320*240, pitches 640/320",
      yb in (0xbb800, 0x12c000) and rA['image']['cb_base'] == yb + 640*480 and rA['image']['cr_base'] == yb + 640*480 + 320*240
      and rA['image']['y_pitch'] == 640 and rA['image']['c_pitch'] == 320 and (rA['image']['width'], rA['image']['height']) == (640, 480), str(rA))
check("P2 block B (720-wide output) presents the OSD buffer the menu drew into: base 0x19c800, width/pitch 720",
      rB['osd']['base'] == 0x19c800 and rB['osd']['width'] == 720 and rB['osd']['pitch'] == 720, str(rB['osd']))
check("P3 block A's OSD register points at 0x245400 — a buffer no CPU instruction wrote (hardware copy/scale path: UNKNOWN, reported not modelled)",
      rA['osd']['base'] == 0x245400 and not any(0x245400 <= a < 0x245400 + 720*480 for a in rt.h.cpu.mem.ov.keys() if a >= 0x245400 and a < 0x29a000))
comp = lcd.compose_rgb(px0); pb_raw = zlib.decompress(pb[pb.index(b'IDAT') + 4:pb.index(b'IEND') - 4])
check("P4 composition with an empty image plane equals the over-black colour export byte for byte", comp == b''.join(pb_raw[y*2161+1:(y+1)*2161] for y in range(480)))
m0 = L.LCDRuntime(mode=0); m0.rt.init_session(); s0 = m0.rt.open(); i0, p0 = m0.frame("mode0")
check("S0 SHOW mode 0 opens screen 0xc006bcf0 (onOpen 0x1060d254) via the same framework; it draws nothing (frame not claimed)",
      s0['status'] == 'halt' and s0['onopen_calls'][0]['fn'] == 0x1060d254 and m0.rt.active_screen == 0xc006bcf0 and not L.LCD.verify_frame(i0, s0['status'])[0])
m2 = L.LCDRuntime(mode=2); m2.rt.init_session(); s2 = m2.rt.open()
check("S2 SHOW mode 2 (screen 0xc006c4ec, onOpen 0x1061427c) stops on an unmodelled dependency (0x1049de88 via NULL) — reported as stop, never as success",
      s2['status'] == 'stop' and s2['onopen_calls'][0]['fn'] == 0x1061427c and s2['opened_flag'] == 0)

npass = sum(1 for _, ok in results if ok); nfail = len(results) - npass
print(f"\nRESULT: {npass} passed, {nfail} failed  —  {'ALL PASS' if nfail == 0 else 'FAILURES'}")
sys.exit(1 if nfail else 0)
