# K5II — Ranked research backlog after M38

Re-evaluated after M38 (`K5II_M38_REPORT.md`): the display manager renders the screens but does not navigate them; the
UI session (M8–M19 menu subsystem) does, the firmware creates it on its own in the normal branch, and it stops at
"No card in the camera".  Items 3–6 of the M38 backlog are carried over.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **A card in the emulated camera**: port M19's virtual FAT16 image + media service (`p3ntax_script.py`, service 0xb0) into the RTOS pipeline, then let the firmware-created UI session run past the no-card warning | every remaining UI question (menu navigation, the editor's strip and name field, OK/Enter, the real MENU key) is behind the session's state machine, and the session's first act in this state is the no-card message | `_m38s3` setup (mode 0x3001e → editor exit → session at 40.39 M); watch flag 109 (task 64's event bits 0x7b), mailboxes 40/41 and the strings task 64 sets; then the five GPIO keys (`P3NTAX_KEY_SCRIPT` 0x06/0x11..0x14) and the sub-CPU keys in the session | §24 |
| 2 | **The session's screens**: how the session asks the display manager / display server for a screen (the "No card" draw at 49.38 M goes through the list widget on surface 0xc1b19e00 without a `dm: set mode`), and what presents it (the apply stays 0 after the editor's exit) | completes the picture of who draws what; the no-card message is composed but never shown | hook the display server's request path from task 64 at 49.3 M (M35's request `0x01110002` is the candidate); the apply observer | §22, §24 |
| 3 | **The hardware selector of the three-level output** (unit 0x40090000 font job) | the only RECONSTRUCTED step in the text path | compare the driver's register writes for the font job vs the 0x40a8 icon jobs | §23 |
| 4 | **Which key is MENU / OK / INFO**: 16 sub-CPU button codes remain unnamed (0x00, 0x01, 0x05, 0x07, 0x09, 0x0a, 0x15..0x18, 0x21, 0x22, 0x25, 0x26, 0x28, 0x29); with the session alive, each code's effect names it | the session reacts to records (task 64 wakes); once it runs a screen, a key sweep maps the codes | after item 1: one run per code with the key held across a report (10 M instructions) | §20, §24 |
| 5 | **The editor's exit on the first switch report** (exit value 0x18 → 0x20000): the rule in `0x102b1572` (keys 0/1/0x18 levels at +0x380..) and why the menu mode computes 0x18 without exiting | explains the display manager's hand-over to the session | disassemble `0x102b1572..0x102b1640` against the two runs (`_m38s3`, `_m38x12`) | §24 |
| 6 | Display controller semantics (present-on-base-write vs apply bit; per-plane masks; layer format 0x83) | removes an UNKNOWN from the displayed-frame model | public Milbeaut documentation if any | §22 |

Recommended **M39**: item 1, then item 2 — give the emulated camera a card and follow the session.
