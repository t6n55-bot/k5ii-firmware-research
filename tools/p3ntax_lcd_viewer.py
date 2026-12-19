#!/usr/bin/env python3
"""p3ntax_lcd_viewer.py — M16 optional viewer: shows the plane the ORIGINAL firmware draws into and
sends button events to the firmware UI runtime.  The viewer draws nothing itself: every pixel on screen
is the index map of VRAM (value -> gray) written by the firmware renderer.  Status line shows the
firmware's own result (instructions, selection, page) after each event.

Keys: arrows = UP/DOWN/LEFT/RIGHT, Return = OK, Escape = MENU, o = reopen, i = idle, q = quit.
Run with the Tk-9 venv:  .venv/bin/python p3ntax_lcd_viewer.py
NOTE: a key event makes the firmware redraw (~9 s of emulation); the window blocks meanwhile.
"""
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tkinter as tk
import p3ntax_lcd as L

KEYS = {"Up": "UP", "Down": "DOWN", "Left": "LEFT", "Right": "RIGHT", "Return": "OK", "Escape": "MENU"}


class Viewer:
    def __init__(self):
        self.root = tk.Tk(); self.root.title("P3NTAX virtual LCD — firmware-rendered (index map)")
        self.status = tk.StringVar(value="bringing the display up with firmware module inits ...")
        self.label = tk.Label(self.root); self.label.pack()
        tk.Label(self.root, textvariable=self.status, anchor="w", justify="left").pack(fill="x")
        self.root.bind("<Key>", self.on_key)
        self.tmp = os.path.join(tempfile.gettempdir(), "p3ntax_lcd_view.png")
        self.root.after(50, self.start)
    def start(self):
        self.lr = L.LCDRuntime(); self.rt = self.lr.rt
        s = self.rt.open(); self.refresh(f"SHOW {s['status']} ({s['insns']} insns)")
    def refresh(self, note):
        info, px = self.lr.frame("view"); self.lr.lcd.reset_plane_stats()
        try: self.lr.lcd.write_colour_png(px, self.tmp, over_black=True)   # firmware LUT (M17), over black
        except RuntimeError: L.LCD.write_indexmap_png(px, self.tmp)       # no LUT -> index map
        self.img = tk.PhotoImage(file=self.tmp); self.label.configure(image=self.img)
        ok, why = L.LCD.verify_frame(info)
        self.status.set(f"{note} | page={self.rt.page_name()} sel={self.rt.selection} | firmware writes={info['firmware_writes']} "
                        f"writers={len(info['writer_pcs'])} PCs | frame {'VERIFIED firmware-rendered' if ok else 'NOT verified: ' + ';'.join(why)}")
        self.root.update_idletasks()
    def on_key(self, ev):
        if ev.keysym == "q": self.root.destroy(); return
        if ev.keysym == "o": s = self.rt.open(); self.refresh(f"reopen {s['status']}"); return
        if ev.keysym == "i": e = self.rt.idle(); self.refresh(f"idle {e['status']}"); return
        name = KEYS.get(ev.keysym)
        if not name: return
        self.status.set(f"{name}: firmware handling the event + redraw ..."); self.root.update_idletasks()
        e = self.rt.press(name)
        self.refresh(f"{name} -> {e['status']} ({e['insns']} insns)" + (" [transition]" if e['onOpen'] else ""))


if __name__ == "__main__":
    Viewer().root.mainloop()
