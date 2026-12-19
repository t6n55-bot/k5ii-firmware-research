# VID slice — 1080p frames extracted from YouTube repair videos (yt-dlp + ffmpeg, sharpest frame per second chosen by edge-variance)

Videos harvested (video-only 1080p streams, kept locally, not published):
- EOs3pxt3rH0  DIGI SERVICE (digi-service.eu, Bulgaria) "How to repair Pentax camera K-5 II Defective SD card slot" 12:11, 1920x1080 @59.94 fps.  **THE key K-5 II source** — mainboard fully removed and shown on both sides at 3:05–3:40, in-body rear side at 4:20–4:30.
- 0qmaW6hg0ME  DIGI SERVICE "How to repair Pentax DSLR camera K-5 - ASTRO MOD" 12:13, 1080p. Mainboard rear side in body, close-up at ~6:37 (t=397–400 s).
- 8ZbI7s1z3qc  DIGI SERVICE "K-5II remove AA filter & replace with IR filter" 14:56, 1080p. Camera filmed from far; board only as a small in-body object at 3:20–3:50. No usable board frames.
- KJn4124FuZk  DIGI SERVICE "K-5 broken SD card slot" (2017) 15:23, 1080p. Dark, low-contrast footage; board on bench 2:00–9:00 but no frame better than EOs3pxt3rH0. Not used.
- nSSHLAkI6j8  "Reparando K5II" 3:00, low-res 480p. Board hinged up 1:40–2:00 only at thumbnail quality. Not used.
- LpU7AsAxjQE  "Замена мотора автофокуса Pentax K5 IIs" 45 min, 1280x720. Camera always ~300 px wide in frame; mainboard never shown close. Dead end for K-5 IIs board photos (best frames t=1128 s and 1389 s show the body open from the front with a small rear board edge visible).

## Records

### VID_01  VID_01_K5II_EOs3pxt3rH0_t232_mainboard_rear_side_removed_full.jpg
- Source page: https://www.youtube.com/watch?v=EOs3pxt3rH0 (t≈3:52, frame b_0540)
- Camera model: K-5 II (video title; body in other frames is K-5-series)
- Board: mainboard, REAR/COMPONENT side (the side facing the rear cover), board fully removed, rotated 180° relative to camera-upright orientation (camera-top is at the bottom of the frame)
- Pixel size: 1920x1080; board occupies ~940x540 px
- Main processor: large BGA with black lid printed "PENTAX" (same lid as K-5). Right of it (camera-left): 2x CHIPSIP DRAM (`CT83962C1`), top-right: 2x ST NOR `M29W640GB70ZA6`.
- Other ICs: second large dark BGA left of the PENTAX chip (this is the "mid-size BGA" of the K-5 photos); a Fujitsu **FM3**-logo BGA (Cortex-M3 MB9xxx family) further left, flanked by two board-to-board connectors; small QFNs; a 4x4 mm QFN below-left of PENTAX.
- Silk legible: `26` and `11` at the top-right corner near a gold-ring screw hole; `3`/`ST`-like marks. See VID_02 for the part number.
- Pads: dozens of round tinned/gold ICT-style pads scattered over the whole side; a distinct 2-row cluster right of the two B2B connectors above the PENTAX chip; a column of pads along the board edge at the FM3 end.
- Caveats: hand-held, slight motion blur, perspective.

### VID_02  VID_02_K5II_EOs3pxt3rH0_t269_mainboard_rear_side_in_body_silk.jpg
- Source: same video, t≈4:29 (frame c_0480). K-5 II. Rear side, board hinged in body, camera-upright orientation (matches IR_07 of the K-5 exactly).
- Silk: **`776?0-` / `T101-01`** (yellow, bottom-centre, left of the bottom B2B connector; second digit group blurred — reads as 77680 or 77660). Compare K-5: `77430- / T101-02` (IR_02). Also `60` (or `09`) silk near the top-left grip-contact strip, and `1283413`-like number near the top edge.
- Layout is identical to the K-5 rear side: 8-pad gold grip-contact strip top-left, oval+round pad pairs down the left edge, CHIPSIP x2 left of PENTAX, ST NOR x2 bottom-left, twin B2B connectors below-right of PENTAX with flexes, wire-harness solder pads top-centre and bottom-right.

### VID_03  VID_03_K5II_EOs3pxt3rH0_t262_mainboard_rear_side_in_body_rot180.jpg
- Same video t≈4:22 (c_0089). Rear side in body, rotated 180°, shows the FM3/B2B end (camera right/grip side) and the wire-harness pads (top-centre row of ~8 pads with wires, right cluster with wires) — useful to tell harness pads from test pads.

### VID_04  VID_04_K5II_EOs3pxt3rH0_t217_mainboard_rear_side_FM3_portrait.jpg
- Same video t≈3:37 (b_0441). Rear side, portrait, close-up of the grip-side end: the FM3 BGA (Fujitsu logo + "FM3"), flanked by two B2B connectors, a QFN below-right, gold-ring mounting hole at the corner, the second big BGA at top. Many round gold pads around the FM3 (columns along the board edge).

### VID_05  VID_05_K5II_EOs3pxt3rH0_t192_mainboard_sensor_side_MB95F_pads.jpg
- Same video t≈3:12 (a_0447). K-5 II. **SENSOR-FACING side**, grip-side half (the 2.5 mm remote/cable-switch jack at the top-left corner, SD slot end is off-frame left/bottom).
- ICs: Fujitsu **`MB95F698K` (H?) / 1334 / 310L / E1** 48-pin QFP (F2MC-8FX 8-bit MCU); 2x **SK hynix `H5TQ4G83AFR PBC`** DDR3 (`DW3B5115H` lot); two 3R3 power inductors + DC-DC converters; a shielded region.
- **Pad cluster: 6 round pads in a 2x3 grid immediately right of the MB95F QFP** (≈1.3 mm pitch judging from the QFP 0.5 mm pins), clean solder-mask-defined tinned pads — the most header-like cluster on either side. Also a row of ~12 rectangular tinned pads below the QFP region (looks like an unpopulated component/row footprint, see VID_06), and scattered round ICT pads.
- Silk: `NEF CN7`(?) label near a small part; `77760-T101`-like text at the bottom-right corner of the sensor side in frame a_0023 (blurred).

### VID_06  VID_06_K5II_EOs3pxt3rH0_t190_mainboard_sensor_side_upper_left.jpg  and VID_12 (a_0318)
- Same video t≈3:10. Sensor side, the same region from a different angle; shows the row of 12 rectangular pads and the 2x3 cluster.

### VID_07  VID_07_K5II_EOs3pxt3rH0_t188_mainboard_sensor_side_oblique.jpg
- Same video t≈3:08 (a_0021). Sensor side, oblique, shows the BGA escape-via field of the PENTAX chip (on the other side) at the right.

### VID_08 / VID_09 / VID_13  sensor side, SD-slot end (b_0157, b_0099, b_0495)
- Same video t≈3:34–3:50. Sensor side with the new SD slot fitted, shield foil over the DDR3/MB95F region, kapton over another region, micro-HDMI/USB at the far end, a coin-cell/capacitor. VID_13 shows the whole sensor side (foil on).

### VID_10  VID_10_K5_0qmaW6hg0ME_t400_mainboard_rear_side_in_body_closeup.jpg
- Source: https://www.youtube.com/watch?v=0qmaW6hg0ME t≈6:40 (frame c_0140). **K-5**. Rear side in body, close-up of the upper half.
- Legible: CHIPSIP `CT83962C1 / A6234I-DM3111` x2; PENTAX lid text `0005-A00 / 1211 213? / 1.1`(?); Wolfson **`WM8990G / 14AFJK2`** audio codec QFN right of the CPU; silk `12°`, `M`; flex label `430 M100 / 0913 01 / 0046981`.
- Pads: a row of ~7 wire-solder pads with white/red harness wires above the CPU (harness, not test pads); cluster of wire pads right; gold round ICT pads scattered below the CPU.

### VID_11  VID_11_K5_0qmaW6hg0ME_t397_mainboard_rear_side_in_body.jpg — same, wider.

## SUMMARY
- Best: VID_01 (K-5 II rear side, whole board, removed), VID_02 (rear side with `T101-01` silk), VID_05 (K-5 II sensor side with MB95F + 2x3 pad cluster), VID_10 (K-5 rear close-up).
- The K-5 II mainboard is the same "T101" board family as the K-5 (`77430-T101-02` on K-5 vs `776?0-T101-01` on K-5 II), same floorplan and same chip set (PENTAX-lidded BGA, CHIPSIP x2, ST NOR x2, WM8990, FM3, MB95F, hynix DDR3 x2).
- No K-5 IIs board image exists in any harvested video.
