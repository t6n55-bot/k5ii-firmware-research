# K-5 II main SoC identity — convergence of ROM fingerprint, PCB atlas, and public part data

Compiled 2026-09-30. Purpose: pin down what the main processor (the FR core running
`k5ii.rom`, sha `c551371f…`) actually is, so the datasheet-gated questions (UART
pin-ball, peripheral clock → baud) can be bounded honestly. Three independent
evidence sources converge. (S2 revised 2026-12-19: the MB91696AM guess is withdrawn.)

## S1 — The control core is Fujitsu FR-family (this ROM). *Statically established.*
`k5ii.rom` decodes cleanly as **FR-family** (FR30/FR60-class): `ldi:32`=`0x9f8x`,
delayed slots (`call:d`/`jmp:d`/`bra:d`), the memory bit-op RMW family
(`BANDL`/`BORL`/`ANDH`/`ORH`/`BTSTL`), `int #0x40` syscalls. These are FR encodings,
not ARM/Thumb. The debug UART (bank `0x60`), CPUCOM, script engine and shutdown
logic all run on this FR core. So whatever the marketing says, the **system/control
core is FR**, and it is the one that owns the debug console.

## S2 — Part: a pre-ARM Milbeaut, most likely the M-5 generation (PRIME II). Exact part number unknown. *Inferred; revised 2026-12-19.*

Earlier versions of this note (and the summaries built from it) gave RiceHigh's 2012 guess **MB91696AM**. That guess is
ruled out:
- **Wrong core.** Fujitsu's 8 Feb 2011 press release says the MB91696AM "is equipped with two ARM processors"; the 6th
  Milbeaut generation is the one that moved the control CPU from FR to dual-core ARM. This ROM is FR code throughout
  (S1), and its RTOS, UART and CPUCOM all run on that FR core. The former explanation ("the ARM cores are internal
  media engines") has no support in the ROM.
- **Wrong date.** MB91696AM samples shipped in April 2011; the K-5 was announced in September 2010.
- **Wrong camera.** The PCB atlas parts search found the MB91696AM/BM (ARM logo on the package) to be **PRIME M** (K-30,
  K-01, K-50), not the K-5. RiceHigh's claim rested on fps figures, not on a chip photo.

What the evidence supports instead:
- **Same platform as the K10D's MB91683 (M-4), one step later.** ROM at `0x10000000`, work RAM at `0x6a000000`, SDRAM
  `0x80000000`/`0xc0000000`, low I/O `0x0–0x5ff` with the same ICR block, REALOS/uITRON through `int #0x40`, and the
  same image units at the same bases (JPEG `0x40030000`, 2D engines `0x40060000`, resize units `0x40020000` /
  `0x400f0000`), several with revised register layouts. See `docs/K5II_RELATED_WORK_K10D_REPOS.md`.
- **The K-7's PRIME II is a Milbeaut M-5 with an FR core** (pentax-hack.info: K-7 and K-m = "Milbeaut M-5", Softune
  REALOS/FR; recorded in `pcb-atlas/notes/PARTS_notes.md`). Pentax names the K-7, K-5 and K-5 II engine "PRIME II".
- **Physically:** the main BGA has a black lid printed only "PENTAX" (`0005-A00 / 12xx xxx / 1.1`, a Pentax code), so
  the die marking is hidden. The size is \~17–19 mm, estimated from photos, not measured. The K-7 board has the same
  style of package in the same position; its lid code could not be read (stellacasse photo, too little resolution).

Open points:
- The exact MB91 part number, and whether the K-5 uses the K-7's silicon or a later revision. The K-5 handles about
  50% more pixel throughput (16.3 MP × 7 fps vs 14.6 MP × 5.2 fps) and records 1080p where the K-7 records 720p.
  The K-7 board carries discrete DDR2 (hynix H5PS1G63EFR) on its rear side, where the K-5 has CHIPSIP modules; the
  K-5 II sensor side carries DDR3 (SK hynix H5TQ4G83AFR).
- **How to settle it:** decode the public K-7 firmware 1.01 (pentax-hack.info, `frmcrypt.exe`) and diff it against
  this ROM: MMIO bases, memory-controller init, any chip-ID or revision reads. Matching init → same silicon.

## S3 — No public datasheet for the exact part; FR-family manuals apply for semantics. *Statically established (search) / inferred (applicability).*
Searches for an MB91696AM datasheet return nothing (custom imaging SoC, NDA-only).
BUT general FR-family peripheral manuals are public — **MB91F109** (bitsavers/
mikrocontroller.net) and the **FR60 MB91460-series** (Infineon) — and the FR serial
(UART/USART/"MultiFunction Serial") and GPIO port register conventions are shared
across the family. Consequence:
- The **register semantics** of bank `0x60` (UART), `0x90`/`0xb0` (port config) and
  `0x100` (GPIO bit-port) can be interpreted against public FR docs.
- The **exact pin-ball / package mapping** (which port bit routes the `0x60` TXD/RXD
  pin) is a per-part fact that the public docs do NOT contain — this is the residual
  datasheet/PCB wall from `uart_debug_console_findings.md` U5.

## S4 — Baud: formula known, clock is the missing input. *Inferred / still-unknown.*
UART baud reload (`0x66`) = `0x2BE` = **702**. Public FR baud formula (timer reload,
16× oversample): `reload = Φ_periph / (16 · baud) − 1` ⇒ `baud ≈ Φ / (16 · 703)`.
- If `Φ ≈ 108 MHz` ⇒ ~**9600 baud**; if `Φ ≈ 216 MHz` ⇒ ~19200. The peripheral
  input clock Φ is **not established** from ROM, and the exact divider/oversample of
  this specific serial block is unconfirmed, so this is a *hypothesis*, not a result.
- **Reliable route stays empirical:** if the TX pad is ever found, derive baud from
  the shortest bit width on a scope/LA. Try 9600 first as the cheapest guess.

## What this gives the project
- Confirms the analysis target: an FR control core inside a Milbeaut LSI. The FR
  instruction model, RTOS (`int #0x40`), and peripheral conventions are all correct
  to reason about.
- Bounds the UART physical hunt precisely: register *meaning* is knowable (FR docs);
  pin *ball* is not (custom part) — matches atlas TP-CAND-01 as the empirical target
  if a pad exists.
- Kills the idea that an exact register map is a web-search away — it isn't; the part
  is NDA. Progress on pin-mux is now a *physical* step (probe TP-CAND-01), not a
  further ROM/datasheet step.

## Sources (public part data)
- Milbeaut overview / generations: en.wikipedia.org/wiki/Milbeaut
- Fujitsu MB91696AM press, 8 Feb 2011 (6th-gen Milbeaut, two ARM cores, samples April 2011; ruled out for the K-5):
  engadget.com/2011/02/09/fujitsus-next-gen-milbeaut-image-processor-does-single-chip-hi/
- PRIME II named for K-7, K-5, K-r: dpreview.com/reviews/pentaxk5; K-7 PRIME II: ricoh-imaging.co.jp/english/products/digital/k-7/feature_6.html
- K-7 mainboard photos: stellacasse.blog.fc2.com/blog-entry-60.html
- FR-family register conventions: MB91F109 manual (mikrocontroller.net attachment
  529778); FR60 MB91460A-series datasheet (Infineon).
