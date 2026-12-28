# Pentax K-5 II Firmware Research — Knowledge Base

> Offline copy exported 2026-11-22 from the shared knowledge-base document (includes the K-5 IIs hand-off results). The two drawings are placeholders in the text.

Nov 22, 2026 · updated Dec 23, 2026 (Custom Image colour tables, section 8)

## 1. What this is

The Pentax K-5 II firmware 1.04 boots, draws its screens, walks its menus and plays back real photographs inside a Python emulator written for this project, with no camera attached. Everything here was learned offline from the public firmware update file. No camera was written to, no firmware was flashed, and no modified firmware exists. The work runs in numbered milestones (M1 to M69 as of 2026-11-22); each one has its own report, test additions and a re-ranked backlog.

**Why.** Pentax has had no firmware-modding scene comparable to CHDK or Magic Lantern. The aim is to build the understanding, tooling and documentation that such a scene would start from: a mapped firmware, an emulator that runs the original code, and reversible configuration channels. The first proof that this is worth doing was manual video exposure on the K-5 II, a feature the camera never shipped, reached through its own text configuration file without touching flash (section 8).

**The boundary we hold.** In bounds: decoding, analysis tooling, running the original firmware offline, modelling proposed changes and documenting what a change would target, and reversible RAM or SD-card configuration. Out of bounds: an installable modified firmware image, re-sealing a modified image, writing to the camera, destructive service commands, hardware exploitation and persistent setting changes. One item in the service-script engine (the factory data-clear and adjustment-read commands) was deliberately left unexecuted; it stays on the backlog as "not pursued".

**How to read the evidence labels.** Every claim in the milestone reports carries one of five labels, and this document keeps them.

| Label | Meaning |
| --- | --- |
| EXECUTED | The original firmware code ran in the emulator and produced the stated result; the run log and summary file exist. |
| STATIC | Read from the disassembly, tables or strings; not executed. |
| RECONSTRUCTED | Assembled from several executed or static pieces; the whole was not observed in one run. |
| INFERRED | The best reading of indirect evidence; could be wrong. |
| UNKNOWN | Not determined; stated so instead of guessed. |

**Where the numbers live.** Addresses are runtime addresses of the main CPU (ROM file offset plus 0x10000000) unless the text says sub-CPU. Milestone names such as M47 refer to the report `K5II_M47_REPORT.md` in the project folder; section 12 lists them.

## 2. The camera and its firmware image

The K-5 II is a four-processor camera, and the public update file carries firmware for three of them. The image analysed throughout is the main CPU's, decoded from the official 1.04 update file.

**The update file.** `fwdc216b.bin`, 11,272,192 bytes, SHA-256 `897082d3…4bb4`. The transform is an XOR that is its own inverse, so the decoder reproduces the original byte for byte (M1, verified both with the public ptxfwtool and with the project's pure-Python `k5ii_fw.py`). The decoded analysis image has SHA-256 `c551371f…899c` and runtime address = file offset + 0x10000000 for the main region.

| File region | Content | Evidence |
| --- | --- | --- |
| 0x0–0x100 | Preserved header: `PENTAX K-5 II`, `Version 1.04` | STATIC |
| 0x100–0xa00000 | Main CPU firmware (Fujitsu FR), big-endian sum-to-zero over the region | STATIC, EXECUTED (it boots) |
| 0xa00000–0xa00100 | Second header, `PENTAX K-5II` | STATIC |
| 0xa00100–0xa80000 | `KB536C.BIN`: a complete bare-metal FR firmware, link base 0x80000, reset vector 0x8b55c, 256 KB RAM. This is the sub-CPU that owns switches, lens, flash and power (M54, M58, M64). It boots in the same emulator. | EXECUTED (boot), STATIC (role) |
| 0xa80000–0xac0000 | `KB536S`: the FM3 Cortex-M3 shake-reduction controller's image, XOR-obfuscated with the same scheme (vectors: stack 0x200037b8, reset 0x231); `KB536B` tail | STATIC (M64, M66) |

The on-chip boot ROM and bootloader are outside the file. The `DEVELOP.MOD` check that unhides the test menu is not in the main image, which places it in that bootloader (INFERRED).

**Processors and who owns what.**

| Processor | Package on the T101 board | Firmware we hold | Owns |
| --- | --- | --- | --- |
| Main CPU: Fujitsu Milbeaut LSI of the pre-ARM generation (most likely M-5, the K-7's PRIME II family), FR control core; exact part number unknown, lid hides the die (not MB91696AM, which is ARM-based PRIME M) | \~17–19 mm BGA with a PENTAX lid (estimated from photos, not measured) | main image | display, USB, SD and file system, image pipeline units, settings flash, the debug UART, the CPUCOM link master |
| Sub-CPU: FR core (KB536C) | unmarked mid BGA (INFERRED) | second region | switch image, e-dials, mode dial, lens communication, flash / P-TTL, battery ADC, power cut |
| Shake-reduction controller: Fujitsu FM3 (MB9B family) | BGA at the grip end | tail (KB536S) | sensor-shift SR; serves one serial channel only |
| Switch scanner: Fujitsu MB95F698K (F2MC-8FX) | 48-pin QFP, sensor side | none | feeds the sub-CPU's switch image over serial channel 3 (INFERRED, M66) |

The main CPU never touches grip, hot-shoe, lens or PC-sync lines directly: the reachable code issues no MMIO for them and reads cached data objects delivered over CPUCOM (section 6). Also on the board: two ST M29W640GB NOR flashes, DDR3 and DRAM, a Wolfson WM8990 audio codec. The K-5 and K-5 II share this board; no K-5 IIs board photo exists publicly.

**Memory map of the main CPU (CPU view).** ROM at 0x10000000; DRAM window at 0xc0000000, with 0x80000000 as its uncached alias (the firmware reads hardware-written buffers through the alias, M33); on-chip peripheral units at 0x40000000–0x401fffff (section 7); FR low I/O banks below 0x10000 (UART at 0x60, CPUCOM serial at 0x80, GPIO ports at 0x5a0–0x5b0 and 0x100–0x109, timers at 0x67000000). The settings sector lives in the main flash at 0x10004000 (section 5).

## 3. The tool chain

Everything is Python 3 with no dependencies beyond the standard library and Pillow for PNG output: about 15,700 lines across roughly 90 scripts in the tools folder, plus a 121 MB SQLite atlas of the firmware. No off-the-shelf Fujitsu FR execution emulator existed (QEMU and Unicorn have no FR target; Ghidra only disassembles), so the interpreter was written from the instruction encodings recovered while disassembling.

| Layer | Files | What it does | Tests |
| --- | --- | --- | --- |
| Firmware package | `k5ii_fw.py`, `k5ii_decode.py` | Decode and re-encode the update file byte-exactly; implement the updater's own structural checks offline (M1) | round-trip to the original hash |
| Disassembly and search | `fr_subset.py`, `dis.py`, `xref.py`, `xref_imm.py`, `find_ldi32.py`, `resolve.py`, `rcall.py`, `regscan.py`, `mmio_in_func.py`, `scan_lowio.py`, `tracer.py`, `strings_off.py` | FR disassembler, cross-references, `ldi:32` immediate search, C++ vtable and function-table resolver (vtable entries are 8-byte adjustor + pointer pairs), MMIO scans | — |
| FR interpreter | `fr_emu.py` | Big-endian FR core: full integer ISA incl. delay slots, step division, bit-op memory family, DMOV, PS/CCR/ILM, TBR/RP/SSP/USP, RETI; ROM-backed memory with a sparse RAM overlay and the 0x80000000 uncached alias; breakpoints, tracing, instruction budgets, callable stubs, an `int #0x40` hook that can block a task | 34/34 |
| Kernel model | `p3ntax_rtos.py`, `p3ntax_hwmodels.py` | Strict uITRON (REALOS) kernel on top of the interpreter: tasks with priorities and slices, event flags, semaphores, mutexes, mailboxes, memory pools, alarms, cyclic handlers, a camera clock, idle fast-forward; hardware models for the DMA controller, timers, GPIO lever pins, the UART console, the sub-CPU link, the display controller, the 2D engines, the icon codec unit, the image unit, the resize units, the SHA-1 unit and the card unit | part of the suite |
| Milestone pipeline | `p3ntax_m21.py` … `p3ntax_m62.py` (30 modules) | Each milestone adds a set-up stage, probes and observers to the chain; the current entry point is `p3ntax_m62.py`, and every run writes a JSON summary and frame PNGs to `m21_traces/` | `p3ntax_rtos_tests.py` 162/162 |
| Virtual SD card | `p3ntax_vcard.py`, `p3ntax_m39.py` | A FAT16 image served through the firmware's own media service: service scripts, a DCIM tree with real photographs, written files come back out | in the suite |
| Graphics | `p3ntax_icon_codec.py`, `p3ntax_lcd.py`, `p3ntax_framebuffer.py`, `p3ntax_m47.py` | The two-stage icon codec (software stage 1 + the hardware unit's stage 2, bit-exact), the 48×48 UI font atlas, the LUT, plane readers that turn the display buffers into PNGs at every page flip | 47 LCD checks |
| Firmware atlas | `build_p3ntax_atlas.py`, `p3ntax_atlas*.py`, `p3ntax_atlas.sqlite` | 44 tables: 40,565 functions, 176,934 call edges, 1,738 vtables, 220 services, 65 tasks, 349 kernel objects, 256 interrupt vectors, 49 syscalls, strings, MMIO sites, curated findings and unknowns; a query CLI and 24 consistency checks; rebuilds in about 2.5 minutes | 80 |
| Earlier harnesses | `p3ntax_menu_show.py`, `p3ntax_script.py`, `p3ntax_ui_activation.py`, `p3ntax_screencontrol.py`, `p3ntax_virtual_camera.py`, `p3ntax_workbench.py`, `p3ntax_filter_preview.py` | M8–M19 single-task harnesses (service menu, script path, Digital Filter previewer) and the patch-analysis workbench that reports what a change would touch without producing an image | 26 + 65 + others |

**How a run works.** The pipeline resets the emulated SoC, runs the firmware's own crt0 and boot task, lets the 60 firmware-created tasks start under the kernel model, answers the sub-CPU link with the model, and then drives the camera with scripts on the camera clock: `P3NTAX_KEY_SCRIPT` (key presses in milliseconds), `P3NTAX_DIAL_SCRIPT` (e-dial detents), `P3NTAX_SUB_MSG_SCRIPT` (arbitrary sub-CPU messages). A 100-million-instruction playback run takes about 20 minutes on a laptop; the longest run to date was 1.6 billion instructions. Observers record every page flip, every unit job and every kernel transition; the summary is the evidence, never a capped trace.

**Discipline that paid off.** Every hardware model is opt-in through an environment variable, so a run can show which model a result depends on. Host interventions are logged as host steps in the summary. Tests are added at every milestone and never removed; a corrected finding gets a correction note in the old report rather than a silent edit.

## 4. What the emulator does today

From a cold reset the original firmware boots, powers on to its own shooting screen, opens and walks its menus from scripted keys and e-dials, changes settings, saves them to the emulated flash sector, powers off, and in playback decodes and shows real photographs from a virtual SD card. All of this is EXECUTED firmware code; the host supplies only hardware models and the scripted inputs.

&#91;embedded content: emulation stages · 7 stages, M20 to M69\]

Each stage was opened by the milestone range in its box; the playback stage is where a real photograph first appeared on the emulated panel.

**Stage by stage.**

1. **Reset and boot (M20–M23).** Reset vector, crt0 (board inits, BSS clear, .data copy), kernel start, 40 init routines, then the static boot task runs the whole module initialisation in firmware order: 220 services, 60 tasks, 96 event flags, 70 mutexes, 52 semaphores, 39 mailboxes, 23 alarms, 9 cyclic handlers. The boot task terminates by itself once the timer and DMA models answer.
2. **Power-on (M24–M31).** The controller waits for the sub-CPU's first reports, decides between the version screen (a lever held) and the normal branch, checks the validity markers (date, language and city set), enters shooting mode 0x30001, and settles after two switch-image pushes. The debug console prints the firmware's own diagnostics along the way.
3. **Rendered screens (M32–M37).** The display server task composes screens through the 2D engine and the icon codec unit into the plane buffers; with those units modelled the mode-P guide screen, the status screen, the version screen and the menus render with icons and text in the firmware's own LUT. The black text boxes of M36 were glyph cells of the 48×48 UI font, solved in M37.
4. **Menus and keys (M38–M48).** A virtual card lets power-on complete normally; MENU opens the Rec menu, the four-way pad walks it in place, OK opens item dialogs and confirming changes the setting (shots-remaining 109 to 192 after a JPEG quality change). Every page flip is read back as a PNG; all 14 menu pages were captured.
5. **Settings and power-off (M49–M52).** One RAM master and two working copies; the power-off sequence runs to the unanswered power-cut command once the power manager's sub-CPU round trip is answered; settings persist in flash sector 0x10004000 through RAM-resident NOR primitives, and an emulated power cycle reads them back.
6. **Playback (M57–M63).** The SHA-1 unit and the image unit's three interrupt pairs were the last blockers; the firmware then decodes the still, resizes it in four passes, composes it with the info bar and flips it to the panel. The INFO key cycles the display modes; a tampered EXIF Artist byte produces the firmware's yellow warning icon next to the photographer name.
7. **E-dials (M53–M69).** Five milestones of negative results, then the dial law: switch-image byte 10 is a signed detent count that steps the menu page ring, byte 9 steps the tab group. The whole chain from the sub-CPU's serial command to the UI task's ring stepper is read instruction by instruction (section 6).

**What it cannot do yet.** Live View and capture (the sensor pipeline and the DSP are not modelled), movie recording, the histogram display mode (a software loop that never terminates on the model's planes, 1.6 G instructions tried), the zoom view in playback (no offline oracle for the resize unit's strip output), USB, and anything that needs the sub-CPU's real behaviour beyond the modelled message set.

## 5. Firmware architecture map

The main firmware is a C++ application on a uITRON real-time kernel (Fujitsu REALOS): 60 tasks talk through mailboxes and event flags, 220 named services are looked up through a registry, and a controller state machine owns the camera's mode while a display manager owns what is on the panel.

&#91;embedded content: input to panel · 6 stages down, 5 up\]

Input descends the left column from the switch scanner to the display manager; the picture climbs the right column from the UI task to the display controller, whose base-register write is the page flip the observers read.

**Boot (EXECUTED, M20–M23).** Reset vector 0x10001ffc, crt0 at 0x100f242a (seven board inits, BSS clear, .data copy from ROM 0x1000ac08 to RAM 0xc0004590), stack 0x6a010800 in on-chip SRAM, kernel start 0x100fb28c, 40 init routines, then the static boot task 0x10481cf8 runs three phases of module initialisation: console first, display, file manager, card insert handler. The kernel is entered with `int #0x40` and the routine number in r12; 49 service calls are named in the atlas (`acre_tsk`, `twai_flg`, `trcv_mbx`, `sig_sem` and so on). Priorities, time slices and the idle behaviour are modelled from the kernel config block at 0x100fdf08.

**Tasks that matter most (EXECUTED roles).**

| Task | Role |
| --- | --- |
| 2 | Display server and UI task: composes screens, polls UI input (physical keys 0x00–0x29 and virtual ids 0x2a–0x36) |
| 10 | CPUCOM serial task: receives sub-CPU frames into the RX buffer |
| 48 | Input task: builds the 17-byte key record from the switch image, refreshes the settings working copy at each key |
| 50 | Playback worker: decode jobs, the software histogram |
| 58 | Display-manager loop: mode transitions, screen creation |
| 59 | Controller dispatch: per-state listeners, forwards key records to mode classes |
| 64 | Playback display-mode dispatcher |

**Controller and display manager.** The controller enters shooting mode 0x30001 once the settings object's validity markers (date, language, city set; value 0xa55a5aa5) hold; a lever held at power-on takes the version-screen branch 0x3000a instead. Display-manager modes found: 0x30011 consumer menu (screen 0x1), 0x30012 playback, 0x3000b focal-length input. A ROM mode-code table at 0x1071a860 maps codes to screen classes. Menus are drawn by a UI session built from stack elements with per-state listeners; there is no key table, and the only key that leaves a queue command is MENU. Three alarms shape behaviour on the model's clock: alarm 22 is the one-minute auto power-off, alarm 23 the three-minute screen timeout, alarm 3 the 1000 ms decode watchdog whose expiry prints "cannot be displayed".

**Render pipeline (EXECUTED, M32–M37, M47).** The display server composes each screen through the 2D engine at 0x40060100 and the icon codec unit at 0x40090000 into plane A, a pair of buffers (0xc1e1aa00 and 0xc1dcfa00) that alternate; a page flip is the task's base-register write to the display controller, with the apply register 0x40040028 only used for the status screen. Text is a 190-cell 48×48 font atlas blitted at three levels; menu labels come from a list widget and a string renderer, not from text components. The LUT holds 256 YCbCr + alpha records with index 127 as the transparent background.

**Settings (EXECUTED, M48–M52).** One RAM master at 0xc005a790 and two working copies; items are addressed by id (JPEG Quality is 0x50, stored at master + 0x420 + id). A dialog's confirm writes the master through two setter routines. At power-off the controller saves the block to the flash settings sector at 0x10004000 through RAM-resident NOR primitives (the only time the firmware writes its own flash in normal use); the next boot reads it back. Set-up Reset restores RAM from the ROM defaults.

**Owner data and the SHA-1 unit (EXECUTED, M57–M63).** Every still carries a three-record table of 20-byte digests (the serial and two owner fields). On playback the firmware hashes the fields in the hardware SHA-1 unit at 0x400c0000 and compares; a mismatch clears the "owner verified" flags and the playback info page draws a yellow warning icon (id 0x12a) beside the photographer name. The digests were reproduced offline with Python's hashlib against the user's own photographs.

**Service menu and script engine (EXECUTED, M8–M19).** The Development menu family (18 classes under one base constructor, vtable pointer at object + 0x58, handler slot 0) is a separate, ASCII-labelled subsystem from the consumer menus. A service script `[OPEN_DEBUG_MENU]` on the virtual card drives it; 56 script command names live at 0x1079f6b8 and the AUTORUN `$` interpreter has 25 command families. The factory data-clear and adjustment-read commands in this engine were not executed (section 1).

## 6. The two-processor link (CPUCOM)

Every switch, dial, lens and power event reaches the main CPU as a message over one serial link from the sub-CPU, and the link is emulated end to end: the firmware powers on, answers keys and dials, and prints its own link diagnostics on the model's replies.

**Transport (EXECUTED, M25).** A serial unit in the FR low I/O area at 0x80, plus three handshake lines on GPIO port 0x5a7: bit 6 REQUEST out, bit 2 ACK in (interrupt vector 2), bit 0 ALIVE in. Frames are 16 bytes: a command byte, 14 data bytes and a byte sum, protocol 1. At power-on the main CPU sends commands 0x1e, 0x04, 0x05, 0x03 and then polls with 0x01; the sub-CPU answers with messages 0x40–0x5e of fixed length, 0xee when idle. On a failed exchange the firmware prints "CPUCOM ERROR Out = Code, Cmd, Size / In = … / Current Protocol = 1" on its debug console. The message registry has 256 entries by command byte, 73 used; messages 0x40–0x5e land in an information-data store as C++ objects, 0x7x carry lens ids, 0x45 and 0x50 go to the power manager.

**Messages that matter (EXECUTED lengths from the five copy routines).**

| Message | Length | Content |
| --- | --- | --- |
| 0x41 | 11 B | Switch image: the state of every button, the pad, the lever, and the two e-dial counters. The KeyEvent path reads this. |
| 0x42 | 22 B | Status report: byte 0 is a sub-CPU state code 0–0x11; the UI's \~30 field wrappers decode this message through the field table at 0x1077c078 (payload byte, mask, shift per field). Bytes 9 and 10 are reserved (init-only zeros on the sub-CPU). |
| 0x43 | 25 B | Second status report (meaning per byte open) |
| 0x46 | 91 B | Report sent as 7 chunks of 13 bytes; has its own field table (0x1077c4a0); card-slot and power fields among its 24 known positions |
| 0x4a | 77 B | Power-up report the controller waits for (id 0xa0009) |
| 0x45 | — | Power manager round trip; its payload is never read, the reply only releases semaphore 12 |
| 0x70 | — | Power cut: the power-off sequence ends in an endless retry loop until the sub-CPU removes power |

**The switch image and the key record (EXECUTED, M64–M69).** The input task copies the 11-byte image into a 17-byte key record and derives bytes 12–16 from it. Key ids are table-driven (key table 0x1077bf18): byte 3 bits 0–3 are the four-way pad, byte 5 bit 2 the lever, byte 9 and byte 10 the front and rear e-dial counters as signed detent counts, byte 4 a lens-side code whose low nibble is classified into record bytes 12 and 13 (classes 4, 8 and others; a class change leaves the menu for the status bar, class 8 switches the display off). Named key ids: 0x06 OK, 0x07 MENU, 0x09 INFO, 0x0a playback, 0x11 UP, 0x12 DOWN, 0x13 RIGHT, 0x14 LEFT, 0x1e lever, 0x2a/0x2b dials, 0x32 mode dial. The UI task's input poller adds virtual ids 0x2a–0x36: 0x2d/0x2e are front dial forward/backward, 0x2f/0x30 rear dial, 0x32 and 0x34 "byte 12 / 13 changed", 0x35 "mode dial moved"; 38 screens listen to 0x32 and 37 to 0x35.

**The dial law (EXECUTED, M65–M68).** Byte 10's signed count steps the menu page ring, a 14-entry table of tab ids `[1 2 3 4 5 8 9 a b c e f 10 11]`, by count modulo 14 with one wrap; byte 9's sign steps one tab group through a next/previous table. The chain is read instruction by instruction: sub-CPU serial command, serial task, input task record builder, controller per-state listener dispatch, mode-class key handler, page object, UI task poller, page handler, ring stepper, display-manager slot 67, task 58 transition, page flip about 150 ms later.

**The sub-CPU firmware (STATIC and EXECUTED boot, M54–M66).** `KB536C.BIN` is the other end of the protocol: its transmit table holds all 26 message codes with 13-byte data chunks, and its 0x42 builder fills bytes from a RAM state block at 0x34500. It does not read switches from its own ports: it receives the switch image over its serial channel 3 by command/response exchanges (command 0x3a's byte 3 is one dial counter, a 14-byte bulk block's byte 4 the other), which is why a third processor, the MB95F698K, is inferred as the physical switch scanner. The FM3's image serves a single different channel, which rules it out for that role.

**What the model does.** `SubCpuModel` answers the poll, sends the power-up reports after command 0x04, posts switch images from key and dial scripts, answers the power-manager command with `P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0"`, and can post any message by script. Everything it sends is RECONSTRUCTED content; what the real sub-CPU puts in 0x42, 0x43 and 0x46 is largely UNKNOWN.

## 7. Hardware units mapped

The Milbeaut SoC's imaging and display units sit at 0x40000000–0x401fffff and are shared with other Fujitsu Milbeaut cameras (the Pentax K10D and Nikon Expeed use the same blocks at the same bases). Nine of them are modelled well enough for the firmware to complete its jobs; the register meanings below are EXECUTED unless marked.

| Base | Unit | What is known | Model |
| --- | --- | --- | --- |
| 0x40040000 | Display controller, block A (640×480 panel) | Live and standby buffer pairs for the image layer (Y/Cb/Cr) and the 8-bpp OSD layer; apply register +0x28; +0x7e display on; LUT bank at +0x400 (256 × alpha, Y, Cb, Cr; index 127 transparent) | base-register observer, LUT reader, PNG export |
| 0x40040800 | Block B (720-wide) | TV encoder, NTSC/PAL from the settings bridge; its own LUT at +0x400 | observed only |
| 0x40050000 | Block C | third output path, LUT at +0x400 | observed only |
| 0x40060100 | 2D engine | fill and copy jobs; control op in bits 8–10, start bit 14; siblings at 0x40060080 and 0x400600c0 | fill/copy model (`P3NTAX_2D_MODEL`) |
| 0x40090000 | Icon codec unit | stage 2 of the UI resource codec (stage 1 is software zero-run + differential Huffman); also decodes the 48×48 font atlas; bit-exact in `p3ntax_icon_codec.py` | full codec |
| 0x40030000 | Image unit (JPEG decoder) | job start +0xf20 bit 14; three interrupt pairs (+0xff4/+0xff6, +0x402 enable and status in the high byte, +0xe/+0xf); header event and done event with a 4-bit result code; +0xf28 stream physical address, +0xf24 sector count; output Y, Cb, Cr planes 4:2:0 at full size, no scaling | job model with planes decoded by Pillow |
| 0x400f0000, 0x40020000 | Resize units (resolution converters) | descriptor of 0x1c words: four source and four destination addresses, pitches, phases, destination size at +0x18/+0x1a (13-bit), source-to-destination ratio in 8.8 at +0x14/+0x16, address low nibbles at +0x2c/+0x2e; one plane per job; the main picture goes through four halving passes; op table at 0x1078df90 | resize model (`P3NTAX_M62_RESIZE`); zoom-view strip output has no oracle |
| 0x40150000 | JPEG encoder | identified from the vector-24 group interrupt map (18 units) | STATIC only |
| 0x400c0000 | SHA-1 hash unit | padding and digest registers, enable/done bit 14; digests reproduced offline with hashlib | full model |
| 0x67000000 | Kernel timer block | status word +0x24 bit 0x20000 polled by the boot task; one-shot and periodic timers | timer model |
| low I/O 0x60 | Debug UART | TX data 0x64, status 0x6c bit 10, baud reload 0x66 = 0x2be; output only, no receiver anywhere in the firmware | console capture |
| low I/O 0x80 | CPUCOM serial | see section 6 | sub-CPU model |
| GPIO 0x5a0, 0x5a3, 0x5a7, 0x5a8, 0x5b0 | Levers, pad pins, link handshake, ready bit | the version-screen lever and the four-way pad are GPIO pins read by the firmware itself | pin models driven by the key script |
| DMA controller | Memory-to-memory and unit transfers | completion-only model since M22; the render pipeline needed real fill/copy semantics on top (M32) | completion model |

**Address views.** The CPU reads RAM at 0xc0000000; the units are given physical addresses (CPU address and 0x3ffffff0); the firmware reads hardware-written buffers (decoded icons, the font atlas) through the uncached alias at 0x80000000. Getting this alias right was the step that turned black boxes into icons (M33).

**Not modelled.** The sensor and capture pipeline, the DSP whose firmware is in the packed tail, the SD host controller behind the media service (the card is served at the service level), USB, audio, the shake-reduction link to the FM3.

## 8. Reversible channels and what they gave

The camera reads three kinds of file from the SD card root and writes diagnostics back to it. All of these are RAM-only, cleared by a power cycle, and were confirmed on the owner's camera (physically verified); none writes flash.

**Development mode.** An empty file named `DEVELOP.MOD` on the card root unhides a TEST MODE menu tab (Capture system test, AF area test, String display test, Icon test, DEBUG MODE DISABLE). The check is in the bootloader, not in the main image. In this mode the camera writes `AeDa####.TXT` (full auto-exposure state with a 32×32×5-channel metering grid, sensor temperature, lens data, AWB gains, AF state), `SYSPARAM.TXT` (its current engineering parameters) and `Ref####.TXT` (card write-speed) to the card. The display tests are harmless; the capture and AF tests move hardware.

**`C:\SYSPARAM.TXT`: 60 engineering parameters.** Lines of the form `[NAME] value@` (the trailing `@` is required) are parsed at boot and at Live View entry into the auto-exposure RAM object at 0xc005c868. The parser and every field offset are mapped (M3, mod guide §6). Results on the camera:

| Parameter | Effect | Status |
| --- | --- | --- |
| `LV_INTEG_TIME` + `LV_FIXED_GAIN` together | Locks Live View and movie exposure: manual shutter in microseconds, gain pinned near base ISO. The K-5 II shipped without manual movie exposure; this is the project's headline mod. Flicker-free values: 10000 for 50 Hz mains, 8333 for 60 Hz. | confirmed |
| `ENABLE_SVD_1EV_UP` | Stills about one stop brighter at identical manual settings (raw domain) | confirmed |
| `STORE_LVAE` | Triggers the AeDa and Ref dumps after one Live View capture | confirmed |
| `LV_FIXED_GAIN`, `CIS_DIRECT_GAIN` values | Do not set the recorded video gain; the applied gain is computed by the AE and clamped per mode. A freely dialable video ISO is not reachable without a firmware patch (M3 mapped exactly the gate and clamp that a patch would touch; no patch was built). | negative, mapped |
| `DA_PARAM`, `DAC_PARAM`, `DA_TONE_FLAT` | No change to the JPEG; calibration-scoped. A reversible film simulation through this file is closed (M4). M4's reason, that the colour science lives in the DSP, is corrected below. | negative |
| `LIVEVIEW_TEMPERATURE_FREE` | Getter skips the thermal-handling block; probably lifts the Live View / video thermal cutoff | untested lever |
| `KILL_LV_AE` | A one-frame kick, not a lock | mapped |

**Custom Image colour tables (added 2026-12-23, STATIC, K-5 IIs 1.07).** The preset colour matrices and 22 tone curves are plain tables in the main ROM, not in the DSP as M4 inferred. Start-up code builds one record per preset in RAM (`0xc006ca74`, 0x2c bytes each) with pointers to them, and a selector at `0x104f04f8` picks the record by preset number. All 22 curves and six of the matrices are byte-identical to the Pentax KP's. Custom looks are therefore a data change, but no card channel that writes this RAM is known. The 1.04 image is not checked yet. Details: `docs/K5IIS_107_CUSTOM_IMAGE_COLOUR_TABLES.md`.

**AUTORUN `$` scripts (`C:\AUTORUN.536`).** A 25-command interpreter: overlays and text drawing with the fixed 24×48 script font (8 colours, 8 symbol glyphs), battery and state queries, controller state transitions. Scripts cannot read arbitrary memory or write files, so they are an output channel for small dashboards only. One hazard is physically verified and root-caused: switching the camera off while a script that issued `$0,9,1,3` (Live View active) is running hangs the camera until the battery is pulled, because the display task's present never completes and the stop handshake waits forever. Exit the script first.

**Service scripts (`C:\<8 digits>.<3 digits>`).** 56 bracketed commands such as `[SCRIPT_EN_MODE EN]` and `[OPEN_DEBUG_MENU]`, executed by the service engine; the emulator runs this path from a virtual card to the Development menu (M19). The data-clear and adjustment commands in the same engine are not pursued.

**The firmware updater (M1, STATIC).** The update file is XOR-obfuscated, not signed: no cryptographic primitive exists anywhere in the image, the pre-flash checks are structural (length, model id 0x00012f70, version, region-end markers), and the only content check is a self-referential readback after programming. What happens at boot in the on-chip ROM and whether the bootloader can reflash a corrupted main image from the card are UNKNOWN, and no recovery-from-brick path is proven. That, not signing, is the reason the project does not flash anything.

**The boot block's recovery loader (added 2026-11-22 from a K-5 IIs 1.07 hand-off, verified on 1.04).** The routine at 0x100f0ca4 that M23 had called a kernel driver init is an SD raw-sector recovery loader, byte-identical between the two bodies. It runs only when GPIO 0x5a3 bit 6 reads 0 and 0x5a8 bit 0 reads 1 at reset. It then reads sector 0 of the card through its own driver, checks the image header word (0x218 on the K-5 II) and the marker 0xa55a5aa5, reads 0xa00000 bytes, checks five marker pairs, copies a 0x750-byte flasher into RAM and reprograms the flash from it. The firmware's own service command `CRE_RECOVERY_FW` writes such a card through block device 0xb0, the SD card, and not the camera flash (our earlier reading of that command is corrected). EXECUTED: with 0x5a8 bit 0 reading 0 the branch is skipped and the boot, the sub-CPU link and the screens are identical; the port-write diff is exactly the branch's own writes. What drives those two pins on a real body, and whether the boot block survives a corrupted main region, stay UNKNOWN, so the no-flash rule stands.

**Observation channels, ranked.** The SD card (telemetry files, no hardware); PTP/MTP over USB (standard device info and properties); AUTORUN dashboards; and the debug UART, whose text output is richest but whose pad on the board is unidentified (eight test-pad candidates in the PCB atlas; the console init muxes no pins, so the question is physical).

## 9. Open questions and the current backlog

The emulator runs the camera's user interface end to end; what remains open is the imaging side and the parts of the sub-CPU's protocol the model has to invent. The ranked backlog as of M70:

1. **Message 0x42, the sub-CPU's status report.** What each of its 22 bytes means, read from the main CPU's 57 reading functions and the sub-CPU's setters; the 25-byte 0x43 report likewise.
2. **The controller's mode set-up on the lens-side code.** What record-byte classes 4, 8 and others select; this is the switch the most screens listen to.
3. **The sub-CPU's lens tables.** A 54-case and a 66-case parameter table; which K-mount lens codes exist and what the rows hold.
4. **Field names by screen.** Which icon each field drives, per screen.
5. **The histogram page.** The software loop never terminates on the model's full-size planes (1.6 G instructions tried, task 50 alone 1.58 G); on the camera its input must differ. Derive the loop bounds from the image-info object; look for a reduced plane or a hardware sample unit.
6. **The warning icon's draw path.** Completeness item.
7. **Playback navigation and deletion** with the full model.
8. **The TV-out path**: block B's enable path and the Video Out setting id.
9. **The JPEG encoder at 0x40150000.** Static first.
10. **Which package is the sub-CPU.** The board atlas has candidates; no ROM step is left.
11. **The Custom Image tables on 1.04.** Run `tools/find_colour_tables.py` on the 1.04 image, then trace the selected record to the image unit (section 8).
12. The service engine's actions through the direct handler call: carried, not pursued.
13. Carried smaller items: flash geometry, the settings mapper's third id range, the font-job selector, the city editor's redraw timer, key 0x22, status-screen exposure values, switch codes 0x08 and 0x0c–0x20 in playback, the zoom job's strip output (no offline oracle).

**Longer-standing unknowns.** The on-chip boot ROM and bootloader; the DSP firmware in the packed tail (its format is foreign); the sensor, capture and movie pipelines (the movie task and the native video-ISO ceiling object are located but never run); the identity of the kernel timer block at 0x67000000; the transfer engine at 0x6a014xxx; the UART pad; USB vendor surface (the mass-storage and PTP stacks are standard, and no path leads from USB into the script engine).

**From the K-5 IIs hand-off.** The sub-CPU line that pairs with the main CPU's GPIO 0x5a8 bit 0, and the physical switch behind pin id 0x2a (GPIO 0x5a3 bit 6), which together select the boot block's recovery loader; the meaning of the sub-CPU's 22-byte status report is shared ground with the K-5 IIs work.

**Open on the mod side.** Whether `LIVEVIEW_TEMPERATURE_FREE` lifts the record-time cutoff; whether `ENABLE_SVD_1EV_UP` is free sensitivity or plain gain; whether the fixed-gain path reaches ISO 3200 in a dark scene. All three are reversible card-file tests.

## 10. Related work

Several outside efforts touch the same ground; two of them use the same Milbeaut platform and were read against our results.

| Work | What it is | How it relates |
| --- | --- | --- |
| rev\_k52s (K-5 IIs firmware 1.07) | A Ghidra plus LLM reading of the sibling model's factory script and debug menu | Addresses shift by +0x5a from our 1.04; it confirms the four SHOW modes of the service screen (version, script, switch test, dev menu) and that the sub-CPU firmware ships in the update file; it is wrong about the `int #0x40` mechanism. Unverified on a camera. |
| Pentax KP reverse-engineering notes (ARM, KB581) | A status document for a newer, ARM-based body | Transfers the project-code convention (K-5 II = 0x218 = KB536), the ModeSet token family and the handshake vocabulary. Its TTL shell and RAM-dump path do not exist on the K-5 II, which has only the older AUTORUN engine. |
| Penth4x K10D repositories (public 2026-11-20) | A one-C-file-per-function Ghidra reconstruction of the K10D firmware recompiled with Fujitsu Softune, a QEMU fork with an FR target and a K10D machine, and the toolchain mirror | Same memory plan (ROM 0x10000000, SRAM 0x6a000000, SDRAM alias 0x80000000, uITRON through `int #0x40` with the routine in r12) and the same peripheral IP at the same bases: the image unit with its high-byte enable at +0x402, the 2D engines at 0x400600xx, the resolution converters at 0x40020000 and 0x400f0000. Different CPUCOM protocol and SD host. Their QEMU core is an interpreter in C that could serve as an ISA oracle or a speed path for our runs; nothing of it was built or run here. They flash real hardware; we do not. |
| Penth4x/xray (read 2026-12-28) | One memory-map infographic per Pentax body, no text or sources | The K-5 and K-5 II diagrams were checked against the official 1.16 and 1.07 files: several entries are contradicted (file names, header size, one-CPU picture, 256 MB RAM budget). Notes offered back: `contrib/xray/K-5_K-5II_verified_notes.md`; facts re-derived by `tools/xray_check.py` |
| Nikon Hacker (Expeed) | The community emulator for Nikon's Milbeaut-based processors | Its `FrResolutionConverter` model agrees with our reading of the resize unit's address low nibbles; cited by the K10D QEMU comments as well. |
| hcarvalhoalves/pentax-rom (PENTAX ROM emulator project, GPL-2.0) | A multi-generation effort (PRIME I–IV) with a QEMU fork; emulates the K-1 II and KP, and has first notes plus an update-file splitter for the K-5 II 1.07 (its `prime-ii/`). No firmware included. | Same decode scheme and the same second-image layout we see (link base 0x80000). Its K-5 II notes left the second FR image's role unchecked; our contribution there documents it as the CPUCOM partner (command table `0xef804`, reply `0xefc04`, the sequencer) and adds a K-5 1.16 cross-body check (`docs/K5II_K5_second_fr_region_crossbody.md`). It is the contributor's own project, not ours. |

**Public tooling we rely on.** ptxfwtool for the update-file container (our decoder agrees byte for byte); llvm-mc for Thumb snippets of the FM3 image; Pillow for images.

**K-5 IIs 1.07 hand-off (received 2026-11-22; the hand-off belongs to its author and is not published here; our reply is `K5II_REPLY_TO_K5IIS_107.md`).** A static study of the sibling body's firmware (Ghidra, no emulator) sent by another user. Verified on our image: the boot-block recovery loader, its RAM flasher, the reset entry, the marker table and the palette and theme records are byte-identical across body and version (SHA-256 compared); the boot block as a whole differs in its kernel configuration. Two runs answered its requests: the recovery branch is not needed for the emulated boot, and the Setup menu's Display Color item is settings id 0x19e, the index into six theme tables that recolour palette entries 203 to 221. On the status screen that is the background field (index 210) and one small element; icons and text never use those entries. Its correction of M23's timer reading (the I/O blocks at 0x4e, 0x5e and 0x6e are FR reload timers) is adopted. Open between the two projects: the recovery loader's entry pins on a real body.

## 11. Sharing notes

This page is the shareable summary; the detailed reports, the tools' source and the atlas can be handed out on request, and nothing here is hosted on a public code site by choice.

**What can go out as it stands.**

- This document and the milestone reports (`K5II_M21_REPORT.md` to `K5II_M69_REPORT.md`), the investigation document, the architecture documents and the mod guide. They contain addresses, tables and findings, no firmware bytes beyond short disassembly excerpts.
- The tools: all Python written for this project (interpreter, kernel model, hardware models, pipeline, atlas builder, codecs, tests). They contain no firmware data; they expect the user to supply the decoded image.
- The atlas database schema and the CSV exports of function, service and memory-region tables (names and addresses, not code).
- Rendered firmware screens from the emulator (menus, status screen, version screen, playback frames of test photographs). The frames that show the owner's name on the playback information page are excluded.

**What should not go out.**

- The firmware update file and the decoded image. They are Ricoh Imaging's copyrighted code; share the SHA-256 hashes and the decode recipe (the public ptxfwtool reproduces it) instead.
- The owner's photographs and any file carrying their EXIF owner fields.
- Anything that reads as a flashing or patching procedure. The project documents what a change would target and nothing more; the boundary in section 1 applies to readers too.
- The service engine's factory commands beyond their existence. Data-clear and adjustment commands write persistent calibration.

**Caveats a reader should carry.** Firmware 1.04 only; the K-5 IIs 1.07 addresses shift by about +0x5a in the regions compared. Everything labelled EXECUTED ran in an emulator whose hardware models are the project's own; the sub-CPU's real message contents are reconstructed. Nothing in sections 4 to 7 was confirmed on a camera; everything in section 8 marked confirmed was.

**How to cite.** Name the milestone report and the evidence label, for example "M65, EXECUTED, five runs" or "M66, INFERRED". Addresses are main-CPU runtime addresses of firmware 1.04 unless the text says sub-CPU, in which case they are link-base addresses of `KB536C.BIN`.

## 12. Document and milestone index

All files live in the project folder; the emulator and its traces in `interfaces-branch/tools/`. Each milestone has a report and the next milestone's backlog.

| Document | Content |
| --- | --- |
| `K5II_MASTER_REFERENCE.md`, `K5II_MASTER.md` | The 2026-10-20 consolidated reference: ROM identity, hardware, RTOS, script engine, display, interfaces, observation channels, the power-off hang |
| `K5II_ROADMAP.md` | Direction, boundary and a dated progress entry for every milestone M1–M69 |
| `K5II_MOD_GUIDE.md` | Development mode, the confirmed video-exposure mod, disabled features, telemetry files, the 60-parameter SYSPARAM catalog |
| `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` | §1–§56: the running investigation behind M26–M69 |
| `K5II_FIRMWARE_ATLAS_M20.md` + `K5II_BOOT_ARCHITECTURE.md`, `K5II_RTOS_ARCHITECTURE.md`, `K5II_SERVICE_REGISTRY.md`, `K5II_MEMORY_MAP.md`, `K5II_OBJECT_MODEL.md`, `K5II_UI_ARCHITECTURE.md`, `K5II_DISPLAY_ARCHITECTURE.md`, `K5II_STORAGE_AND_SCRIPT.md`, `K5II_PHOTOGRAPHIC_SUBSYSTEMS.md`, `K5II_VIDEO_ARCHITECTURE.md`, `K5II_UNKNOWN_SUBSYSTEMS.md` | The architecture atlas and its twelve subsystem documents |
| `K5II_CPUCOM_LINK_INVESTIGATION.md` | The sub-CPU link, from static strings to the emulated protocol |
| `interfaces-branch/README_SYNTHESIS.md` + `findings/*.md` | External interfaces: USB, grip, hot shoe, PC-sync, lens mount, UART, SD debug, disabled features, SoC identity |
| `pcb-atlas/ATLAS.md` | Mainboard photo atlas and the eight test-pad candidates |
| `K5II_FR_emulation_feasibility.md`, `K5II_FR_emulation_phase2.md`, `K5II_full_emulation_feasibility.md` | Why and how the interpreter was built |
| `K5II_custom_image_*.md`, `K5II_digital_filter_*.md`, `K5II_video_ISO_feasibility.md`, `K5II_version_diff.md` | The M3–M5 studies: video ISO gate and clamp, Custom Image versus Digital Filter, the 1.04 to 1.07 diff (about 105 of 13,000 functions changed, contrast-AF tuning) |
| `K5IIS_107_CUSTOM_IMAGE_COLOUR_TABLES.md` | The Custom Image colour matrices and tone curves in the main ROM (K-5 IIs 1.07); corrects M4 |
| `K5II_RELATED_WORK_rev_k52s.md`, `K5II_RELATED_WORK_K10D_REPOS.md` | Assessments of the outside work, the K-5 IIs 1.07 hand-off (not published) and our verified reply (K5II\_REPLY\_TO\_K5IIS\_107.md) |

**Milestones by theme.**

| Range | Theme |
| --- | --- |
| M1–M5 | Update-file reconstruction and validator, patch-analysis workbench, video ISO target, Custom Image study, version diff |
| M6–M19 | The FR interpreter; the service menu executed; UI activation; LCD pipeline, LUT and composition; the service-script path from a virtual card |
| M20 | The firmware atlas: boot executed, 220 services, 60 tasks |
| M21–M31 | Kernel model, DMA, reset path, alarms and clock, the sub-CPU link, power-on to the shooting mode, the settle loop |
| M32–M37 | Render pipeline, icon codec unit, uncached alias, the first rendered shooting screen, the UI font |
| M38–M48 | Keys, the virtual card, MENU and the Rec menu, the hand-back puzzle, the camera clock, all menu pages, dialogs and the settings store |
| M49–M52 | Settings master and copies, power-off sequence, flash settings sector, emulated power cycle |
| M53–M56 | E-dial search, the sub-CPU firmware found and booted, the dials drive the menu, the dial law |
| M57–M63 | SHA-1 unit, image unit, resize units, the picture on the panel, display modes, the owner warning icon |
| M64–M69 | The dial chain read to its last link, virtual key ids, the switch image's provenance, the 0x42 status report, the lens-side code |
