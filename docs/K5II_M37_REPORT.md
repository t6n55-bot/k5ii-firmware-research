# K5II — M37: the menu text — the UI font atlas decoded, and why the screens showed black boxes

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-12. Item 1 of `K5II_M37_RESEARCH_BACKLOG.md`
(the request: get the menu layout fully rendered — text and icons in place).  Investigation notes:
`K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §23.

## 1. Result in one paragraph

The black boxes of every screen since M33 were the **glyph cells of the UI font, painted outline-colour edge to edge**.
The firmware's string renderer (`0x102012f2` → one glyph at a time through `0x10201810` → the glyph blit `0x1020190a`)
reads the glyphs straight out of the decoded font atlas and paints a source byte `0x7f` as transparent, `0xff` in the
text colour (LUT index 255) and anything else in the outline colour (index 0).  The atlas, decoded by transfer unit
`0x40090000` with the glyph-code tables at `0x101f3400`, holds the **levels 0, 1, 2** — the decoder (`p3ntax_icon_codec`,
both stages, now also offline from ROM: source `0x101b4f8c`, 546 058 bits, bit-exact with every run) is right, and the
result is **the camera's UI font: 190 cells of 48×48** (`K5II_M37_ui_font_atlas.png` — CJK/Korean/Cyrillic headings,
ASCII, Latin-1/Latin-2) with 1 = background, 2 = body, 0 = outline.  The missing piece is the unit's output mapping for
this job, v → v·255/2 (0x00 / 0x7f / 0xff), RECONSTRUCTED from the blit's expectations and applied in the model when the
glyph tables are programmed (which register selects it is UNKNOWN).  With it the firmware draws its screens with text:
the Rec Mode menu ("File Format JPEG / JPEG Recorded Pixels 16M / JPEG Quality ★★★ / AF Settings / Lens Correction /
MENU Exit"), the guide display ("P Program Automatic Exposure"), the status screen (ISO, EV scale, AUTO 11 …) and the
screen the user asked about: mode `0x3001e` is the **Destination Name** editor of the world-time setting, not an adjust
page.  Its character strip is still empty — the one remaining gap.

## 2. What was established

| item | label | fact |
|---|---|---|
| component model | EXECUTED | factory `0x101fb9ba` (ROM component records 0x14 bytes, registry `0xc000a294`, type jump table `0x106f37fc`, assert strings "unregistered id / unrecognised type"); types 1/2 icon, 3 panel, 4 text (`0x106f3e64`, string at +0x2c), 5/6 list, 7/8/24 unused; draw = `0x101f8f88` → `0x101fcf14` → vtable +0x1c when node +0x18 is set |
| text components | EXECUTED | the menu creates 46 of them, all with empty strings, none drawn — M36's lead ("`0x101fbe58` not reached") was wrong: it is the text *creator* and runs 46 times |
| the label path | EXECUTED (`_m37c`) | list draw `0x10203a28` → string renderer `0x102012f2(ctx, {string, x, y, surface, 640, 480, flags})` → glyph wrapper `0x10201810` (font singleton `0xc006d5b0`) → blit `0x1020190a(surface, desc, src, dst)`; desc +4 = glyph index (cell = ASCII − 13), src = atlas + (index − 4)·2304; 98 blits per screen |
| the blit rule | STATIC | `0x7f` skip, `0xff` → desc+0xe (= 0xff, the text colour), else → desc+0xf ? 1 : 0 (outline) |
| the atlas | EXECUTED offline | descriptor after the glyph tables (`0x101f341c`: source, 0x10aa2 stage-1 bytes, 437 760 pixels); `decode_atlas` = 190 cells × 48×48, levels {0,1,2}; cell 19 = space, 52 = 'A' |
| the unit jobs | EXECUTED (`_m37d`) | control `0x40090002`: 0x4028 for most icons, 0x40a8 for the atlas and 13 icons; +0x04 0x8000, +0x06 0x8000, +0x58.. 0 — bit 7 is **not** a three-level mode (those icons decode to 8-bit indexes up to 202) |
| the scaling | RECONSTRUCTED | `DisplayUnitModel.perform_copy`: when the programmed lengths are the glyph tables, v ≤ 2 → v·255/2 (`decode+scale3`; `P3NTAX_UNIT_NO_SCALE=1` disables); the hardware's selector is UNKNOWN |
| rendered screens | EXECUTED (`_m37e2`, `_m37f2`) | menu page 1, guide display, status screen (block A) and the Destination Name editor with text; plane A indexes 152 / 0 / 255 / 94 / 21 |

## 3. Host steps and models that changed

`p3ntax_hwmodels.py` (the atlas scaling, per-job control registers in the copy log), `p3ntax_icon_codec.py`
(`decode_atlas`, `atlas_cell`, `write_atlas_png`), `p3ntax_m37.py` (watch points: component factory and creators, draw
calls, text objects, string draws, glyph blits).  No new host step in the firmware's flow; the scaling is a hardware
model.  The standard run (no unit model) is unchanged.  Tests R32, R33.

## 4. What this does not prove

The unit register (or table property) that makes the hardware emit 0x00/0x7f/0xff for the font job is UNKNOWN — the
mapping is justified by the blit and by the rendered screens only.  The Destination Name editor's character strip is
not drawn (a second font or a path not exercised).  Text of the message screens 0x1b/0xab was not displayed within the
run budget.  Screen names are read from the rendered text (EXECUTED) except where stated.

## 5. Tests and files

`p3ntax_rtos_tests.py` (R32 atlas decode, R33 rendered menu text), `fr_emu_tests.py` 34/34, `p3ntax_atlas_tests.py`
91/91.  Runs: `_m37a/b/c/d` (instrumentation), `_m37e2` (menu 0x30011), `_m37f2` (0x3001e).  Images:
`K5II_M37_ui_font_atlas.png`, `K5II_M37_menu_rec_page1_text.png`, `K5II_M37_guide_display_text.png`,
`K5II_M37_status_screen_text.png`, `K5II_M37_destination_name_screen_0xa7.png`.  Next: `K5II_M38_RESEARCH_BACKLOG.md`.
