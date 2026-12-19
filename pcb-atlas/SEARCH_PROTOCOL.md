# Shared protocol for the PCB-photo search

Goal: collect the highest-resolution photographs of Pentax K-5 / K-5 II / K-5 IIs internal PCBs
(mainboard especially) so we can visually locate candidate factory test/debug pads near the
main Fujitsu/Socionext Milbeaut FR-family processor. Do NOT claim any pad is UART TX/RX/GND.

For each useful image:
1. Download the LARGEST available version with curl:
   curl -L -A "Mozilla/5.0" -o <dest> "<url>"
   - eBay: replace /s-l500 /s-l640 /s-l1600 in URL with /s-l1600 (or s-l2000/s-l4000 if it exists).
   - Flickr: try the _o / _k / _h / _b size suffixes or the "sizes" page.
   - Yahoo Auctions JP / Mercari / Aucfree/aucview mirror pages keep images after auction ends.
   - imgur, wordpress (strip ?resize / -300x200 suffix), blogspot (replace /s400/ with /s0/ or /s1600/).
   Destination: <project>/pcb-atlas/images/<PREFIX>_<NN>_<short-desc>.<ext>
   Then check the file type and pixel size.
   Discard anything below ~600 px wide unless it is the only image of a given board side.
2. Look at the image and describe what you see.
3. Append a record to <project>/pcb-atlas/notes/<PREFIX>_notes.md :

### <PREFIX>_<NN>  <filename>
- Source page: <URL of page>
- Direct image URL: <URL>
- Camera model: K-5 / K-5 II / K-5 IIs / unsure (state evidence: title, silk, seller text)
- Board: mainboard / DC-DC board / rear-panel board / top board / sensor board / other; side visible: component side facing rear cover / facing sensor / unsure
- Pixel size: WxH
- Main processor visible? markings (e.g. Fujitsu MB91xxx / Milbeaut / "PRIME II" logo), package type, approx location on board
- Other large ICs and markings (RAM, flash, ASICs) if legible
- Silk/PCB part numbers, rev codes, date codes, TP labels, "TPxx", "CNxx", "Jxx", etc. transcribed verbatim
- Unpopulated headers / pogo-pad arrays / unusual pad clusters: location relative to processor, count, pitch estimate, shape (round/square/oval, gold/tinned), whether solder-mask-defined test pads vs plain vias
- Flex connectors / board-to-board connectors visible (don't confuse with test pads)
- Notes / caveats (blur, angle, partially covered)

4. Keep a running list of ALL candidate search terms discovered (board part numbers, silk codes) at
   the top of your notes file, and re-search with them.
5. At the end of your work, write a short SUMMARY section in your notes file: best 3-5 images,
   recurring pad clusters, and any part numbers found. Also list dead ends (pages with no usable photos).

Do not stop after a few pages; try at least 25-40 distinct search queries and follow links from forum threads.
Known context: the K-5 family uses the "PRIME II" image processor (Fujitsu Milbeaut, FR core; most likely the M-5 generation).
K-5 II/IIs have the same chassis as K-5 but a different AF module (SAFOX X) and, for IIs, no AA filter.
