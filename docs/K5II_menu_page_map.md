# K5II Development-menu page map (M15)

Objects, ring structure, vtables, lifecycle methods and handlers of the service ("Development") menu
pages, as **built by the firmware itself** in `fr_emu` (session factory `0x1060c45a`) and as traversed
by the firmware's own dispatcher. Labels: **EXECUTED** (observed under execution, PC recorded),
**STATIC** (disassembly), **INFERRED**, **UNKNOWN**. 2026-10-21. Reproduce: `p3ntax_ui_runtime.py --ring`,
`p3ntax_menu_transition_tests.py` (36/36).

## Pages (EXECUTED state after the factory ran; vtable slots read from ROM)
| host label | object | open routine (called from factory at) | vtable | slot0 handler | slot1 onOpen | slot2 onClose | slot3 dtor | items min..max (+0x4c..+0x50) | initial sel (+0x54) |
|---|---|---|---|---|---|---|---|---|---|
| DevMenu1 ("Development Menu1", ROM labels at `0x1079fd20`) | `0xc006c148` | `0x106114f8` (`0x1060c4ec`) | `0x1079fcf0` | `0x1061152a` | `0x10611674` | `0x106116ac` | `0x106114c2` | 2..8 | 2 |
| page2 | `0xc006c1b8` | `0x10611cbc` (`0x1060c518`) | `0x1079fedc` | `0x10611cee` | `0x10611e2c` | `0x10611e5e` | `0x10611c86` | 2..6 | 2 |
| page3 | `0xc006c21c` | `0x1061228e` (`0x1060c544`) | `0x107a000c` | `0x106122c0` | `0x106123b0` | `0x106123d8` | `0x10612258` | 2..6 | 2 |
| page4 | `0xc006c280` | `0x106128f2` (`0x1060c570`) | `0x107a0178` | `0x10612924` | `0x10612a32` | `0x10612a5a` | `0x106128bc` | 2..5 | 2 |
| page5 | `0xc006c2e4` | `0x10612d66` (`0x1060c502`) | `0x107a0298` | `0x10612d98` | `0x10612ecc` | `0x10612ef4` | `0x10612d30` | 2..8 | 2 |

"page2..page5" are **host labels** (position in the ring). Which ROM caption each one draws is **UNKNOWN**
(not mapped in M15; M8 found "Development Menu2" captions in the same string block — INFERRED to be page2).
All five derive from the base ctor `0x1060ca62` (STATIC, M8 family) and share the UP/DOWN navigation
engine (matchers `0x1060c824/0x1060c888/0x1060c8ec/0x1060c950`).

## Ring structure (EXECUTED — links written by firmware)
Links are written twice: the base ctor writes `+8/+0xc = 0` (`0x1060ca94/0x1060ca98`), then the session
factory links them (`0x1060c510/0x1060c526` for DevMenu1, `0x1060c53c/0x1060c552`, `0x1060c568/0x1060c57e`,
`0x1060c594/0x1060c5aa`, `0x1060c5c0/0x1060c5ce`).

```
+0xc (NEXT: DOWN past the last item)   DevMenu1 → page2 → page3 → page4 → page5 → DevMenu1
+8   (PREV: UP past the first item)    DevMenu1 → page5 → page4 → page3 → page2 → DevMenu1
```
Direction was decided by execution, not by field name (the M14 doc had the two labels swapped):
- DOWN at the last item: handler returns `*(this+0xc)` and sets `dest+0x54 = *(dest+0x4c)` (first item) —
  DevMenu1 handler at `0x10611662/0x10611668`; EXECUTED for all five pages.
- UP at the first item: handler returns `*(this+8)` and sets `dest+0x54 = *(dest+0x50)` (last item) —
  DevMenu1 handler at `0x10611584–0x1061158c`; page2's at `0x10611d44`; EXECUTED for all five pages.

## Lifecycle per page (EXECUTED in the ring run, `menu_transition_state.json`)
| transition | handler (obj, fn) | handler return | onClose @`0x1060c36c` (obj, fn) | onOpen @`0x1060c388` (obj, fn) | onOpen returned | dst sel | insns |
|---|---|---|---|---|---|---|---|
| DevMenu1 →DOWN→ page2 | `0xc006c148`, `0x1061152a` | `0xc006c1b8` | `0xc006c148`, `0x106116ac` | `0xc006c1b8`, `0x10611e2c` | `0xc006c1b8` | 2 | 1 727 656 |
| page2 →DOWN→ page3 | `0xc006c1b8`, `0x10611cee` | `0xc006c21c` | `0xc006c1b8`, `0x10611e5e` | `0xc006c21c`, `0x106123b0` | `0xc006c21c` | 2 | 1 763 356 |
| page3 →DOWN→ page4 | `0xc006c21c`, `0x106122c0` | `0xc006c280` | `0xc006c21c`, `0x106123d8` | `0xc006c280`, `0x10612a32` | `0xc006c280` | 2 | 1 521 408 |
| page4 →DOWN→ page5 | `0xc006c280`, `0x10612924` | `0xc006c2e4` | `0xc006c280`, `0x10612a5a` | `0xc006c2e4`, `0x10612ecc` | `0xc006c2e4` | 2 | 2 307 309 |
| page5 →DOWN→ DevMenu1 | `0xc006c2e4`, `0x10612d98` | `0xc006c148` | `0xc006c2e4`, `0x10612ef4` | `0xc006c148`, `0x10611674` | `0xc006c148` | 2 | 2 277 467 |
| DevMenu1 →UP→ page5 | `0xc006c148`, `0x1061152a` | `0xc006c2e4` | `0xc006c148`, `0x106116ac` | `0xc006c2e4`, `0x10612ecc` | `0xc006c2e4` | 8 | 2 307 207 |
| page5 →UP→ page4 | … | `0xc006c280` | `0xc006c2e4`, `0x10612ef4` | `0xc006c280`, `0x10612a32` | `0xc006c280` | 5 | 1 521 293 |
| page4 →UP→ page3 | … | `0xc006c21c` | `0xc006c280`, `0x10612a5a` | `0xc006c21c`, `0x106123b0` | `0xc006c21c` | 6 | 1 763 229 |
| page3 →UP→ page2 | … | `0xc006c1b8` | `0xc006c21c`, `0x106123d8` | `0xc006c1b8`, `0x10611e2c` | `0xc006c1b8` | 6 | 1 727 528 |
| page2 →UP→ DevMenu1 | `0xc006c1b8`, `0x10611cee` | `0xc006c148` | `0xc006c1b8`, `0x10611e5e` | `0xc006c148`, `0x10611674` | `0xc006c148` | 8 | 2 277 364 |
Active-screen pointer `session+0x50` written only at `0x1060c35a` (twice per transition: handler result,
then re-stored after the destination `onOpen` returned itself). Each page's `onOpen` ran its **own draw**
(the per-page instruction counts differ); the individual draw routines beyond DevMenu1's `0x10611734` are
**not mapped** (STATIC not done).

## Page-specific settings
DevMenu1's `onOpen` reads live settings via getters `0x10615fca…` into `obj+0x5e..+0x68` (M11, EXECUTED).
The OK key sets `obj+0x5c = 1` (`0x10611b90`) and the redraw's settings writer `0x10615f9a` then calls
through `*(obj+0x14)` — a **settings-service object that is NULL in private RAM** (bad call at `0x10615fc0`);
its provider is **UNKNOWN**. Other pages' settings: **UNKNOWN**.

## Relationship to the session (EXECUTED)
All five are opened by the session factory and owned by the session: `session+0x50` holds the active page,
`session+0x54` the shared key-event object the handlers query, `session+0xa9` the opened flag. The ring
pointers live in the pages, not the session. Whether a page stores a back-pointer to its session:
**UNKNOWN** (no such field was observed being read in the executed paths).

## Close / reopen (EXECUTED)
MENU (key 7): handler returns `0` → framework `onClose(cur)` at `0x1060c36c` → `session+0x50 = 0`
(`0x1060c35a`) → exit signal `0x101f37f4(session, 0)` at `0x1060c3a0` → observer `*(session+0x3c)` is NULL
here (**RECONSTRUCTED gap**: the command layer registers it at `0x105e3b6e` via `0x101f3740`) → RTOS query
`0x101f435c` (`int #0x40`, modelled). Afterwards events reach no handler. SHOW mode 3 reopens: open routine
guard `0xc006c1b4` stays 1 so the same object is returned, `onOpen` is called again at `0x1060c2c2`, and the
page's selection is preserved.
