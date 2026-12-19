#!/usr/bin/env python3
"""Tests for the P3NTAX Virtual Camera (M7 Phase 3 Task F).

Headless: renders screens to numpy arrays and verifies the firmware actually produced the text
pixels, that navigation / settings work, that screenshots are accurate, and that there are no
framebuffer overruns.  Also measures startup / first-frame / subsequent-frame time and memory.

The interactive Tk GUI launch is probed (can the toolkit open a window?) and reported honestly as
VERIFIED or UNVERIFIED — this harness does not claim the window opened unless Tk actually created it.

Run:  python3 p3ntax_virtual_camera_tests.py
"""
import sys, time, subprocess, resource
import numpy as np

import p3ntax_virtual_camera as VC
import p3ntax_framebuffer as P

PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}{('  — ' + extra) if extra else ''}")
    PASS += bool(cond); FAIL += (not cond)
    return cond


_WARM = VC.FirmwareGlyphCache()     # one shared firmware-populated cache reused across behavioural tests

def fresh(shared=True):
    """shared=True reuses the warm firmware glyph cache (fast); shared=False forces a cold cache so a
    test can prove the firmware renderer actually runs from scratch."""
    glyphs = _WARM if shared else VC.FirmwareGlyphCache()
    lcd = VC.LCD(glyphs)
    state = VC.CameraState()
    return glyphs, lcd, state


print("P3NTAX Virtual Camera — verification:\n")

# ---- 1. firmware glyph rendering actually executes FR instructions
glyphs, lcd, state = fresh(shared=False)
t_start = time.perf_counter()
VC.render(state, lcd)                       # first frame: forces firmware glyph rendering
first_frame_ms = (time.perf_counter() - t_start) * 1000.0
check("1. firmware glyph routine executed (cache populated by FR execution)",
      glyphs.firmware_glyphs_rendered > 0 and glyphs.firmware_insns > 10000,
      f"{glyphs.firmware_glyphs_rendered} glyphs, {glyphs.firmware_insns} FR insns")

# 1b. a cached cell equals an independent firmware render of the same glyph (true provenance)
cpu = P.new_cpu(VC.GW, VC.GH)
P.firmware_draw_glyph(cpu, 'P', 0, 0, fg=VC.INK, bg=VC.BG_T)
ref = P.fb_to_image(cpu)[:VC.GH, :VC.GW]
cell = glyphs.cell('P', VC.INK, VC.BG_T)
check("1b. cached glyph pixels are identical to a fresh firmware render", np.array_equal(ref, cell))

# ---- 2. the firmware text appears in the framebuffer with firmware provenance
# the header draws "PENTAX K-5 II"; its cells must carry firmware-written ink
header_region = lcd.prov[8:8 + VC.GH, 12:12 + VC.GW * 13]
check("2. header text region is firmware-provenanced", header_region.any(),
      f"{int(header_region.sum())} firmware px in header")
ink_px = int((lcd.fb[8:8 + VC.GH, 12:12 + VC.GW] == VC.INK).sum())
check("2b. 'P' glyph has firmware ink pixels in the framebuffer", ink_px > 50, f"{ink_px} ink px")

# ---- 3. navigation works in BOTH directions and wraps
glyphs, lcd, state = fresh()
n = len(state.items)
start = state.sel
state.down(); d1 = state.sel
state.up(); u1 = state.sel
check("3. down then up returns to start", d1 == (start + 1) % n and u1 == start, f"down->{d1} up->{u1}")
for _ in range(n):
    state.down()
check("3b. navigating a full cycle wraps to start", state.sel == start, f"sel={state.sel}")

# ---- 4. changing a setting updates its displayed value
glyphs, lcd, state = fresh()
state.sel = 0                                    # IMAGE TONE
before = state.value_str("IMAGE TONE")
state.right(); after_r = state.value_str("IMAGE TONE")
state.left();  after_l = state.value_str("IMAGE TONE")
check("4. right changes the value, left reverts it",
      after_r != before and after_l == before, f"{before} ->right {after_r} ->left {after_l}")
state.sel = 1                                    # ISO
iso0 = state.value_str("ISO"); state.right(); iso1 = state.value_str("ISO")
check("4b. ISO value cycles", iso0 != iso1, f"{iso0} -> {iso1}")

# ---- 5. a changed value is actually drawn in the framebuffer (not just state)
glyphs, lcd, state = fresh()
state.sel = 1
VC.render(state, lcd); fb_iso_a = lcd.fb.copy()
state.right(); VC.render(state, lcd); fb_iso_b = lcd.fb.copy()
check("5. framebuffer differs after an ISO change", not np.array_equal(fb_iso_a, fb_iso_b))

# ---- 6. screen transition (Main -> About -> back)
glyphs, lcd, state = fresh()
state.sel = len(state.items) - 1                 # ABOUT P3NTAX
state.select()
check("6. Enter on 'ABOUT P3NTAX' switches to the About screen", state.screen == VC.SCREEN_ABOUT)
VC.render(state, lcd)
about_has_text = lcd.prov.any()
check("6b. About screen renders firmware text", about_has_text)
state.back()
check("6c. Esc returns to Main", state.screen == VC.SCREEN_MAIN)

# ---- 7. screenshot export is accurate (matches the framebuffer)
glyphs, lcd, state = fresh()
VC.render(state, lcd)
import tempfile, os
from PIL import Image
path = os.path.join(tempfile.gettempdir(), "p3ntax_vc_shot_test.png")
VC.save_screenshot(lcd.fb, path)
shot = np.array(Image.open(path))
check("7. exported PNG matches the framebuffer pixels",
      shot.shape[:2] == lcd.fb.shape and np.array_equal(shot[:, :, 0], lcd.fb),
      f"{shot.shape}")

# ---- 8. no framebuffer overrun / wrong size
glyphs, lcd, state = fresh()
VC.render(state, lcd)
check("8. framebuffer is exactly 640x480", lcd.fb.shape == (VC.LCD_H, VC.LCD_W))
check("8b. integer scaling stays integer and within bounds",
      (lambda sc: sc[1] >= 1 and sc[0].shape[0] == VC.LCD_H * sc[1])(VC.integer_scale(lcd.fb, 1300, 1000)))

# ---- 9. debug overlay does not mutate the framebuffer
glyphs, lcd, state = fresh()
VC.render(state, lcd); fb_before = lcd.fb.copy()
rgb, s = VC.integer_scale(lcd.fb, 1300, 1000)
rgb = VC.fb_to_rgb(rgb)
_ = VC.overlay_provenance(rgb, lcd.prov, s)
check("9. provenance overlay leaves the framebuffer unchanged", np.array_equal(fb_before, lcd.fb))

# ---- 10. existing emulator + framebuffer regression suites still pass
r1 = subprocess.run([sys.executable, "fr_emu_tests.py"], capture_output=True, text=True)
check("10. emulator regression suite passes (24/24)", "ALL PASS" in r1.stdout,
      r1.stdout.strip().splitlines()[-1] if r1.stdout.strip() else "no output")
r2 = subprocess.run([sys.executable, "p3ntax_framebuffer_test.py"], capture_output=True, text=True)
check("10b. firmware framebuffer suite passes (10/10)", "ALL PASS" in r2.stdout,
      r2.stdout.strip().splitlines()[-1] if r2.stdout.strip() else "no output")

# ---- 11. GUI launch probe (honest: VERIFIED only if Tk really opens a window)
gui_status = "UNVERIFIED"
gui_detail = ""
try:
    import tkinter as tk
    try:
        root = tk.Tk()
        root.update()
        root.destroy()
        gui_status = "VERIFIED"
        gui_detail = "Tk created and updated a real window"
    except Exception as e:                        # headless / no display
        gui_status = "UNVERIFIED"
        gui_detail = f"Tk present but no display ({type(e).__name__})"
except Exception as e:
    gui_detail = f"tkinter import failed ({type(e).__name__})"
print(f"  [{'PASS' if gui_status == 'VERIFIED' else 'INFO'}] 11. GUI launch: {gui_status} — {gui_detail}")

# ---- performance / memory
glyphs2, lcd2, state2 = fresh(shared=False)      # cold cache: measures true startup cost
t0 = time.perf_counter(); VC.render(state2, lcd2); first = (time.perf_counter() - t0) * 1000.0
# subsequent frame: change selection (new glyphs may cache), then a fully-cached redraw
state2.down(); t1 = time.perf_counter(); VC.render(state2, lcd2); second = (time.perf_counter() - t1) * 1000.0
t2 = time.perf_counter(); VC.render(state2, lcd2); cached = (time.perf_counter() - t2) * 1000.0
maxrss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
mb = maxrss / (1024 * 1024) if sys.platform == "darwin" else maxrss / 1024

print("\n  Performance (this machine):")
print(f"    first frame (firmware renders needed glyphs): {first:7.1f} ms")
print(f"    frame after navigation:                       {second:7.1f} ms")
print(f"    fully-cached redraw:                          {cached:7.1f} ms")
print(f"    peak resident memory:                         {mb:7.1f} MB")

print(f"\nRESULT: {PASS} passed, {FAIL} failed  —  {'ALL PASS' if FAIL == 0 else 'FAILURES'}")
print(f"GUI launch: {gui_status}")
sys.exit(1 if FAIL else 0)
