# K5II — M63: the playback information pages and the tampered-owner mark, the resize unit's remaining fields, block B

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-20. Items 1–3 of `K5II_M63_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §50. Module `p3ntax_m62.py` (M63 probes added; no new module).

## 0. Result in one paragraph

The playback screen's four display modes are now all executed: standard (M62), **no information** (the picture alone, OSD transparent),
**detailed information** (two sub-pages, scrolled with DOWN / UP = switch codes 0x12 / 0x11) and **histogram**, which the firmware
computes in software, sample by sample through its floating-point library (> 128 M instructions without finishing on the model's planes).
The key that cycles them is **switch code 0x09 = INFO** (standard → histogram → detailed → none → standard, 2.4 s latency), found by a
sweep and confirmed from the no-information mode.  The negative owner case is closed end to end: a copy of the footage with one byte of
the EXIF Artist field changed leaves the firmware's verifier at "present, not verified", the copyright sub-page builder derives the flag,
and on a pad-driven page change the panel shows the **yellow warning triangle (icon 0x12a) next to the photographer name** — the clean
card shows nothing there (the only differing region of the frame).  The resize unit's op-code table is decoded (27 codes; only the
OSD op 0 and the planar op 2 occur in playback); the e-dials in playback drive the **zoom view** (rear dial) and the **navigation view**
(front dial) through zoom jobs that use the unit's second output mode (+0x2c set, a 10 240-wide destination) whose geometry stays
UNKNOWN — their OSD is right, their picture area not.  Block B is the **TV encoder**: NTSC 262 lines / 858 samples or PAL 312 / 864
from the Video Out setting through the settings bridge, programmed at display-on and fed at every page flip.

## 1. Item 1 — the information pages, the INFO key, the tampered owner field

### 1.1 The four display modes (EXECUTED, `_m63m1` / `_m63m3`, `_m62p7/p9`)

The playback screen's four display modes (this+0x1ec, restored from settings id 0x120, `P3NTAX_PLAY_INFO_MODE`):

| mode | page function | what the panel shows (model runs) |
|---|---|---|
| 0 | `0x102de322` standard | the picture with the info bar (JPEG, 1/, F, ISO) and the pad icon — M62 (`_m62p7`) |
| 1 | `0x102de542` histogram | the picture with the info bar (no pad icon) is presented first (`_m63m1` 45 899 ms), then task 50 computes the histogram **in software**, sample by sample through the floating-point library (`0x105b38e2..0x105b3a50` → `0x106ecb5e / 0x106ecdd4 / 0x106ed004 / 0x106ed2a4`), well over 100 M instructions on the full-size planes — `_m63m1b` (140 M budget) did not reach the page |
| 2 | `0x102de9fa` detailed information | two sub-pages (this+0x1f5): shooting information / copyright — M62 (`_m62p8/p9`) |
| 3 | `0x102dfc36` no information | the picture alone, the OSD plane fully transparent (`_m63m3`, flip at 45 892 ms; `K5II_M63_playback_no_info_640x480.png`) |

### 1.2 The key that cycles the mode (`_m63k1`)

* STATIC: the playback screen family (0x102d0000..0x102e8000) compares the key record's word +8 only with 6 (51 sites), 3 (1) and 0
  (8) — an event kind, not a switch code; the mode transition `0x102de020` acts on kind 6 with the mode and the two state bytes
  +0x1f0 / +0x1f5.
* EXECUTED (`_m63k1`, a sweep of the unnamed switch codes 0x08, 0x09, 0x0c.. at 5 s intervals in playback, the picture model on):
  the dispatcher saw the mode go **0 → 1 at 55 367 ms — 2.4 s after switch code 0x09** (0x08 at 48 s changed nothing); the histogram
  computation then took the rest of the budget.  `_m63k2` (mode 3 preset, 0x09 at 48 s and 56 s): **3 → 0 at 50 367 ms** (the standard
  page with the info bar presented at 50 387 ms) and **0 → 1 at 58 367 ms**.  So **INFO = switch code 0x09** and the cycle runs
  standard → histogram → detailed information → no information → standard, with the firmware's 2.4 s latency of the key path (M46).

### 1.3 The tampered owner field (EXECUTED, `_m63t1`)

* The hashed owner fields of the footage are the EXIF **Artist** tag (14 bytes at file offset 294; SHA-1 <artist-digest>, M59's "14-byte
  field") and **Copyright** (15 bytes at 330; <copyright-digest>); the digests are found by the offline check (R56a / R61a).  A copy of the JPEG
  card (`test_footage_jpg_tampered`) has one byte of the Artist field changed (case flip of its first character).
* `_m63t1/t2` (mode 2 and the copyright sub-page preset): the verifier leaves fileinfo+0x108 at **2** (the "verified" write `0x1064665e`
  is the only code that runs in the clean run and not here), the info object's word 66 = 2, the builder derives **flag 1** for the
  photographer icon and 0 for the copyright one, and the icon element receives it: the virtual call of `0x104040a4` lands in
  `0x101fa158(element, flag)` — store the flag at element+8, raise the dirty byte element+9 (`0x101f8f70`).  But the presented frames and
  the final OSD buffers of t1 were byte-identical to the verified run's: with the sub-page preset at screen creation the page is not
  recomposed after the builder runs.
* `_m63t3` vs `_m63c3` (tampered / clean card, mode 2, **DOWN = switch code 0x12 at 50 s → the copyright sub-page at 52 370 ms, UP =
  0x11 back at 62 370 ms**): the builder runs on the page change with flags 1 / 0 (clean: 0 / 0) and the presented sub-page frame of the
  tampered run differs from the clean one in exactly one region, (194, 131)–(238, 173) — the 48 × 48 icon cell of element 0x03320012
  with 1 368 more opaque OSD pixels: **the warning triangle next to the photographer name** (`K5II_M63_owner_warning_icon_tampered.png`,
  the region alone, enlarged 4×; the page itself carries the owner names and stays in `m21_traces/`).  The copyright icon stays hidden
  (its field verifies).  The camera marks an edited owner field on the information display — EXECUTED end to end (the file's bytes →
  the SHA-1 record → the verifier → the info object → the builder → the icon element → the OSD plane).

## 2. Item 2 — the resize unit's remaining fields (STATIC + EXECUTED)

* op-code table `0x1078df90` (27 entries, STATIC, corrected): op 0 → ctrl 0 (the OSD plane job), 1 → 0x200, 2 → 0x410 (the planar
  sample jobs), 3 → 0x630, 4 → 0x820, 5 → 0xa30, 6 → 0xc20, 7 → 0xe20 (+flag), 8..22 → 0x1041..0x1067 (3 × 5 variants), 23..26 →
  0x1273/0x1277/0x1274/0x1278.  Only ops 0 and 2 occur in playback (`_m62p4/p7`, `_m63z1`).
* per-channel mode fields +0x04 (desc +0x38..+0x43) and +0x06 (desc +0x62..+0x68), the phase words +0x10/+0x12, the coefficient block
  +0x50.. (written only when desc+0x6c is set), +0x2c/+0x2e (desc +0x54/+0x56: 1/4 for the OSD job), +0x70..+0x78 (desc +0x58..+0x60)

* **The e-dials in playback (EXECUTED, `_m63z1`; `P3NTAX_DIAL_SCRIPT` 50 s byte 10 = 1, 56 s = 2, 64 s byte 9 = 1, 70 s = 2, 78 s = 1):**
  byte 10 (the rear dial, M56's "page dial") zooms: 2.4 s after the first step the firmware flips the **zoom view** — the picture fills
  the whole 640×480 frame (no black bands), the OSD carries the zoom gauge (top) and the magnifier gauge (bottom); byte 9 (the front dial)
  at 78 s brings the **navigation view** — a reduced picture at the bottom left with the green frame of the zoomed region and left /
  right arrows.  72 transfer jobs in all.  The zoom chain (STATIC+EXECUTED registers): a job on the full-size planes with a source
  offset inside the Y plane (0xe44e3e0 = row 11), ratio 0x7b / 0x111 (horizontal 0.48 — an up-scale, vertical 1.07), +0x18/+0x1a =
  2048 × 3040 for luma but 5120 × 1520 for chroma, destination pitch 10 240 / 5 120, and the field **+0x2c = 4 (luma) / 2 (chroma)**;
  the next job reads the result at a *different* address (0x10132450, 5120 × 3840 at pitch 10 240, ratio 0x200) and three 1:2 halvings
  follow (2560 × 1920 → 1280 × 960 → 640 × 480 → chroma 320 × 240) into the compose buffer.  So the op-2 job has a second output mode in
  which +0x2c/+0x2e (desc +0x54/+0x56; 1 / 4 for the OSD job, 0 for the display chain) expand the output — the geometry of that mode
  (a 10 240-wide canvas written at an offset, +0x18 not the plain destination width) is **UNKNOWN**: the M62 model renders these jobs
  as noise.  The second dial step (byte 10 = 2) runs the chain again from a source offset 0xe4496e0 (row 7) with ratio 0xf6 / 0x181 and
  +0x18 = 5120 × 2160.  Panel images of the zoom view and the navigation view: `m21_traces/m62_panel_m63z1_3.png`, `_7.png` (OSD
  EXECUTED, picture area invalid).

## 3. Item 3 — block B, the video output (STATIC + EXECUTED register log)

* `0x1069d5f8(obj, standard)` programs the encoder timing at display-on: standard 0 → `0x1069dc50(0)` (register 0x40040b06 bit 0),
  9/8, 3, **262 lines (0x106)**, **858 samples (0x35a)**, 0x11, 0x11, 0x7a; standard 1 → bit 1, **312 lines (0x138)**, **864 samples
  (0x360)**, 0x16, 0x16, 0x84 — NTSC (525/60: 262.5 lines per field, 858 samples per line at 13.5 MHz) and PAL (625/50: 312.5 / 864).
  The run's log (`_m61i7`, 32.01 M, task 58) shows the NTSC set: 0x40040908 = 0x908, 0x4004090a = 3, 0x40040910 = 0x106, 0x40040912 = 0x35a,
  0x40040920 = 0x1100 → 0x1111, 0x40040922 = 0x7a.
* The caller `0x104a94e2(obj, standard)` is the display driver's output set-up (six UI / driver callers).  The standard comes from the
  **settings bridge `0x10224620`** (a 28-case notifier, jump table `0x1070cffc`): case "video out" compares the new value this+0xbb with the
  cached this+0xb7 and calls the driver with **0 = NTSC, 1 = PAL**; the driver-level path `0x104aebd8` re-reads it through `0x104af9a8`.
  The settings id behind this+0xbb (the Set-up menu's Video Out item) was not followed (M64 #5).
* Block B's image layer (bases 0x40040818/1c/20, pitches 640/320) and OSD plane (0x400408c8, pitch 720) are programmed at every page
  flip alongside block A (M36/M47), and the resize unit fills them from the compose buffer at 576×432 (32, 24) / 648×432 (M62) — the
  firmware renders the TV picture permanently; whether the encoder output is enabled (0x40040802 = 0x8040 at display-on) depends on
  a cable-detect / setting path not followed (UNKNOWN).

## 4. What this does not prove

The histogram page was never drawn (the software loop did not finish within 128 M instructions on planes the model does not
materialise; whether it terminates on real data is UNKNOWN).  The zoom / navigation views' picture areas are the model's noise: the
unit's expanded output mode (+0x2c/+0x2e, destination pitch 10 240) is not understood.  Which physical button is switch code 0x09 is
INFERRED from its effect (it cycles the information display, the INFO button's documented role); 0x08 and the codes 0x0c.. showed
nothing in playback within the sweep's budget.  The TV encoder's enable (cable detect, the Video Out setting id) was not followed.
The icon's draw path between the dirty byte and the OSD plane was observed only through its result.

## 5. Host steps and models that changed

* `p3ntax_m62.py` (no new module): observe-only probes `mode_log` (the page dispatcher 0x102de198: mode, sub-page, +0x1f0),
  `trans_log` (0x102de020 with the key record's words) and `vslot_log` (the owner-mark setters' virtual calls); nothing else changed.
* Host data: `test_footage_jpg_tampered/` — a copy of the JPEG card with one byte of the newest file's EXIF Artist field changed (a
  private copy of the user's own files; nothing is written to the camera).
* Runs: `_m63m1/m1b` (mode 1), `_m63m3` (mode 3), `_m63k1` (key sweep), `_m63k2` (INFO from mode 3), `_m63z1` (e-dials), `_m63t1/t2`
  (tampered card, sub-page preset), `_m63t3` / `_m63c3` (tampered / clean card, DOWN / UP).

## 6. Tests and files

Tests R61a (op table, TV encoder constants, settings bridge, owner-field offsets — STATIC), R61b (INFO key and modes, no-info frame,
zoom jobs — `_m63k1/k2/m3/z1`), R61c (the tampered-owner icon — `_m63c3/t3`) in `p3ntax_rtos_tests.py`; suite 148/148.  Images:
`K5II_M63_playback_no_info_640x480.png` (mode 3), `K5II_M63_owner_warning_icon_tampered.png` (the icon cell of the tampered run's
copyright sub-page, 4×).  Next: `K5II_M64_RESEARCH_BACKLOG.md`.
