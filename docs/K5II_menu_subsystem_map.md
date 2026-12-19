# K5II menu subsystem map (M8 Phase A)

> **Correction (M47 pass, 2026-11-14):** the four-way key codes are **0x11 UP, 0x12 DOWN, 0x13 RIGHT, 0x14 LEFT** (the menu's tab stepping, the K-5 manual layout and the isUp/isDown/isRight/isLeft order agree, `K5II_M47_REPORT.md`); where this document says LEFT = 0x13 / RIGHT = 0x14 read the two swapped.

Map of the original Pentax K-5 II v1.04 menu architecture, recovered from the decoded firmware image
(`interfaces-branch/tools/k5ii.rom`, runtime = fileoffset + 0x10000000). Addresses, evidence and
confidence are given per item. **Nothing here is invented or taken from the GUI prototype** — every
claim is backed by disassembly, a cross-reference, or executed code. 2026-10-21.

> Note: several docs named in the M8 brief (`K5II_display_events_and_planes.md`, `..._script_engine_findings.md`,
> etc.) are **not present** in this working tree, so this map is built directly from the firmware.

## The concrete subsystem we mapped and executed: the Development (service) menu

The firmware contains a table-less, object-oriented menu engine. The clearest instance — with labels,
state, navigation and bounds all visible — is the **Development Menu** (a service/debug menu). It is
an ideal first target because its labels are in-image ASCII and its object is small.

### 1. Menu labels (strings) — CONFIRMED
Contiguous ASCII block around `0x1079fd20`:
- `0x1079fd20` `"Development Menu1"` (title)
- items (fixed 22-char fields, `<EN>`/`<DIS>` pairs): `DEBUG MODE`, `CARDDOOR OPEN`, `WRITE CARD VNDR`,
  `SCRIPT EN MODE`, `AUTO TEST MODE`, `USR DAT CLEAR`, `REGION CODE <%02X>`
- footer: `[MENU]`, `Cancel`, `[OK]`
- siblings `Development Menu2..5` follow (SWITCH TEST, RELEASE AGING, LENS COM CHECK, AF PINT DISP,
  CAMERA LOG DISP, …).

### 2. Menu object vtable — CONFIRMED (`resolve.py vtof/vtdump`)
vtable `0x1079fcf0` (sits immediately before the menu strings):

| slot | vcall offset | fn | role (evidence) |
|---|---|---|---|
| 0 | +0x0c | `0x1061152a` | **key-event handler** — dispatches UP/DOWN/LEFT/RIGHT, moves selection, redraws |
| 1 | +0x14 | `0x10611674` | **onOpen** — reads live settings into ctx (`0x106116d4`), sets selection=0, draws |
| 2 | +0x1c | `0x106116ac` | **onClose** — tears down, selection=0 |
| 3 | +0x24 | `0x106114c2` | **dtor** — stores vtable@+0x58, frees |

### 3. Menu object (`this`) fields — CONFIRMED by disassembly + execution
| offset | meaning | evidence |
|---|---|---|
| **+0x54** | **selection index** | read at `0x1061155e`; written `+1`/`-1` at `0x106115a8`/`0x1061157a` |
| +0x58 | vtable pointer | stored in dtor `0x106114d6` |
| +0x3c, +0x40 | per-direction auto-repeat counters | reset by the matchers (`0x1060c87e`, `0x1060c8e2`) |
| +0x5e,+0x5f,+0x60,+0x61,+0x62,+0x68 | per-item toggle state | read in the builder to pick `<EN>`/`<DIS>`; initialised in `0x106116d4` from getters `0x10615fca`, `0x1061600c`, `0x1061604e`, `0x10616090`, `0x106160d2`, `0x1061616e` |
| +0x64 | consumed/closing flag | set 0 on open/close; handler early-outs if non-zero (`0x1061154a`) |

### 4. Navigation + bounds — CONFIRMED (and EXECUTED, see Phase C)
Handler `0x1061152a`, key phase (`r5==2`):
- `0x1060c824 isUp(event)`  → if `sel>2`: `sel-=1`
- `0x1060c888 isDown(event)`→ if `sel<8`: `sel+=1`
- `0x1060c8ec isRight(event)`, `0x1060c950 isLeft(event)` → value-change path (selection unchanged)
- then redraw builder `0x10611734`.
Bounds (`cmp #2`/`cmp #8`) are firmware-decided; at the limits the handler diverts to the
page-wrap/parent path (reads sub-object ptrs at ctx+0x8 / ctx+0xc).

### 5. Menu rendering — CONFIRMED (builder) / engine shared
Builder `0x10611734` calls the generic **add-row** primitive `0x1060c77c` once per item with
`r5`=row, `r7`=label, stack args = colour/attr; it reads per-item toggle bytes to choose the label
and a per-row attribute table at `0x1079ef10`. The add-row/really-draw path belongs to the shared
menu engine (`0x1060c7xx`) and ultimately the display subsystem.

### 6. Event matchers (menu engine) — CONFIRMED
`0x1060c824/0x1060c888/0x1060c8ec/0x1060c950` each do `event->isKey(code)` via the event object's
C++ MI vtable (entry `[adjustor:2][pad:2][fnptr:4]`): primary query at event-vtable **+0x20**,
secondary (auto-repeat) at **+0x10**. Key codes: **UP=0x11, DOWN=0x12, LEFT=0x13, RIGHT=0x14**.

## The whole service-menu FAMILY shares one engine (M8 task #2) — EXECUTED
The base menu ctor `0x1060ca62` has **18 derived classes** (its 19 `ldi:32` call sites; vtables cluster
`0x1079f03c`…`0x107a069c`, beside the "Development Menu" strings). **7** of them use the shared UP/DOWN
navigation engine (they call the `isDown` matcher `0x1060c888` and store selection at `this+0x54`):
handlers `0x1061152a, 0x106122c0, 0x10611cee, 0x10612924, 0x10612d98, 0x106136ee, 0x1060e24a`. We
executed DOWN on each (`p3ntax_menu_runtime.press_menu`, watchpoint on `+0x54`): **6 move the selection
by genuine firmware** (most 4→5; one wraps to 0 for its item count; one needs extra state). So the
Phase-C technique is **not specific to one menu** — it drives the family.

## The main CONSUMER (photographic) menu is a SEPARATE subsystem — NOT YET located
The 18 classes above are the **service/debug** menu engine. The consumer menu (Rec/Playback/Setup/
Custom) is **not** in this family: it carries **no ASCII item labels and no parenthesised class tag**
in the image (searched) — its item text/structure are **localised resources** (string-IDs / bitmap
resources; cf. the 794 UI icons + script font, [[k5ii-graphics-font-icons]]), driven by the display/
resource system. Locating and executing it is a larger task than the service menus: it needs the
resource/localisation layer and likely runtime display state, not just a reconstructed object. Next
step for it: find the resource-driven menu-page controller (around the `ScreenControl` domain,
`0x10780a3f`) rather than the `0x1060ca62` family.

## Confidence
- **HIGH / executed**: object vtable, selection field (+0x54), nav handler, bounds, matchers, keycodes
  — all verified by running the real instructions (`p3ntax_menu_runtime.py`, 14/14 tests); plus the
  **family generalization** (6 distinct menu-class handlers executed).
- **HIGH / static**: labels, onOpen/onClose/dtor roles, toggle-state offsets, builder.
- **MEDIUM**: the generic engine internals (`0x1060c7xx` add-row / draw) — read but not executed
  offline (they reach the display subsystem).
- **NOT YET**: the main *photographic* menu (Rec/Playback/Setup/Custom) object(s). The service menu
  shares the same engine idiom (vtable object + event matchers + selection field), so the same method
  applies; those objects were not located in this pass.

## Dependencies on RTOS / display
The handler itself needs no RTOS. Rendering (add-row → draw) and the event *source* (who constructs
the event object and calls the handler) depend on the menu-task/display stack — see
[[K5II_button_event_path]] and [[K5II_full_emulation_feasibility]].
