# K5II GUI rendering — Phase 3: the P3NTAX Virtual Camera (M7)

**An interactive desktop app that simulates the K-5 II rear LCD and renders a Pentax-style menu using
the original firmware's own glyph-drawing code.** The displayed text pixels are produced by executing
Fujitsu FR instructions out of the camera's firmware ROM — not by host system fonts. 2026-10-21.
Offline only: ROM image + private emulated RAM. No camera writes, no modified/flashed firmware.

**VERIFIED** = read/executed in the emulator. Honesty labels are kept throughout (firmware-rendered
vs reconstructed), and the app has a built-in overlay (press **M**) that tints every reconstructed
pixel so the split is visible at runtime.

---

## Task A — the genuine firmware STRING renderer now runs (bonus criterion ✅)

Phase 2 drew one glyph at a time with the firmware blitter `0x104835ca`, but laid the glyphs out in
Python. Phase 3 executes the firmware's **own** string routine `0x10483544`, which reads a
NUL-terminated string from RAM, looks up each glyph, calls the blitter, **and advances the X cursor
itself** (`0x104835b0: X += 0x18`). So the character layout is now firmware code, not our harness.

Recovered calling convention (by tracing):

| reg / slot | meaning |
|---|---|
| `r4` | display context (unused offline → 0) |
| `r5` | pointer to NUL-terminated ASCII (chars `0x20`–`0x86`) |
| `r6` | X in **character cells** (firmware ×24) |
| `r7` | Y in **character cells** (firmware ×48) |
| `[r15]` | framebuffer base |
| `[r15+6]` | stride (u16) |
| `[r15+14]` | foreground palette index (u16) |
| `[r15+18]` | background palette index (u16) |

Result (`p3ntax_firmware_strings.py` → `p3ntax_firmware_strings.png`), all **clean halts**:

| string | firmware pixel writes | glyphs | insns |
|---|---|---|---|
| `PENTAX K-5 II` | 14 976 | 11 | 145 796 |
| `P3NTAX` | 6 912 | 6 | 69 481 |
| `IMAGE TONE` | 11 520 | 9 | 113 092 |
| `ISO 100` | 8 064 | 6 | 79 975 |

### Two emulator bugs the string routine exposed (both fixed; regression intact)

Getting `0x10483544` to run end-to-end required fixing two real FR-semantics bugs in `fr_emu.py`.
Each was invisible to the earlier single-glyph path and only surfaced once a routine made a **nested
call** inside a loop:

1. **Delayed-call return address.** For `call:d` / `call @ri:d`, the emulator set `RP = PC+2` (the
   delay-slot address) instead of `PC+4` (the instruction after the delay slot). The glyph call
   returned one slot early.
2. **`STM` register-bit order is reversed vs `LDM`.** On FR, `STM` and `LDM` encode the *same*
   register set with *opposite* bit orders so the push/pop round-trips: for the R8–R15 group, **STM**
   maps bit7→R8 … bit0→R15, while **LDM** maps bit0→R8 … bit7→R15. Thus `stm 0x8fe0` and `ldm 0x8d07`
   both mean `{R8,R9,R10}`. The emulator used LDM's mapping for both, so the glyph routine's
   `stm (r10,r9,r8)` actually saved **r13/r14/r15** and its closing `ldm (r8,r9,r10)` restored
   garbage. Across the nested glyph call this clobbered the caller's **string pointer (r9)** and **X
   accumulator (r8)** → the string loop never hit the NUL terminator and ran away. Fix: STM decodes
   `R(start + 7 − k)`.

After the fix: `fr_emu_tests.py` 24/24, `p3ntax_framebuffer_test.py` 10/10, and register preservation
across the glyph call is exact.

---

## Task B — a genuine GUI fill primitive, and the honest blocker

The glyph blitter writes **all 1152 pixels** of a 24×48 cell, including the level-0 **background**
(palette `[bg,0,fg,fg]`, level 0 is opaque). Verified: drawing `I` with `bg=0x55` wrote 832 background
+ 176 outline + 144 ink pixels — i.e. the firmware performs a real, executed **cell-sized rectangle
fill** as part of every character. The app uses this for the firmware text-cell backgrounds.

A *general* `(x,y,w,h)` rectangle/line/highlight-bar primitive, however, lives behind the runtime
**display/plane object** that the firmware constructs at boot (getters like `0x104ac144`). That object
is not reconstructable offline (same blocker documented in Phase 2), so the app's full-width highlight
bar, header band, and separators are **reconstructed in Python and labelled** — never dressed up as
firmware output. We did not over-RE a convincing-but-fake primitive.

---

## Tasks C–E — the app (`p3ntax_virtual_camera.py`)

- **Simulated rear LCD**: a 640×480 8-bit framebuffer (numpy) is the single authoritative source of
  displayed pixels. Nothing is drawn with system fonts.
- **Firmware glyph cache (labelled OPTIMIZATION)**: each distinct `(char, fg, bg)` is rendered **once**
  by the firmware blitter `0x104835ca` into a 24×48 cell, then reused. *The initial pixels of every
  glyph originate from verified firmware execution*; caching only avoids re-executing ~11.7k
  instructions for a glyph already drawn. `test 1b` asserts a cached cell is byte-identical to a fresh
  firmware render.
- **Provenance mask**: a parallel boolean buffer marks which framebuffer pixels were firmware-written.
  The **M** key tints reconstructed (non-firmware) pixels at display time **without modifying the
  framebuffer** (`test 9`).
- **Two screens + state machine** (our own logic, explicitly *not* the firmware's menu code): a Main
  menu (Image Tone / ISO / White Balance / Digital Filter / About P3NTAX, each with a live value) and
  an About P3NTAX screen.
- **Live framebuffer viewer**: integer nearest-neighbour upscaling to the window, a status line with
  render time / FPS / firmware-glyph count, PNG **screenshot export** (S), and the firmware/recon
  overlay (M).

### Keyboard bindings

| key | action |
|---|---|
| ↑ / ↓ | move the menu highlight (wraps) |
| ← / → | change the selected setting's value (wraps) |
| Enter | select / open submenu (opens About) |
| Esc | back to Main |
| M | toggle firmware-vs-reconstructed overlay |
| S | save a PNG screenshot |
| Q | quit |

### Run it (desktop Python 3 with Tk)

```bash
cd interfaces-branch/tools
python3 p3ntax_virtual_camera.py
```

**Dependencies:** `numpy`, `Pillow` (`pip3 install numpy pillow`). Tkinter ships with python.org
Python 3. The window opens at ~656×524 and paints the first frame **before** entering the event loop,
so it is never blank; the terminal prints the first-frame timing and firmware-glyph count.

---

## Task F — verification (`p3ntax_virtual_camera_tests.py`, 18/18 PASS)

Headless suite: firmware execution is real (`1`, `1b`), firmware text reaches the framebuffer with
firmware provenance (`2`, `2b`), navigation works both directions and wraps (`3`, `3b`), settings
change and revert (`4`, `4b`) and actually re-draw (`5`), screen transitions work (`6`), screenshot
export matches the framebuffer exactly (`7`), the framebuffer is 640×480 with integer scaling (`8`),
the overlay doesn't mutate the framebuffer (`9`), and both prior suites still pass (`10`: 24/24,
`10b`: 10/10).

**GUI launch is reported honestly.** The automated probe opens a real Tk window only if a display is
present; in a headless environment it prints `GUI launch: UNVERIFIED` rather than claiming success.
(The automated run in headless is UNVERIFIED; interactive launch on a desktop was exercised
separately.)

### Performance (measured)

| metric | value |
|---|---|
| cold first frame (firmware renders the needed glyphs) | ~1.35 s |
| frame right after navigation (a few new glyphs) | ~128 ms |
| fully-cached redraw (interactive steady state) | ~0.2 ms |
| peak resident memory (during the cold glyph build) | ~1.6 GB |

The ~1.6 GB peak comes from the cold cache build: each glyph render spins up a fresh emulator that
reloads the 8 MB ROM. Steady-state interaction is ~0.2 ms/frame once glyphs are cached. (A future
optimization: share one emulator/ROM image across glyph renders to cut the peak.)

---

## Task G — DOOM feasibility (analysis only; no port attempted)

Two very different questions get conflated, so separate them cleanly:

### (a) DOOM running *inside the desktop app* — **feasible**
The virtual camera is an ordinary desktop Python process. It already owns a framebuffer, a scaling
viewer, and a keyboard event loop. Hosting a software DOOM (e.g. a Python port, or the C engine piped
into the same framebuffer) next to the menu is a normal application-programming task — the "camera"
here is just a themed window. This proves nothing about the hardware; it would be DOOM on a desktop wearing
a K-5 II costume. Worth doing only as a demo, and it must be labelled as such.

### (b) DOOM running *natively on the physical K-5 II* — **NOT established**
Running DOOM on the actual camera requires four things we have **not** demonstrated:

1. **Arbitrary code execution on the camera.** We can *emulate* firmware routines offline, but we have
   no proven path to execute our own code on the device. Firmware updates are checksum-validated, not
   cryptographically signed (see [[k5ii-firmware-auth]]), but boot-time/secure-boot behavior and
   brick-recovery are unknown — so "unsigned ≠ a working, safe code-exec channel."
2. **Memory.** DOOM needs a few MB of writable RAM and a way to load the WAD. We have not mapped free
   RAM, allocator ownership, or any asset-loading route on the device.
3. **Input.** We would need to read the real buttons/dial. Those are owned by the **sub-CPU** and
   bridged over CPUCOM (see [[k5ii-two-processor-cpucom]]); we have not shown we can poll them.
4. **Display ownership.** We would need to take over the LCD plane. The framebuffer address comes from
   a runtime display object (`0x104ac144`) that is constructed and owned by the firmware's display
   stack; we have only ever written to a *private test buffer* offline, never the camera's live plane.

**Conclusion:** DOOM-in-the-app is feasible and honest *as a host demo*. DOOM-on-the-camera is **not
feasible to claim** today — none of code-exec, memory, input, or display ownership on the device has
been established. The emulator makes the *rendering* math reproducible offline; it does not grant
control of the hardware.

---

## Deliverables

| file | what |
|---|---|
| `p3ntax_virtual_camera.py` | the interactive app (engine + Tk UI) |
| `p3ntax_firmware_strings.py` / `.png` | genuine firmware string-renderer output (Task A) |
| `p3ntax_virtual_camera.png` | Main menu frame (engine render) |
| `p3ntax_virtual_camera_tests.py` | 18-test headless suite + perf/memory + GUI probe |
| `fr_emu.py` | emulator (delayed-call RP + STM bit-order fixes) |
| `p3ntax_framebuffer.py` | firmware glyph blitter wrapper (Phase 2, reused) |

## Boundary

Offline only. No camera writes, no modified installable firmware, no flashing, no persistent
calibration changes. Original firmware image + private emulated RAM only.
