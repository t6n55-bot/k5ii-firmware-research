#!/usr/bin/env python3
"""p3ntax_virtual_camera.py — the P3NTAX Virtual Camera (M7 Phase 3).

A native desktop app that simulates the Pentax K-5 II rear LCD and renders a Pentax-style menu
**using the original firmware's own glyph-drawing routine**.  The text pixels in the framebuffer are
produced by executing Fujitsu FR instructions from the camera's firmware ROM (`0x104835ca`, the glyph
blitter) — not by host system fonts.

What is firmware and what is reconstructed (kept honest, shown by the 'M' debug overlay):
  * FIRMWARE-RENDERED  — every character cell (ink *and* its 24x48 background fill) is written by the
    original firmware blitter.  Glyph cells are cached after their first firmware render (an
    OPTIMIZATION; the initial pixels of every glyph originate from verified firmware execution).
  * RECONSTRUCTED      — the panel background, full-width highlight bar, and separator lines.  Genuine
    arbitrary-rectangle fills live behind the runtime display object (built at boot) and are not
    available offline, so this chrome is drawn by Python and clearly labelled.

The framebuffer (640x480, 8bpp grayscale) is the single authoritative source of displayed pixels.
The simulated menu STATE MACHINE here is our own — it is NOT the camera's firmware menu logic.

Offline only: ROM image + private emulated RAM.  No camera writes, no modified firmware, no flashing.

Run (desktop Python 3 with Tk — see K5II_GUI_rendering_phase3.md):
    python3 p3ntax_virtual_camera.py
Dependencies: numpy, Pillow (pip3 install numpy pillow).  Tkinter ships with python.org Python.
"""
import sys, os, io, time, datetime

# This tools/ dir is auto-prepended to sys.path[0] when the script runs, which lets it shadow stdlib
# modules that happen to share a name with a local file (e.g. a local dis.py vs stdlib `dis`, which
# numpy imports on Python 3.11+).  Drop the script dir from the front and re-add it at the END so our
# own modules (fr_emu, p3ntax_framebuffer) still import, but never shadow the standard library.
_here = os.path.dirname(os.path.abspath(__file__))
if sys.path and sys.path[0] in ("", _here):
    sys.path.pop(0)
if _here not in sys.path:
    sys.path.append(_here)

import numpy as np

import p3ntax_framebuffer as P   # firmware glyph blitter (verified in M7 Phase 2)
import p3ntax_menu_runtime as MENU   # M8: the GENUINE firmware menu handler (decides the selection)

# ------------------------------------------------------------------ LCD geometry / theme
LCD_W, LCD_H = 640, 480
GW, GH = 24, 48                  # firmware glyph cell size
INK   = 0xff                     # firmware foreground palette index
BG_T  = 0x20                     # text-cell background (firmware fills this)
BG_HL = 0x66                     # highlighted text-cell background (firmware fills this)
PANEL_BG   = 0x14                # reconstructed dark panel
HEADER_BG  = 0x30                # reconstructed header band
HILITE_BAR = 0x5a                # reconstructed selection bar
SEP        = 0x3c                # reconstructed separator line


# ------------------------------------------------------------------ firmware glyph cache (optimization)
class FirmwareGlyphCache:
    """Each distinct (char, fg, bg) glyph is rendered ONCE by the firmware blitter 0x104835ca and
    cached as a 48x24 array.  Populating the cache *is* firmware execution; reuse is the optimization."""
    def __init__(self):
        self._cache = {}
        self.firmware_glyphs_rendered = 0
        self.firmware_insns = 0

    def cell(self, ch, fg=INK, bg=BG_T):
        key = (ch, fg, bg)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        cc = ord(ch)
        if ch == ' ' or not (0x20 <= cc <= 0x86):
            arr = np.full((GH, GW), bg, np.uint8)      # blank cell (space advances, draws nothing)
        else:
            cpu = P.new_cpu(GW, GH)
            n, ic = P.firmware_draw_glyph(cpu, ch, 0, 0, fg=fg, bg=bg)   # FIRMWARE writes the pixels
            arr = P.fb_to_image(cpu)[:GH, :GW].copy()
            self.firmware_glyphs_rendered += 1
            self.firmware_insns += ic
        self._cache[key] = arr
        return arr


# ------------------------------------------------------------------ framebuffer with provenance mask
class LCD:
    def __init__(self, glyphs):
        self.fb = np.zeros((LCD_H, LCD_W), np.uint8)
        self.prov = np.zeros((LCD_H, LCD_W), bool)     # True = pixel written by firmware
        self.glyphs = glyphs

    def clear(self, val=PANEL_BG):
        self.fb[:, :] = val
        self.prov[:, :] = False                        # background is reconstructed

    def fill_rect(self, x, y, w, h, val, firmware=False):
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(LCD_W, x + w), min(LCD_H, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        self.fb[y0:y1, x0:x1] = val
        self.prov[y0:y1, x0:x1] = firmware

    def draw_text(self, text, x, y, fg=INK, bg=BG_T, spacing=GW):
        """Composite firmware-rendered glyph cells.  Cell pixels (ink + firmware background) are
        marked as firmware provenance; blank space cells are left as-is (reconstructed gap)."""
        cx = x
        for ch in text:
            if 0 <= cx and cx + GW <= LCD_W and 0 <= y and y + GH <= LCD_H:
                cell = self.glyphs.cell(ch, fg, bg)
                if ch != ' ':
                    self.fb[y:y + GH, cx:cx + GW] = cell
                    self.prov[y:y + GH, cx:cx + GW] = True     # firmware wrote this whole cell
            cx += spacing
        return cx

    def text_width(self, text, spacing=GW):
        return len(text) * spacing


# ------------------------------------------------------------------ simulated camera state machine
#   (OUR state machine — explicitly NOT the firmware's menu logic.)
IMAGE_TONES = ["BRIGHT", "NATURAL", "PORTRAIT", "LANDSCAPE", "VIBRANT", "MONOCHROME"]
ISO_VALUES  = ["100", "200", "400", "800", "1600", "3200", "6400", "12800"]
WB_VALUES   = ["AUTO", "DAYLIGHT", "SHADE", "CLOUDY", "TUNGSTEN", "FLUOR", "FLASH"]
FILTERS     = ["OFF", "TOY CAMERA", "RETRO", "HIGH CONTRAST", "SOFT", "STARBURST"]

SCREEN_MAIN, SCREEN_ABOUT, SCREEN_FW = "MAIN", "ABOUT", "FIRMWARE"

# The real Development-menu item labels from the ROM — what the GENUINE firmware handler navigates.
FW_ITEMS = ["DEBUG MODE", "CARDDOOR OPEN", "WRITE CARD VNDR", "SCRIPT EN MODE",
            "AUTO TEST MODE", "USR DAT CLEAR", "REGION CODE"]
_fw_runtime = MENU.MenuRuntime()   # executes firmware handler 0x1061152a


class CameraState:
    def __init__(self):
        self.screen = SCREEN_MAIN
        self.sel = 0
        self.values = {"IMAGE TONE": 1, "ISO": 0, "WHITE BALANCE": 0, "DIGITAL FILTER": 0}
        self.items = [
            ("IMAGE TONE",     IMAGE_TONES),
            ("ISO",            ISO_VALUES),
            ("WHITE BALANCE",  WB_VALUES),
            ("DIGITAL FILTER", FILTERS),
            ("ABOUT P3NTAX",   None),
        ]
        self.fw_sel = 2            # firmware selection (this+0x54; the ctor initialises it to 2)
        self.fw_last = None        # readout from the last firmware handler execution
        self.dirty = True          # needs re-render

    # --- navigation ---
    def up(self):
        if self.screen == SCREEN_MAIN:
            self.sel = (self.sel - 1) % len(self.items); self.dirty = True      # simulated
        elif self.screen == SCREEN_FW:
            self._fw_press(MENU.KEY_UP)                                         # FIRMWARE decides

    def down(self):
        if self.screen == SCREEN_MAIN:
            self.sel = (self.sel + 1) % len(self.items); self.dirty = True      # simulated
        elif self.screen == SCREEN_FW:
            self._fw_press(MENU.KEY_DOWN)                                       # FIRMWARE decides

    def _fw_press(self, keycode):
        """Hand the keypress to the ORIGINAL firmware handler; it computes the new selection.
        Python passes only the keycode — it does NOT decide the result (M8 Phase E rule)."""
        r = _fw_runtime.press(keycode, self.fw_sel)
        self.fw_sel = r["after"]                 # <- value produced by firmware instructions
        self.fw_last = dict(r, key=MENU.key_name(keycode))
        self.dirty = True

    def enter_fw(self):
        self.screen = SCREEN_FW; self.dirty = True

    def _cycle(self, delta):
        name, vals = self.items[self.sel]
        if vals is None:
            return
        self.values[name] = (self.values[name] + delta) % len(vals)
        self.dirty = True

    def left(self):
        if self.screen == SCREEN_MAIN:
            self._cycle(-1)

    def right(self):
        if self.screen == SCREEN_MAIN:
            self._cycle(+1)

    def select(self):
        if self.screen == SCREEN_MAIN:
            name, vals = self.items[self.sel]
            if name == "ABOUT P3NTAX":
                self.screen = SCREEN_ABOUT; self.dirty = True

    def back(self):
        if self.screen in (SCREEN_ABOUT, SCREEN_FW):
            self.screen = SCREEN_MAIN; self.dirty = True

    def value_str(self, name):
        _, vals = next(it for it in self.items if it[0] == name)
        return vals[self.values[name]] if vals else ""


# ------------------------------------------------------------------ screen rendering (into the FB)
def render(state, lcd):
    lcd.clear(PANEL_BG)
    if state.screen == SCREEN_MAIN:
        _render_main(state, lcd)
    elif state.screen == SCREEN_FW:
        _render_fw(state, lcd)
    else:
        _render_about(state, lcd)
    return lcd.fb


def _render_fw(state, lcd):
    """The genuine firmware Development menu: real ROM labels, selection driven by firmware."""
    lcd.fill_rect(0, 0, LCD_W, 64, HEADER_BG, firmware=False)
    lcd.draw_text("FIRMWARE MENU", 12, 8, fg=INK, bg=HEADER_BG)
    lcd.fill_rect(0, 64, LCD_W, 2, SEP, firmware=False)
    # firmware selection this+0x54 runs 2..8; map to the 7 real item rows 0..6
    hi = max(0, min(len(FW_ITEMS) - 1, state.fw_sel - 2))
    top, row_h = 70, 57
    for i, name in enumerate(FW_ITEMS):
        y = top + i * row_h
        selected = (i == hi)
        if selected:
            lcd.fill_rect(0, y - 4, LCD_W, GH + 8, HILITE_BAR, firmware=False)  # reconstructed bar
        lcd.draw_text(name, 16, y, fg=INK, bg=(BG_HL if selected else BG_T))


def _render_main(state, lcd):
    # header band (reconstructed) + firmware title text
    lcd.fill_rect(0, 0, LCD_W, 64, HEADER_BG, firmware=False)
    lcd.draw_text("PENTAX K-5 II", 12, 8, fg=INK, bg=HEADER_BG)
    lcd.fill_rect(0, 64, LCD_W, 2, SEP, firmware=False)

    row_h = 74
    top = 78
    for i, (name, vals) in enumerate(state.items):
        y = top + i * row_h
        selected = (i == state.sel)
        if selected:
            lcd.fill_rect(0, y - 6, LCD_W, GH + 12, HILITE_BAR, firmware=False)  # reconstructed bar
        bg = BG_HL if selected else BG_T
        lcd.draw_text(name, 16, y, fg=INK, bg=bg)
        if vals is not None:
            val = state.value_str(name)
            vx = LCD_W - 16 - lcd.text_width(val)
            lcd.draw_text(val, vx, y, fg=INK, bg=bg)


def _render_about(state, lcd):
    lcd.fill_rect(0, 0, LCD_W, 64, HEADER_BG, firmware=False)
    lcd.draw_text("ABOUT P3NTAX", 12, 8, fg=INK, bg=HEADER_BG)
    lcd.fill_rect(0, 64, LCD_W, 2, SEP, firmware=False)
    lines = ["P3NTAX K-5 II", "FIRMWARE MOD", "RENDERED BY", "ORIGINAL ROM", "PRESS ESC"]
    for i, t in enumerate(lines):
        lcd.draw_text(t, 16, 92 + i * 74, fg=INK, bg=BG_T)


# ------------------------------------------------------------------ display scaling / screenshot
def integer_scale(fb, max_w, max_h):
    """Nearest-neighbour INTEGER upscale of the framebuffer to fit (max_w, max_h)."""
    s = max(1, min(max_w // LCD_W, max_h // LCD_H))
    if s == 1 and (max_w < LCD_W or max_h < LCD_H):
        return fb, 1
    return np.repeat(np.repeat(fb, s, axis=0), s, axis=1), s


def overlay_provenance(rgb, prov, scale):
    """Tint RECONSTRUCTED pixels (prov == False) red, for the debug overlay.  Does NOT touch the FB."""
    big = np.repeat(np.repeat(~prov, scale, axis=0), scale, axis=1)
    out = rgb.copy()
    out[big, 0] = np.clip(out[big, 0].astype(int) + 70, 0, 255)
    out[big, 2] = np.clip(out[big, 2].astype(int) - 40, 0, 255)
    return out


def fb_to_rgb(fb):
    return np.stack([fb, fb, fb], axis=-1).astype(np.uint8)


def save_screenshot(fb, path=None):
    from PIL import Image
    if path is None:
        path = f"p3ntax_screenshot_{datetime.datetime.now():%H%M%S}.png"
    Image.fromarray(fb_to_rgb(fb)).save(path)
    return path


# ------------------------------------------------------------------ Tk application
def launch():
    import tkinter as tk
    from PIL import Image, ImageTk

    glyphs = FirmwareGlyphCache()
    lcd = LCD(glyphs)
    state = CameraState()

    DISPLAY_SCALE = 1                       # integer upscale of the 640x480 LCD for the window
    root = tk.Tk()
    root.title("P3NTAX Virtual Camera — K-5 II")
    root.configure(bg="#0a0a0a")

    # The LCD is shown in a Label (reliable on some older system Tk builds, where
    # Canvas.create_image can fail to paint).  Fixed integer scale -> no window-size timing issues.
    lcd_view = tk.Label(root, bd=0, bg="#0a0a0a")
    lcd_view.pack()
    status = tk.Label(root, bg="#0a0a0a", fg="#8fef8f", anchor="w",
                      font=("Menlo", 11), text="  rendering first frame with firmware glyphs…")
    status.pack(fill="x")

    st = {"debug": False, "photo": None, "last_render_ms": 0.0, "fps": 0.0,
          "last_t": time.time(), "scale": DISPLAY_SCALE}

    def redraw(force=False):
        try:
            t0 = time.perf_counter()
            if state.dirty or force:
                render(state, lcd)
                state.dirty = False
                st["last_render_ms"] = (time.perf_counter() - t0) * 1000.0
            s = max(1, int(st["scale"]))
            scaled = np.repeat(np.repeat(lcd.fb, s, axis=0), s, axis=1) if s > 1 else lcd.fb
            rgb = fb_to_rgb(scaled)
            if st["debug"]:
                rgb = overlay_provenance(rgb, lcd.prov, s)
            img = ImageTk.PhotoImage(Image.fromarray(rgb))
            st["photo"] = img
            lcd_view.configure(image=img)            # Label reliably paints the image
            now = time.time()
            dt = now - st["last_t"]; st["last_t"] = now
            if dt > 0:
                st["fps"] = 0.8 * st["fps"] + 0.2 * (1.0 / dt)
            if state.screen == SCREEN_FW and state.fw_last:
                r = state.fw_last
                # the firmware-execution debug panel (P3NTAX — FIRMWARE EXECUTION)
                status.config(fg="#8fef8f",
                    text=f"  FIRMWARE EXEC  event={r['key']}  handler=0x1061152a  "
                         f"insns={r['insns']}  sel {r['before']}→{r['after']}  "
                         f"leaf-isKey={r['leaf_calls']}  (GENUINE — firmware decided)   [Esc] back")
            elif state.screen == SCREEN_FW:
                status.config(fg="#8fef8f",
                    text="  FIRMWARE MENU — selection driven by original handler 0x1061152a.  "
                         "[↑↓] execute firmware   [Esc] back")
            else:
                ov = "  [M] OVERLAY ON" if st["debug"] else ""
                status.config(fg="#8fef8f",
                    text=f"  {state.screen}   {s}x   render {st['last_render_ms']:.1f} ms   "
                         f"~{st['fps']:.0f} fps   fw glyphs: {glyphs.firmware_glyphs_rendered}{ov}"
                         f"   [F] firmware menu  [↑↓][←→][Enter/Esc][+/-][M][S][Q]")
        except Exception as ex:
            import traceback; traceback.print_exc()
            status.config(text=f"  render error: {ex}")

    def on_key(e):
        k = e.keysym.lower()
        if   k == "up":     state.up()
        elif k == "down":   state.down()
        elif k == "left":   state.left()
        elif k == "right":  state.right()
        elif k == "return": state.select()
        elif k == "escape": state.back()
        elif k == "m":      st["debug"] = not st["debug"]
        elif k == "f":      state.enter_fw()        # open the GENUINE firmware menu
        elif k in ("plus", "equal", "kp_add"):   st["scale"] = min(3, st["scale"] + 1)
        elif k in ("minus", "kp_subtract"):      st["scale"] = max(1, st["scale"] - 1)
        elif k == "s":
            path = save_screenshot(lcd.fb)
            status.config(text=f"  saved {path}")
            root.after(1200, lambda: redraw(force=True))
            return
        elif k == "q":
            root.destroy(); return
        redraw()

    root.bind("<Key>", on_key)

    # paint the first frame BEFORE handing control to the event loop, so the window is never blank
    print("P3NTAX Virtual Camera: window opening; rendering first frame with firmware glyphs…",
          flush=True)
    redraw(force=True)
    root.update()                                   # force the first paint on the old system Tk
    print(f"first frame drawn ({glyphs.firmware_glyphs_rendered} firmware glyphs, "
          f"{st['last_render_ms']:.0f} ms). Use arrow keys; Q to quit.", flush=True)
    root.mainloop()


if __name__ == "__main__":
    launch()
