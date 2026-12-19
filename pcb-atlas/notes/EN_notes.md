# EN notes — English-language teardown / repair / forum sources (Pentax K-5, K-5 II, K-5 IIs)

Slice prefix: EN. Scope: iFixit, PentaxForums, PentaxUser, DPReview, Flickr, Reddit, YouTube, imgur, blogs,
EEVblog, Camera-wiki / Wikimedia Commons. (LifePixel / Kolari / MaxMax / Spencer's are another slice.)

## Candidate search terms discovered (re-search list)

- "PRIME II" / Fujitsu Milbeaut / MB91696AM (RiceHigh's guess for the K-5 processor; not visually confirmed from any EN photo)
- Sony IMX071 (K-5 sensor, from DPReview/PentaxForums text)
- digi-service.eu / "DIGI SERVICE" (Bulgarian repair shop, YouTube channel with many K-5 / K-5 II repair videos)
- "K-5 Disassembly Walkthrough" (PentaxForums thread 187802, 2012) — blocked, no archive
- "K-5 Full spectrum conversion (IR filter removal)" (PentaxForums thread 348564, 2017, user Azergoth) — images already captured by the IR slice (IR_01..IR_06)
- "Pentax K5 Astromod Guide" (CloudyNights topic 797629) — captured by the IR slice (IR_07..IR_10)
- "Как разобрать Pentax K5" (penta-club.ru topic 144929) — Russian thread that reportedly has photos of top/bottom/main-board removal; JS/Cloudflare-gated for curl
- forum.xitek.com thread 993602 (Chinese origin of RiceHigh's K-5 interior photos; host unreachable from here)
- Photobucket album smg.photobucket.com/albums/v313/RiceHigh/K-5/Inside/ (mirrors of the xitek photos, 700 px, watermarked)
- Pentax part numbers seen in text: 77760-A0281 (connector cover K-3/K-5/K-7), 77760-A0162 (jack cover) — USCamera. USCamera sells the K-5 and K-5 II/IIs parts lists (exploded views) but those are paywalled.
- No silk-screen board part numbers were legible in any EN-slice image (all are video thumbnails / low-res).

## Records

### EN_01  EN_01_K5_astromod_yt_thumb_mainboard_rear.jpg  (+ EN_01b crop 4x, EN_01c crop 3x wide)
- Source page: https://www.youtube.com/watch?v=0qmaW6hg0ME  ("How to repair Pentax DSLR camera K-5 - ASTRO MOD", DIGI SERVICE, Dec 2023, 12:13 long)
- Direct image URL: https://i.ytimg.com/vi/0qmaW6hg0ME/maxresdefault.jpg
- Camera model: K-5 (video title; body in frame shows K-5 style top plate; a K-5 body with rear LCD lies at top right)
- Board: mainboard, seen in situ from the rear of the camera with rear cover and LCD removed; component side facing rear cover
- Pixel size: 1280x720 (thumbnail). Storyboard mosaics (320x180 tiles) show the board on screen roughly at t = 5:15–6:45 and again 6:45–7:30 (board on the bench face-up while the SR unit is out), and the sensor/SR block at ~5:20–6:00. Video frames (1080p) would be much better than the thumbnail — recommended to screen-grab at those times.
- Main processor visible? A large square BGA with a dark top mark sits centre-left of the board (left of the two board-to-board connectors). Marking is not legible at this resolution; package looks ~15–17 mm square BGA. Consistent with the PRIME II position seen in the JP/IR images.
- Other large ICs: two identical rectangular BGAs stacked vertically along the left edge, immediately left of the processor (RAM pair, likely DDR); two smaller square BGA/TSOPs at bottom-left corner (flash?); one medium square IC top-centre; one medium square IC on the right half (sub-CPU / power management candidate, unverified). Several small SOT/QFN parts centre-right.
- Silk / part numbers: not legible. A white label lower centre-right (near the bottom connector row) — unreadable.
- Unpopulated headers / pad clusters: (a) a row of ~8–10 gold pads along the top-left edge of the board just under the top plate flex (looks like an edge-row of test pads or an unpopulated FPC footprint); (b) a short row of small pads bottom-right under the white label; (c) a few isolated round pads near the left-edge top corner. None can be confirmed as test pads vs. vias at 1280 px.
- Flex connectors / B2B: two vertical board-to-board connectors side by side in the lower centre (mate with the sensor/SR side); two horizontal FPC connectors at the bottom edge (yellow flexes still inserted); a wide FPC socket bottom-centre-right; wire harness (red/black/coloured) entering at the right edge from the flash/top assembly.
- Notes: thumbnail only, hand/blur partially covers the right edge. Best single EN-slice overview of the K-5 mainboard layout.

### EN_02  EN_02_K5_monomod_SR_unit_sensor_front.jpg
- Source page: https://monomod.eu/blog/monochrome-conversion-no2-pentax-k-5  (MonoMoD, "Monochrome conversion No.2 – Pentax K-5")
- Direct image URL: https://files.builder.misssite.com/1d/b9/1db901a8-8161-4e15-9437-e915e386d119.jpg
- Camera model: K-5 (page title; sensor is the 16 MP APS-C package)
- Board: sensor board / SR (shake-reduction) unit, front side (sensor face), filters and filter frame removed; SR unit flex exiting to the left with a barcode label "0046312" (partially readable)
- Pixel size: 2114x1727
- Main processor visible? No (sensor unit only).
- Other ICs: sensor package (ceramic, gold bond-wire rows on all four sides), one small SMD (probably thermistor/hall element) inside each of the three SR coil pockets.
- Silk: none legible; the flex label reads a 7-digit serial-like barcode number, not a Pentax part number.
- Pad clusters: none. The sensor ceramic has a row of gold contacts at the bottom edge (the package's own pin field).
- Flex connectors: SR-unit flex (left) — not a mainboard connector.
- Notes: high-res but not a mainboard image. Other images on that page are sample photos or the bare sensor die; page has no mainboard photo. Useful as reference for what the sensor block looks like off the board.

### EN_03  EN_03_K5II_shutter_repair_yt_thumb_mainboard_flipped.jpg  (+ EN_03b crop 2x)
- Source page: https://www.youtube.com/watch?v=nSSHLAkI6j8  ("Reparando K5II repairing pentax", 3:00, Spanish)
- Direct image URL: https://i.ytimg.com/vi/nSSHLAkI6j8/maxresdefault.jpg
- Camera model: K-5 II (title; the "K-5 II" badge is visible on the detached front cover bottom-left)
- Board: mainboard hinged up/out of the chassis (upper-left of the frame, seen edge-on and from its sensor-facing side); rear-panel LCD board (green LCD backlight/LCD module) still in place; top assembly with pentaprism and flash removed at top-right
- Pixel size: 1280x720
- Main processor visible? No — board is seen from the underside/edge; only the barcode label on the shield can side and several yellow flexes.
- Silk / labels: white barcode label on the board/shield (unreadable at this size).
- Pad clusters: none visible.
- Flex connectors: several yellow FPCs leaving the mainboard toward the front of the mirror box; a small green sub-board with a wire harness at upper-left (likely the DC/DC or flash-charge sub-board).
- Notes: low-res video capture. Confirms the K-5 II uses the same chassis/board layout as the K-5. Storyboard shows the camera only at the start (t≈0:00–0:20) with board hinged up; the rest of the video is reassembly.

### EN_05  EN_05_K5_ricehigh_xitek_mirrorbox_rear_no_mainboard.jpg
- Source page: http://ricehigh.blogspot.com/2012/04/disassemble-k-5.html  (origin: forum.xitek.com/thread-993602-1-1-1.html, Photobucket album v313/RiceHigh/K-5/Inside)
- Direct image URL: http://img.photobucket.com/albums/v313/RiceHigh/K-5/Inside/1005209_1333816429.jpg  (five siblings ..816621, ..816826, ..816884, ..816990, ..817377 — all 700x466, all mechanical: SR unit rear, mirror-box gear train, shutter, small green sub-boards with wire harness)
- Camera model: K-5 (blog title; xitek user's K-5 with "mirror jumping" fault)
- Board: none — image shows the rear of the mirror box / SR frame with the mainboard already removed; only a small green sub-board (top right, next to the flash capacitor/wiring) and yellow flexes.
- Pixel size: 700x466, heavy "Groupsy by photobucket" watermark
- Main processor visible? No.
- Pad clusters: none.
- Notes: dead end for the mainboard; recorded so nobody re-fetches it. The two small green sub-boards in the sibling photos (SR-driver board with 6 hand-soldered wires; shutter/motor board) are not the mainboard.

### EN_06  EN_06_K5_edial_board_pentaxforums.jpg
- Source page: https://www.pentaxforums.com/articles/photo-articles/tutorial-repairing-or-replacing-k-3-k-5-or-k-7-e-dials.html  (photogem's e-dial repair tutorial; Wayback 2023-09-25). Related forum threads: 418799 (DIY section), 418837 (K-5 section), 418839 (K-3 section).
- Direct image URL: https://www.pentaxforums.com/content/uploads/files/1/p2432/pentax_edial_repair.jpg
- Camera model: K-5 family (tutorial covers K-7/K-5/K-5II/K-3; photo appears to be the K-5 rear e-dial area)
- Board: rear e-dial encoder sub-board (small green PCB under the rear cover, top-right corner of the back); not the mainboard
- Pixel size: 1000x355
- Main processor visible? No.
- Silk: none legible; three hand-soldered wires (white/yellow/white) to the encoder board; an orange FPC below.
- Pad clusters: none.
- Notes: only illustrative of rear-cover sub-boards. The forum threads themselves (with more photos) are behind Cloudflare and not in Wayback.

## Videos catalogued (thumbnails / storyboards inspected; no board part numbers legible)

| Video | Model | Content relevant to boards | Best timestamps (from storyboard) |
|---|---|---|---|
| youtube.com/watch?v=0qmaW6hg0ME (DIGI SERVICE, K-5 astro mod, 12:13) | K-5 | full rear disassembly; mainboard exposed and later lying face-up on bench; SR block removed | 5:15–7:30 mainboard; 5:20–6:00 SR/sensor block |
| youtube.com/watch?v=C5g-8s6RU7o (DIGI SERVICE, "K-5 Flash problem", 11:33) | K-5 | top cover / pentaprism / flash assembly removal, small top boards | 3:45–6:30 top assembly open |
| youtube.com/watch?v=8ZbI7s1z3qc (DIGI SERVICE, "K-5II remove AA filter & replace with IR", 14:56) | K-5 II | rear cover off, mainboard hinged up, SR block out | 1:40–4:30 board hinged; 4:30–8:00 SR block |
| youtube.com/watch?v=EOs3pxt3rH0 (DIGI SERVICE, "K-5 II defective SD card slot", 12:11) | K-5 II | mainboard removed to bench, SD slot resoldered ("Solder all the wires on the PCB" caption) | 0:00–0:20 board close-ups |
| youtube.com/watch?v=UGfzW2LWaZA (DIGI SERVICE, K-5 II SD slot trailer, 0:25) | K-5 II | trailer only | — |
| youtube.com/watch?v=KJn4124FuZk ("K-5 broken SD card slot", 15:23, 2017) | K-5 | board on bench, SD-slot repair, dark footage | 2:00–9:00 |
| youtube.com/watch?v=x1VxPsXgBsU (DIGI SERVICE, K-5 detached lens release button, 10:xx) | K-5 | front cover only | — |
| youtube.com/watch?v=_9hia-P7JaY (K-5 aperture problem, 2018) | K-5 | mirror box / aperture lever, front | — |
| youtube.com/watch?v=nSSHLAkI6j8 ("Reparando K5II", 3:00) | K-5 II | board hinged up (EN_03) | 0:00–0:20 |
| youtube.com/watch?v=kox07T2xu7k ("IR Modification of Pentax K-7", 7:00) | K-7 (same chassis) | description: "desolder about 8 wires from the lower end of the circuit board, flip up the circuit board"; thumbnail shows K-7 mainboard flipped up (saved by the IR slice as IR_11) | 0:30–2:30 |
| youtube.com/watch?v=219Y7ztgcRc (Pentax K-X teardown) | K-x | not K-5 family | — |

## Dead ends (no usable photos or inaccessible)

- PentaxForums threads 187802 (K-5 Disassembly Walkthrough), 227275 (K-5 DIY Repair Help), 414680 (K5-II damaged SD slot), 431245 (K-5 won't turn on), 418799/418837 (e-dial tutorials): Cloudflare challenge blocks curl/page fetch and the shared browser pane; no Wayback snapshots (CDX 404 / 504). Only 348564 (already harvested by IR slice) and the e-dial article page are archived.
- PentaxUser threads 43537 ("Anyone ever take a K-5 or K-7 apart?"), 45225 ("Pentax K5 repair"), 60771 ("repair for K5"): Cloudflare; Wayback copies are themselves challenge pages.
- CloudyNights 797629 / 796408: Cloudflare (IR slice got the images another way).
- DPReview 3148136 ("Pentax k5 emergency", 2012): archived, but text-only (dead camera symptoms); no interior photos. DPReview "Pentax processing chips" thread 4523703: Cloudflare.
- iFixit: no K-5 / K-5 II device page or teardown exists (only film Pentax bodies and Optio WG-1).
- Wikimedia Commons API search ("Pentax K-5" + circuit/PCB/mainboard/disassembled): no K-5 interior files.
- Flickr: search results are only K-5 photographer pools; no teardown albums surfaced.
- Reddit / imgur / EEVblog: no K-5 teardown or board-repair posts surfaced in 200 searches (the PARTS slice found one reddit "motherboard trouble" image separately).
- eBay via curl: returns an error page (bot block); another slice covered eBay in a browser.
- monomod.eu: only sensor/SR images (EN_02) — no mainboard.
- RiceHigh MB91696AM post (ricehigh.blogspot.com/2012/08/fujitsu-milbeaut-image-processor.html): Fujitsu press-release diagrams only; his claim that PRIME II = MB91696AM is inference from fps figures, not a chip photo.
- USCamera K-5 / K-5 II parts lists: paywalled downloads (would contain exploded views and board part numbers — worth buying if part numbers are needed).
- xitek.com: connection timeout from this network.

## SUMMARY

Best images from this slice (all are video-derived; the JP_ and IR_ slices' still photos are far better for pad hunting):
1. EN_01 / EN_01b / EN_01c — K-5 mainboard in situ, rear/component side, 1280x720 YouTube thumbnail (DIGI SERVICE astro-mod video). Shows overall floorplan: big square BGA processor centre-left, two RAM BGAs on the left edge, two small memory parts bottom-left, twin board-to-board connectors lower centre, FPC sockets along the bottom. Candidate pad rows: top-left edge row of ~8–10 gold pads; short pad row bottom-right under a white label. Grab 1080p frames at 5:15–7:30 from the video for real resolution.
2. EN_03 / EN_03b — K-5 II with mainboard hinged up (confirms identical chassis/board arrangement to the K-5).
3. EN_02 — 2114x1727 photo of the K-5 sensor/SR unit (sensor board) off the camera; useful for identifying the SR-unit flex and coil pockets, no processor.
4. EN_06 — rear e-dial encoder sub-board (K-5), to avoid confusing that little PCB with mainboard test pads.

Recurring pad clusters: the only repeatable feature across EN_01 and the IR/JP boards is a row of edge test/FPC pads along the top-left of the rear side of the mainboard near the RAM pair, plus small pad groups beside the lower FPC sockets. Nothing in this slice is high-res enough to count pads or read "TP"/"CN" silk.

Part numbers: none legible from EN-slice images. Text-only leads: Sony IMX071 sensor; Fujitsu Milbeaut MB91696AM as the speculated PRIME II (unverified); Pentax part-number prefix 77760-xxxx (covers) and 77430-01 (flex, from the JP slice's image name).

Recommended follow-ups outside this slice's tooling: (a) open the DIGI SERVICE videos (0qmaW6hg0ME 5:15–7:30, 8ZbI7s1z3qc 1:40–4:30, EOs3pxt3rH0 0:00–0:20) in a real player and screenshot 1080p frames of the mainboard; (b) get PentaxForums thread 187802 through a logged-in browser session (the walkthrough is the most complete EN K-5 disassembly and is not archived anywhere); (c) penta-club.ru topic 144929 (Russian) reportedly has main-board removal photos.
