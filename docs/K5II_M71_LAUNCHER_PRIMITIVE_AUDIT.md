# M71 — Launcher primitive audit of the card-reachable interpreters

**Question (user-directed).** Can a KPx-style launcher run on the K-5 / K-5 II? A launcher of
that kind needs one of: (a) a write-what-where into main-CPU RAM, (b) an indirect call/jump to a
script-controlled address, or (c) a path that copies card bytes into executable RAM and transfers
control to them. The KP has an SD→RAM loader that provides (c). This pass asks, at the instruction
level, whether any of those primitives exists in the two interpreters a card can reach on the K-5
family: the **AUTORUN `$` script engine** and the **service-script executor**. SYSPARAM.TXT (third
card channel) was already shown to reach only the AE object.

Image audited: K-5 II **1.07** (`fwdc216b.bin`, decoded), the only K-5 II update Ricoh still
serves; the AUTORUN finding is cross-checked on the **K-5 1.16** (`fwdc209b.bin`). Runtime base
`0x10000000` on both. Offline static analysis only; nothing was run on a camera.

## 1. AUTORUN opcode surface

The dispatcher resolves a command name against a 9-byte-per-entry name table and calls a 6–8-byte
stub, which trampolines to the opcode worker.

| | K-5 II 1.07 | K-5 1.16 |
|---|---|---|
| command-name table (25 entries) | `0x1079f064` | `0x10798684` |
| dispatch stub-pointer table | `0x1079efd0` | `0x107985f0` |
| file pattern | `C:\AUTORUN.%03d` | `C:\AUTORUN.%03d` |

The 25 opcodes: `END EXIT PAUSE WAIT GOTO IFGOTO ALLCLR CLS PRINT LANGUAGE COLOR $ % GOSUB IFGOSUB
RETURN IF ELSE WHILE INTERVAL CYCLE FILEOUT FSEARCH TIMERON TIMEROFF`. Each worker receives
`r4 = controller object (ctx)`, `r5 = argument string`.

### Opcodes that could in principle write or redirect (1.07 addresses)

- **`%` (variable assignment), worker `0x1060a8a0`.** Stores to `(ctx+0x38)[index*4]` — value and
  index both parsed from the script. This is the only opcode whose store is script-indexed, so it
  is the sole write-primitive candidate. **The index is bounded (see §2): no write-what-where.**
- **`$` (command send), worker `0x1060afde`.** Builds a structured command from the argument,
  evaluates operands via `0x1060abb8`, writes them to **fixed** controller fields (`ctx+0x7c`),
  then calls the send path (`0x1060bcbc`, `0x1060bbe6` per byte, `0x1060b7b8`). No script-indexed
  store; it only emits a message to the receiver singleton. Consistent with M10 (`$`/FILEOUT
  cannot read arbitrary memory): the receiver honours only its fixed command set.
- **`GOTO` worker `0x1060a4cc` (and `GOSUB` `0x1060a5e2`, which reuses it).** Walks the script's
  own label table at `ctx+0xa0`, matches a `:`-prefixed label, and sets the next-line pointer
  `ctx+0x1e0` to a position **inside the script buffer** (`ctx+8` base). It is script-line control
  flow, never a jump to a code address.
- `FILEOUT`, `PRINT`, `COLOR`, `CLS`, `WAIT`, `INTERVAL`, `CYCLE`, `TIMERON/OFF` call fixed engine
  helpers through `ldi:32 #helper,r12; call @r12` — the target is a constant, never script-derived.

## 2. The `%` index is hard-bounded to 0..26 (both bodies)

The index parser (`0x1060b368` on 1.07, `0x10606f4c` on K-5 1.16) maps the variable token to a
small integer and clamps it:

- letters `A`–`J` → 0..9 (`cmp #0x4a; subn #0x41`); single letters `L/M/N/T/R/K/S` → `0xa`..`0x10`;
  digits via a numeric sub-path; otherwise 0;
- final check: `cmp #0x1a, index; bls ok` — any index `> 0x1a` (26) branches to the script-error
  handler (`0x10609c16`, code `0x90`) and nothing is stored.

So the variable array at `ctx+0x38` is a fixed 27-word block, and `%` can never address outside it.
The RHS evaluator `0x1060abb8` accepts only a numeric literal (dec or `0x`/`0X` hex) or a
`%`-prefixed variable reference (same bounded index) — no arbitrary read, corroborating M10.

Cross-body: the K-5 1.16 parser `0x10606f4c` carries the identical `A`–`J` map (`subn r1,r0` at
`0x10606fa0`) and the identical `0x1a` clamp (`0x10607002` / `bls 0x10607016`).

## 3. Service-script executor

The service executor (M19 / `K5II_STORAGE_AND_SCRIPT.md`) dispatches a **fixed 56-command list**;
each command sets request bytes for a specific engine object. The write-capable commands
(`LENS_CPU_FIRMUP`, `CRE_RECOVERY_FW`, the `*_STORE` / `USR_DAT_CLEAR` / region-code commands)
target the lens CPU, a recovery card, or NVRAM — none takes a caller-supplied address, and none
copies card data into main-CPU executable RAM and jumps to it. No change to that reading here.

## 4. Decision

Within the three card-reachable channels, **no launcher primitive exists**:

- no write-what-where (the one script-indexed store, `%`, is clamped to a 27-word array);
- no indirect call/jump to a script-controlled address (every indirect call targets a constant;
  GOTO/GOSUB stay inside the script buffer);
- no card→RAM code-load-and-execute (service list is fixed; `$` only sends fixed messages;
  SYSPARAM.TXT reaches only the AE object).

A KPx-style launcher, which depends on the KP's SD→RAM loader, therefore **has no equivalent entry
point on the K-5 / K-5 II through the known card channels.** This closes the launcher question for
those channels on both bodies.

## 5. What this does not rule out

Static scope only, and only the card-reachable interpreters. Not examined/engaged here: the
bootloader and any service/debug mode outside the 56-command script, the USB/PTP command surface,
the firmware-update path itself (which does write code, but is a signed/whole-image flash, not a
launcher), and memory-safety bugs in the engine helpers (e.g. an unchecked length in a `$` operand
copy) that a deeper pass could look for. None of these is a demonstrated path; they are the only
directions left if the question is reopened.

## 6. Reproduction

Decode the update (`tools/k5ii_fw.py`), then from the runtime image (base `0x10000000`): find the
AUTORUN name table by the `FILEOUT`/`FSEARCH`/`TIMEROFF` 9-byte entries, read the 25-entry
stub-pointer table just before it, follow the `%` stub (index 12) to its worker, and read the
index parser it calls — the `0x1a` clamp and the `ctx+0x38` indexed store are as above. No firmware
bytes are included in this repository.
