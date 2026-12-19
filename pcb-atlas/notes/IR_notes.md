# IR_notes.md — Infrared / full-spectrum / astro-mod conversion sources (K-5 / K-5 II / K-5 IIs; K-7 labelled)

Slice prefix: IR. Scope: conversion tutorials/threads/videos that show the camera opened past the rear cover
(mainboard visible) during IR-cut filter removal. Protocol: SEARCH_PROTOCOL.md.

## Candidate search terms discovered (re-search with these)
- Silk on K-5 mainboard, component side facing rear cover: `77430-` / `T101-02` (two-line silk near the lower
  board-to-board connector, reads "77430-  T101-02"; the leading "77430" also appears on a hand-written label on
  the rear-LCD flex and as "77430-01" silk on the sensor-unit (SR) flex board). Treat `77430` as the K-5 PCB
  assembly family number. (`77430-01` = sensor/SR flex board, `77430-02`? = mainboard — unconfirmed.)
- Silk `1230901` (top-left corner of mainboard, rear side, next to the gold battery-grip/strap contact pads).
- Silk `13°` near top-left corner (probably a revision/lot mark, next to two oval test pads).
- Label on the top-right flex (over the mainboard): `430 M100 / 0508 01 / 0148150` with DataMatrix + `0148150`
  (serial-like; camera SN maybe). Another label lower-right: `2013052` (date-like) on the sub-flex.
- Big processor with black heat-spreader/label printed **PENTAX** (rotated 45 deg) and small text
  `0005-A00 / 1209 226 / 1.1`-ish (read at 1400 px; not reliable). No Fujitsu/Milbeaut text visible on the top —
  the Pentax-branded lid hides the die marking.
- RAM: 2x `CHIPSIP` FBGA packages (text `CT839E2C1(?) / A0T3845-CM0017(?)`) left of the processor.
- NOR flash: 2x ST `M29W640GB 70ZA6` (TSOP-48) lower-left corner of the mainboard, rear side.
- IC right of the processor, rotated: `…9898OG / T4ADJK2` (could be Fujitsu `MB9…`? unclear; check higher-res).
- Sensor-side (facing sensor) of the mainboard shows a square ring of ~9x9 vias (BGA fan-out) near the USB/HDMI
  connector end + a second smaller 4x9 grid — see IR_04.
- YouTube channel `DIGI SERVICE` (digi-service.eu, Bulgaria) — multiple K-5 / K-5 II repair videos that open the
  body to the mainboard (SD-slot replacement = mainboard removed and both sides shown on camera).

---

### IR_01  IR_01_pf348564_k5_mainboard_rear_side_lifted.jpg
- Source page: https://www.pentaxforums.com/forums/62-do-yourself/348564-k-5-full-spectrum-conversion-ir-filter-removal.html (Azergoth, 2017-06-30 "K-5 Full spectrum conversion (IR filter removal)"; live page is Cloudflare-blocked; used Wayback 20230408043402)
- Direct image URL: https://web.archive.org/web/20230408043402im_/https://www.pentaxforums.com/forums/attachments/62-do-yourself/361153d1498840590-k-5-full-spectrum-conversion-ir-filter-removal-img_5260.jpg (orig: https://www.pentaxforums.com/forums/attachments/62-do-yourself/361153d1498840590-k-5-full-spectrum-conversion-ir-filter-removal-img_5260.jpg)
- Camera model: K-5 (thread title; body says K-5; AF-selector etc. match)
- Board: mainboard, component side facing REAR COVER; board hinged up along bottom flexes; rear-LCD assembly below
- Pixel size: 1200x900 (forum max)
- Main processor visible? YES — large square BGA with black "PENTAX" lid, centre-left of board. Handwritten mark on lid.
- Other large ICs: 2x CHIPSIP (RAM) left of CPU (stacked vertically), 2x ST TSOP (NOR flash) lower-left, one mid-size
  BGA right of centre (unlabelled at this res), small SOIC right of top.
- Silk: label "77430" (red, on flex at top-right). Fine silk illegible.
- Pad clusters: two oval gold pads + several round gold pads top-left next to the 6-pad gold contact strip (grip
  contacts); a few gold pads lower-left near NOR flash; 2 gold pads right of CPU top; 3-4 gold pads between CPU and
  flex connectors. All look like round solder-mask-defined test pads (gold ENIG), ~1 mm.
- Flex/board-to-board: two orange flexes with black stiffeners at bottom centre (sensor flexes, labelled "774.."
  silk on board under them), one large flex bottom right (rear LCD), 8 discrete wires soldered at top-left
  (viewfinder/AF area), 6 wires bottom-right (yellow/pink/blue/black).
- Notes: slightly blurred phone photo, oblique; good for topology, not for fine silk.

### IR_02  IR_02_pf348564_k5_mainboard_rear_side_rotated.jpg
- Source page: same thread
- Direct image URL: https://web.archive.org/web/20230408043402im_/https://www.pentaxforums.com/forums/attachments/62-do-yourself/361154d1498840709-k-5-full-spectrum-conversion-ir-filter-removal-img_5265.jpg
- Camera model: K-5
- Board: mainboard, rear side, camera rotated 90 deg (top of camera at left); board still in body with all wires soldered
- Pixel size: 900x1200
- Main processor visible? yes (PENTAX lid, lower-centre in this orientation)
- Silk transcribed: `77430-` over `T101-02` (vertical, right of centre, beside a small board-to-board connector).
  Two small board-to-board connectors (approx 30-40 pin, 0.4 mm) stacked right of CPU; one wider one top-right.
- Pads: 4-5 gold round pads in a cluster right of the small B2B connector; several gold pads between CPU and RAM.
- Notes: blur; the "77430- / T101-02" silk is the most useful part-number find in this slice.

### IR_03  IR_03_pf348564_k5_top_assembly_removed.jpg
- Source page: same thread
- Direct image URL: …/361155d1498840792-k-5-full-spectrum-conversion-ir-filter-removal-img_5267.jpg (same archive prefix)
- Camera model: K-5
- Board: top-cover assembly (flash/pentaprism/top LCD) lifted; small green top board with soldered wires visible under the
  prism; NOT mainboard.
- Pixel size: 1200x900
- Notes: shows the mode-dial flex, top LCD, and a small green PCB with silk "C1" near the flash trigger — no processor.

### IR_04  IR_04_pf348564_k5_mainboard_sensor_side_lifted.jpg
- Source page: same thread
- Direct image URL: …/361156d1498840883-k-5-full-spectrum-conversion-ir-filter-removal-img_5274.jpg
- Camera model: K-5
- Board: mainboard, side facing the SENSOR (solder side), board flipped up; sensor/SR unit visible underneath with
  silk `77430-01` and hand-written "2010 12 22"(?) on its flex.
- Pixel size: 1200x900
- Main processor visible? no (other side). Visible: square ring of vias ~9x9 with hollow centre (BGA fan-out, most
  likely the CHIPSIP RAM or the CPU — position: near the USB/HDMI connector end, i.e. camera-left, upper), plus a
  4x9 via grid above it, a SOIC-8, a small 2-pin coin/crystal can, several small QFN/SOT parts, copper tape over the
  right half (shielding), USB mini-B and HDMI-mini connectors at left edge.
- Pad clusters: only vias visible (plain, tinned); no obvious labelled TP row on this side in this photo.
- Flex/B2B: gold contact strip top-left corner; large flex pass-through right.
- Notes: this is the ONLY sensor-facing-side view found in the IR slice; blurred.

### IR_05  IR_05_pf348564_k5_sensor_unit_with_filter.jpg
- Source: same thread; …/361157d1498840964-…-img_5276.jpg; K-5; sensor/SR unit removed, filter stack still on; silk
  "1 M" on SR plate; 1200x900. Not a PCB image (kept for context).

### IR_06  IR_06_pf348564_k5_sensor_unit_filter_removed.jpg
- Source: same thread; …/361158d1498841035-…-img_5278.jpg; K-5; sensor with filter stack (IR-cut + AA, glued, with
  piezo strips) removed and lying at right; 1200x900. Not a PCB image.

### IR_07  IR_07_cn797629_k5_mainboard_rear_side_straight.jpg   **(best image of the slice)**
- Source page: https://www.cloudynights.com/topic/797629-pentax-k5-astromod-guide/ (Martaniu, 2021-11-09 "Pentax K5
  Astromod Guide"; live page 403 to fetchers; Wayback 20220723213131 works)
- Direct image URL: https://www.cloudynights.com/uploads/monthly_11_2021/post-384979-0-36450300-1636475294.jpg
- Camera model: K-5 (thread title; K-5 body)
- Board: mainboard, component side facing REAR COVER, straight-on, rear cover off, board still installed & wired
- Pixel size: 1404x1138
- Main processor: PENTAX-lidded BGA, ~13x13 mm, centre-left. Lid text (zoomed) approx `0005-A00 / 1209 226 / 1.1`.
- Other ICs: 2x CHIPSIP FBGA (RAM) at left, stacked; 2x ST `M29W640GB 70ZA6` NOR flash TSOP48 bottom-left;
  mid-size BGA (~10 mm, unmarked black) right-of-centre; SOIC-16 top-centre-right marked `…9898OG / T4ADJK2`
  (rotated); SOIC-8 `…13710` far right; several QFN power parts under the top-right flex; two 4.7uF "4.7 25h" caps
  centre.
- Silk: `1230901` top-left; `13°` top-left; `77430-…` (under the two sensor flexes, partly hidden); "Ⅲ" marks.
- Pad clusters (all gold round ENIG test pads, ~0.9-1 mm, solder-mask-defined):
  * top-left: 6-pad gold strip (grip/strap contacts) + 2 oval pads below it, 3 round pads in a row right of them,
    2 more oval pads + 2 round pads lower (near "13°"), 2 oval pads at bottom-left of that column.
  * right of CPU (upper): row of 3 + row of 2 gold pads (5 total) just right of the CPU top edge — closest test-pad
    cluster to the processor on this side.
  * centre: 2-3 gold pads left of the "4.7 25h" caps; 2 pads above them.
  * right-centre: 7-pad triangular/hex cluster (2-3-2) under the top-right flex label area, next to the unmarked
    BGA — looks like a JTAG/serial-style cluster; plus 2 pads right of the CPU-right cluster.
  * bottom-right: 2 gold pads near the "2013052" label; bottom-left 2 pads between NOR flashes and edge.
- Flex/B2B: two sensor flexes (black stiffeners) bottom-centre; rear LCD flex bottom-right with `2013052` label;
  top-right flex with `430 M100 / 0508 01 / 0148150` label; 8 wires soldered top-left; 6 wires bottom-right;
  40-pin 0.4 mm B2B connector bottom-right edge.
- Notes: best overall map of the rear side; slight JPEG softness but silk 1230901 and the ST part numbers are legible.

### IR_08  IR_08_cn797629_k5_mainboard_removed_and_sensor_frame.jpg
- Source page: same CN thread
- Direct image URL: https://www.cloudynights.com/uploads/monthly_11_2021/post-384979-0-41433400-1636475309.jpg
- Camera model: K-5
- Board: mainboard fully removed, rear side up, lying above the body (small in frame, ~600 px wide); body shows
  SR/sensor plate with silk `77430-01` `26` and a hand-written `2012 4.25` on the sensor flex.
- Pixel size: 1105x1200
- Silk visible on removed board: `77430-` / `T101-02` (confirms IR_02). Full board outline visible: gold 8-pad strip
  top-left, two B2B connectors top-right, one B2B bottom-centre, one bottom-right, white 4-pin connector right.
- Notes: low resolution of the board itself; useful for outline/connector placement.

### IR_09  IR_09_cn797629_k5_sensor_unit_filter_frame.jpg
- Source: same CN thread; …/post-384979-0-75129500-1636475320.jpg; 1246x1126; sensor/SR unit with red circles on
  the two filter-frame screws; silk "1 C" on plate. Not a PCB image.

### IR_10  IR_10_cn797629_k5_filter_measurements.jpg
- Source: same CN thread; …/post-384979-0-50714500-1636475327.jpg; 1348x1200; caliper photos of the K-5 filter
  stack: 30.01 x 28.50 mm, 0.61 mm thick (the AA+IR laminate measured 2.21/27.92/21.97 in other shots). Not PCB.

### IR_11  IR_11_yt_kox07T2xu7k_K7_IRmod_thumb.jpg   **(K-7, not K-5)**
- Source page: https://www.youtube.com/watch?v=kox07T2xu7k "IR Modification of Pentax K-7 (Removing IR Blocking
  Filter)", channel "Inre Sinnesvilja (Video)", 2020-11-15, 7:00. Description steps: bottom panels off, lift top a
  little, disconnect flat cables + desolder ~8 wires at the lower end of the circuit board, flip up the circuit board,
  take out shutter assembly, remove IR-block filter (bluish glass).
- Direct image URL: https://i.ytimg.com/vi/kox07T2xu7k/maxresdefault.jpg
- Camera model: K-7 (explicit). Page does NOT claim K-5 identical — included only because K-7/K-5 share the chassis
  and the procedure (8 wires at lower edge of mainboard, flip board up) matches the K-5 threads exactly.
- Board: mainboard visible in background, flipped up, rear side toward camera, tiny (~250 px). 1280x720.
- Notes: only useful as a pointer; frames from the video would need yt-dlp (not done).

---

## Video sources (thumbnails fetched; no frames extracted)
- `lF8Lrwi3mfU` "Pentax K-5 full spectrum conversion for astronomy or IR photography" — Antoine Hlmn, 2017-06-29,
  32 s time-lapse (the video from the PentaxForums thread). maxresdefault.jpg is a 120x90 placeholder (no maxres);
  hqdefault only. Thread photos (IR_01-06) are the stills.
- `8ZbI7s1z3qc` "How to repair DSLR Pentax K-5II - remove AA filter & replace with IR filter" — DIGI SERVICE,
  2018-01-07, 14:56. Description: "There is special software need to adjust AF position." Thumbnail is a title
  card (K-5 II product shot) — no PCB. **Best candidate for K-5 II mainboard frames** (full teardown to sensor).
- DIGI SERVICE K-5 / K-5 II repair videos that necessarily remove the mainboard (SD slot is on it):
  `KJn4124FuZk` K-5 broken SD card slot (2017, 15:23); `EOs3pxt3rH0` K-5 II defective SD card slot (2021, 12:11);
  `UGfzW2LWaZA` trailer (25 s); `C5g-8s6RU7o` K-5 flash problem (11:33); `x1VxPsXgBsU` K-5 detached release button
  (10:36); `_9hia-P7JaY` K-5 aperture (15:31). All thumbnails are title cards (no PCB). yt-dlp + ffmpeg are installed
  on this machine if frame extraction is wanted.

## Dead ends (no usable photos or unreachable)
- LifePixel: does not convert Pentax DSLRs; no K-5 tutorial exists (their DIY list has no Pentax K-5 page).
- Kolari Vision: service pages only; their DIY guide is K10D (different chassis) — excluded.
- MaxMax https://maxmax.com/PentaxK-5.htm — product page, one stock photo.
- Spencer's Camera K-5 Astro — store page, no internals.
- IRreCams (irrecams.de) K-5 service page — no internals.
- Cloudy Nights 796408 "Astromodding (full spectrum) a Pentax K-5", 796902 "Pentax K5 Sensor filters", 909867 —
  403 to curl/page fetch, no Wayback/archive.ph capture.
- astronomia.com t-40330 "Modifica full spectrum Pentax K5" (Italian, text describes desoldering cables at the
  bottom and lifting the board) — 403, no archive capture. t-40476 same.
- pentaxuser.com 53627 / 52675 — discussion only, no photos (archived copies read).
- dpreview 4695553 "My IR-converted K-5" — sample photos only.
- Flickr groups 1471353@N24 and pentax-dslr-astrophotography discussions — text only.
- pentaxians.de IR-Umbau threads — text only (IrreCams conversions).
- penta-club.ru 121225 (Wayback 2019) — text only; astroclub.kiev.ua — Canon/Sony only.
- webastro.net 82748 — text only.
- pentaxforums 187802 "K-5 Disassembly Walkthrough", 257785, 426426, 245922 — Cloudflare, no Wayback capture.
- RiceHigh "Disassemble a K-5" (2012, Xitek user) — photobucket copies only 700x466; already being handled by the
  PARTS slice (PARTS_ricehigh_* in images/), so not duplicated here. Xitek original thread image host (minus.com) dead.
- Web search budget for the session was exhausted at ~30 queries; DuckDuckGo/Bing via curl return no organic results.

## SUMMARY
Best images (all K-5, mainboard rear/component side unless stated):
1. **IR_07** (Cloudy Nights astromod guide, 1404x1138) — straight-on rear side, best for pad-cluster mapping; part
   numbers legible: ST M29W640GB NOR x2, CHIPSIP RAM x2, PENTAX-lidded CPU, silk 1230901.
2. **IR_01 / IR_02** (PentaxForums Azergoth, 1200x900) — oblique rear side; IR_02 gives silk **`77430- T101-02`**.
3. **IR_04** (same thread) — only view of the sensor-facing side: ~9x9 BGA via ring near the USB/HDMI end.
4. IR_08 — full board outline removed from body (low res).
5. IR_11 — K-7 video thumbnail (context only).
Recurring pad clusters on the rear side (from IR_07, corroborated by IR_01/02): (a) 5-pad group (3+2) immediately
right of the CPU's top edge; (b) 7-pad 2-3-2 cluster right-of-centre beside the unmarked mid-size BGA, under the
top-right flex; (c) oval+round pad column at the top-left beside the gold grip-contact strip; (d) 4-5 pad cluster
beside the small B2B connector next to the "77430- T101-02" silk. None are labelled in any photo at this
resolution; do not assume function.
Part numbers: mainboard silk `77430- / T101-02`, `1230901`; sensor/SR flex `77430-01`; CPU lid "PENTAX"
(`0005-A00 1209 226 1.1`?); ST `M29W640GB70ZA6` x2; CHIPSIP DRAM x2; SOIC `…9898OG T4ADJK2`.
Pages showing the processor side: PentaxForums 348564 (IR_01, IR_02), Cloudy Nights 797629 (IR_07, IR_08).
Pages showing the sensor side: PentaxForums 348564 only (IR_04).
K-5 II / IIs: no photo source found; the DIGI SERVICE K-5 II videos (8ZbI7s1z3qc, EOs3pxt3rH0) are the only leads.
