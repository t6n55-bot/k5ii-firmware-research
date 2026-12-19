# Pentax K-5 / K-5 II / K-5 IIs mainboard photo atlas and test-pad candidates

Compiled 2026-09-29. Purpose: a visual map of factory test/debug pads on the "T101" mainboard so it can later be
combined with the firmware pin-mux analysis of the boot-initialised debug UART (FR core I/O bank 0x60).
**Nothing here assigns TX/RX/GND. All candidates are visual only.**

Files:
- The photographs belong to their authors and are **not included**. The annotated sheets (`atlas/A1..A6`,
  `B_candidate_crops`, `C_contact_sheet`) and the downloaded `images/` that the text mentions are left out; every
  image record in `notes/` keeps its source page and direct image URL, so the atlas can be rebuilt from the originals.
- `notes/*_notes.md` — per-slice records with source URL, direct image URL, model, side, pixel size, transcriptions.
- `SEARCH_PROTOCOL.md` — how the records were collected.

## 1. Headline results

1. **The K-5 and K-5 II use the same mainboard design family, designator T100/T101.** K-5 silk reads
   `77430- / T101-02`; K-5 II silk reads `776x0- / T101-01` (77680 = K-5 II product number per USCamera parts
   listings; the K-7 parts list confirms the scheme: product-no + designator, T100 = "MAIN CIRCUIT BOARD").
   Floorplan, chip set, connectors and pad clusters are identical between the two models in every photo.
2. **No photograph of a K-5 IIs mainboard was found anywhere** (English, Japanese, Korean, Russian, Chinese,
   auctions, IR converters, YouTube). The K-5 IIs differs from the K-5 II only by the missing AA filter, so the
   K-5 II board (77680) is the working assumption; treat it as unverified.
3. **Main processor**: large BGA (~17–19 mm, estimated from photos, not measured) with a black lid printed "PENTAX"
   (lid text approx `0005-A00 / 12xx xxx / 1.1`). No Fujitsu/Milbeaut marking is visible on any photo — the lid hides it.
   Most likely a Milbeaut M-5 (FR core, the K-7's PRIME II family; see the pentax-hack.info note below and
   `interfaces/findings/soc_identity_findings.md`). RiceHigh's 2012 guess MB91696AM is ruled out (ARM-based, PRIME M).
   The K-7 board (stellacasse, `JP_06`) carries the same style of PENTAX-lidded BGA in the same position; its lid code is
   not legible at the available resolution.
4. **Other processors on the board** (relevant to "which CPU owns which pad"):
   - Fujitsu **FM3** BGA (ARM Cortex-M3, MB9Bxxx family) at the grip-side end of the rear side, flanked by two
     board-to-board connectors (K-5 II VID_04; on the K-5 the same spot is under the top-right flex label in all photos).
   - Fujitsu **MB95F698K** 48-pin QFP (F2MC-8FX 8-bit MCU) on the sensor-facing side, grip-side half (K-5 II
     VID_05; K-5 JP_08 shows a QFP in the same place at low resolution).
   - Second large dark BGA ("mid BGA") right of the CPU on the rear side, unmarked in all photos.
   - Wolfson WM8990G audio codec QFN right of the CPU; ST M29W640GB70ZA6 NOR x2; CHIPSIP CT83962C1 DRAM x2 (rear
     side); SK hynix H5TQ4G83AFR DDR3 x2 (sensor side); an 8-pin SOIC (`25L…`, serial flash/EEPROM) top-right.
   Either the FM3 or the MB95F is the "sub-CPU" of the two-processor CPUCOM architecture; the photos cannot say which.

## 2. Best sources (see C_contact_sheet.jpg)

| ID | Model | Side | Pixels | Source | Notes |
|---|---|---|---|---|---|
| IR_07 | K-5 | rear | 1404x1138 | https://www.cloudynights.com/topic/797629-pentax-k5-astromod-guide/ (Martaniu 2021) | straight-on, best K-5 still; silk 1230901, 13° |
| VID_10 | K-5 | rear | 1920x1080 frame | https://www.youtube.com/watch?v=0qmaW6hg0ME t=6:40 (DIGI SERVICE) | close-up upper half; WM8990, CHIPSIP legible |
| JP_01/02 | K-5 | rear | 1080x1920 | stellacasse FC2 blog (see notes/JP_notes.md) | full + lower-half close-up, wires |
| IR_02 | K-5 | rear | 1200x900 | https://www.pentaxforums.com/forums/62-do-yourself/348564-k-5-full-spectrum-conversion-ir-filter-removal.html (Wayback) | silk `77430- T101-02` legible |
| IR_04 | K-5 | sensor | 1200x900 | same thread | only K-5 sensor-side still; port-side half |
| JP_08/10 | K-5 | sensor/rear | ~890x590 | xitek.com (Chinese forum) | low-res, QFP visible on sensor side |
| VID_02 | K-5 II | rear | 1920x1080 frame | https://www.youtube.com/watch?v=EOs3pxt3rH0 t=4:29 (DIGI SERVICE) | silk `776x0- T101-01`; layout = K-5 |
| VID_01 | K-5 II | rear | 1920x1080 frame | same, t=3:52 | whole board removed (rotated 180°) |
| VID_04 | K-5 II | rear | 1920x1080 frame | same, t=3:37 | FM3 end close-up |
| VID_05/06/07 | K-5 II | sensor | 1920x1080 frames | same, t=3:08–3:12 | MB95F698K, DDR3, 2x3 pad cluster |
| VID_13/08 | K-5 II | sensor | 1920x1080 frames | same, t=3:36–3:50 | whole sensor side, SD-slot end |
| JP_06 | K-7 | rear | 1080x1920 | stellacasse | related model (77240), same chassis generation |
| PARTS_03/04/05 | K-7 | — | PDF pages | K-7 parts list (see notes/PARTS_notes.md) | board designators T100 etc. |
| — | K-5 IIs | — | — | https://www.youtube.com/watch?v=LpU7AsAxjQE (45 min, RU) | only lead; board never shown close |

Dead ends worth knowing: PentaxForums thread 187802 "K-5 Disassembly Walkthrough" (Cloudflare-gated, not archived);
penta-club.ru topic 144929 (JS-gated); LifePixel/Kolari/MaxMax/Spencer's have no Pentax K-5 tutorials; eBay/AliExpress
listings block curl and none were found showing a naked K-5 main board; Korean sources have no teardowns at all.
Full dead-end lists are in each `notes/*_notes.md`.

## 3. Candidate test-pad clusters

Orientation: "rear side" = component side facing the rear LCD/cover, camera upright (grip on the right, as in A1/A2).
"Sensor side" = the side facing the SR/sensor block. Coordinates are pixel boxes on the named reference image.

| ID | Side | Location | Appearance | Seen on | Recurs K-5 ↔ K-5 II? | Proximity to processors | Comment |
|---|---|---|---|---|---|---|---|
| TP-CAND-01 | rear | just right of the CPU's upper-right corner, below-left of WM8990 | 5 round gold ENIG pads, 3 over 2, ~1.3 mm pitch | IR_07 (585,628)-(652,682); VID_10 | K-5: yes (2 photos). K-5 II: same spot blurred in VID_02, presumed | ~3 mm from CPU edge — closest cluster to the main CPU | Top candidate for main-CPU signals. Could also be codec/I2S test points. |
| TP-CAND-02 | rear | upper-right corner of the mid BGA, right of centre | 7 round gold pads in a staggered 2-2-3 group | IR_07 (1015,650)-(1090,735); IR_02 | K-5: yes (2 photos). K-5 II: region under a finger in VID_01/02, unresolved | adjacent to the unmarked mid BGA, ~15 mm from CPU | JTAG/SWD-like count (7). Owner unknown. |
| TP-CAND-03 | rear | left board edge, below the 8-pad grip-contact strip; silk 1230901/13° (K-5), 09/60 (K-5 II) | 4 pairs of oval+round gold pads, column | IR_07 (90,480)-(165,735); JP_01; VID_10; VID_02 (372,415)-(438,535) | **yes, identical on both models** | far from CPU, next to grip contacts and CHIPSIP DRAM | Likely power/grip-related test points (oval = through-hole?). Low priority for UART. |
| TP-CAND-04 | rear | top-right board corner beside the flex label, near the screw hole | 6 round gold pads in a 2-column zigzag | IR_07 (1288,488)-(1335,560) | K-5: yes. K-5 II: corner has silk 26/11 and single pads in VID_01, arrangement unresolved | near the SOIC-8 serial memory and the hidden FM3 region | Header-like. Could be serial-memory or FM3 programming points. |
| TP-CAND-05 | rear | immediately above the FM3 BGA, between FM3 and the B2B connector (grip end) | 2 rows of ~6 round gold pads | VID_04 (880,630)-(1010,690) (K-5 II only) | K-5: this region is under the top-right flex label in every K-5 photo | adjacent to FM3 | Most plausible **FM3 (Cortex-M3) SWD/serial programming** cluster. |
| TP-CAND-06 | sensor | right of the MB95F698K QFP | 6 round tinned pads in a clean 2x3 grid | VID_05 (1362,338)-(1415,412) (K-5 II) | K-5: region under conductive tape in IR_04; JP_08 shows the QFP only | adjacent to the 8-bit MCU | Most header-like cluster on the board. F2MC-8FX serial writer needs 5–6 lines (VCC, VSS, RSTX, MOD, DBG) — fits; therefore probably **not** the main-CPU UART. |
| TP-CAND-07 | rear | column of pads along the grip-side board edge near the FM3 | ~8 round gold pads in 1–2 columns | VID_01 (560,640)-(600,900), VID_04 | K-5 II only; K-5 hidden by flex | near FM3 | May be ordinary ICT points. Low confidence. |
| TP-CAND-08 | sensor | below the MB95F/DDR3 region | row of 12 identical rectangular tinned pads | VID_05 (995,600)-(1270,640) | K-5 II; K-5 IR_04 shows a similar row at the SD end | between MB95F and the CPU via field | Looks like an **unpopulated 0402 component row** (series resistors on a bus), not test pads — but a bus this close to the sub-MCU is worth tracing. |

Excluded (not test pads): the row of ~8 tinned pads above the CPU and the clusters at the right and bottom edges
that carry coloured harness wires (top-cover switches, flash, battery) — see A1/VID_03; the 8 rectangular gold pads
at the top-left edge (battery-grip contacts); the square via ring and via arrays on the sensor side under the CPU
(IR_04 — plain vias, not pads); the many isolated single round pads (standard in-circuit-test points; not clusters);
the two 30–40-pin B2B connectors, the 80-pin B2B at bottom-right (rear LCD board) and all FPC sockets.

## 4. How this feeds the pin-mux step

- If the firmware pin-mux trace lands the UART on package balls on the CPU's **upper-right** quadrant (camera
  upright, rear side), TP-CAND-01 is the first thing to probe; on the **right** edge, TP-CAND-02; anywhere else,
  expect a via-only route with no pad (the K-5 IR_04 sensor side shows only vias under the CPU).
- FM3-adjacent (TP-CAND-05/04/07) and MB95F-adjacent (TP-CAND-06) clusters most likely belong to the sub-processors'
  programming/debug interfaces, which are a separate (but also interesting) bidirectional channel: the FM3's own UART
  or SWD would carry the CPUCOM side of the two-processor link.
- Before any electrical work: measure idle voltage on a candidate pad first (do not assume 3.3 V), then look for
  activity at boot; derive the baud from bit width (only the divisor 0x2BE is known).

## 5. Search terms that produced results (for future rounds)
`Pentax K5 astromod guide` (Cloudy Nights), `K-5 full spectrum conversion` (PentaxForums via Wayback),
`PENTAX K-5 分解` (stellacasse FC2 blog), `宾得 K5 拆机` (xitek), DIGI SERVICE YouTube channel (`Pentax K-5 II SD card slot`,
`K-5 ASTRO MOD`), `77430-T0100` / `77680-T0100` / `77240` parts-list numbers, K-7 parts list PDF (board designators).
Not found anywhere: naked replacement 77430-T0100/77680-T0100 boards for sale with photos; a service manual.

## 6. Addendum from the parts/auction slice (PARTS_notes.md)
- A naked **Pentax K-m (product 77170) mainboard**, both sides, was found on eBay (PARTS_06–09, ~1300 px): silk
  `0077170 T101-04`, CPU BGA custom-marked "PENTAX" only, hynix DDR2, Spansion NOR, round gold test pads in 2x4 /
  1x4 / 1x7 clusters near the CPU/RAM edge, no TP silk labels. This confirms the silk scheme `00<product> T101-xx` for
  the whole Milbeaut-generation family, and that Pentax custom-marks the Milbeaut package — no MB91xxx number will ever
  be readable on a K-5 board photo.
- Genuine **K-7 Service Parts List (77240)** PDF saved as `docs/PARTS_K-7_77240_Service_Parts_List_2009.pdf`
  (T100 = Main circuit board, Fig.3 exploded view, Fig.5 wiring). The K-5 (`K5_77430.pdf`) and K-5 II
  (`k5II-77680-pl.pdf`) parts lists are sold by uscamera.com (~$10 each) — the cheapest way to get the official
  K-5/K-5 II board map and connector numbering.
- pentax-hack.info: K-7 / K-m = Milbeaut "M-5" generation, FR core, Softune REALOS/FR — consistent with the FR-core
  UART findings. MB91696AM/BM (ARM) is PRIME M (K-30/K-01), not the K-5.
