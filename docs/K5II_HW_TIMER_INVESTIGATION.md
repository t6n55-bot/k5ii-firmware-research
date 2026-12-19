# K5II — The boot-time hardware poll at MMIO 0x67000024 (M21 investigation)

Question (M20 unknown U-01): the firmware boot task spins at `0x104a00c8` until **bit 0x20000 (bit 17)** of the word at
**`0x67000024`** is set. What is the peripheral, who sets the bit, and can it be modelled honestly?
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**.

## 1. What the ROM establishes (STATIC)

| fact | evidence |
|---|---|
| `0x67000000` appears exactly once as a literal: the kernel's low-level driver init `0x100f0f18` stores it as the **base of a driver object `0xc004d174`** together with two callbacks `0x100f0efe` / `0x100f0ee4` | `memory 0x67000000`, disassembly |
| `0x100f0f18` is called by `0x100f0f3c` (hardware init with retries: `0x100f10b6(unit, 0x100/0x5000..)`, `0x100f20ec`, `0x100f0fec`) which the **reset handler `0x100f04ae` runs via `0x100f0ca4`** before jumping to crt0 — i.e. this peripheral is configured at reset, before the kernel starts | `callers 0x100f0f18` → `0x100f04ae`, `0x100f0f3c`; `0x100f0ca4` |
| **36 kernel functions** (`0x100f1e1c..0x100f23a4`) use the driver object; the register offsets they touch are `+0x0 +0x2 +0x4 +0x8 +0xc +0x10 +0x14 +0x18 +0x1c +0x20 +0x24 +0x28 +0x29 +0x2c +0x2e +0x2f` — a register-rich unit (control/count/compare/status), consistent with a **timer / tick unit** | data references to `0xc004d174` |
| The kernel's own accessors of **`+0x24`**: `0x100f222e` tests **bit 17** (`lsl #14 ; lsr2 #15`), `0x100f2248` tests bit 0, `0x100f2262` tests bit 1, `0x100f22ee` returns the word. `0x100f222e` is called by `0x100f1160` (kernel) | disassembly |
| The callbacks `0x100f0ee4` / `0x100f0efe` set or clear bit 0 of the I/O bytes `0x5b0` / `0x5a9` (GPIO lines) depending on their argument | disassembly |
| The boot task reaches the status word through a different object: `obj 0xc0404a30 +0x134 → 0xc0404e30 +0xc = 0x67000000`, polling `0x104a3672` (bit 17) in `0x104a00c8` | M20/M21 traces |
| Interrupt vectors 16..61 are 40-byte stubs `0x1069f628+0x28k` → IRQ runtime `0x101f4698/0x101f46ca(vector)` → handler object `table[0xc000a0ec + 4·vector]` slot 1; vector 24 is the kernel's own `0x100f251a` → `0x106ca9a0` | M20 vector table, M21 disassembly |

## 2. Interpretation (INFERRED, MEDIUM)

The unit at `0x67000000` is the kernel's **system timer** (configured at reset by the kernel's own driver, used by the
kernel's time functions, with a status word whose bit 17 the kernel itself tests). The boot task waits for that status bit
through a HAL wrapper object. Bit 17 is most plausibly a **"timer running / clock ready"** or **"interrupt pending"**
status that the hardware sets after the unit is enabled — the one fact we cannot establish from the ROM is *which write*
enables it, because the reset-time configuration (`0x100f0f3c` and the 36 driver functions) runs before crt0 and is not
part of the emulated boot, and because the register semantics of this Milbeaut unit are not public (no datasheet).

What it is **not**: it is not set by any executed application code; it is not an RTOS object; it is not the LCD
handshake byte (`0xa2`).

## 3. What was tried (EXECUTED / RECONSTRUCTED)

* M20 `boot_ready`: pre-setting bit 17 lets the boot task run ~12 000 more instructions and block again at `0x1067f1bc`
  (another driver's wait). Labelled RECONSTRUCTED; not boot success.
* M21: the kernel-driven boot stops at the same poll; the host **parks** the boot task (SUSPENDED) instead of forcing the
  register; nothing else is modelled (strict).
* M22: the reset-time kernel driver path `0x100f0f3c` WAS executed (after `0x100f0f18`). Before touching the unit it
  writes `0x80e` to I/O halfword `0x58` and `0x813` to `0x5e`, then polls **bit 2 of `0x5e`** until set (loop
  `0x100f2086..0x100f20ac`; 142 847 polls in the probe, never satisfied, no access to `0x67000000` at all). The timer
  unit is therefore behind a second unknown status in the low I/O bank — a clock/peripheral-ready handshake (INFERRED).
  Backlog M23 #1.

## 4. Why the boundary is kept

Forcing the bit would make the boot "pass" without knowing what the hardware does; the brief forbids that. The honest
state: **module initialisation is complete when the poll is reached; the remainder of the boot (task start commands by
the controller `0x105e4ed0`, application start) depends on the timer unit's status**, which the emulator does not model.

## 5. M23 — the reset-time driver completes under labelled models (EXECUTED under RECONSTRUCTED models)

The reset-time kernel driver (`0x100f0000 → 0x100f00c4 → 0x100f0ca4`) was run to completion in `p3ntax_m21.py` phase 0
with `p3ntax_hwmodels.ResetHwModel`. Each poll it reached was read in the disassembly and answered by a **separate,
switchable model** whose hypothesis is stated; every answered read is counted in `reset_init.models_answered`.

| wait | register(s) | hypothesis the model implements |
|---|---|---|
| `0x100f0ebc..0x100f0ed0` and `0x100f2086..0x100f20ac` | I/O command blocks `0x40 + 0x10·k` (`0x4e`, `0x5e`, `0x6e`): control `+0x0` ← `0x80d`/`0x80e`, command/status `+0xe` ← `0x813` | bit 2 of `+0xe` = "command accepted", reads 1 after the write (`ioblk`) |
| `0x100f0d50` | GPIO byte `0x5a8` bit 0 (`0x5a3` bit 6 already 0) | a ready/presence input, reads 1 (`gpio5a8`) |
| `0x100f0304`, `0x100f03c2`, `0x100f03f0` | units `0x40070000`, `0x400e0000`: control halfwords `+0x2 +0x4 +0x30 +0x38`, status `+0xa` | status echoes the control bits written (`0x2000/0x4000/0x8000`) (`u40070000`) |
| kernel `0x100f1160/0x100f222e`, boot task `0x104a00c8` | timer unit `0x67000000`: control `+0x2c`, status `+0x24` | bit 17 of `+0x24` reads 1 while control bit 0 is set (`timer`) |
| boot task `0x10489c10/0x10489d96` via hal `0x106821bc` | byte register `0x5c005000` | bit 0 = device ready (`ready_bits`) |

**The enable sequence (EXECUTED, firmware code):** `0x6700002f ← 1`, `+0x2c ← 0x4000` then `0x4001` (bit 0 = enable),
`+0x29`/`+0x28` written, `+0x2e ← 0xd` (prescaler/divider), `+0x34`, `+0x36 ← 0`. This answers the question of §2:
the write that enables the unit is control bit 0 at `+0x2c`, issued by the driver once the `0x5e` handshake passes.
With the timer model the kernel's own bit-17 check passes and the **boot task passes its poll**: it then completes
module initialisation, issues `sta_tsk` for all 60 tasks, calls `set_tim` and exits with `ext_tsk` (3.1 M instructions).

**Boundary.** The models say nothing about timing or about the silicon meaning of the bits; they are the minimal
hypotheses under which the firmware's own code proceeds, and they are switchable (`--no-reset-hw` reproduces the §3
state: the driver loops on `0x5e` and the boot task is parked at the poll).
