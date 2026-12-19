# JP_notes — Japanese-language sources for Pentax K-5 / K-5 II / K-5 IIs internal PCBs

Slice prefix: JP. Protocol: <project>/pcb-atlas/SEARCH_PROTOCOL.md
Images: <project>/pcb-atlas/images/JP_*.jpg

## Candidate search terms discovered (re-search list)
- Silk / labels seen on K-5 mainboard (JP_01/JP_02): `12°` corner silk, `0013901` 2D-barcode sticker, flex label `77430` (mainboard-side flex), sensor-unit flex `77430-01 21`, "WB1" hand-mark on sensor frame
- K-5 chips: `CHIPSIP` BGA x2 (SiP memory modules; marking approx `CT8356ZC1` / `A6923108-CM2710`), ST/Numonyx-logo memory x2 (marking approx `N2M64A0GB` / `702M6` / `VS ..` — blurry), `PENTAX`-branded BGA processor (~17 mm), second smaller BGA (~10 mm) near bottom-left, small IC with sine-wave logo near eyepiece side
- K-7 (predecessor, same chassis family) mainboard (JP_06): `hynix H5PS1G63EFR-Y5C 922A` (1Gb DDR2) x2, `MX-78G 29LV160DBXHI 3A306109 TAIWAN` (Macronix MX29LV160 16Mb NOR flash), Samsung-style `SEC 937 ...` NAND/flash, `LV8400 9SN4` x2 + `LV8406 9E47` (ON Semi motor drivers), `KPA` 6-pin x3, `4.7 25G` caps, flex `77240-1651-01`, sticker `0076680`, silk `10` at corner
- Japanese terms that DID surface pages: 「K-5 赤外改造」「K-5 天体改造 分解」「PENTAXジャンクカメラの修理方法」
- Useful blog: 宇宙船の窓 (stellacasse.blog.fc2.com) — IR-mod teardowns of K-5 (entry-40), K-7 (entry-60), K-x (61), K-100D (63), K10D (64), *istDL2 (79), *istD (86), *istDS2 (87)

---

### JP_01  JP_01_stellacasse_K5_mainboard_rear_side_full.jpg
- Source page: http://stellacasse.blog.fc2.com/blog-entry-40.html  「PENTAX K-5の赤外改造 - 宇宙船の窓」 (2019-09-03)
- Direct image URL: https://blog-imgs-131.fc2.com/s/t/e/stellacasse/IMG_1091.jpg
- Camera model: K-5 (page title, top-plate sub-LCD visible in other photos; author explicitly says K-5)
- Board: mainboard, component side facing rear cover (rear LCD assembly flipped open to the left; eyepiece at right of frame, so camera "top" is at image right; image is rotated 90°)
- Pixel size: 1080x1920 (phone photo, moderate sharpness)
- Main processor visible? YES — large square BGA (~17 mm) custom-marked "PENTAX" (no Fujitsu/Milbeaut visible marking), located roughly centre of board, between the two CHIPSIP packages (above it, toward camera-left) and the eyepiece wire bundle (camera-top). This is the PRIME II package position.
- Other large ICs: two "CHIPSIP" BGA (SiP memory, ~12x14 mm) in a row toward camera-left/bottom edge; two smaller ST-logo (Numonyx) TSOP/BGA memories beside them; a second ~10 mm BGA near the lower-left (camera bottom-right when viewed from rear) next to a "0013901" 2D barcode sticker; small IC with sine-wave logo + 28-pin QFN near the eyepiece side; "4.7 25U" tantalum caps.
- Silk transcribed: `12°` (at board corner next to 5 gold edge pads), sticker `0013901`, flex label `77430` (orange flex, camera-top-right), flex `...74` and `...1` partial on left flexes. No "TP"/"CN" labels legible at this resolution.
- Pad clusters (candidates, NOT identified):
  (a) **5 rectangular gold pads in a row at the board corner** beside silk `12°`, right at the board edge under the top-cover wire bundle (yellow/red/black/white/grey wires). Pitch ~1.3–1.5 mm, ~1x2 mm each, solder-mask-defined, bare gold, unpopulated. Same feature exists at the same corner on the K-7 board (JP_06, silk `10`). Strong candidate for a factory contact/test array.
  (b) Cluster of ~6 round gold pads (2 rows of 3, ~1 mm dia) directly below (camera-bottom of) the PENTAX processor, plus 3–4 more scattered round pads to its right.
  (c) Cluster of ~7 round gold pads (2-3-2) immediately below/left of the smaller BGA near the `0013901` sticker, plus a 2x2 group.
  (d) Row of ~15 soldered wire-lead points at the camera-bottom-right of the board (author: "リード線が右下に集中している… 合計15か所") — these are hand-soldered wires to shutter/aperture/grip, not test pads.
- Flex/B2B connectors: 2 vertical board-to-board connectors (~40-pin) at camera-left where the two orange sensor flexes plug in; 1 wide B2B (~50-pin) at camera-bottom-left; small ZIF (~10-pin) near eyepiece for top-LCD flex; large FPC connector under `77430` flex at camera-top-right.
- Notes: only medium resolution; text on chips mostly unreadable; several regions covered by flexes and tape.

### JP_02  JP_02_stellacasse_K5_mainboard_lower_closeup_wires.jpg
- Source page: http://stellacasse.blog.fc2.com/blog-entry-40.html
- Direct image URL: https://blog-imgs-131.fc2.com/s/t/e/stellacasse/IMG_1092.jpg
- Camera model: K-5 (same teardown)
- Board: mainboard, rear-cover side, close-up of the camera-bottom-right quadrant (the region with the 15 wire-lead solder points)
- Pixel size: 1080x1920
- Main processor visible? Only the edge of a BGA at right (marking partly "BH98..."/"043" — unreadable); the `0013901` barcode sticker is centre.
- Visible: two ~40-pin B2B connectors (one top-left under a taped flex, one bottom-right); ~15 hand-soldered wire pads in three groups (pink/black/light-blue/brown; red/blue/black/white; blue/yellow; black/red/purple/light-blue); "4.7 25U" tantalum caps; a 2x2 gold pad group and a 3-pad row near the sticker; edge pads "w"/"n" silk fragments at top.
- Notes: this region is the DC/motor-driver area; wire pads are not test pads.

### JP_03  JP_03_stellacasse_K5_sensor_unit_flex_77430-01.jpg
- Source page: same. Direct: https://blog-imgs-131.fc2.com/s/t/e/stellacasse/IMG_1094.jpg
- Camera model: K-5. Board: sensor (SR) unit back side, still in body, mainboard flipped away at left.
- Pixel size: 1080x1920
- Silk: flex `77430-01 21`, hand-written `WB1`, sensor-board green PCB visible through steel frame. No processor. Not a test-pad source; kept for part-number reference.

### JP_04  JP_04_stellacasse_K5_bottom_open_grip_contacts.jpg
- Same source; Direct: https://blog-imgs-131.fc2.com/s/t/e/stellacasse/IMG_1089.jpg
- K-5 bottom cover removed: 20-pin pogo grip-contact block, tripod boss, small flex `77240 1601-01` (partial) at top; base casting date `09.30`. No mainboard. 1080x1920.

### JP_05  JP_05_stellacasse_K5_front_open_mirrorbox.jpg
- Same source; Direct: https://blog-imgs-131.fc2.com/s/t/e/stellacasse/IMG_1093.jpg
- K-5 front cover off: mirror box, aperture-control block, small green sub-boards (aperture/AF driver, flash-capacitor board bottom-right). No mainboard. 1080x1920.

### JP_06  JP_06_stellacasse_K7_mainboard_rear_side_full_RELATED_MODEL.jpg  (K-7, NOT K-5 — reference only)
- Source page: http://stellacasse.blog.fc2.com/blog-entry-60.html 「PENTAX K-7の赤外改造 - 宇宙船の窓」 (2020-01-02). Author states the K-7 layout is almost identical to K-5 ("ほとんど配置も同じ") except 17 wire leads instead of 15 and different colours.
- Direct image URL: https://blog-imgs-131.fc2.com/s/t/e/stellacasse/IMG_1404.jpg
- Camera model: K-7 (title). Board: mainboard, rear-cover side, landscape, sharp.
- Pixel size: 1920x1080 — sharpest board photo found on JP sources.
- Main processor: ~17 mm BGA custom-marked "PENTAX" (PRIME II), left-centre, flanked by hynix H5PS1G63EFR-Y5C DDR2 x2 (left column), Macronix MX29LV160DBXHI NOR flash (TSOP, lower-left), Samsung-style "SEC 937 …" flash (BGA/TSOP right of DDR2). Second ~10 mm BGA (hand-marked "512", faint logo) right-centre.
- Other ICs: LV8400 9SN4 x2, LV8406 9E47 (motor drivers), KPA x3 small SOT, "4.7 25G" caps, 28-pin QFN top-right, crystal near processor bottom-left.
- Silk/labels: `10` at top-left corner, sticker `0076680` (on frame) and a 2D-barcode sticker on flex; flex `77240-1651-01` (JP_07).
- Pad clusters: (a) **5 rectangular gold edge pads at top-left corner** next to `10` silk, under the top-cover wire bundle — identical feature/position to K-5 JP_01 (a). (b) 6 round gold pads (2x3) left of the 2D-barcode label near LV8400 — analogous to K-5 (b)/(c). (c) two lone round pads just below the processor's lower-left corner. (d) 17 wire-lead solder holes at bottom-centre (author's "配線17か所").
- Connectors: two 30–40-pin B2B at bottom-left (sensor flexes), wide FPC at top-right, ZIF at top-centre, large B2B at right.

### JP_07  JP_07_stellacasse_K7_flex_77240-1651-01_RELATED_MODEL.jpg
- K-7 sub-board/flex marked `77240-1651-01` and sticker `0076680`; Direct: https://blog-imgs-131.fc2.com/s/t/e/stellacasse/IMG_1406.jpg (1080x1920). Reference for part-number pattern (772xx = flex/sub-board family; 774xx = K-5 sensor flex).

### JP_08  JP_08_xitek_K5_mainboard_lifted_sensor_side_view.jpg
- Source page: https://info.xitek.com/allpage/favorites/201211/22-291672.html 「宾得K5拆低通改红外天文机」(Chinese, 2012-11, DIY LPF removal on a K-5; found via JP/CN search)
- Direct image URL: https://cmscdn.xitek.com/uploads/allimg/121122/9_22145227_3.jpg
- Camera model: K-5 (article title)
- Board: mainboard lifted up at top of frame — shows the *sensor-facing* (back) side of the mainboard edge-on/oblique, plus the SR/sensor frame after sensor removal; small aperture/flash sub-boards at right.
- Pixel size: 888x590 (DSLR photo, sharp but small)
- Processor: not visible (back side). Visible on back side: a QFN (~7 mm) near top-centre, hand-written "3.16" on board, many small passives; a 2x2 pad group.
- Notes: mainly useful for the mechanical context (mainboard hinges up on the camera-top edge, wires at camera-bottom).

### JP_09  JP_09_xitek_K5_mainboard_lower_right_closeup_0052677.jpg
- Source page: same. Direct: https://cmscdn.xitek.com/uploads/allimg/121122/9_22145227_4.jpg
- Camera model: K-5. Board: mainboard rear-cover side, camera-bottom-right quadrant (same region as JP_02 but sharper).
- Pixel size: 888x590
- Visible: 2D-barcode sticker `0052677` (this unit; K-5 JP_01 unit was `0013901` → per-board serial sticker), the ~10 mm BGA (top-centre, unreadable), a 16-pin QFN top-right, two ~40-pin B2B connectors, "4.7 25U" tantalums, the same hand-soldered wire groups (pink/black/blue/brown + red/blue/black/white + blue/yellow + purple/black/light-blue), and the 3-pad row + 2x2 gold pad group near the sticker (matches JP_01 (c)).

### JP_10  JP_10_xitek_K5_mainboard_overview_rear_side.jpg
- Source page: same. Direct: https://cmscdn.xitek.com/uploads/allimg/121122/9_22145227_2.jpg
- Camera model: K-5. Board: mainboard rear-cover side, whole board in situ (rear LCD assembly removed, lying at right), oblique.
- Pixel size: 888x590
- Confirms JP_01 layout on a second unit: `12°` silk at camera-top-left corner beside the 5 gold edge pads; CHIPSIP x2 + 2 small memories at camera-left; PENTAX BGA centre-left; second BGA centre-right; `0052677` sticker lower-right; wire bundle to top cover at top-left.

### JP_11  JP_11_yt_DIGISERVICE_K5II_mainboard_in_camera_rear_side_t178s.jpg
- Source page: https://www.youtube.com/watch?v=EOs3pxt3rH0 「How to repair Pentax camera K-5 II Defective SD card slot」(DIGI SERVICE, Bulgaria, 2021-06-24, 1080p; found via JP YouTube search) — frame at ~178 s
- Direct image URL: n/a (video frame; extracted with yt-dlp + ffmpeg)
- Camera model: K-5 II (video title; rear panel shows K-5 II button layout)
- Board: mainboard, rear-cover side, in camera, LCD/rear panel removed, camera upright (eyepiece at top)
- Pixel size: 1920x1080 (video frame, slightly soft)
- Main processor: ~17 mm BGA marked "PENTAX" at left-centre (below the top-cover wire bundle). To its left: two ~12x14 mm BGAs (memory) and two smaller TSOP/BGA memories at lower-left; a ~10 mm BGA right-centre; a ~9 mm QFN/BGA marked "LPM…"/"LFMB…" (unreadable) at far right above the 50-pin B2B; a QFN (~7 mm) top-centre near the wires.
- Silk/labels: 2D-barcode sticker at lower-right (unreadable); orange flex with label at top-right; "20"-type silk not visible in this frame.
- Pads: several round gold pads scattered below/right of the processor; 5 gold edge pads at top-left corner hidden under wires. Wire groups identical in position to K-5 (bottom-right).
- Connectors: 2 vertical B2B (sensor flexes) bottom-left, wide B2B bottom-right, small ZIF top-centre.

### JP_12  JP_12_yt_DIGISERVICE_K5II_mainboard_sensor_side_closeup_t190s.jpg
- Same video, frame ~190 s. Board: K-5 II mainboard OUT of camera, **sensor-facing (back) side**, close-up of the camera-bottom-left region (SD slot corner). 1920x1080.
- ICs (readable): `SK hynix H5TQ4G83AFR-PBC 331V` x2 (4 Gb DDR3 SDRAM, date 2013 wk31) — so K-5 II uses discrete DDR3 on the back side instead of the K-5's CHIPSIP SiP modules; `MB95F698KN 1334 316? E1` QFN-48 (**Fujitsu MB95F698K, F2MC-8FX 8-bit MCU = sub-CPU**) near the SD-slot corner; `SONY 3?44 … 3B7A0RE` small QFN (unknown); `BAS7…` SOT; silk `NEF CN7` (tantalum designator); silk `1339507`-like near bottom-right edge; two "3R3" power inductors + "AG 47/57" tantalums (DC-DC section) at left.
- Pads: row of ~13 rectangular tinned pads (test-point row) mid-board between the MCU and the DDR3; 2x3 round pad cluster at the top-right corner of this view (=camera-top-left corner of back side); 2x2 gold square pads at lower-left; single round pads near MCU.

### JP_13  JP_13_yt_DIGISERVICE_K5II_mainboard_rear_side_free_t218s.jpg
- Same video, frame ~218 s. K-5 II mainboard out of camera, rear-cover side, whole board (rotated ~10°), after SD-slot replacement. 1920x1080.
- Shows: `20` silk at camera-top-left corner beside the 5 gold edge pads (K-5: `12°`, K-7: `10` — a board-revision/lot mark next to the same edge-pad array); CHIPSIP-marked package at right in this frame (so this K-5 II board still carries at least one CHIPSIP SiP); PENTAX BGA; two B2B connectors and the gold-plated edge contacts at bottom-right (5 pads).

### JP_14  JP_14_yt_DIGISERVICE_K5II_mainboard_sensor_side_upright_t192s.jpg
- Same video, frame ~192 s. K-5 II mainboard back side, upright, camera-bottom half in view. 1920x1080. Best single view of the MB95F698K sub-MCU, the 13-pad test row, the 2x3 corner pad cluster, and the DC-DC section. Two SK hynix DDR3 at bottom.

---
## Search log (JP/CN slice) — ~60 distinct queries
Engines that worked from our network: DuckDuckGo html endpoint with a Lynx user-agent (`html.duckduckgo.com/html/?q=…&kl=jp-jp`), Brave Search (until rate-limited), web search (budget exhausted after ~50 queries). Bing/Google/Yahoo!JAPAN/goo/Ecosia/Mojeek/Yandex/Startpage/Baidu all blocked or returned nothing for Japanese queries via curl. Yahoo!オークション itself is geo-blocked (EEA notice); aucfree = 403; aucview/aucfan item pages = AWS WAF captcha; aucfan *search* pages work (EUC-JP hex query `search1/q-~<hex>/s-ya/`) but only give 300x200 thumbnails; Jauce and ZenMarket (Yahoo Auction proxies) are reachable but showed **no live listings** for 「K-5 基板」「K-5 部品取り」「K-5II 基板」「ペンタックス メイン基板」(Sept 2026). Mercari/PayPayフリマ/goofish(闲鱼)/Taobao pages need JS — nothing extractable.
Queries used (JP): PENTAX K-5 分解 基板 / K-5 メイン基板 ヤフオク / K-5 天体改造 分解 / K-5 赤外改造 / K-5 絞り制御ブロック 交換 分解 / K-5 II 分解 修理 ブログ / K-5IIs 分解 / K-5 ジャンク 基板 / K-5 部品取り / K-5 ローパスフィルター 除去 / K-5 液晶 交換 分解 / K-5 シャッター ユニット 交換 分解 / K-5 電源スイッチ 修理 分解 / K-5 水没 分解 / K-5 SDカード スロット 修理 分解 / K-5 ミラー 暴走 修理 分解 / K-5 グリップ 接点 修理 分解 / K-7 分解 基板 / site: variants for ameblo, fc2, hatena, cocolog, exblog, note, livedoor/goo, kakaku, youtube, twitter / hoshizoraclub, 星見屋, 三基光学館, ハヤタカメララボ / PENTAX K-5 MB95F698K.
Queries used (CN): 宾得 K-5 主板 拆机 / 宾得 K5 拆机 / 宾得 K-5 主板 维修 / 宾得 K-5 II 主板 CHIPSIP / 宾得 K-5 IIs 拆机 主板 / 宾得 K5 换屏 拆机 主板 / 宾得 K-5 主板 闲鱼 / site:xitek, site:mydigit, site:bilibili, site:tieba.

## Dead ends (pages fetched, no usable PCB photo)
- note.com/cute_lion791 「PENTAXジャンクカメラの修理方法」 — link hub only (its K-5 links are listed above; the only PCB source it points to is stellacasse).
- sada-kkrodr-junkcamera.hatenablog.com K-5 (review), pchansblog.exblog.jp/26685896 (review), ganref reviews, pentax-memo.brassworks.jp/cameras/k-5 (mentions 基板交換 2012/11 at service, no photos), utan1985.com K-5 exterior, azuki-tips LCD-cover removal (exterior only), da1chi focusing-screen swap, blog.hisway306.jp K-5 repair report (no internals), kakaku threads SortID=12565513 / 21282271 / 12479607 (text only; CMOS unit and mainboard replacements mentioned, no photos), camera-repair.jp monitoring 9328 & 39042 (Fukui Camera Service K-5 / K-5 IIs — exterior thumbnail only), ameblo ss900kai K-5IIs (eyecup/battery swap), ameblo pgotigra K-5IIs maintenance (service), ameblo pryce16 (ME Super), ameblo gtapentrueno (K-S1), matsumo.seesaa.net (shop-modified K-5, no internals), opticaldesignermrmt (shop demo IR K-5, no internals), hayatacamera.co.jp (no Pentax), hoshizoraclub ameblo (K-70/KP full-removal mods; no K-5 post found in 3 pages of entry list; images are K-70), masaty.seesaa.net 「ペンタックスの基板を流用」 (compact-lens unit, not K-5), ichiroku K-7 mode dial (top cover only), eij485b K-7 (top cover only, but 1600 px photos of top-cover LCD/flash boards and flex `77240 1701-01`), tklog K-7 bottom cover, phev.blog.fc2.com K-3 teardown (different processor generation), yamagiri500 K-5 filter mod (sensor-frame only, 560 px), gatapasya repair-shop blog (K-5 opinion piece), prskf.com (lens shop), jp.ifixit.com Pentax (no K-5), mydigit.cn (WAF), tieba.baidu.com/p/9790397653 K-5II screen swap (Baidu captcha), goofish item 715918225299 (JS), shuma.taobao K-5 II mainboard "repair guide" (AI text), wenku.baidu K5 拆解全攻略 (AI text), forum.xitek.com thread-1970149 (connection refused), info.xitek K-5II teardown 204703 pages 2-6 (WAF; page 1 only has a screw-map photo), pconline "拆机图" gallery for K-5 (56 official cutaway/press renders, only 240x180 served), YouTube C5g-8s6RU7o K-5 flash repair (top cover only), YouTube KJn4124FuZk K-5 SD-slot repair (wide dark shot; board too small), YouTube 4e-UriZLRNU / lICAvM_Ffck etc. (no disassembly).
- Bilibili BV1A3Kr6BEQs 「宾得K5ii更换屏幕记录」(30 min, 1080p, 2026-07) and BV1AA411H7Gs 「K5换屏教程」(24 min) — download attempted (see below).

---
## SUMMARY (JP/CN slice)

### Best images (in order of usefulness)
1. **JP_14 / JP_12** — K-5 II mainboard *sensor-facing side*, 1920x1080 video frames (DIGI SERVICE, YouTube EOs3pxt3rH0). Readable: Fujitsu **MB95F698KN** QFN-48 (F2MC-8FX 8-bit sub-MCU), 2x **SK hynix H5TQ4G83AFR-PBC** DDR3, a Sony QFN, silk `NEF CN7`, a **row of 13 rectangular tinned test pads** and a **2x3 round-pad cluster** at the corner, 2x2 gold pads by the DC-DC section.
2. **JP_06** — K-7 mainboard rear side, 1920x1080, very sharp (stellacasse). Not K-5, but the author states the layout is nearly identical; chip set fully readable (hynix DDR2, Macronix NOR, LV8400/LV8406 drivers, "PENTAX"-marked PRIME II). Gives the clearest view of the **5-pad gold edge array at the corner marked `10`** and the 2x3 pad cluster by the barcode label.
3. **JP_01 / JP_10** — K-5 mainboard rear side (stellacasse 1080x1920; xitek 888x590). Confirms on two different K-5 units: CHIPSIP SiP memories x2, ST/Numonyx memories x2, "PENTAX" BGA, second ~10 mm BGA, corner silk `12°` with the **same 5-pad edge array**, board serial sticker (`0013901`, `0052677`).
4. **JP_11 / JP_13** — K-5 II mainboard rear side in-camera and free (1080p frames). Corner silk `20`, CHIPSIP still present, same connector positions as K-5.
5. **JP_09 / JP_02** — K-5 lower-right quadrant close-ups (wire-lead area, B2B connectors, small BGA, 3-pad row + 2x2 pad group).

### Recurring pad clusters (all "candidate", none identified)
- **(A) 5 rectangular gold pads in a row at the camera-top-left corner of the mainboard (rear-cover side), directly beside a 2-digit silk (`12°` K-5, `20` K-5 II, `10` K-7)** and under the top-cover wire bundle. Present on every unit seen (2x K-5, 1x K-5 II, 1x K-7). Solder-mask-defined, unpopulated, ~1.3–1.5 mm pitch. This is the most promising factory-contact array; it sits at the far end of the board from the processor (processor is centre-left; these pads are at the top-left edge, ~25 mm away).
- **(B) 2x3 round gold pads (~1 mm)** just below the PENTAX processor (K-5, rear side) / at the corner of the sensor side (K-5 II) / beside the 2D-barcode label near LV8400 (K-7). Plus scattered single round pads around the processor.
- **(C) 13-pad row of rectangular tinned pads** on the K-5 II sensor side between the MB95F698K sub-MCU and the DDR3 chips (JP_14). Looks like an ICT/test row rather than vias.
- **(D) 2x2 gold square pads** next to the DC-DC inductors on the sensor side (K-5 II) and near the `0013901`/`0052677` sticker on the rear side (K-5).
- Hand-soldered wire groups (15 on K-5, 17 on K-7) in the camera-bottom-right quadrant are NOT test pads.

### Part numbers / silk found
- Processor: BGA custom-marked "PENTAX" (no MB91xxx text visible on any photo); ~17 mm; position centre-left of the rear side.
- K-5: CHIPSIP `CT8356ZC1`/`A6923108-CM2710` (approx.) x2; ST/Numonyx x2 (blurry); board stickers `0013901`, `0052677`; corner silk `12°`; flexes `77430`, `77430-01 21` (sensor unit), `77240 1601-01` (bottom).
- K-5 II: `MB95F698KN 1334 316 E1` (sub-CPU), `H5TQ4G83AFR-PBC 331V` x2, SONY QFN `3?44 … 3B7A0RE`, `BAS7`, silk `NEF CN7`, corner silk `20`, "3R3" inductors.
- K-7 (reference): `H5PS1G63EFR-Y5C 922A` x2, `MX29LV160DBXHI`, `SEC 937 …`, `LV8400 9SN4` x2, `LV8406 9E47`, `KPA` x3, flex `77240-1651-01`, sticker `0076680`, corner silk `10`; top-cover flex `77240 1701-01` (eij485b).
- Pentax flex/sub-board numbering pattern 772xx-xxxx-01 / 774xx-01 may be useful as a search term on auction sites.

### Files
Images: <project>/pcb-atlas/images/JP_01 … JP_14 (JP_06/JP_07 are K-7 reference, clearly labelled RELATED_MODEL).
Videos kept locally (not published): yt/EOs3pxt3rH0.mp4 (K-5 II SD-slot repair, 1080p; frames at 160–240 s are the board), yt/KJn4124FuZk.mp4 (K-5), yt/C5g-8s6RU7o.mp4 (K-5 flash), full-res frame dumps in yt/full_EO/ and yt/full_KJ/.
