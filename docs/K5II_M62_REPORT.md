# K5II — M62: the picture on the panel, the unit's output format, the verified-owner mark

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-20. Items 1–3 of `K5II_M62_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §49. Module `p3ntax_m62.py` (on top of `p3ntax_m61.py`).

## 0. Result in one paragraph

The playback picture reaches the panel through a unit the models had never driven: the **transfer / resize unit 0x400f0000** (group-interrupt
bit 12; its twin 0x40020000 at bit 11).  Its driver programs, per plane, a destination size and a source : destination ratio in 8.8 fixed
point; after the preview is cropped by the 2D engine the unit places it as 640×420 inside a 640×432 black background frame, the display
server copies that frame into its compose buffer (the bottom 48 rows stay black for the info bar) and into the standby image pair, and
flips.  The firmware then decodes the **main 4928×3264 image at 1:1** — the decode command carries no scale, only the sampling-class and
4:2:2→4:2:0 conversion bits — and the unit reduces it in **four passes** (4672×3104 → 2400×1600 → 1248×832 → 640×420) into a second
background frame, which is composed and flipped the same way; block B receives the compose buffer as 576×432 at (32, 24), a second output
with a safe border.  An opt-in model of the unit (PIL resize; the main image's 24 MB of planes decoded from the JPEG stream at 1/4 size
instead) runs the whole chain, and the composed panel — image layer under the OSD with the firmware LUT's alpha — shows the picture with
the playback info bar (`K5II_M62_playback_screen_640x480.png`; pixels RECONSTRUCTED, geometry / compose / OSD EXECUTED).  The verified-owner
fields are read at exactly two ROM sites, in the builder of the playback screen's detailed-information page (display mode 2, restored from
settings id 0x120): a field that reads 2 ("present but not verified") shows the **warning-triangle icon 0x12a** next to the photographer /
copyright-holder name — the camera marks edited owner fields.  With the preset display mode the builder runs on the footage and derives
flags 0 / 0 (both fields verified), while the unit makes a 192×124 thumbnail for the page.  Along the way: the vector-24 unit map (18
units; 0x40150000 is the JPEG encoder), the LITE switches that remove M61's slowdown, and a model bug that clobbered the kernel's vector
table (chroma planes written to address 0) before the one-plane-per-job version.

## 1. Item 1 — the display frame to the panel

### 1.1 The controller's two blocks (STATIC + EXECUTED register log)

| register (block A; block B = +0x800) | meaning | evidence |
|---|---|---|
| +0x18 / +0x1c / +0x20 | image layer Y / Cb / Cr bases (physical; RAM at +0xc0000000) | every page flip programs them (`0x1069ca6e` family, task 2) |
| +0x24 / +0x26 | Y pitch 640 / chroma pitch 320 | written once at display-on (30.8 M) |
| +0x10 / +0x12 | image layer control (0x4100 / 0x83) | display-on sequence |
| +0xc8, +0xc0 / +0xc2 | OSD plane base (8 bpp, LUT 0x40040400), control 0x4000 / 0x80 | M17 / M47 |
| +0x28 | apply (bit 31) — display on / hold | M36 / M47 |
| +0x60, +0xd0..+0xee | 0x7fff + 16 x 0xffff at display-on, 0 at hold | — |

The pairs the firmware keeps (M36): image layer live `0x1d5f200/0x1daa200/0x1dbce00`, standby `0x1ceea00/0x1d39a00/0x1d4c600` (Y 307 200 bytes,
Cb/Cr 76 800 — a 640x480 4:2:0 planar frame); OSD plane A `0x1e1aa00` / `0x1dcfa00`.  The display server composes the image layer in a
working buffer `0x1aa9600` (Y+Cb+Cr contiguous, copied as one 640x720 block) and the OSD in `0x1b19e00`, then 2D-copies both into the
standby pair and programs the bases (the page flip).

### 1.2 The chain after the decode (EXECUTED, `_m62p1` / `_m62p4`; model `_m62p7`)

The decoded planes reach the panel through three engines, and the one that was missing is the **transfer / resize unit 0x400f0000**
(group-interrupt bit 12, handler `0x1051f53e`; a second instance of the same block sits at 0x40020000, bit 11 — the complete bit → unit map
of the vector-24 dispatcher `0x1052010c` is in §49).  Its driver `0x105259ac` (task 23) programs it from a 0x70-byte descriptor:

| register | meaning | evidence |
|---|---|---|
| +0x02 | operation code (table `0x1078df90`, 27 codes; 0x410 = planar sample copy/scale, 0 = the 8-bpp OSD plane) + start bit 14 | driver / `_m62p4` |
| +0x30 / +0x40 | source / destination plane address (physical, & 0x3ffffff0; one plane per job) | setters `0x1069555a` / `0x106955a2` |
| +0x18 / +0x1a | **destination** width / height | the main-image job: 4672 x 3104 with the ratio below |
| +0x14 / +0x16 | **source : destination ratio, 8.8 fixed point** (0x100 = 1:1; 0x10e = 4928/4672; 0x11c = 640/576) | all 27 jobs |
| +0x20 / +0x22 | source / destination pitch | the OSD job: 640 → 720 (plane B) |
| +0x10 / +0x12, +0x50.., +0x70.. | filter phase / coefficients (not modelled) | — |
| +0x0a / +0x0c | interrupt enable / status (bit 15) | handler |

The 27 jobs after the decode (`_m62p4`, all by task 23, each plane separately):

1. the preview's cropped frame (`0x1013b120`, 640 x 424 / chroma 320 x 212) → **640 x 420** at row 6 of the 640 x 432 black background
   frame (`0x1019e730` + 6 x 640; chroma at row 3) — ratio 0x100 / 0x102;
2. the display server's compose buffer (640 x 480 at `0x1aa9600`) → **576 x 432 at (32, 24)** of block B's image buffer, ratio 0x11c, and
   the OSD plane (640 x 480) → 648 x 432 at (32, 24) of plane B (pitch 720) — block B is a second output with a 32 x 24 safe border
   (INFERRED: the video output);
3. the main image 4928 x 3264 → 4672 x 3104 (`0x10cf2a00`), chroma 2464 x 1632 → 2336 x 1552; → 2400 x 1600 (ratio 0x1f2) / chroma 1200 x 800;
   → 1248 x 832 (0x1ec) / 624 x 416; → **640 x 420** (0x1f3 / 0x1fb) **into row 6 of a new background frame** (`0x128abe30`; chroma at row 3) —
   four passes, each at most 1:2;
4. the compose buffer → block B again (and once more at the auto-off).

Between the passes the 2D engine (M32 model, now recording its programming task) does the rest: task 23 crops the decoded preview into
the 640 x 424 frame; task 26 fills the background frames (Y 4, chroma 0x80), clears the compose buffer (Y 3) and the OSD plane (0x7f),
copies the background frame **to row 0** of the compose buffer (the bottom 48 rows stay black for the playback info bar), copies the
compose buffer (640 x 720 = Y+Cb+Cr) into the standby image pair and the OSD into the standby plane, and task 2 programs the bases
(the page flip).  The firmware shows the preview first (flip at 45 904 ms, apply held at 45 905), then the four-pass main image (hold flip
at 45 934 ms).

### 1.3 The picture on the panel (EXECUTED chain, RECONSTRUCTED pixels; `_m62p7`)

With `P3NTAX_M62_RESIZE=1` the unit model answers every job of the chain (27 after the decode, one plane each; the four main-image passes
from a 1/4-size decode of the stream kept as PIL buffers, the display-size planes written into emulated RAM).  The flip at 45 933 ms then
carries the picture: the standby image pair's Y plane is black on exactly the 48 info-bar rows (30 720 samples of 3) and the 12 border rows
(7 680 of 4) and holds picture samples elsewhere; the composed panel (`compose()`: Y/Cb/Cr at the programmed bases, upsampled chroma, the
OSD plane blended with the per-index alpha of the firmware LUT — the blend rule is RECONSTRUCTED) is `K5II_M62_playback_screen_640x480.png`:
the photograph with the playback info bar (JPEG, 1/, F, ISO) and the navigation icon.  The panel geometry is the controller's 640×480
frame; the picture occupies rows 6..425 (the firmware's 640×420 placement), not the 640×424 of the M61 crop — the unit scales 424 → 420
(ratio 0x102) and the 12 spare rows are split 6 / 6.  The apply bit after this flip is 0 ("hold", M47) until the next present; the auto-off
alarm (60 s after the key) blanks the pairs.

### 1.4 Why `_m61i7` / `_m62p1` showed black

Without the unit model the background frames stay black and the firmware presents them; without pixels the M61 run ended before the
chain.  `_m62p5/p6` (first model version) corrupted the kernel's vector table — the model wrote chroma planes to destination address 0 —
and the next completion was lost (handler 0): a model bug, documented in §49, fixed in the one-plane-per-job version.

## 2. Item 2 — the unit's output format (STATIC + EXECUTED)

* The decode command `0x10521008` (driver mode 1) derives the unit's format bits from two request words: **+0x20 = the source sampling
  class** reported by the header job (1 = 4:2:2, 2 = 4:2:0) and **+0x18 = the requested output layout**.  (1,1) → `0x106900d8(regs, 0)`,
  class 1; (1,2) → `0x106900d8(regs, 0xc0)` — the **4:2:2 → 4:2:0 conversion bits 6–7** of +0xf00 (mask 0xcf31) — class 1; (2,2) → class 2;
  any other pair → the error path `0x105212bc`.
* `0x1069004c(regs, class)` sets bits 8–9 of +0xf00 (mask 0xccf1) through the jump table `0x107c1fe0`: class 1 → 0, class 2 → 0x100,
  class 0 → 0x200, class 3 → 0x300; `0x10690096` is the reverse map (used by the header path to turn the unit's +0x0 bits 0–2 into the class).
* The remaining fields the decode command writes are all 0: bits 1–5 of +0xf00 (`0x1069010c`, mask 0xcfc1 — M61's "scale bits 4–5" are
  part of this field), bit 0 (`0x10690140`), and the +0xf20 fields (`0x106902ee` bit 14, `0x106903f2` bit 1, `0x10690434` bit 0,
  `0x106903be` bits 2–9).  **A decode is always 1:1**; the display reduction is the 2D engine's crop of the preview (M61), not a unit
  scaler.  Bits 10/11 of +0xf00 and bit 10 of +0xf20 (`0x1068ffc0 / 0x1068fff0 / 0x1051c728`) are the bank flags of the two chroma
  plane addresses and of the source (0 for the 0xce.. planes, M61).
* Run `_m61i7` agrees: the preview's SOF sampling is 0x21 (4:2:2), the request carries (+0x20, +0x18) = (1, 2), +0xf00 = 0x40c1 (bits 6–7 set,
  bits 8–9 = 0 = class 1, bit 14 = irq) and the firmware's own 2D copies address the output as Y 640-wide, Cb/Cr 320x240 → **4:2:0 planar,
  pitch = width** (Cb at Y + w·h, Cr at Cb + (w/2)(h/2)).
* The main image IS decoded in playback (`_m62p1` onwards: a second header job with 24 067 sectors, then the decode job with planes
  0xce441020 / 0xcf398020 / 0xcf76dc20 = Y + 4928·3264, Cb + 2464·1632 — 4:2:0 planar at full size), 1:1, right after the preview was shown;
  the reduction to the panel is the resize unit's (§1.2).  The thumbnail job (160×120) is not exercised.

## 3. Item 3 — the verified-owner indicator

### 3.1 STATIC

* The playback info object's words 66 / 67 (+0x250 / +0x254; the copies of fileinfo +0x108 / +0x10c, M61) are read through the field
  getter `0x105a9002` (obj+0x148+4·idx; 275 call sites, 228 with a constant index) at **exactly two sites**: `0x102df974` (idx 0x42) and
  `0x102df98c` (idx 0x43), both in the screen-element builder `0x102df8b8`.
* The builder turns each word into **flag = (value == 2)** (`addn2 #-2; cmp #1; addc`) — i.e. "owner string present but NOT verified"
  (M61: 2 = string present, 1 = digest verified, 0 = not applicable) — and, when field 57 == 1 or `0x102d4338` says so, calls
  `0x104040a4(widget, flagA)` and `0x104040d2(widget, flagB)`: each finds the child element **0x03320012 / 0x03320013** by id (`0x10594c34`)
  and calls its virtual show/hide with the flag; then `0x10404100(widget, obj+0x29c)` / `0x10404222(widget, obj+0x2bd)` spread the two
  owner strings (32 characters each) over one-character text elements `0x03320014..` (`ui_set_text 0x101f756e`), hiding the empty ones.
  Otherwise all four are called with 0 (nothing shown).
* The layout table of the page (ROM `0x10757360`, 103 rows of 20 bytes: id, type, resource, flags, position; root id 0x03320000 type 0x12):
  rows `0x107574c8 / 0x107574dc` make 0x03320012 / 0x03320013 **type-1 icons with resource 0x12a** — the **warning triangle** of the M33
  icon atlas (`assets/graphics/icons/icon_12a_48x48.png`) — beside 0x03320010 / 0x03320011 = icons 0x12d (person with camera =
  Photographer) and 0x12e (person with © = Copyright holder) and the up/down arrows 0xf9 / 0xfa (0x0332000e/f).
* The page is **display mode 2 of the playback screen**: `0x102de198` dispatches on this+0x1ec (0 → `0x102de322`, 1 → `0x102de542`,
  2 → `0x102de9fa` → the builder, 3 → `0x102dfc36`); the mode is restored at screen creation (`0x102dd1a0`) from **settings id 0x120**
  (getter `0x102e66fa..0x102e672e` → `0x1048e632`; the neighbouring id 0x12a has its own getter / setter `0x102e67a6` / `0x102e67be`, also
  used by the init — `_m62p3` preset that one first, to no effect), and `0x102de020` switches it on key records whose code word is 6 (a UI
  key id, not a sub-CPU switch code; which button is UNKNOWN — M63 #1).
* Reading (INFERRED from the facts above): the detailed-information page's copyright sub-page shows the Photographer and Copyright
  Holder names and puts a warning triangle next to a name whose SHA-1 record (M59) does not verify — the camera marks edited owner
  fields.  With the user's footage both fields verify (M61: 1 / 1), so no triangle.

### 3.2 EXECUTED (`_m62p6` / `_m62p8`)

`P3NTAX_PLAY_INFO_MODE=2` writes 2 into the byte of settings id 0x120 whenever the getter is entered with that id (RECONSTRUCTED memory
state, like M35's auto-power-off preset; `_m62p6/p8`: three reads by the screen task 64 at 45 874 ms, address 0xc040ae5c, was 0).  The
playback screen then opens in mode 2: the unit's first job after the decode is a **192×124 thumbnail** of the cropped preview (ratio
0x355 / 0x36b ≈ 3.33) instead of the 640×420 placement, the chain runs as in §1 and the page is flipped at 46 002 / 46 130 ms.  Mode 2
has **two sub-pages** (`0x102de9fa`: this+0x1f5 = 0 → the shooting-information sub-page `0x102dea64`, else the copyright sub-page →
`0x102df8b8`, or `0x102df312` / `0x102dfa02` for file type 6; the up / down arrows 0xf9 / 0xfa of the layout table are the hint); `_m62p8`
built the first sub-page only.  `P3NTAX_PLAY_INFO_SUBPAGE=1` presets the selector at the dispatcher (`_m62p9`): the builder `0x102df8b8`
runs, the probes at `0x102df978` / `0x102df990` see the fields 66 / 67 = **1 / 1** (both owner digests verify, M61) and the derived
"unverified" flags are **0 / 0** — no warning icon for the user's footage.  (Outcome of `_m62p9` recorded in test R60d.)  The composed page
of that run holds the owner names and stays in `m21_traces/` (not reproduced here).  The negative case (an edited owner string → field
2 → icon shown) is M63 #1.

## 4. What this does not prove

The unit's pixels are the model's (PIL BOX resize, 1/4-size decode of the main image): the real filter (coefficient registers +0x50..,
phases +0x10/+0x12) is not modelled, nor the per-channel mode fields of +0x04/+0x06.  The OSD blend over the image layer is RECONSTRUCTED
(straight alpha from the LUT); the controller's real mixing, gamma and the panel's pixel aspect are UNKNOWN.  Block B as the video output
is INFERRED from its border geometry and plane pitch.  The warning icon's rendering on a tampered file was not executed (only the flag
derivation on a verified file and the static icon binding).  The key that cycles the display mode is UNKNOWN.  The 192×124 thumbnail of
mode 2 was seen in `_m62p6/p8`; the rest of that page's picture path was not followed.

## 5. Host steps and models that changed

* `p3ntax_m21.py`: the 2D-engine model records the programming task / pc / kernel time of every operation (observe-only).
* `p3ntax_m59.py / p3ntax_m60.py / p3ntax_m61.py`: `P3NTAX_M59_LITE / M60_LITE / M61_LITE` leave out the per-access observers of those
  modules (the models are unchanged).
* `p3ntax_m62.py`: observers (panel composition at every flip / apply after the decode; 2D chain; hardware-register log and unit register
  snapshots `P3NTAX_M62_MMIO`; owner-reader probes), the opt-in RECONSTRUCTED device model `P3NTAX_M62_RESIZE` (the transfer / resize
  units: source = destination × ratio, PIL BOX resize, one plane per job, main-image planes from the JPEG stream at 1/4 size, model buffer
  registry) and the opt-in RECONSTRUCTED memory state `P3NTAX_PLAY_INFO_MODE` (settings id 0x120 at the getter; `P3NTAX_PLAY_INFO_ID`).
* Model bug and fix: the first resize version wrote the chroma planes of a job to destination 0 (→ 0xc0000000, over the kernel's vector
  table at 0xc000a0ec); the next completion was injected with handler 0 and lost, and the idle runner spent the budget 20 000 instructions
  per millisecond (`_m62p5/p6`).  The one-plane-per-job version skips a zero destination.  A second slip: the summary export held a PIL object
  and the first `_m62p7` dump was cut short (kept as `_m62p7_truncated`); the run was repeated.

## 6. Tests and files

Tests R60a (owner reader, STATIC), R60b (decode format bits, STATIC + `_m61i7`), R60c (the chain under the model, `_m62p7`), R60d (the
information page's flags, `_m62p9`) in `p3ntax_rtos_tests.py`.  Runs: `_m62p1` (PLAY, picture model, no resize), `_m62p2` (candidate keys;
stopped), `_m62p3` (mode preset on id 0x12a — no effect), `_m62p4` (register log), `_m62p5/p6` (first resize version; vector-table bug),
`_m62p7` (resize model → the panel), `_m62p8` (mode 2 + resize model: shooting-information sub-page), `_m62p9` (mode 2, copyright sub-page).  Image: `K5II_M62_playback_screen_640x480.png` (panel composition of
`_m62p7`'s flip #2; `m21_traces/m62_panel_m62p7_2_image.png` = the image layer alone).  Next: `K5II_M63_RESEARCH_BACKLOG.md`.
