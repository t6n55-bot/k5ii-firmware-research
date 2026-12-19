# Related work: xxxizum1kxxx/rev_k52s (K-5 IIs firmware 1.07, factory script / debug menu research)

Repository: https://github.com/xxxizum1kxxx/rev_k52s (public, one commit, no license — "all rights reserved"; no firmware
or dumps included; most analysis produced by LLM agents driving Ghidra through GhidraMCP; **not verified on a real
camera** — the hardware test log in `docs/debug-mode-guide.md` has every "Actual" cell blank).  Read 2026-11-12.  Their
target is the K-5 IIs 1.07 image; ours is the K-5 II 1.04 image.  Everything below from their side is their claim
(STATIC on their image unless they say emulated); the cross-checks are ours (STATIC/EXECUTED on our image).

## 1. What they have

- The factory script mode: `C:\00077681.541` + `C:\DEVELOP.MOD` on the card, entered at power-on through the special
  power-on branch (card door open = key `0x1e`, or the SCRIPT_EN_MODE/DEBUG_MODE flags); 46 script commands with the
  parser/executor priorities; the persistent SysFlags object (+0x04 DEBUG_MODE, +0x08 CFDOOR_OPEN, +0x0c WRITE_CF_VNDR,
  +0x10 SCRIPT_EN_MODE, +0x18 SW_DEBUG_MENU; on = `0x5AA5A55A`), `SysFlags_commit`.
- DEBUG_MODE consumers: TEST MODE page 0x0d in setup (rows → screens 0x65..0x69), four-part version strings,
  Development Menu 1–5 (flag editing, data clearing, region code, tests, calibration transfer, lens ROM/firmware,
  board tests; BOARD TEST 36 FLASH INIT re-enables debug mode), the in-menu exit (DEBUG MODE DISABLE).
- SD-card entry points: AUTORUN.541 (BASIC-like test language, keyword table, CHKDAT.541 log), SYSPARAM.TXT (≈90
  keys, read only when DEBUG_MODE is on), updater files (FWDC218B/C/D.BIN sizes, KB541*.BIN, KBCHG.BIN, NOWAIT),
  calibration/backup files (KB541ADJ.CSV, KB541CPU.BIN, KB541.ADJ, KB541CAM.LOG, LENSEEP.LNS …).
- Firmware container: three sections (main FR, "C" section, **ARM Cortex-M sub-CPU firmware** at 0xA80000..0xABFF7F),
  XOR/IV decoding reproduced byte-exactly; updater model-marker check (model code × 0x10001 followed by `0xA55A5AA5`),
  downgrade block, read-back compare, zero big-endian word sum (no checking code found in the main image).
- K-5 1.16 ↔ K-5 IIs 1.07 porting: 71/75 named functions matched by wildcarded immediates; monotonic shift.
- Tools: `make_debug_card.py` (card presets; dangerous commands blocked by default), `pentax_fw.py` (decode/encode/
  checksum/fix), Ghidra helpers, a Ghidra P-code and a Nikon-FrEmulator harness for the parser.

## 2. Cross-check against our K-5 II 1.04 image (ours)

| their item (1.07) | our image (1.04) | verdict |
|---|---|---|
| `op_new 0x101f55ae`, `op_delete 0x101f55ce`, `mutex_lock 0x101f5510`, `mutex_unlock 0x101f5524`, `ui_show_debug_mode_label 0x10245f40` | same addresses, same roles in our atlas (`operator_new_like`, `w_mutex_lock/unlock`, `debug_mode_menu_entry`) | identical (no shift below ≈0x1025xxxx) |
| `ScriptMode_load_script 0x1060f700`, `parse_command 0x1060f950`, `execute 0x1061000e`, `script_readline 0x10616bda`, `AutoTest_load_autorun 0x1060940e`, `Boot_dispatch 0x105e5b58`, `Boot_classify 0x105e815a` | our `script_reader 0x1060f75a`, `script_cascade 0x1060f9aa` (56 names), `script_executor 0x10610068`, `line_reader 0x10616c34`, `autorun_load 0x10609468`, startup command `0x105e5bb2`, classification `0x105e81b4` | **+0x5a shift** in the 0x105e..0x1061 region; names agree |
| "the firmware does not use `INT #0x40`; system services are ordinary calls" | our `w_mutex_lock 0x101f5510` is `ld @r4,r4; ldi:32 #0x100fbfe4,r12; int #0x40` — every kernel service goes through `INT #0x40` with the handler address in r12 (M20 syscall table, M21 kernel model, 220 services) | **they are wrong** (a Ghidra-plugin recognition gap on their side) |
| `0xC000468C` is a 0/1/2 label-mode value, not the debug flag | our docs call it "DEBUG MODE flag/state"; our atlas has 28 reference sites (`debug_mode_menu_entry` among them) | plausible correction of our wording: the persistent flag is SysFlags +0x04; `0xc000468c` is a mode value consulted at 28 sites — to re-read (M36 backlog) |
| SysFlags object: factory flags at +0x04..+0x18, marker `0x5AA5A55A` | our M28 settings object `0xc0405fe0`: date/time/city set flags at +0x1c/+0x20/+0x24, marker `0xa55a5aa5` (145 ROM occurrences; `0x5aa5a55a` 16) | likely the **same object** (their flags precede our markers); the marker constant differs per group — to verify |
| factory screen runner `0x1060c1ba`: starting screen = version page / ScriptMode / SwitchTest / Development Menu 1 | our SHOW `0x1060c212` (= theirs + 0x58): modes 0 version, 1 service command, 2 (`0x10614224`), 3 Dev menu (M35) | agrees; **names our mode 2 = SWITCH TEST** |
| updater: marker check, downgrade block, read-back compare, no crypto | our firmware-auth finding: non-crypto checksum + post-flash read-back, not signed | agrees; theirs adds the zero word sum and the marker format |
| key table `0x1077c7b0`, key code → byte/mask | ours `0x1077bf18` (M31), same shape | data shift ≈ 0x898 |
| card-door switch = key `0x1e` | our key handler reads "switch 0x1e (byte 5 mask 4, active-low)" before dispatch (M31) | agrees; **names our switch 0x1e** |

## 3. What we have that they do not

- The whole runtime: FR interpreter, strict uITRON kernel model, boot to 60 tasks/220 services, the controller's
  power-on, the display manager, the render pipeline (2D engine + icon codec), rendered screens (initial-setup
  Language, mode-P guide, status screen, version screen), the key path end to end, the sub-CPU link protocol
  (CPUCOM) model, the service-script path **executed** on a virtual card (M19: `[OPEN_DEBUG_MENU]` → Dev menu drawn).
- The UI-session/transition machinery (mode-code table, mapper, display manager exit path).
- The `C:\Debug.txt` file logger as an observation channel; the LV-AE freeze via SYSPARAM.TXT.

## 4. Leads for us

1. **Sub-CPU firmware is in the update file** (ARM Cortex-M, FM3 on our PCB atlas): our K-5 II 1.04 container very
   likely has the same third section; extracting it would let the CPUCOM `SubCpuModel` be checked against (or replaced
   by) the real sub-CPU code — a new emulator (Thumb) would be needed.
2. Their `make_debug_card.py` presets are the real-camera path for the Dev menu and for **read-only backups**
   (`CPU_ROM_STORE`, `ALL_ADJ_DAT_READ`, `CAM_LOG_DAT_READ`) — our boundary allows none of this on the camera, but their
   command/risk table agrees with ours (`K5II_STORAGE_AND_SCRIPT.md`) and adds the executor priority order.
3. Re-read `0xc000468c` (mode value vs flag) and map SysFlags +0x04..+0x18 in our settings object (M36 backlog).
4. Their TEST MODE page (screens 0x65..0x69: capture/system test, AF test, strings test, icon test) are
   display-manager screens we could render offline once DEBUG_MODE is set in the settings object.
