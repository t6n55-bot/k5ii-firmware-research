# K5II — M55: the e-dial through the model's own image, the second FR image boots in the emulator, the service-script reset path

Scope: items 1–3 of `K5II_M55_RESEARCH_BACKLOG.md`.  OFFLINE ONLY: original firmware images, private emulated memory, no physical
camera write, no flash, no installable modified firmware; observe-only on persistence.  Evidence labels: EXECUTED / STATIC /
RECONSTRUCTED / INFERRED / UNKNOWN.  Tools: `P3NTAX_DIAL_SCRIPT` (new: switch-image bytes carried by the sub-CPU model's own
reports, `p3ntax_hwmodels.SubCpuModel._dial`, parsed in `p3ntax_m21.py`), `virtual_card_usrclr/` (a ModeSet file with
`[USR_DAT_CLEAR]`), the region-2 smoke runner (scratch `r2_smoke2.py`).  Tests: R52a–b in `p3ntax_rtos_tests.py`.

## 1. Result in one paragraph

Item 1 is closed: carried in the sub-CPU model's own switch image, a change of byte 9 or byte 10 reaches the input task's record
and **drives the menu** — 13 tab/page changes from 13 scripted counter steps, none key-driven; the e-dials are usable inputs from now
on (the delta-to-page law is observed, not yet derived).  Item 2: the second FR image **boots in `fr_emu`** from its reset vector,
sets up clock and ports, programs a UART-shaped register block and parks on hardware status bits (I/O 0x511, then 0xf2) — an FR60-class
single-chip image, emulable with our interpreter; its command/message role is still UNKNOWN (an interim "60-entry command table"
reading is withdrawn: the table is a 25-entry event dispatcher).  Item 3: a `[USR_DAT_CLEAR]` trigger file is read from the card,
but the script engine's action does not run in the normal-branch pipeline (the M19 handshake), so the store-operations mask stays
static; exercising that persistence-writing token is left for an explicit decision.

## 2. Item 1 — the e-dial counters in the model's own switch image (EXECUTED, `_m55p`)

The new knob `P3NTAX_DIAL_SCRIPT="43000ms:9=0xfe;45000ms:9=0xfd;…"` writes the given switch-image bytes into **every** report the
sub-CPU model posts from that camera time on (so the change counts as an edge, like a key press) and bounds the kernel's idle
fast-forward at each dial time (the first two attempts, `_m55p` / `_m55p2`, lacked one of those two properties and showed nothing:
the overlay was applied after the edge comparison, and the fast-forward jumped from 39 s to 80 s).

| step | evidence | finding |
|---|---|---|
| the record follows | EXECUTED (`_m55p3`, last 300 builder entries kept) | record byte 9 = `fe fd fc fd fe ff`, then byte 10 = `fe fd fc ff`, then byte 9 = `01 02 ff`, each at the scripted time (29 builder runs; the record changed only at those events and at MENU) |
| the menu reacts | EXECUTED | **every counter change flips the menu tab**: Rec 1 → Custom 1 ("EV Steps …") → Set-up 1 ("English …") → Playback ("Slideshow …") → Rec 1 → Custom 1 → Set-up 1 (byte 9 events), then Rec 5 → Rec 2 → Custom 2 → Custom 1 (byte 10 events), then Rec 1 → Playback → Rec 1 (byte 9 = 1, 2, 0xff) — 13 dial-driven page flips (14 with the MENU page), none of them key-driven (`K5II_M55_rear_dial_first_click_custom1_tab.png`, `K5II_M55_rear_dial_third_click_playback_tab.png`) |
| what the counters are | EXECUTED + STATIC | bytes 9 and 10 of the switch image are the two e-dial counters (M54's static reading, codes 0x2a / 0x2b); the firmware consumes the **change** between consecutive images (the periodic all-ones image never moved anything in M53–M54; the overlay persisting between events produces exactly one event per scripted step) |
| the delta law | UNKNOWN (observed only) | the byte-9 events walked the tab **groups** in the order Rec → Custom → Set-up → Playback → Rec regardless of the sign of the change (−1, −1, −1, +1, +1, +1 all advanced one group); byte-10 events moved by pages (Set-up 1 → Rec 5 → Rec 2 → Custom 2 → Custom 1); the counter is treated as an 8-bit value whose difference is scaled by a table the input task holds — one controlled run per dial with single +1 steps and the M47 page map will give the law (M56 #1).  The inputs the pad cannot give are now available to the scripts: numeric editors next |

## 3. Item 2 — the second FR image runs in `fr_emu` (EXECUTED) and what it is not yet (STATIC)

| step | evidence | finding |
|---|---|---|
| smoke run | EXECUTED (`r2_smoke.py`: `fr_emu` with the region served at `0x80000..0x100000`, RAM as overlay, I/O reads 0) | from the reset vector `0x8b55c` the image runs: clock/PLL setup (writes to `0x510/0x513/0x514/0x516`, `0x320`), port setup (`0x488–0x48a`, `0x40d`, `0xd`), then parks polling **I/O `0x511`** from `0x84a5a` (a status bit the host does not model) — 3 M instructions in 8 s, 459 distinct pcs |
| with a poll breaker | EXECUTED (`r2_smoke2.py`: a register polled 20 000 times from one pc toggles 0x00/0xff — RECONSTRUCTED hardware) | 20 M instructions in 58 s, 2 886 distinct pcs over 84 code pages; I/O writes to the port block `0x400–0x4c0` (`0x411`/`0x11` 68×, `0x4b1`, `0x4c0`, `0x409/0x410`), a serial-looking block **`0x74–0x7a`** (32 + 17 + 16 + 9 + 9 writes), `0x1ac` (31 word writes), then a wait on `0xf2` (`0x874a6`, 1.9 M polls) — the image is emulable with the same interpreter as the main CPU; a hardware model of its I/O map is the next step.  The map (ports and clock control at `0x400–0x51x`, a UART-shaped register block at `0x70–0x7b`, direct-page I/O below `0x400`) matches the Fujitsu FR60 single-chip families (MB91F46x-class) rather than the main CPU's Milbeaut map (INFERRED) |
| the "command table" | STATIC (correction of an interim reading) | the 25-entry pointer table `0xec658` is indexed by **a sub-code 2–26** (`0x8b7c0`: `value − 2 < 0x19`), its handlers set / clear flag bits through `0x866aa`/`0x8683a`/`0x842fa` — an event dispatcher, not a CPUCOM command table; the longer run of pointers my scan reported (60 entries, "0x70 → 0x8fd16") was the next tables read as one |
| CPUCOM evidence | STATIC | still none: no 0x40–0x5e length table, no byte-sum-over-15 loop, the 0xee sites are value tables, a state machine (`0xb6e7c`: state byte 0x60/0x65/0x68 with a 0xee compare) and stack offsets.  Whether this image answers 0x70 / 0x45 / 0x50 stays **UNKNOWN**; the serial block `0x74–0x7a` it programs is where a CPUCOM link would be — M56 |

## 4. Item 3 — the service-script path `[USR_DAT_CLEAR]` (EXECUTED, `_m55q`)

> **M58 correction:** the file is listed but its own sector (lba 523, cluster 2) is not in the read list; the 32-sector read at 555 is cluster 3.  The file's content was never read in this run (`K5II_M58_REPORT.md` §4).

| step | evidence | finding |
|---|---|---|
| the trigger file is read | EXECUTED | with `virtual_card_usrclr/00077680.536` = `[USR_DAT_CLEAR]` the boot reads the card's root directory and the file's cluster (the card model lists the file, 17 bytes, and the read timeline includes its sector); the reader is the service command object's onOpen (`0x1060f56e → script_reader 0x1060f75a`, the only user of the format string `C:\%08d.%03d`) |
| the action does not run | EXECUTED | no store operation (`0x105ec486` never entered), no store slot, no save-chain call, no settings-item write, no ROM-space write; the camera boots into the shooting guide as usual and the RAM master holds the defaults.  M19 found the same for `DEBUG_MODE EN`: the script engine parses the token and then waits for the UI-task handshake that the normal branch (no service UI session) never provides, so its action dispatch is not reached in this pipeline |
| the mask bits | STATIC (unchanged) | `0x105ec486`'s bit positions remain undecoded; exercising them needs the M19 service-session host step, and `USR_DAT_CLEAR` is tagged in the atlas as a persistence-writing action — the firmware's attempt would land in the private overlay only (as the power-off save does), but it is a step I would rather take with the user's explicit go-ahead than on my own |

## 5. Runs

| tag | purpose | key knobs |
|---|---|---|
| `_m55p` | Rec menu open; the model's switch image carries byte 9 = 0xfe/0xfd/0xfc/… then byte 10, then byte 9 = 1/2 | `P3NTAX_DIAL_SCRIPT="43000ms:9=0xfe;…"`, `P3NTAX_EDGE_REPORTS=1`, `P3NTAX_M52_BLOCKS=1`, budget 80 M |
| `_m55q` | boot with `virtual_card_usrclr/00077680.536` = `[USR_DAT_CLEAR]`, the store-operation / save / item observers | `P3NTAX_CARD_DIR=virtual_card_usrclr P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0"`, budget 60 M |
| `r2_smoke.py`, `r2_smoke2.py` | the second FR image from its reset vector in `fr_emu` | scratch scripts; RECONSTRUCTED I/O (reads 0; poll breaker) |

All variables literal; 0 tracebacks; suite 114/114 (R52a: the dial run — records follow the script, 13 page flips with the recorded page sequence; R52b: the trigger file read, no store operation).
