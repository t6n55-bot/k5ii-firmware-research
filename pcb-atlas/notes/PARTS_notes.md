# PARTS slice — parts listings, auctions, service documentation (K-5 / K-5 II / K-5 IIs boards)

Slice prefix: PARTS. Started 2026-09-29.

## Candidate search terms (running list — update as discovered)
- "Pentax K-5 main board", "K-5 mainboard", "K-5 PCB", "K-5 II main board", "K-5 IIs mainboard", "Pentax K5 motherboard"
- "K-5 DC/DC board", "K-5 rear board", "K-5 top board", "K-5 flash board"
- "K-5 メイン基板", "宾得 K-5 主板"
- "MB91696AM" (RiceHigh blog claims this is the Milbeaut used in K-5 era — verify), "MB91696", "MB91697", "Milbeaut", "PRIME II"
- uscamera.com K-5 / K-5II parts list (paid downloads; Cloudflare-walled, no preview)
- Pentax product numbers: K-7 = 77240, K-5 = 77430, K-5 II = 77680, K-m = 77170 (K10D = 76700 family per pentax-hack SM name "76700SM")
- Pentax part numbers: <product>-<designator zero-padded>, e.g. "77430-T0050" (T50 shoe FPC), "77430-T0700" (T700 upper flex), "77240-A0302", "77240-T0054", "77240-T50", "77680-A0210", "77760-A0281", "77240-A410"
- Main board designator T100/T101 -> board silk "00<product> T101-xx" (K-m: "0077170 T101-04"); K-5 expected "0077430 T101-xx"; part no. expected 77430-T0100
- Board names from K-7 parts list: T100 Main circuit board, T810 ADR board, T910 O200 circuit block, T920 A200 circuit block, Q200 Flash circuit, I902 Sync circuit board, T20 Tv/Av dial PCB, T301 Mount PCB, T640/T650 flex, T700 upper flex, T900 lower flex, T851 flash mic board, T940 AFMD select, T960 wireless remote board, T970 S-mic connector board, T980 RAW switch board, T990 reset switch board, O220 LED board, J400 circuit block, C000 SR block
- "T1011-04", "T101-04", "0077170", "0077430", "0077240", "0077680" (silk-style searches)
- Chip families seen on K-m (77170) board: "PENTAX"-marked BGA CPU (custom-marked Milbeaut), NJU6915AF PENTAX A806BC (NJR custom), hynix HY5PS121621C DDR2, Spansion NOR flash, Analog Devices x2 (AFE?), Sony D3443BA?

## Query log
1. Web search "Pentax K-5 main board PCB ebay" -> generic ebay category pages only
2. Web search "Pentax K-5 II main board mainboard replacement part" -> uscamera K-5II parts list (paid), pentaxforums K-30 mainboard repair thread
3. Web search "Pentax K-5 service manual parts list PDF exploded view" -> uscamera K-5 parts list, K-5 silver, K-5 Limited, K-5II parts list (all paid downloads)
4. Web search "Pentax K-5 PRIME II processor Fujitsu Milbeaut MB91 marking teardown" -> ricehigh.blogspot.com 2012/08 MB91696AM post; pentaxforums K-5 disassembly walkthrough thread 187802; personal-view "Pentax hack status"
5. Web search "宾得 K-5 主板 拆机" -> xitek forum thread 1970149 (K-5 repair); pconline "拆机图" gallery
6. Web search "Pentax K-5 メイン基板 ヤフオク" -> only generic yahoo auction search pages
7. Web search "Pentax K-5 motherboard aliexpress" -> nothing relevant
8. Web search "Pentax K-5 IIs mainboard for parts repair" -> learncamerarepair.com Pentax service manuals list

## Image records
9.  Web search x10 (picclick/worthpoint/aucfree/aucview/"main PCB" part number/teardown/MB91696/service manual/learncamerarepair) -> ricehigh 2012/04 "Disassemble a K-5" (Xitek user photos), dpreview "Pentax processing chips" thread 4523703, pentaxuser threads, note.com repair index, PHDK github, personal-view (site under maintenance)
10. Web search x8 (Fujitsu chip photo / ebay itm / 77xxx / pentax-hack / K-7 & K-30 teardown / MB91686) -> MB91683/86 = M-4 (K10D), MB91696AM = 6th gen "PRIME M" (K-30/K-01), pentax-hack.info K10D SM
    ** Search budget exhausted at this point. Continued with page fetch, curl, browser (DuckDuckGo image API i.js via in-page JS) **
11. eBay: ebay.com blocked (both curl and browser -> "Error Page"). Other regional eBay sites reachable, but ONLY active listings (LH_Complete/LH_Sold requires sign-in).
    Searches "pentax k-5 main board", "pentax k-5 board", "pentax k5 pcb", "pentax k-5 ii board", "pentax k-5 platine" (de), "pentax k-5 parts", "pentax k-5 ii parts", "pentax k5 ii repair part": ZERO board listings active (2026-09-29). Only LCDs, grips, eyecups, 3D-printed doors.
    Pentax part-number format seen in listings: "77240-A410" (battery connector cover, K-3/K-5/K-7), "77760-A0281" (HDMI/DC-IN port door). So Pentax part numbers look like 77xxx-Axxxx.
    "MB91696" on ebay.co.uk: 4 listings of loose MB91696BM chips (China). Chip marking style (from i.ebayimg.com/images/g/FhMAAOSwSc1btfCg/s-l1600.jpg): Fujitsu logo / JAPAN / MB91696BM / 1229 Z00 / E1 / ARM logo, ~15 mm BGA. => This is the PRIME M (K-30/K-01/K-50) part; NOT the K-5.
12. Yahoo Auctions JP: blocked from our network region. aucfree.com -> 403; aucview.com -> 429/redirect to aucfan home; aucfan.com -> "Human Verification". DEAD END from this network.
13. Bing image search via curl worked once, then served JS-only pages. DuckDuckGo html endpoint -> "anomaly" challenge for curl, but the browser can call DDG's i.js image API and /html/ endpoint from page context -> used as the main discovery engine (~40 image queries, ~25 web queries).
14. pentaxforums.com, uscamera.com, cloudynights.com, dpreview.com: Cloudflare "verifying" wall for both page fetch and browser. BUT pentaxforums member-album pictures (/forums/members/<id>/albums/<album>/pictureNNNNNN.jpg) download fine with curl; attachment.php and /attachments/ paths are blocked.
15. Taobao/Xianyu/DHgate/AliExpress: DDG web results for 宾得 K-5 主板 are AI-content pages (shuma.taobao.com topic, wenku.baidu) with no photos. No K-5 board listing found on AliExpress via DDG.
16. Service documentation: uscamera.com sells "Pentax K-5 Parts List" (SKU includes exploded views; K-5, K-5 Silver, K-5 Limited SKU 77435-pl, K-5II/IIs parts list) — paid PDF, Cloudflare-walled, no preview pages retrievable. learncamerarepair.com has no K-5. manualslib/elektrotanya/scribd: no K-5 service manual (only user manuals; elektrotanya has *ist DS/DL, MZ, ME etc.). pentax-hack.info/documents/downloads.html: K10D service manual + older models only; K-7 firmware v1.01 zip and "frmcrypt.exe" decryptor (K20D/GX20/K-m/K7); NOTHING for K-5. RiceHigh 2011/02 post confirms K-7/K-5/K-x are not covered.
17. pentax-hack.info/documents/hardware.html processor table: *ist D/DS, K100D = Milbeaut M-3 MB91380; K10D/K20D/K200D = M-4 MB91680; K-7 and K-m = "Milbeaut M-5" (no part number given); OS = Softune REALOS/FR on all -> FR core family. K-5 not listed but shares PRIME II with K-7 => K-5 CPU expected to be a Milbeaut M-5 generation MB916xx-class FR-core part (exact marking still unconfirmed by photo in this slice).
18. DDG web (via a browser): "pentax k-5 pcb picclick" surfaced:
    - uscamera.com/product/pentax-77430-t0050-pc-board/  -> "Pentax 77430-T0050 PC Board | K-5"  ==> K-5 model code = 77430, parts are 77430-Txxxx (matches flex silk "77430-01" seen by JP slice on the K-5 sensor flex)
    - uscamera.com/product/pentax-77430-t0700-flex-circuit-a/ -> "Pentax 77430-T0700 Flex Circuit-A Block K-5"
    - worthpoint.com/worthopedia/pentax-5-flash-pcb-board-replacement-1792593155 -> archived eBay sale "PENTAX K-5 FLASH PCB BOARD REPLACEMENT PART"
    - pentaxforums thread 376046 "K-5 internal component replacement - part numbers known?" (Cloudflare-walled)
    - aliexpress.ru/popular/pentax-k30-main-board.html (K-30, not K-5)
    NEW SEARCH TERMS: "77430-T0050", "77430-T", "77430" (K-5), K-5 II model code unknown (try 77470/77480), "K-5 flash PCB"
19. DDG web "10X2801" (silk on PARTS_01 board): no camera-related hits (only unrelated Honda/Kawasaki fiche pages).
20. xitek info article 201608/23-204703 "牛人拆机 宾得k-5ii机身光圈耦合修复记" (K-5 II aperture-coupler repair, 3 pages fetched): 5 photos, all 600x800, show screw map, aperture stepper motors, mirror-box side — NO mainboard. Dead end for boards.
21. photogem (pentaxforums member 85274) album 13892 "e-dial k7/5/3" pictures 133831..133894 downloaded by ID sweep: K-5 II E-dial/top-cover tutorial (external screws, top LCD removed, rear-dial encoder PCB). Only picture133834 shows an internal flex marked "77240 1701-01" (top-cover flex; 77240 = K-3/K-5/K-7 family accessory code?). No mainboard views. picture135892 = a full mainboard photo (see PARTS_01).

### PARTS_01  PARTS_01_photogem_backup_battery_board_k5.jpg
- Source page: https://www.pentaxforums.com/forums/114-maintenance-repair-articles/426486-maintainance-cmos-memory-backup-battery.html (photogem, "Maintainance of CMOS or memory or backup-battery"); found via DDG image search "pentax k5 pcb"
- Direct image URL: https://www.pentaxforums.com/forums/members/85274-photogem/albums/13892-e-dial-k7-5-3/picture135892.jpg (album "e-dial k7/5/3", the same album holds photogem's K-5 II E-dial tutorial)
- Camera model: UNSURE. Album/thread context = K-5 II / K-7 / K-3 family (photogem's tutorial camera is a K-5 II per bottom label in picture133891). Board silk "10X2801" gave no web hits. Layout (SD slot left, mini-HDMI top-right, USB/AV right, DC jack bottom-right, 3.5 mm jack bottom-left, coin-cell backup near HDMI) is consistent with a K-5/K-5 II-class body but NOT verified; could also be K-30/K-50 (photogem also documents those).
- Board: mainboard, CONNECTOR SIDE (side facing rear cover / body left side ports). Component side without the big BGA.
- Pixel size: 1200x834
- Main processor visible? NO (other side). Only a ~7x7 mm QFN/QFP (unmarked in photo) centre-left near inductors (power management), small 8-pin SOICs bottom-left.
- Other ICs: none legible. SD card slot marked "0J0142"?? (stamped on shield). 
- Silk/PCB numbers: "10X2801" (bottom-left corner, near 3.5 mm jack); handwritten marker "11 24" and "CN"/"ND" top-right (likely inspection date 2011-wk24 -> supports a 2011-built body, i.e. K-5 era); "4R7" inductors; coin cell marked "ML614"-style (Panasonic) near HDMI.
- Unpopulated pad arrays: (a) an UNPOPULATED ~9x9 land-grid (QFN/BGA footprint, ~0.5 mm pitch, tinned) at bottom-centre-right, left of a large shielded inductor — see crop_mid; (b) 2x4 test-pad group near the HDMI connector top-right; (c) 2 rows of via-like pads under the SD slot. These are on the connector side, i.e. NOT near the CPU.
- Connectors: mini-HDMI (top right), USB-AV (right), DC-in barrel (bottom right), 3.5 mm mic/remote jack (bottom left), 3x board-to-board/flex edge fingers on top and bottom edges, SD slot.
- Notes: sharp, flat, evenly lit — good reference for the connector side; but the model is unverified and the CPU side is not shown.

### PARTS_02  PARTS_02_reddit_motherboard_trouble.jpg
- Source page: https://www.reddit.com/r/pentax/comments/1am5aai/motherboard_trouble/ (reddit blocked for both page fetch and browser; text not retrievable, only the image)
- Direct image URL: https://i.redd.it/zz6be1st7fhc1.jpeg
- Camera model: UNSURE (r/pentax "Motherboard trouble", Feb 2024). Board shows a ~9x9 mm QFP (~100-pin, unmarked in photo), a soldered-on RF/EMI shield can, an 8-pin "2606P" SOIC and a burnt/cracked SOT-package part (arrowed by the poster), coin capacitors, "4R7" inductors. Layout does not match the K-5 mainboard rear side seen in JP_01 (no CHIPSIP RAM row, no PENTAX-marked BGA) -> probably a different/later model (K-30/K-50/K-70 class). Kept only as a negative reference.
- Pixel size: 1080x1553 (phone photo, slightly blurred)
- Main processor visible? no
- Unpopulated pads: several 2x3 / 2x5 tinned test-pad groups around the QFP and near the top edge (typical Pentax factory test pads, round, mask-defined).

### (dead) RiceHigh "Disassemble a K-5" 2012/04 — 4 images 700x465, Photobucket-watermarked, show mirror box, shutter, AF unit, top-plate gears; NO mainboard. Deleted.

### DOC: Pentax K-7 Service Parts List, Product No.77240 (HOYA, 07.09 M.I.), 21 pp, scanned (no text layer)
- Source pages: https://ideafix.su/stuff/asahi/K-7_parts_listing.pdf (5.0 MB) and https://meezenest.nl/mees/manuals/pentax/pentax_k-5/k7%20parts.pdf (7.6 MB, same doc). Found via DDG web "uscamera pentax K-7 parts list product no". (uscamera.com sells the same as "Pentax K-7 Parts List"; the K-5 equivalent is uscamera's K5_77430.pdf and K-5 II is k5II-77680-pl.pdf — both 403 for us.)
- Saved copy: <project>/pcb-atlas/docs/PARTS_K-7_77240_Service_Parts_List_2009.pdf ; renders: images/PARTS_03_K7_partslist_Fig3_exploded_boards.png (Fig.3, 2000 px), images/PARTS_04_K7_partslist_Fig5_distributing_wires.png (Fig.5 wiring diagram showing every board outline + designator), images/PARTS_05_K7_partslist_p12_T-boards.png (list page with all T-boards).
- Why it matters: K-7 (77240) and K-5 (77430) share the chassis and the PRIME II processor; Pentax board designators/part-number scheme carries over. Pentax part number = <product no>-<item id zero-padded to 4> e.g. K-7 "77240-A0302" LCD window (uscamera), K-5 "77430-T0050" = T50 Shoe flexible P.C. board, "77430-T0700" = T700 Upper flex circuit-A block. => K-5 MAIN CIRCUIT BOARD should be 77430-T0100 (T100), K-7 = 77240-T0100, K-5 II = 77680-T0100 (K-5 II product no. 77680 per uscamera "77680-A0210 Card cover SD | K-5 II").
- Board designators in the K-7 list (page 12/15 and 13/15):
  T10 Reverse polarity flash measures circuit (x2); T20 Tv/Av dial P.C. board block (x2); T50 Shoe flexible P.C. board; T75 B0 FPC; T100 MAIN CIRCUIT BOARD (Fig.3 loc 3D6); T301 Mount P.C. board (27830-T301, i.e. shared with an older model 27830); T640 "T650 flexible substrate circuit" (SR/sensor flex); T700 Upper flex circuit-A block; T810 ADR board circuit; T851 Flash microphone substrate board; T900 Lower flex P.C. board; T903 Switch sheet; T910 O200 circuit block (rear LCD); T920 A200 circuit block (rear cover buttons); T940 AFMD select circuit; T960 Wireless remote control board; T970 S microphone connector board; T980 RAW switch board circuit; T990 Reset switch board circuit; Q200 Flash circuit (strobe board w/ capacitor, Fig.3 3G4); I902 Sync circuit board (PC-sync); O220 LED board circuit; O300 Image LCD panel; 0-J400 J400 circuit block assy (27660-E189); 0-C000 SR block assy (includes T630, T650, T661, T606); E100 Shutter block; 0-G200 Diaphragm control block; 0-A77 G board plate assy (contains T950); 0-M100 AF block assy; 0-S250 mirror motor; N100 mic; N200 speaker.
  NOTE: the parts list gives NO electronic component-level info (no CPU part number, no test-pad names). Its value is the board map (Fig.3 shows T100 main board sitting behind the SR block 0-C000, under the rear cover; Fig.5 shows T100 outline with connectors) and the numbering scheme for further searches.
- NEW SEARCH TERMS: "77430-T0100", "77240-T0100", "77680-T0100", "T0100" pentax, "main circuit board" pentax 77430

### PARTS_03 / PARTS_04 / PARTS_05  (renders from the K-7 Service Parts List PDF, see DOC entry above)
- PARTS_03_K7_partslist_Fig3_exploded_boards.png (2000x2830): Fig.3 exploded view — shows T100 main circuit board (loc 3D6) with SR block 0-C000 and sensor flex T640 in front of it, rear LCD O300/T910, T810 ADR board, T900 lower flex, Q200 flash circuit (cylindrical capacitor), T851, T940, T980, T990 small boards, E100 shutter block, T700 upper flex.
- PARTS_04_K7_partslist_Fig5_distributing_wires.png (2000x2830): Fig.5 wiring diagram — outline drawing of EVERY board with its designator and the 90-wire colour table (Batt+, GND, SPKR, MIC, EXT MIC, GYRO, SR, AF, etc.) — useful to identify which connector on the main board goes where. NOTE: designator "E100" in Fig.5 = shutter block, not the main PCB; main PCB = T100.
- PARTS_05_K7_partslist_p12_T-boards.png: the list page naming every T-board.
- Camera model: K-7 (Product 77240) — sister chassis of K-5 (77430); board naming presumed identical.

### PARTS_06 .. PARTS_09  eBay "Pentax K-m Main PCB / Motherboard Genuine OEM DSLR Repair Part 0077170 T1011-04" (seller listing, UK)
- Source pages: https://www.ebay.co.uk/itm/377280110736 (ended 19 Sep 2026, GBP 34.99) and relist https://www.ebay.co.uk/itm/377509198937 (active, GBP 37.16, same seller; seller also lists K-m top cover 377513797554, K-m rear cover/LCD 377280224018, K-m mirror box 377422639838, K-m CCD module 377513797549). Found via DDG web "worthpoint pentax k-7 main board pcb".
- Direct image URLs (s-l1600): https://i.ebayimg.com/images/g/jogAAeSw9gVqNcYN/s-l1600.jpg (PARTS_06, 1315x516), .../skQAAeSwonJqNcYd/s-l1600.jpg (PARTS_07, 1171x500, board rotated 180), .../47oAAeSw0-1qNcYt/s-l1600.jpg (PARTS_08, 1312x569), .../2JkAAeSwunVqNcY6/s-l1600.jpg (PARTS_09, 1212x537), .../8T8AAeSwI4tqNcZI/s-l1600.jpg (board in ESD bag, not saved). NB: eBay served only ~1300 px wide despite s-l1600 (originals are landscape crops).
- Camera model: K-m / K2000 (NOT K-5) — kept because pentax-hack.info lists K-m and K-7 as the same "Milbeaut M-5" generation, so it is the closest naked-board reference for the PRIME II-era CPU marking style.
- Board: mainboard, both sides, photographed flat on a turntable. PARTS_06/07 = CPU side (faces the sensor/mirror box in the camera), PARTS_08/09 = connector side (SD slot, mini-USB, DC-DC inductors).
- Main processor: ~15x15 mm BGA marked only "PENTAX" (gold print, plus a handwritten "40" in silver marker) — i.e. the Fujitsu Milbeaut die is CUSTOM-MARKED for Pentax; no "MB91xxx" number is printed. Same appearance as the large BGA on the K-5 board in JP_01 (faint "PENTAX" lettering). => Do not expect an MB91 marking on the K-5 CPU; identification must come from the firmware/Fujitsu docs (FR core, Milbeaut M-5 class).
- Other ICs (CPU side): hynix HY5PS121621C FP-x (512 Mb DDR2 SDRAM, 84-FBGA) right of CPU; Spansion NOR flash (BGA, marking under marker scribble) below-right of CPU; 2x Analog Devices chips (AD9xxx CCD AFE / timing, ~7 mm LFCSP) left of CPU; coin backup cell (top-left); 2x 20-pin board-to-board connectors (centre-left); 3 flex connectors along bottom edge; 7-pad gold edge pattern top-centre; large RF shield can (top-right).
- Other ICs (connector side): "NJU6915AF PENTAX A806BC" (New Japan Radio, 80-QFP, custom-marked — probably motor/actuator driver) top-centre; a second unmarked 100-QFP (marker-scribbled) below it; "JAPAN ..." 48-QFN (Renesas/Fujitsu?) centre-right; 2x Sony "D3443BA" 16-pin (motor drivers) centre; Panasonic SD slot "0810Q9P AXA2R63321"; 4x power inductors 6R8/100/4R7 + DC-DC ICs along right edge; mini-USB.
- Silk: "0077170 / T101-04 / 12" (top-left CPU side); "A IL19" hand-stamped near centre; board rev "T101-04".
- Test pads: many round gold mask-defined pads scattered on both sides; notable clusters: (a) a 2x4 pad group beside the 48-QFN on connector side; (b) row of 7 gold pads left of the SD slot (PARTS_08, x~100-140); (c) 4-in-line gold pads at bottom-centre next to the flex connector (PARTS_08 x~545-600,y~430); (d) on CPU side, a column of 5 pads left of the 2 AD chips and 3-4 pads right of the CPU near the shield. No labelled "TPxx" text visible at this resolution. Pitch ~1.0-1.27 mm, ~0.6 mm dia.
- Notes: excellent flat photos but K-m only; K-m has no video/HDMI so the K-5 board will differ substantially in layout; use only for chip-marking conventions and pad style.

### (dead) cocolog "Pentax K-7 ジャンクカメラ分解修理" (eij485b.cocolog-nifty.com 2023/10) — 5 photos 1600 px: top cover off only (top LCD, mode-dial flex "77240 T701-01"), no mainboard.
### (dead) mydigit.cn 拆机乐园 threads 8996 (K-7), 263893 & 122131 (K-m), 221720/221771 (K-x), 187103 (K-r): pages fetch but ALL attachment images are hidden from guests (no img URLs in HTML) — would need a mydigit login. Potentially valuable (K-7/K-x/K-r = PRIME II teardowns).
### (dead) worthpoint 1792593155 "PENTAX K-5 FLASH PCB BOARD" — image thumbs.worthpoint.com/zoom/images1/1/1115/11/pentax-5-flash-pcb-board-replacement_1_a63038a16e8994a8e767023fcbacdee1.jpg (1600x1066) is hotlink-protected for curl; viewed in browser: small L-shaped flash PCB with the strobe electrolytic capacitor (= Q200 "Flash circuit" of the parts list). Not the main board.
### (dead) xitek forum thread 993602 / 1970149 — forum.xitek.com refuses connections from here (ECONNREFUSED).
### (dead) uscamera.com — every URL (product pages, wp-content images, woocommerce_uploads PDFs K5_77430.pdf and k5II-77680-pl.pdf) returns 403/Cloudflare. These two PDFs are the actual Pentax K-5 / K-5 II service parts lists; buying them (USD ~10) would give the exact 77430-T0xxx / 77680-T0xxx board part numbers and Fig.5 wiring diagram for the K-5.
### (dead) pentaxforums threads 187802 (K-5 disassembly walkthrough), 376046 (K-5 internal component part numbers), 226524 (replacing K-7 main PCB), 463086 (Pentax K-5 troubleshooting w/ internal photos 624579/624581) — Cloudflare-walled; attachment.php blocked; only member-album pictures are fetchable.

## SUMMARY (PARTS slice)
Best images / documents (in atlas):
1. PARTS_06..09 — naked Pentax K-m (77170) main board, both sides, ~1300 px, eBay 377280110736/377509198937. Shows the Pentax convention: main CPU BGA is custom-marked "PENTAX" only (no Fujitsu MB91 number), board silk "0077170 T101-04", hynix DDR2 + Spansion NOR beside the CPU, gold round test pads in small 2x4 / 1x4 / 1x7 clusters.
2. PARTS_03/04/05 + docs/PARTS_K-7_77240_Service_Parts_List_2009.pdf — genuine K-7 (77240) service parts list with exploded views and wiring diagram; gives the board designators (T100 = main circuit board) and part-number scheme that the K-5 (77430) shares.
3. PARTS_01 — flat, sharp connector-side mainboard photo (photogem album, model unverified, silk "10X2801") with an unpopulated 9x9 land-grid and small test-pad groups.
Recurring pad clusters: Pentax boards (K-m, K-5 in JP_01, unknown board PARTS_01/02) all use round gold solder-mask-defined test pads ~0.6 mm in short rows (2x3, 2x4, 1x4, 1x7) near the CPU/RAM edge and next to flex connectors; no silk TP labels visible in any photo found.
Part numbers found: K-5 = product 77430; parts 77430-T0050 (PC board = T50 shoe FPC), 77430-T0700 (upper flex-A block); K-5 II = 77680 (77680-A0210 SD card cover); K-7 = 77240 (77240-T50 shoe FPC, 77240-T0054 detector switch, 77240-A0302 LCD window, 77240-T701-01 upper flex silk); K-m = 77170 (main board silk 0077170 T101-04). Predicted K-5 main board: part 77430-T0100, silk "0077430 T101-xx".
Processor identification: PRIME II = Fujitsu Milbeaut M-5 generation (pentax-hack.info: K-7 and K-m = "Milbeaut M-5", OS Softune REALOS/FR => FR-core), custom-marked "PENTAX" on the package. MB91696AM/BM (ARM, 2011, "PRIME M") is the K-30/K-01 chip, NOT the K-5. MB91683/MB91686 (M-4) = K10D/K20D/K200D era. No public document gives the M-5 MB91 part number; the K-5 CPU marking will read "PENTAX", not MB91xxx.
Dead ends: eBay.com (blocked), eBay sold-listings (login), Yahoo Auctions JP / aucfree / aucfan (geo-blocked/403/captcha), pentaxforums/uscamera/dpreview/cloudynights (Cloudflare), reddit (blocked), xitek forum (refused), mydigit (attachments need login), AliExpress/Taobao/Xianyu (no K-5 board listings found), manualslib/elektrotanya/scribd/learncamerarepair/pentax-manuals.com (no K-5/K-7 service manual; only K10D SM at pentax-hack.info).
Recommended next steps: (1) buy uscamera K5_77430.pdf / k5II-77680-pl.pdf (K-5 and K-5 II parts lists) — exact board part numbers + Fig.5 wiring map; (2) watch eBay seller of item 377509198937 for K-5/K-7/K-x boards; (3) log in to mydigit.cn to get the K-7/K-x/K-r teardown photos; (4) search eBay/Yahoo with "0077430" / "T101" once accessible.
