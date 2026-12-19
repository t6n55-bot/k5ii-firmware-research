# KR_notes — Korean-language (primary) and Russian-language (secondary, tagged RU) sources
# Target: Pentax K-5 / K-5 II / K-5 IIs internal PCB photographs. Slice prefix: KR.

## Candidate search terms discovered (running list)
- Korean: 펜탁스 K-5 분해 / K-5 메인보드 / 펜탁스 K5 수리 분해 / K-5 II 분해 / K-5 IIs 분해 / 펜탁스 K-5 조리개 수리 / 펜탁스 K-5 셔터 수리 /
  K-5 적외선 개조 / K-5 천체 개조 / 펜탁스 K-5 기판 / 펜탁스 K-5 자가수리 / 펜탁스 K-5 내부 / 펜탁스 K5 뜯어 / 펜탁스 K-5 LCD 교체 /
  펜탁스 K-5 침수 / 펜탁스 K-5 IIs 셔터 교체 / 펜탁스 K-5 핫슈 수리 / 펜탁스 K-5 상판 분해
- Russian: Pentax K-5 разборка / K-5 ремонт плата / K-5 переделка ИК / Выломать ИК фильтр с К5 / Как разобрать Pentax K5 /
  Разобрал и починил Pentax K-5 / замена стеклышка видоискателя К5 / К5 выпала кнопка / Замена мотора автофокуса Pentax K5 IIs
- Silk/PCB part numbers found: NONE so far in KR/RU sources (no mainboard photo located in these languages).

## Tooling notes (for re-runs)
- Web search (Google-style) with `site:blog.naver.com` / `site:tistory.com` / `site:cafe.naver.com` returns nothing useful for Korean queries.
  Naver's own blog-search JSON endpoint works with curl:
  `https://section.blog.naver.com/ajax/SearchList.naver?countPerPage=20&currentPage=1&keyword=<urlenc>&orderBy=sim&type=post`
  (needs `Referer: https://section.blog.naver.com/Search/Post.naver`; strip the leading `)]}',` before JSON-parsing).
- Naver blog post bodies: `https://m.blog.naver.com/PostView.naver?blogId=<id>&logNo=<no>` with an iPhone UA; images live on
  `postfiles.pstatic.net` / `mblogthumb-phinf.pstatic.net` (strip `?type=w80_blur` etc. for full size).
- penta-club.ru topic pages are captcha/403-gated for bots, BUT `https://www.penta-club.ru/forum/uploads/<attachment>.jpg`
  serves full-size attachments directly (drop the `_thumb` suffix). Topic text is readable via Wayback
  (`https://web.archive.org/web/2/<url>`; use `/cdx/search/cdx?url=...` to find timestamps when "/web/2/" times out).
- temabar.com returns 403 to bots; its 2022 Wayback capture (cp1251-encoded) has the pictures under `/pictures/N_web.jpg`.
- Bunjang (번개장터) listing search JSON: `https://api.bunjang.co.kr/api/1/find_v2.json?q=<urlenc>&order=score&page=0&n=40`.
- YouTube search results are parseable from `ytInitialData` in the results HTML with curl.

## Image records

### KR_01  KR_01_RU_temabar_K5_bottomcover_removed.jpg   [RU]
- Source page: http://temabar.com/?go=all/razobral-i-pochinil-pentax-k-5/  ("Разобрал и починил Pentax K-5", Artem Baranov blog, 11 Mar 2014).
  Live site returns 403 to bots; read via Wayback: https://web.archive.org/web/20220118133923/http://temabar.com/?go=all/razobral-i-pochinil-pentax-k-5/
- Direct image URL: https://web.archive.org/web/2im_/http://temabar.com/pictures/1_web.jpg  (original http://temabar.com/pictures/1_web.jpg)
- Camera model: K-5 (page title, "K-5" red logo visible on grip in photo).
- Board: NOT a mainboard photo. Camera lying on its back, BOTTOM cover removed (battery cavity with white door-latch, tripod-socket boss,
  rubber grip with red K-5 logo). Visible: a stamped steel shield plate with a grid of ~24 dimples (spot-weld pattern) over the bottom
  bay; multiple orange flex cables; twisted colour wire harness (red/black/blue/pink/white/yellow); the green EDGE of a PCB running
  along the left (grip-side) wall — most likely the mainboard or DC-DC board seen edge-on, with a gold-fingered flex tail exiting it.
- Pixel size: 989x700 (only size available; 700-px-high JPEG, iPhone photo).
- Main processor visible? NO. No ICs legible.
- Silk/part numbers: none legible.
- Pad clusters: none visible (board only edge-on).
- Notes: blurry, low-res. Text of the post (RU): to get the top cover off you must remove 6 visible screws + 2 hidden ones — one inside
  the battery compartment and one under the rubber grip pad beneath the "K-5" logo (pad held by double-sided tape). The exposure-comp/ISO
  button block is held by 3 screws. Author says full strip/reassembly takes ~20 min once the hidden screws are known. Other photos on the
  page (4_web, 5_web, 7_web, 8_web) are exterior shots / the EV+ISO button block / battery-bay close-up — not PCB.

### KR_02  KR_02_RU_pentaclub_K5_sensor_filterstack_removed.jpg   [RU]
- Source page: https://www.penta-club.ru/forum/topic/121225-выломать-ик-фильтр-с-к5-что-меня-ждет/  ("Выломать ИК фильтр с К5 - что меня ждет", Pentaclub, 2015-10-31 attachment)
  Wayback copy: https://web.archive.org/web/20190905044237/http://www.penta-club.ru/forum/topic/121225-...
- Direct image URL: https://www.penta-club.ru/forum/uploads/post-9737-0-47790100-1446307459.jpg  (full size, served directly)
- Camera model: K-5 (thread title "К5"; poster is doing an IR conversion).
- Board: SENSOR BOARD — front view of the CMOS sensor with the AA/IR filter stack removed (bare sensor die, purple package with
  gold bond-wire pad rows on all four sides, glue/adhesive residue crumbs). Side visible: sensor face (towards lens).
- Pixel size: 1341x1024.
- Main processor visible? NO.
- Other ICs: none. The green sensor carrier PCB is visible around the package; along its BOTTOM edge there is a dense row of
  ~50+ tinned solder joints (the sensor-to-PCB or flex termination row), and two black flex connectors underneath.
  Three metal screw bosses with orange/red thread-lock (SR/shift-mechanism mounts) at left/right/bottom.
- Silk/part numbers: none legible.
- Pad clusters: none that qualify as test pads (the tinned row is a connector/termination row).
- Notes: good sharpness; sensor is still mounted in the SR (shake-reduction) cradle in the body.

## Video leads (not downloaded — frame grabs would need yt-dlp; listed for the caller to decide)
- [RU] "Замена мотора автофокуса Pentax K5 IIs. Колхозный способ" — https://www.youtube.com/watch?v=LpU7AsAxjQE
  (Камера Обскура (фотостудия), 45 min, 299 views). Storyboard sprites (160x90 frames, fetched as images) show a FULL strip-down
  on a wooden bench: front panel off, mirror box out, and a green PCB (mainboard-size) being handled/unplugged around minutes 20-35,
  plus the body shell with bare frame. This is the most promising RU source for a K-5 IIs mainboard view; needs frame extraction at
  1080p to be useful.
- [RU] "Pentax k5. проблема с горячим башмаком" — https://www.youtube.com/watch?v=tpoR5nF3ROs (Digital Shaman LAB, 4 min) — hot-shoe
  repair, top cover off; possible top-board view.
- [RU] "Pentax K-5 II, особенности реализации влагозащиты корпуса" — https://www.youtube.com/watch?v=f2Y7yir_5As (Prophotos.ru, 29 s) — cutaway/sealing demo, unlikely PCB.
- [EN, found via KR/RU YouTube queries; likely covered by other slices] DIGI SERVICE (Bulgaria): K-5 ASTRO MOD 0qmaW6hg0ME; K-5 flash
  problem C5g-8s6RU7o; K-5 SD slot KJn4124FuZk; K-5 II SD slot EOs3pxt3rH0 / UGfzW2LWaZA; K-5II AA-filter->IR 8ZbI7s1z3qc;
  K-5 aperture _9hia-P7JaY; K-5 release button x1VxPsXgBsU.  Salvador Calero "Reparando K5II" nSSHLAkI6j8 (ES, 3 min).

## Tangential (other Pentax models — NOT K-5 chassis; noted only as leads for other slices)
- [KR] 펜탁스 K-R 분해 사진(LCD 분해까지) — https://blog.naver.com/xynzun/223732153227 (K-r teardown incl. LCD; different chassis).
- [KR] 펜탁스 K-1 Mark II의 전시용 분해 사진 — https://gigglehd.com/gg/index.php?mid=dica&document_srl=2634780 (K-1 II cutaway display photos).
- [KR] PENTAX K-3 Mark III 내부 이미지 — https://blog.naver.com/telemacro/222174097882 (press cutaway images).
- [KR] 적외선 카메라 만들기 2탄 - PENTAX istDs — https://blog.naver.com/secrettime/220743332910 (*ist DS IR conversion; old chassis).
- [KR] 펜탁스 K-r 수리하기 준비 — https://blog.naver.com/goingwith7/223279795977 (K-r e-dial repair prep).
- [KR] YouTube "PENTAX istD 상판 분해" 0cNLwNRYOwQ (*ist D top cover).
- [RU] pikabu "Проклятье диафрагмы Pentax" https://pikabu.ru/story/proklyate_diafragmyi_pentax_7445876 — 3 photos at 2048 px of a
  BLUE-body K-30/K-50 with front cover off (aperture-solenoid block, front sub-board with a plated stamped bracket marked "092"). Not K-5.
- [RU] drive2.ru K-30 solenoid fix https://www.drive2.ru/b/636390734160732472/ and K-50 https://www.drive2.ru/b/489845625387483687/ — not K-5.

## Dead ends (pages checked, no usable K-5 PCB photos)
- Korean web search in general: no Korean-language K-5 / K-5 II / K-5 IIs teardown post exists that is indexed by Naver blog search,
  Naver image search, Daum, DuckDuckGo or Google-style search. ~45 distinct Korean queries tried (see term list). Korean Pentax owners
  send bodies to 한국펜탁스카메라 (official service, 을지로/용산) and blog about the A/S experience, not the internals.
- Naver blog hits that only *mention* K-5 repair: woojtjt/30176908044 ("보드 교체하고 핀교정 받으면…", K-5 board swap at service),
  prijoa/221116324304 (K-3 purchase, K-5 anecdote), x_creature/221217344245 (K-1→K-1 II mainboard-swap news), anjel6810/223866212734
  (IR-conversion post = translated Kolari list, no photos).
- Naver cafe (section.cafe.naver.com search) — JS-only app, JSON endpoint not reachable with curl; 중고나라 requires login.
- SLR Club — site search /service/search/ is JS-rendered (returns shell only); Popco zboard search returns 9-byte block page; DCinside
  gallery search returns a 4 KB bot-block page.
- Bunjang: only K-5-family "parts/broken" listing found is 419421697 (K-5 IIs, IR filter removed, diopter broken) — 9 exterior photos, 675 px.
- YouTube KR "K-5분해결합법" (usQNlXlThtM) = Daewoo K5 pistol field-strip. Other Korean "펜탁스 분해" videos are film bodies/lenses.
- penta-club.ru topic 144929 "Как разобрать Pentax K5" — text only (asks how to remove the front panel; links to temabar and to threads
  142675 / 127063); no photos.
- penta-club.ru topic 142675 "Замена стеклышка видоискателя К5" — text only; the author's photos were external (not archived).
- penta-club.ru topic 127063 "К5 выпала кнопка…" — 7 attachments, all of the lens-release button / home-made pin (post-8061-*, post-10888-*).
- penta-club.ru topic 107091 "Pentax K-5 и инфракрасная съёмка" — attachments are IR sample photos; itmages.ru hosts are dead.
- penta-club.ru topic 153069 "К5+магнит" — magnet-near-camera question, no photos.
- penta-club.ru subforum 49 (Самостоятельный ремонт и самоделки) index snapshots 2013-2026 list no other K-5 thread titles.
- temabar.com images 4/5/7/8_web.jpg — exterior, EV/ISO button block, battery-bay; only 1_web.jpg shows internals (KR_01).
- YouTube RU tpoR5nF3ROs (hot-shoe) — storyboard nearly empty; f2Y7yir_5As — 29 s weather-seal demo.
- Russian repair-shop pages (teh-profi.net, fotoblick.ru, doctor-gadgets.ru, master-gsm.net, remonton.kiev.ua) — price lists, stock photos.

## SUMMARY
Result of the KR/RU slice: **no photograph of a K-5 / K-5 II / K-5 IIs mainboard was found in Korean or Russian sources.**
Korean-language teardown content for this camera family effectively does not exist online; Russian sources contain teardown
*narratives* (penta-club, temabar) but almost no board photos.

Best images (only 2 kept, neither is a mainboard):
1. KR_02_RU_pentaclub_K5_sensor_filterstack_removed.jpg — 1341x1024, sharp front view of the K-5 sensor in its SR cradle with the
   filter stack removed; shows the sensor carrier PCB edge, its bottom termination row and two flex connectors. Sensor board only.
2. KR_01_RU_temabar_K5_bottomcover_removed.jpg — 989x700, K-5 with bottom cover off; dimpled steel shield over the bottom bay, flexes and
   wire harness, mainboard/DC-DC board visible only edge-on. Useful for orientation (where the board edge and flex tails sit), not pads.

Recurring pad clusters: none observed (no board-face photos in this slice).
Part numbers / silk codes: none found. The only markings read were "092" on a stamped bracket in the (non-K-5) pikabu K-30 photo.

Best lead for follow-up (needs a decision on video download): YouTube LpU7AsAxjQE "Замена мотора автофокуса Pentax K5 IIs" — 45-minute
full strip-down of a K-5 IIs; storyboard sprites show the body reduced to the bare frame and a mainboard-sized green PCB being handled
around the middle third. Extracting 1080p frames with yt-dlp/ffmpeg would likely give component-side mainboard views (K-5 IIs).
Secondary: DIGI SERVICE (EN, Bulgaria) K-5 / K-5 II repair videos (astro-mod 0qmaW6hg0ME, flash C5g-8s6RU7o, SD slot KJn4124FuZk /
EOs3pxt3rH0 / UGfzW2LWaZA) — SD-slot replacement requires mainboard removal, so those probably show the board too.
Disassembly facts recorded (temabar): top cover = 6 visible screws + 1 in battery bay + 1 under the grip rubber beneath the "K-5" logo.
