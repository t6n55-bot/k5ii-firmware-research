# K-5 II 1.04 — Freezing Live-View auto-exposure via the firmware's own LV-AE parameters

ROM: `k5ii_104_deobfuscated.rom`, SHA-256 `c551371f…2c66899c`.
Runtime address = file offset + `0x10000000`. Static analysis only; no camera touched, no patch proposed.
CPU = Fujitsu FR-family. **Delayed-branch slots**: the instruction after `call:d`/`jmp:d`/`bra:d`
executes *before* the transfer — arg setup and returns are read accordingly below.

Evidence labels: **[EST]** statically-established (direct from instructions/strings) /
**[INF]** inferred from established facts / **[UNK]** unknown / not provable from ROM.

Boundary: this documents how to drive the camera's **own** built-in parameters. It proposes no
flash patch, byte edit or ROM modification.

---

## 0. One-paragraph answer

The firmware contains a real **text config reader** that opens `C:\SYSPARAM.TXT` on the SD card,
reads it, and parses `[NAME] value` lines, writing recognised parameters into the **RAM** AE
singleton object (`0xc005c868`). Three of those parameters directly freeze/fix Live-View exposure:
`KILL_LV_AE`, `LV_FIXED_GAIN`, `LV_INTEG_TIME` (plus `STORE_LVAE`, `LV_MODE`, `DISABLE_BULB_ALG`,
`ENABLE_ROLLING_CAPTURE`, `LV_INVALID_OFFSET_V`, `LV_DEBUG_SW`). The parse path is **RAM-only**
(no flash write found anywhere in it), so it is session config and reset by a power cycle. The one
unproven link is the exact user action that *arms* the read (a RAM one-shot flag whose writer is
not locatable in ROM).

---

## 1. INGESTION — how a user sets these parameters

### 1.1 `C:\SYSPARAM.TXT` is READ from the card (not only written). [EST]
The reader/parser is **one large function entered at `0x104a5e7a`** (`st dr1,@-r15` / `enter #1020`
then `sub #0x7f8,r15` — a ~2 KB stack buffer, as for a text file). It:

- `0x104a5eb4` loads the path string `C:\SYSPARAM.TXT` (`0x1077fe8c`) into a stack slot.
- `0x104a5ede` `call 0x106c14ee` with r4 = filesystem/context object, r5 = path, r6 = mode —
  a **file-open** (the helper at `0x106c14ee` dispatches through a C++ file object's vtable
  methods at `+0x78`/`+0xb8`). On failure (handle 0) it jumps to the cleanup tail `0x104a7a46`.
- `0x104a5f06` and `0x104a5f80` call the file object's read methods (vtable `+0x28` / `+0x38`),
  filling a buffer allocated by `0x101f55f0` (same 0x400 allocator used elsewhere).
- `0x104a6024`+ then **scans the returned buffer bytes** for `#` (0x23, comment),
  `[` (0x5b) and `]` (0x5d) — i.e. it parses bracketed lines. Scanning returned bytes for
  brackets is unambiguously a **reader**, not the dumper.

⇒ `SYSPARAM.TXT` **is read from the SD card** and feeds the parameter parser. (The camera also has
a separate *writer* that dumps `SYSPARAM.TXT` — that is how the owner's card already shows
`[LV_INTEG_TIME] 30032`. The reader documented here is the ingestion counterpart.)

### 1.2 The parser stores into the RAM AE singleton. [EST]
The parser is the tail of the same function (name-matches `0x104a73e8 … 0x104a7b5x`). It `strcmp`s
(`strcmp = 0x106ee506`) each `[NAME]` against a keyword, parses the value (`0x106ed352`), and on a
match does `stb`/`st …,@(offset,r8)` where **r8 = the AE singleton** (preserved from entry; the
caller passes it — see 1.3). Confirmed stores (offsets are into `0xc005c868`):

| Parameter (string) | match site | present-flag off | value off | store width |
|---|---|---|---|---|
| `KILL_LV_AE` (`0x107803f4`) | `0x104a740e` | **+0x154** (`0x104a7438`) | **+0x158** (`0x104a7454`) | byte flag / 32-bit value |
| `LV_INTEG_TIME` (`0x1078059c`) | `0x104a7ab8` | **+0x20** (`0x104a7ade`) | **+0xa0** (`0x104a7af0`) | byte / 32-bit |
| `LV_FIXED_GAIN` (`0x107805ac`) | `0x104a7af2` | **+0x2c** (`0x104a7b18`) | **+0xa4** (`0x104a7b2a`) | byte / 32-bit |
| `STORE_LVAE` (`0x107801a0`) | `0x104a6d8e` | index→+0x116.. | — | byte flags |

Other LV/AE keywords in the same vocabulary (same parser, same RAM target): `DISABLE_BULB_ALG`
(`0x107801ac`), `LV_MODE` (`0x107801c0`), `LV_DEBUG_SW` (`0x107801c8`),
`ENABLE_ROLLING_CAPTURE` (`0x107801d4`), `LV_INVALID_OFFSET_V` (`0x10780400`). **[EST]**

### 1.3 What invokes the reader — the apply/arm chain. [EST for the chain; one link UNK]
```
0x102afac0  LV/capture state action ─┐
0x105e5dd2  movie/LV subsystem       ─┤ both call ↓
0x102b144c  apply wrapper  ── ldi32 #0x105331aa ; call
0x105331aa  APPLY-FN:
              ldub @0xc0006474           ; "reload armed?" one-shot flag
              cmp #0 ; beq → return       ; if 0, do nothing
              call 0x104a59e8             ; r4 = AE singleton (0xc005c868)
              call 0x104a5a20             ; LOAD-GUARD ↓
              call 0x105376a2 / 0x10534380 / (0x1053700c)  ; downstream config push
              stb #0,@0xc0006474          ; clear the one-shot
0x104a5a20  LOAD-GUARD(r4 = singleton):
              ldub @r8                    ; "already loaded" byte (singleton[0])
              bne → return                ; load once
              call 0x104f41fc             ; init helper (RAM 0xc005dc0c / 0xc005d9a0)
              call 0x104f786e             ; VALIDITY GATE ↓ (must return !=0)
              beq → return
              call:d 0x104a5e7a           ; ← READ+PARSE SYSPARAM.TXT (1.1/1.2)
              stb #1,@r8                  ; mark loaded
```
- **Validity gate `0x104f786e`** tail-checks a **magic signature** `0x5aa5a55a` at a RAM param
  block (`0xc004d1e0`, read `@+4`, checker `0x10483eea`). It is a *"is the parameter area valid"*
  test, **not** a debug/develop-mode gate. **[EST]**
- **Arm flag `0xc0006474`**: read + cleared only at `0x105331aa`. **A whole-image scan finds the
  4-byte constant `c0 00 64 74` exactly once (the reader).** No immediate/word/short-call *writer*
  exists, so the flag is set through a computed address (base-register + displacement) that static
  xref cannot resolve. ⇒ **the exact event that arms a (re)load is [UNK].** The apply step itself
  demonstrably runs at **LV/capture and movie transitions** (the two wrapper callers), so if the
  flag is armed (plausibly at boot/first-LV, or on service/develop entry), the parse fires there.

### 1.4 Is the SD service-script an alternative ingestion path? [EST — no]
The LV-AE parser (`0x104a73e8…`) is **separate** from the `C:\%08d.%03d` service-script interpreter
(parser `0x1060f9aa`). The service-script vocabulary (documented in `disabled_features_findings.md`)
contains `LIVE_VIEW_TEST_MODE`, `DEBUG_MODE`, region/adjustment commands — **but no
`KILL_LV_AE`/`LV_FIXED_GAIN`/`LV_INTEG_TIME` keyword**. Those three are reachable **only** through
`SYSPARAM.TXT`. ⇒ the concrete user-editable channel is **the `C:\SYSPARAM.TXT` text file on the
card**.

---

## 2. APPLICATION — where the LV-AE loop reads these

### 2.1 The AE singleton exposes every parameter as a getter-table entry. [EST]
The singleton (`0xc005c868`, accessor `0x104a59e8`, ctor `0x104a7b5a`) is reached by **317 accessor
call sites**; only **3 direct references** to the raw address exist (one boot-init word at
`0x1000bc00`, two in the accessor). The object carries an **89-entry function-pointer getter table
at `0x107805d4..0x10780738`** (base loaded at `0x104a5a9e`). Each entry is a one-line stub
`ldi:20 #off,r13 ; jmp 0x104a5e1e ; ldub/ld @(r13,r8),r9`. The **`KILL_LV_AE` getter is slot 68 =
`0x104a5cb8`**, returning the byte at `+0x154`. Sibling getters return `+0x20`, `+0x2c`, etc.
⇒ consumers read these fields through this **table dispatch** (index→stub), i.e. the "invisible
call" wall.

### 2.2 The per-frame LV-AE update / dump. [EST location; INF role]
The function that formats the AE state — debug strings `[Current] Gain / ExpUs` (`0x10783810`),
`[Next] Gain / ExpUs` (`0x10783828`), `[ExpUs] Min / Max` (`0x10783858`),
`[Basic] ResetLoop / BasicGain / StExpUs` (`0x1078389c`) — is **one function entered at
`0x104d98ee`** (all four string refs at `0x104d993a/9986/9a16/9aba`). It is itself invoked **via a
function-pointer table** (its address appears as a data word at `0x107837e8`), confirming the LV-AE
loop is dispatched as a callback/state entry. This is the routine whose "[Next] Gain/ExpUs" output
is the live auto-exposure result — i.e. the loop that a KILL/fix freezes. **[EST]** that this is the
AE state (re)compute+report; **[INF]** that it is the exact per-frame integrator.

### 2.3 Honest limit on the exact skip-branch. [UNK — not fully resolved]
Because both the `KILL_LV_AE` read (getter slot 68) **and** the AE update (`0x104d98ee`) are reached
through function-pointer tables, the single branch `if (singleton+0x154) skip AE-update` was **not
isolated to one instruction** within budget. What *is* proven: the parser sets the present-flags
precisely so a consumer can test them (a present-flag has no purpose otherwise), the KILL flag is a
first-class getter-table export, and the AE update exists and is table-dispatched. **[INF]** the AE
update (or its dispatcher) tests `+0x154`/`+0x20`/`+0x2c` and, when set, holds gain/exposure at the
`+0x158`/`+0xa0`/`+0xa4` values instead of recomputing.

---

## 3. REVERSIBILITY / SAFETY — runtime, not persistent

- **The entire SYSPARAM parse path writes only RAM.** Every parser store targets the AE singleton
  at `0xc005c868` (a `0xc……` RAM address) via `stb/st …,@(off,r8)`. **No flash-erase/-write call
  appears anywhere in the reader/parser (`0x104a5e7a…0x104a7b5x`) or the common-store tail
  `0x104a67e6`.** **[EST]** ⇒ parameters set from `SYSPARAM.TXT` are **session config: they live in
  RAM and are cleared by a power cycle.** Fully reversible — pull the card / power-cycle.
- **`STORE_LVAE` does NOT persist to flash.** Despite the name, its handler (`0x104a6d8e` →
  common-store `0x104a67e6`) only sets **byte flags in the RAM singleton** (indices +0x116..). It
  means "activate/stow these LV-AE values in the live object", not "burn to NVRAM". **[EST]**
- **Validity gate reads, never writes, the param block.** Gate `0x104f786e` only *checks* the magic
  `0x5aa5a55a` at `0xc004d1e0`; it does not modify it. **[EST]**
- **Downstream apply pushes config to the sensor/DSP driver, not to flash** (`0x105376a2`,
  `0x10534380` — build/queue config; no flash primitive observed). **[INF]**
- **Do NOT conflate with calibration.** The service/factory layer *does* have persistent
  camera↔SD adjustment writes (`CPU/DSP ADJ … SD=>CAMERA`, lens-ROM writes, `CRE_RECOVERY_FW`) —
  those are a **different subsystem** (service-script / USB-vendor), reached via different
  parsers, and are genuine flash/NVRAM operations. The `SYSPARAM.TXT` LV-AE path is unrelated to
  them. **No persistent-flash write is reachable from editing `SYSPARAM.TXT`.** **[EST for the
  SYSPARAM path; the calibration paths are persistent and out of scope.]**

⇒ **No brick risk in the documented LV-AE-freeze path.** The owner has no confirmed brick-recovery;
this path needs none, because it is RAM/session only.

---

## 4. GLITCH-FREE SEQUENCE (from the code's own apply design)

The owner saw frame tearing when setting exposure on a **live, running** AE loop. The firmware's own
mechanism avoids this because it is **batch + transition-timed**:

1. The reader parses the **entire** `SYSPARAM.TXT` in **one pass**, staging *all* present-flags and
   values into the singleton **before** any downstream apply runs (`0x104a5e7a` completes, then
   `0x105331aa` calls the apply steps). There is no window in which the AE loop runs with
   half-applied values. **[EST]**
2. The apply step fires at an **LV/capture state transition** (wrapper callers `0x102afac0`,
   `0x105e5dd2`), i.e. between LV stop/restart — not mid-frame. **[EST]**

Code-grounded order to avoid tearing:

> **Put `KILL_LV_AE` *together with* `LV_FIXED_GAIN` and `LV_INTEG_TIME` in the same
> `SYSPARAM.TXT`, so the AE loop is disabled in the *same* parse/apply pass that installs the fixed
> gain + integration time — and let the firmware apply the batch at an LV entry (stop → start Live
> View / enter movie), rather than poking a running loop.** Killing the loop and fixing the values
> in one atomic batch removes the race the owner hit (loop writing gain/exp while a value changes
> under it). **[INF, grounded in the single-pass parse + transition-timed apply above.]**

---

## 5. Concrete, user-reachable recipe (camera operating as designed)

**[EST for the file/keywords and RAM-only effect; [UNK] = the arm event in 1.3.]**

1. On the SD card, create/extend `C:\SYSPARAM.TXT` with bracketed lines using the **exact**
   keywords the parser matches, e.g.:
   ```
   [KILL_LV_AE] 1
   [LV_FIXED_GAIN] <gain value>
   [LV_INTEG_TIME] <integration time, same units as the dumped 30032>
   ```
   (`#` begins a comment; `[` / `]` delimit a token, per the byte scan at `0x104a6024`.)
2. Values land in RAM only; a power cycle fully reverts. Reversible, no flash write.
3. **Open item:** the ROM does not reveal the exact action that *arms* the one-shot read flag
   `0xc0006474` (1.3). The safe, non-destructive way to probe this empirically is to place the file,
   power-cycle, enter Live View / movie, then pull the card and read the `SYSPARAM.TXT` the camera
   **dumps** back — if the dumped values echo what was placed, the read fired. (Observation only.)

---

## 6. Summary table

| Q | Answer | Evidence |
|---|---|---|
| 1 Ingestion | `C:\SYSPARAM.TXT` read from card (open `0x106c14ee`, parse `0x104a5e7a`), parsed into RAM singleton; keywords `KILL_LV_AE`/`LV_FIXED_GAIN`/`LV_INTEG_TIME`. NOT in the service-script vocabulary. Arm event for the read = **[UNK]**. | [EST] / arm [UNK] |
| 2 Application | Fields exposed as getter-table entries (KILL = slot 68 `0x104a5cb8` → `+0x154`); AE update/report fn `0x104d98ee` ("[Next] Gain/ExpUs"), table-dispatched. Exact skip-branch not isolated. | [EST] loc / [INF] gate / [UNK] exact branch |
| 3 Reversibility | **RAM/session only**, reset on power cycle. No flash write in the SYSPARAM path incl. `STORE_LVAE`. Calibration flash writes are a *separate* subsystem. **No brick risk.** | [EST] |
| 4 Glitch-free | Batch KILL + fixed gain + integ in **one** `SYSPARAM.TXT` pass; firmware applies at an LV transition, not mid-frame. Avoids the live-poke race. | [EST] design / [INF] order |

### Key addresses
Reader/parser entry `0x104a5e7a` · file-open `0x106c14ee` · path str `0x1077fe8c` ·
apply-fn `0x105331aa` · apply wrapper `0x102b144c` (callers `0x102afac0`, `0x105e5dd2`) ·
arm flag `0xc0006474` · load-guard `0x104a5a20` · validity gate `0x104f786e` (magic `0x5aa5a55a` @
`0xc004d1e0`) · AE singleton `0xc005c868` (accessor `0x104a59e8`, ctor `0x104a7b5a`) ·
getter table `0x107805d4..0x10780738` (KILL getter `0x104a5cb8`) · AE update/report `0x104d98ee`
(fn-ptr word @ `0x107837e8`).
Offsets in singleton: KILL flag `+0x154` / value `+0x158`; LV_INTEG_TIME flag `+0x20` / value
`+0xa0`; LV_FIXED_GAIN flag `+0x2c` / value `+0xa4`.

## VERIFIED (2026-10-20, parent session re-check)
- SYSPARAM.TXT is READ+parsed: reader scans for '#'(0x23)/'[' at 0x104a6024+ (text config), opens C:\SYSPARAM.TXT (0x1077fe8c) via 0x106c14ee. [confirmed]
- Parser object = RAM singleton 0xc005c868: apply-fn 0x105331aa calls accessor 0x104a59e8 (returns 0xc005c868) then load-guard 0x104a5a20 -> parser. All param stores target that RAM object. [confirmed]
- RAM-only / reversible: scan of the whole load chain 0x104a5a20-0x104a7b60 found NO flash-program call; the lone flash-region hit 0x1058f00e is itself a RAM singleton accessor (builds obj @0xc005e58c), not a programmer. Power-cycle clears. [confirmed]
- Procedure (RAM-only, reversible): plain-text C:\SYSPARAM.TXT with, in one file:
    [KILL_LV_AE] 1
    [LV_INTEG_TIME] 30032   (shutter; start from the owner's dumped value)
    [LV_FIXED_GAIN] 8192    (gain; 8192 = base gain seen in AEDA [Next])
  Applies atomically at LV/movie entry (glitch-free). Reversible by power-cycle.
- UNPROVEN: the event arming reload flag 0xc0006474 (writer at computed addr). Test: place file, power-cycle, enter LV, read the SYSPARAM.TXT the camera dumps back to confirm values took. Value units undecoded.
