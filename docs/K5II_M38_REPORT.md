# K5II — M38: keys in the rendered menu, and the empty character strip of the Destination Name editor

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-13. Items 1–2 of `K5II_M38_RESEARCH_BACKLOG.md`
(walk the menu with scripted keys; close the character-strip gap).  Investigation notes:
`K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §24.  Tool: `interfaces-branch/tools/p3ntax_m38.py` (on top of `p3ntax_m37.py`).

## 1. Result in one paragraph

> **Correction (M47 pass, 2026-11-14; `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §33–§34):** the Rec Mode menu does react to the pad once the keys arrive in camera time with the display on (M47): 0x13 / 0x14 step the tabs, 0x12 / 0x11 move the cursor, OK opens the item's dialog. The "no reaction" here came from the model's timeline (instruction-timed keys, the idle fast-forward); the key-pin mapping and the record layout stand.

Neither item closes the way the backlog assumed, and both end at the same door.  **Keys:** the four-way pad and the
fifth button are not sub-CPU switches at all — they are five **main-CPU GPIO pins (port 0x5a0, bits 0..4)** that the input
task merges into the switch record over the sub-CPU image (M27's inference, now EXECUTED: a pressed sub-CPU byte 3 reached
the record as 0xff; a low GPIO bit reached it as the cleared key bit).  The mapping is bit 0 → key 0x06, bit 1 → 0x14,
bit 2 → 0x13, bit 3 → 0x12, bit 4 → 0x11, and `P3NTAX_KEY_SCRIPT` now drives these codes through the pin model.  With
real presses, the display manager's **Rec Mode menu (mode 0x30011) does not react to any of the five keys**: its key push
`0x102aeff8` stores the levels of the shooting keys only, no mode object consumes the record, nothing is redrawn.  The
menu is navigated by the **UI session** (the M8–M19 menu subsystem), and the firmware creates that session itself in the
normal branch — after the Destination Name editor (mode 0x3001e) exits on its first switch report (exit value 0x18 →
class-2 value 0x20000 → type-0 transition → factory-B case 0 → tasks 62..67).  That session is alive and event-driven
(flags 104/105/109/110, mailboxes 40/41), draws **"No card in the camera"** at 49.38 M, wakes its worker (task 64) on
every key record, and changes nothing: the emulated camera has no card.  **Strip:** the editor registers **63 type-25
rows, one selectable character each** ("A".."Z", "0".."9", punctuation — the ROM table `0x10771104`), set as text with
`ui_set_text`; their draw (`0x1040c5e4`, the row class's own draw-one) runs for all 63 rows and reaches their 70 type-20
children, but every child fails the **draw gate `0x1061bb62`** (component layer word AND the owner's layer mask = 0):
the mask comes from the child's *owner*, the row component, through its surface binding (+0x24), and the rows are never
bound — the row's own draw-one does not run the binding draw `0x101fcf14` and nothing else draws the rows in this run;
the full redraw that binds them is the editor's content update, which comes from the UI session's editor logic
(INFERRED), and that never runs here.  Both items therefore wait on one thing: the UI session in a state where it drives screens — a card in the
emulated camera (M19's virtual FAT16 card, not yet in the RTOS pipeline) is the first prerequisite.  Tests R34a/R34b;
suite 73/73; standard regression re-run after the runner/model changes.

## 2. What was established

| item | label | fact |
|---|---|---|
| sub-CPU key delivery | EXECUTED | the periodic report model posts the scripted image at t ≥ t0 (debug trace: report #10 at 44.8 M with byte 3 = 0xfd, delivered as chunk 0 of message 0x41); the record built by the input task still had byte 3 = 0xff (runs `_m38j*`, `_m38v12`) |
| four-way pad / key 6 | EXECUTED | GPIO 0x5a0 read low: bit 0 → record byte 0 bit 6 (key 0x06), bit 1 → byte 3 bit 3 (0x14), bit 2 → byte 3 bit 2 (0x13), bit 3 → byte 3 bit 1 (0x12), bit 4 → byte 3 bit 0 (0x11) (runs `_m38g06..g14`, `_m38x12`); the builder `0x104b7cee` overwrites the sub-CPU bits for these keys |
| key script | RECONSTRUCTED | `P3NTAX_KEY_SCRIPT` codes 0x06/0x11..0x14 are driven through `ResetHwModel.gpio_script` (GPIO 0x5a0 bits read low from instruction count t); host step "scripted main-CPU key pins" |
| record layout | EXECUTED | the 17-byte switch image starts at record + 4 (M31's `rec_bytes` started at +8, i.e. image byte 4): byte 11 = 0xfb (lever pins), byte 12 = 0x0f, byte 13 = 0x08 |
| switch reports | EXECUTED | 500 ms of virtual time = 10 M instructions (`INSNS_PER_TICK` 20 000): records at 40.0, 44.8, 53.6, 62.3, 71.1 M; a press must span a report to be seen |
| menu + keys | EXECUTED | mode 0x30011 with each of the five keys held across two reports: no transition, no exit signal, no new screen, no draw, no present (`_m38g*`, `_m38x12`) |
| manager key push | STATIC | `0x102aeff8` stores the levels of keys 0, 1, 5, 0x18/0x25 (+0x380..) and consults the current mode object's slots +0xf8/+0x110 (menu mode object vtable `0x1070aff8`: `0x10204632`/`0x1020463e`); the widgets' vtables (list `0x106f4114`, text, icon, panel: 16–20 entries) have no key method |
| editor exit | EXECUTED | screen 0xa7: the first switch report after the present (40.03 M) → exit value 0x18 (`0x102b1f84` via `0x102b1572`) → `exit_signal(dm, 0x20000)` → transition request → `[0, 0x20000]` → factory-B case 0 (`0x105e3ad2`) at 40.39 M → tasks 62..67 (`_m38s3`); in the menu mode the same exit value is computed (`0x18`, screen 0 created) but no exit signal follows |
| UI session (normal branch) | EXECUTED | tasks 62/63/65 wait on flags 104/105/110 (any bit), 64 on flag 109 pattern 0x7b, 66/67 on mailboxes 40/41; task 64 builds components (ids 0x301xxxx/0x30dxxxx/0x32exxxx, 8.8 M instructions), sets status strings ("-", "K", "\|", "0"), and at 49.38 M the display server draws **"No card in the camera"** (list widget `0x10203a28` → string renderer, surface 0xc1b19e00, never presented: the apply stays 0 after the editor exit) |
| session + keys | EXECUTED | each of the five keys held across the 58.4 M report: task 64 wakes at 58.42 M (woken by task 2), runs ~20 k instructions, blocks again; no draw, no transition (`_m38f*`, `_m38go12`) |
| session go signal | EXECUTED | `P3NTAX_SESSION_GO`: no session task waits for the go pattern (bit 1 of its private flag) — the normal-branch session is not gated by M35's go signal; the step found nothing to signal (`_m38go`) |
| strip rows | EXECUTED | the editor build (36.57 M) registers 63 type-25 components `0x1b80087..0x1b800c5` (record +8 = ROM pointers `0x10771104 + 4k` = one-character strings "A".."Z","0".."9",".",",","(",")","[","]","<",">","@","-","_","/",":",";","!","?","*","#"," ","+","=","$","%","'","\"","{","}"), 62 type-7 and 62 type-3 components at (36, 52) (the name field's cells) and `ui_set_text` with the 63 characters |
| strip row class | STATIC | type 25 creator `0x101fc34c` → `0x101fc6ac` (icon-class object, vtable `0x106f4090`) + `0x10431b4c` (row node, 0x50 bytes) + `0x10431c10`; row node vtable `0x10759a5c` (47 entries) replaces draw-one (+0x128) with `0x1040c5e4`: walks the child list (+0x2c/+0x30), lays the children out (alignment +0x48, width +0x54, mode +0x58) and calls each child's draw-one |
| draw gate | EXECUTED | draw-one `0x101f8f88`(node): node word 0 (owner) ≠ 0, visible byte +0x18, then slot +0x150 = `0x101f9028` → `0x1061bb62(component, mask)` = (component word 0 & *mask) ≠ 0 with mask = `0x101fd162(owner)` = `0x1061b9a2(*(owner + 0x24))`, i.e. the **owner's** surface binding.  All 70 strip children (type-20 nodes, vtable `0x106f1fac`, owner = their row component, never bound) return 0; the 12 icon, 6 panel and 6 list nodes (owner = the screen) return 1; the components' own +0x24 / +8 are 0 in every case at the gate (`_m38s7..s11`) |
| surfaces | EXECUTED + STATIC | the display server holds two surfaces (+0xb8, +0xbc, both created in `0x104ad92a`); a component's byte +0x1c picks the getter (`0x104ac138` = +0xbc, `0x104ac13e` = +0xb8); every drawn component of the editor used +0xbc (non-null) |
| registry lookup | EXECUTED | the factory walks a list of group tables (iterator `0x10481c9a`: element = *(node − 4)) from *(registry + 4) to *(registry); group by id & 0xffff0000; records of 0x14 bytes until id 0 — 2449 of 2554 creations resolved (105 ids are missing from their group: the "unregistered id" path) |
| node header | EXECUTED | node + 0 = owner, + 4 = id (0 for the strip children), + 0x18 = visible, + 0x1c = the component object (word 0 = layer mask 0xffffffff), + 0x28 = the node class vtable |
| message text | EXECUTED | "No card in the camera" is the firmware's own string for the emulated camera's state (no media); INFERRED: the 398×48 black box of screen 0x1b at 36.8 M (M34) is this message's box |

## 3. What this means for the backlog

The display manager renders screens; it does not navigate them.  Navigation, the editor's content (the current name, the
strip's active character, the cursor) and every "OK/Enter" live in the UI session's menu subsystem (M8–M19), which the
firmware starts on its own after the editor's exit — and which, in the emulated camera, stops at the no-card warning.
The next prerequisite is therefore the **card**: M19's virtual FAT16 image through the media service (`p3ntax_script.py`)
ported into the RTOS pipeline, then the session's state machine (flag 109 bits 0..6 = its events) with the five GPIO keys
and the sub-CPU keys.  `K5II_M39_RESEARCH_BACKLOG.md`.

## 4. Runs

`_m38k*` (0.7 M press: fell between reports), `_m38h*`/`_m38j*` (sub-CPU bits held: overwritten), `_m38dbg`/`_m38dbg2`
(report model trace), `_m38v12` (record image at +4), `_m38g06..g14` (GPIO bits, menu), `_m38f06..f14` (GPIO bits,
session), `_m38x12` (fixed mapping, R34a), `_m38go`/`_m38go12` (session go step), `_m38s..s11` (editor census: registry
lookup, draw-one visits, strip draw, gate, surfaces).  Each ≈ 5–7 min.  Standard regression (`python3 p3ntax_m21.py`,
no opt-in models, no key script) after the runner and model changes: 1196 s, exit 0, 0 tracebacks, 60 tasks / 220
services; RTOS suite 73/73 against the fresh default summary.
