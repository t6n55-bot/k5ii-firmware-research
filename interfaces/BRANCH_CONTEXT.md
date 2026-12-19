# Interfaces Branch — shared context for all analysts

Parallel static-analysis branch of the Pentax K-5 II v1.04 firmware project.
Goal of THIS branch: map externally accessible electrical interfaces as possible
observability / telemetry / service / debug channels for RAM-loaded hobby code.
DO NOT investigate the AUTORUN shutdown/freeze problem (handled elsewhere).

## Hard rules (preserve; do not regress)
- CPU: Fujitsu FR-family / FR80-class (Milbeaut/PRIME II era). NOT ARM.
- FR code mixes 16/32/48-bit instructions; DELAYED slots matter (call:d/ret:d/b..:d
  execute the following instruction before transferring). A wrong boundary makes
  plausible nonsense. The decoder emits explicit UNKNOWN words; do not assume an
  unknown word is data.
- Runtime mapping (main decoded region): runtime = file offset + 0x10000000.
  i.e. runtime 0x10609468 == file offset 0x00609468. Confirmed by pointer tables.
- Firmware image (analysis): k5ii.rom, 11,272,192 bytes (0xAC0000),
  SHA-256 c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c.
  Original package fwdc216b.bin SHA-256 897082d3...4574bb4.
- Final 256 KiB (0xA80000-0xAC0000) is byte-identical pre/post decode; role unresolved.
  Second region 0xA00100-0xA80000 runtime placement unresolved.

## Evidence discipline (REQUIRED in every finding)
Label each conclusion exactly one of:
- statically established (proven from bytes/disassembly in THIS image),
- inferred (reasoned from structure/naming but not proven),
- physical proof (only if a physical camera observation exists; none in this branch),
- unknown.
Never assume logic levels. Do NOT claim an unidentified digital contact is 3.3V UART.
Do NOT name a physical pin location without firmware or documented evidence.
Do NOT promote a nearby string/constant to a meaning without a call-path.
A negative result ("this connector is only a discrete trigger/power line") is valuable.

## Per-finding output format (all 9)
1. interface/subsystem
2. exact firmware addresses (runtime 0x10xxxxxx)
3. relevant hardware register addresses
4. call chain (producer -> queue/request -> consumer -> state mutation/completion)
5. inferred external function
6. input / output / bidirectional
7. evidence level (see above)
8. what remains unresolved
9. next highest-value static-analysis step

## Hardware MMIO map (statically established: ldi:32 immediate distribution)
On-chip peripheral register space clusters at 0x40000000-0x401Fxxxx:
  0x40000000(165) 0x40010000(5) 0x40020000(5) 0x40030000(136) 0x40040000(581,display)
  0x40050000(104) 0x40060000(181) 0x40070000(4) 0x40080000(4) 0x40090000(45)
  0x400A0000(63) 0x400B0000(36) 0x400C0000(38) 0x400D0000(101) 0x400E0000(4)
  0x400F0000(5) 0x40100000(244) 0x40120000(150) 0x40140000(79) 0x40150000(95)
  0x40160000(61) 0x40170000(40) 0x401C0000(49) plus sparse 0x402x/0x408F4000/0x40C00000.
SDRAM / variables: 0xC0000000-0xC007xxxx (high counts). Values like 0xCCCCCCCD or
float-looking words are constants, not MMIO.
Known display regs: mode-2 0x400400C8, mode-7 0x400408C8.

## Tools (in interfaces-branch/tools/, run from there; all offline, read-only)
- k5ii.rom (symlink to the verified deobfuscated image)
- fr_subset.py: decode(b,p)->(nbytes,text); conservative FR30 subset.
- dis.py START END : linear disassembly of a runtime range.
- grange.py LO HI [regex] : strings whose runtime addr in [LO,HI], optional regex.
- xref.py ADDR... : 32-bit big-endian refs (ldi:32 #imm and raw pointer words).
- rcall.py ADDR... : PC-relative call/call:d sites + 32-bit immediates to targets.
- regscan.py : MMIO immediate distribution.
- strings_off.py N : all ASCII strings >=N chars with runtime address.
- evidence/all_strings.txt : precomputed strings (min len 4) with addresses.

## Method
Prefer producer -> request/queue -> consumer -> state/completion tracing over naming
from nearby strings. Save RAW evidence (disassembly listings, xref dumps) to files in
evidence/ so another model can independently audit. Keep curated findings separate.
