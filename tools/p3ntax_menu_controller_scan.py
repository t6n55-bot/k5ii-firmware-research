#!/usr/bin/env python3
"""p3ntax_menu_controller_scan.py — M9.2 structural search for a consumer-menu controller.

Reproduces the progressively-sharper filters used to hunt the Rec/Playback/Setup/Custom photography-menu
controller in the firmware (which carries no string/class-tag anchor). Read-only, offline.

Result (see K5II_photo_menu_controller_M9_2.md): the filters surface credible app-layer UI controllers
with instruction-level evidence, but none is *confirmable* as the photography menu statically — the
UI framework is uniformly C++-virtual, so the generic MI-dispatch idiom cannot distinguish an
event->isKey() call from a widget/resource virtual call. Final identification needs a runtime anchor.
"""
from pathlib import Path
import collections

BASE = 0x10000000
b = Path('k5ii.rom').read_bytes()
SERVICE = range(0x1060c000, 0x10615000)   # the executed Development/service-menu family


def seq(o, n):
    return [(b[o + 2 * k] << 8) | b[o + 2 * k + 1] for k in range(n)]


def has_nav(s, e):
    """load a field from @(r13,rThis), ±1 it, store back to the SAME offset (selection-nav)."""
    q = seq(s, (e - s) // 2)
    for i, w in enumerate(q):
        if (w >> 8) == 0x10:                      # st rSel,@(r13,rThis)
            ts = w & 0xff; back = q[max(0, i - 10):i]
            inc = any(((v >> 8) == 0xa0 and (v & 0xf) == (ts & 0xf)) or
                      ((v >> 8) == 0xa1 and (v & 0xff) == (0xf0 | (ts & 0xf))) for v in back)
            if inc and (0x0000 | ts) in back:
                return True
    return False


def has_mi_call(s, e):
    """the MI adjustor virtual-call idiom `extsh r4 ; ld @(4,r12),r12` (used by event->isKey AND by
    widget/resource virtual calls — it does NOT by itself prove key handling)."""
    for o in range(s, e - 4, 2):
        if b[o] == 0x97 and b[o + 1] == 0xa4 and b[o + 2] == 0x00 and b[o + 3] == 0xcc:
            return True
    return False


def main():
    entries = [o for o in range(0, len(b) - 1, 2) if (b[o] << 8 | b[o + 1]) == 0x1781]
    entries.append(len(b))
    nav, nav_mi = [], []
    for i in range(len(entries) - 1):
        s = entries[i]; e = min(entries[i + 1], s + 0x500)
        if has_nav(s, e):
            nav.append(s + BASE)
            if has_mi_call(s, e):
                nav_mi.append(s + BASE)
    print(f"functions with selection-nav (load/±1/bound/store-back): {len(nav)}")
    print(f"  ... that also contain the MI virtual-call idiom:        {len(nav_mi)}")
    app = [c for c in nav_mi if c not in SERVICE]
    print(f"  ... in the app layer (outside the service-menu family): {len(app)}")
    for c in app:
        print(f"     0x{c:08x}")
    print("\nNote: the MI idiom is generic virtual dispatch, so these are CANDIDATES, not confirmed")
    print("menu controllers. 0x10271d42 = resource-driven singleton widget ctrl (IDs 0x01250013/");
    print("0x01120000); 0x10203bdc = animation/transition state machine (vt 0x106f4114 slot5);")
    print("0x1053bac2 = capture control (refs video-ISO gate 0x104f786e). None confirmable as the")
    print("Rec/Play/Setup/Custom menu without a runtime anchor + resource-name map.")


if __name__ == "__main__":
    main()
