# K5II — M47: the menu read page by page at every flip; the four-way pad named by the firmware; OK on an item

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-14. Items 1–2 of `K5II_M47_RESEARCH_BACKLOG.md`
(the flip-done event and the menu read through the plane buffer; OK on an item).  Investigation notes:
`K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §33.  Tool: `interfaces-branch/tools/p3ntax_m47.py` (on top of `p3ntax_m45.py`).
No host-triggered screen changes in any run: the only host step added is a READ-ONLY observer.

## 1. Result in one paragraph

Item 1 dissolved before it was modelled: there is no missing flip-done event.  The display server's byte +0x7e is not a
flip latch but the **display ON state** (the atlas names `0x104a8f0e` *display_on_impl*; `0x104a8ff4` is display-off), the
apply bit `0x40040028.31` is written by display-on only, and **every page is presented by task 2 writing the controller's
plane base registers** (`0x400400c8` plane A, `0x40040018..` layer 0, `0x400408c8` OSD) with the *other* buffer of a pair
(`0xc1e1aa00` / `0xc1dcfa00`) after each redraw — exactly the mechanism §19 (M36) had described for the status screen.  The
M36 apply observer watched the apply bit, so from M40 on it saw only display-on, and a fixed-address read of plane A showed
every second page; that is the whole of M46's "one key invisible, two keys page 3".  With a page-flip observer (a frame per
plane-A base write) the emulated camera's menu reads out **page by page, firmware-only, in camera time**: MENU at 39 s opens
Rec Mode 1 with the cursor on the tab; key 0x13 steps the tabs forward through all **fourteen pages** (Rec 1–5, Playback,
Set-up 1–4, Custom 1–4; ten presses: `K5II_M47_custom1_after_ten_RIGHTs.png`), key 0x14 steps them backwards (Rec 1 → Custom 4
→ … → Set-up 4), key 0x12 moves the cursor from the tab into the list and down, key 0x11 up (from the tab it wraps to the
last enabled item), **OK on an item opens its selection dialog in place** (File Format: JPEG / RAW / RAW+; JPEG Quality: four
star levels, `K5II_M47_jpeg_quality_dialog_after_OK.png`), 0x12 inside the dialog moves the selection **and the firmware
recomputes the remaining-shots counter (109 → 192 at ★★)**, OK confirms and the menu shows the new value
(`K5II_M47_jpeg_quality_confirmed_two_stars.png`; the change lives in the emulated RAM settings object only), MENU closes the
menu (and, without a session, nothing redraws the status screen afterwards).  The menu therefore **corrects the pad names**:
M39 named the codes from the K-30-style layout; the K-5 manual's layout is ▲ Drive / ▼ Flash / ◄ White Balance / ► Custom
Image, which agrees with M39's own direct-key screens and with the menu — **0x11 UP, 0x12 DOWN, 0x13 RIGHT, 0x14 LEFT**
(M14's isUp/isDown/isRight/isLeft order; M14's "LEFT=0x13 RIGHT=0x14" and M39's "0x12 LEFT / 0x13 DOWN / 0x14 RIGHT" were
slips).  Tests R43a/b/c; suite 94/94.

## 2. What was established

| item | label | fact |
|---|---|---|
| +0x7e | STATIC + EXECUTED | `0x104a8f0e` (*display_on_impl*): if +0x7e == 0, enable each present plane (+0x68/+0x69/+0x6a) and write the apply routine (`0x1069cd32` plane A, `0x1069edae` block B, `0x1061ad1e` OSD) with the "held" state +0x9c, then **+0x7e := 1**; `0x104a8ff4`: the reverse, **+0x7e := 0**.  `0x104a92d0(srv, flag)` is the hold toggle: flag 1 = apply(…, 0) when the display is on, flag 0 = apply(…, 1) when held; it ends with +0x9c := flag.  The M45/M46 reading "flip-pending latch / apply guard" is withdrawn |
| the page flip | EXECUTED | after every redraw task 2 writes `0x400400c2 = 0x80`, `0x400400c8 = base` (plane A), `0x40040012/18/1c/20` (layer 0), `0x40040812/18/1c/20`, `0x400408c2/c8` (block B / OSD) with the standby pair, then ~110 k instructions later the per-frame words `0x4004003a/0x40040068/0x400400f8/0x400500c4 = 0x1d1d` and `0x4004083a/0x400400a8/0x400408f8 = 0xe0e` (meaning UNKNOWN); the apply bit is **not** rewritten (walk `_m46l`: bases 0x1e1aa00 → 0x1dcfa00 → 0x1e1aa00 → … at 42.89 / 46.11 / 49.43 / 52.40 M, one apply at 42.906 M) |
| observer | RECONSTRUCTED (read-only) | `p3ntax_m47`: a frame per write to `0x400400c8` — PNG of the buffer at the new base, display-on byte, glyph rows blitted since the previous flip (compose buffer `0xc1b19e00`, pitch 640), the last pressed switch record; a late-write check re-hashes the previous buffer at the next flip (never tripped after power-on) |
| pad names | EXECUTED (menu) + STATIC (manual) | from the tab row: 0x13 → tab 2 (`K5II_M47_rec_menu_tab2_after_RIGHT_0x13.png`), 0x14 → Custom 4 (`K5II_M47_custom4_after_LEFT_0x14.png`), 0x12 → "File Format" highlighted (`K5II_M47_item_cursor_after_DOWN_0x12.png`), 0x12 again → "JPEG Recorded Pixels", 0x11 → back; 0x11 ×2 from the tab → "JPEG Quality" (wrap from the bottom, the greyed "Lens Correction" skipped); OK on the tab row → nothing.  K-5 manual: ▲ Drive, ▼ Flash, ◄ WB, ► Custom Image; M39's screens: 0x11 Drive, 0x12 Flash, 0x13 Custom Image, 0x14 WB → **0x11 UP, 0x12 DOWN, 0x13 RIGHT, 0x14 LEFT** |
| the tab ring | EXECUTED (`_m47e`, `_m47a`) | ten 0x13 from Rec 1: Rec 2, Rec 3, Rec 4, Rec 5, Playback, Set-up 1, Set-up 2, Set-up 3, Set-up 4, Custom 1; five 0x14 from Rec 1: Custom 4, Custom 3, Custom 2, Custom 1, Set-up 4 — fourteen pages, one ring (§3) |
| OK on an item | EXECUTED (`_m47d`, `_m47g`) | OK on "File Format" → in-place dialog JPEG / RAW / RAW+ with "MENU Cancel / OK OK" and the shots counter (`K5II_M47_file_format_dialog_after_OK.png`); OK on "JPEG Quality" → ★★★★ / ★★★ / ★★ / ★; 0x12 in the dialog → ★★ and **the counter 109 → 192**; OK → menu page with ★★ (RAM settings object changed, offline) |
| MENU in the menu | EXECUTED (`_m47h`, `_m47f`) | MENU on a page → exit value 0, screen 0 created, no further flip: the menu closes and **no screen follows** (the status-screen return is not the manager's job — INFERRED: the session's); a third MENU and a pad key afterwards draw nothing |
| mode objects | EXECUTED | the pages are display-manager mode objects: Rec 1 `0xc0459090` (vt `0x1070aff8`), Rec 2 `0xc04591d0` (vt `0x1070b5d8`), Rec 3 `0xc0459310`, … (one object per tab) |
| key timing | **withdrawn (M48)**: in clean runs the records land exactly on their scripted times; the observation below came from the contaminated runs and from reading absolute `mono_ms` as script time | keys scheduled while a page is being drawn are delivered together right after it (runs `_m47c/f/h`: a key at 43.0 s landed 50 k instructions after the 41.5 s present) because the idle fast-forward jumps to the next scripted key while tasks wait on device completions; the frames' `mono_ms` is therefore inflated (a key at 43.0 s, its page "at 45.5 s") — pages and key order are unaffected, the camera-time spacing is not yet trustworthy during draws (M48 #1) |
| auto power-off | EXECUTED | Set-up 3 shows "Auto Power Off Off" in the clean runs (`_m47e2`): the `P3NTAX_AUTO_OFF_OFF` override reaches the firmware's own menu; the "1min." of the first set was the environment error of §4 |

## 3. The menu tree of the emulated camera (EXECUTED, glyph rows per page)

| page | items (as drawn; values that are text) |
|---|---|
| Rec 1 | File Format JPEG · JPEG Recorded Pixels 16M · JPEG Quality ★★★ · AF Settings · Lens Correction (greyed) |
| Rec 2 | Cross Processing · Extended Bracketing · Digital Filter · HDR Capture · Multi-exposure · Interval Shooting · Composition Adjust. |
| Rec 3 | D-Range Setting · ISO AUTO Setting · High-ISO NR · Slow Shutter Speed NR · Program Line · Color Space · RAW File Format PEF |
| Rec 4 | Movie · Live View · Electronic Level · Horizon Correction · Shake Reduction · Input Focal Length · GPS |
| Rec 5 | Instant Review 1sec. · Digital Preview · E-Dial Programming · Button Customization · Memory · Save USER Mode |
| Playback | Slideshow · Quick Zoom Off · Bright/Dark Area · Auto Image Rotation · Delete All Images |
| Set-up 1 | Language English · Date Adjustment · World Time · Text Size Standard · Beep · Guide Display 3sec. · Status Screen |
| Set-up 2 | LCD Display Settings · LCD Color Tuning · Video Out NTSC · HDMI Out Auto · USB Connection MSC · Folder Name Date · Create New Folder |
| Set-up 3 | File Name · Copyright Information · Auto Power Off 1min. · Select Battery · Reset |
| Set-up 4 | Pixel Mapping · Dust Alert · Dust Removal · Sensor Cleaning · Format |
| Custom 1 | EV Steps · Sensitivity Steps · Expanded Sensitivity · Meter Operating Time · AE-L with AF Locked · Link AE to AF Point · Auto EV Compensation |
| Custom 2 | Auto Bracketing Order · One-Push Bracketing · WB Adjustable Range · WB When Using Flash · AWB in Tungsten Light · Color Temperature Steps · Superimpose AF Area |
| Custom 3 | AF.S Setting · AF.C Setting · AF Assist Light · AF with Remote Control · Remote Control in Bulb · Release While Charging · Flash in Wireless Mode |
| Custom 4 | 22. LCD Panel Illumination · 23. Saving Rotation Info · 24. Save Menu Location · 25. Catch-in Focus · 26. AF Fine Adjustment · 27. Using Aperture Ring · Reset Custom Functions |

Every page ends with the hint "MENU Exit"; the dialogs with "MENU Cancel / OK OK" and the card icon with the shots count.
Each page's PNG is `interfaces-branch/tools/m21_traces/m47_page_<run>_<n>_black.png`.

## 4. Runs

**Environment error and reruns (pass after M47).** The first set of walks (`_m47a..h`, `_m47s*`) was launched with the variables in one
unquoted shell string, which zsh passes as a single variable: `P3NTAX_NO_UI_REQUEST`, `P3NTAX_CARD_DIR` and `P3NTAX_AUTO_OFF_OFF` never
reached those runs, so the host editor request of M35 fired at 32.2 M (before the MENU press), the default script card was used and
the one-minute auto power-off stayed armed.  The seven walks were rerun with the literal environment (`_m47a2/b2/d2/e2/f2/g2/h2`, host
steps checked: no UI-session request, auto power-off setting = off).  **Every frame is hash-identical to the first set** (a 7/7, b 8/8,
d 6/6, e 11/12, g 7/7, h 2/2, f 4/4); the one differing frame is Set-up 3, which now reads **"Auto Power Off Off"** (the M35 setting
override is visible in the firmware's own menu), no power-off transition occurs, and `_m47b2` gains the Set-up 2 page that the power-off
had cut.  The tests use the clean runs.  The earlier statement that the auto power-off override was ineffective was this error, not the
override.

All clean runs with `P3NTAX_EDGE_REPORTS=1 P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_NO_UI_REQUEST=1 P3NTAX_AUTO_OFF_OFF=1`, MENU at
39 000 ms, keys from 43 s in 1.5 s steps (codes): `_m47a2` 0x14 ×5, `_m47b2` 0x13 ×7, `_m47d2` 0x12, 0x12, 0x11, OK, `_m47e2` 0x13 ×10,
`_m47f2` OK/0x13 alternating + MENU, `_m47g2` 0x11, 0x11, OK, 0x12, OK, `_m47h2` MENU, MENU, 0x14, `_m47z` MENU, 0x13 then three minutes
idle.  5–9 min each, 0 tracebacks.  Standard regression after the pass (`python3 p3ntax_m21.py`, std12): 1189 s, exit 0, 0 tracebacks,
60 tasks / 220 services.  RTOS suite 95/95 (R43a/b/c, R44a new), emulator 34/34, atlas 91/91.
