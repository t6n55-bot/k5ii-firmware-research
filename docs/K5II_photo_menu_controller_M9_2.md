# K5II photography-menu controller hunt (M9.2)

Searching for the genuine consumer Rec/Playback/Setup/Custom menu **controller** (to execute a
navigation transition). Offline; read-only. **Verified vs hypothesis labelled.** Reproduce:
`interfaces-branch/tools/p3ntax_menu_controller_scan.py`. 2026-10-21.

## Verdict
**Minimum success — PARTIAL.** Credible app-layer UI controllers were isolated with instruction-level
evidence, but **none is confirmable as the photography-menu controller statically**, and a genuine
navigation transition could not be executed. The **precise missing dependency** (per the brief) is a
**runtime anchor** — identified below — not an impossibility of the subsystem.

## What was done (Phase A/B) and found

### The consumer UI shares the service-menu framework — VERIFIED
The display-view classes the brief pointed to (`0x1079A5C4`–`0x1079BE80`) have vtable slots filled with
**`0x106f0b20`** — the exact base UI-element default handler from the executed Development menu (base
vtable `0x1079efe0` slot0). So the consumer views are built on the **same UI framework** as the service
menu we executed in M8. (Instruction-level: the vtable slot words equal `0x106f0b20`.)

### The display-view classes are rendering widgets, NOT the controller — VERIFIED
Their slot[0]s are **constructors** (each loads its own vtable, e.g. `0x105e40b2` → `0x1079a5c4`), and
a scan of **every method** of the two rich composite classes (`0x1079a878` 13 methods, `0x1079b560`
33 methods) found **no selection-navigation** handler. They draw; they don't navigate.

### Structural controller search (3 progressively sharper filters)
`p3ntax_menu_controller_scan.py`:
1. selection-nav (load a field, ±1 with a bound, store back to the same offset): **143** functions.
2. + the phase-dispatch signature (`cmp #2/#1,r5` near entry): **3** (one app-layer `0x10203bdc`, two
   service-menu handlers).
3. + the MI virtual-call idiom (`extsh r4; ld @(4,r12),r12`): **8** functions, **6 app-layer**:
   `0x10271d42, 0x102aeff8, 0x10532cf4, 0x1053bac2, 0x10596d9c, 0x1062908a`.

### What the top candidates actually are (instruction-level) — characterised
- **`0x10203bdc`** (vtable `0x106f4114` slot5): a **state-machine step** — switches on an *internal*
  state `this+0x6c` (0..6) and advances an index `this+0x84` bounded by a count `this+0x7c`. No key
  check → an **animation/transition**, not directional nav.
- **`0x10271d42`** (singleton; globals `0xc000cb94/98`): a **resource-driven widget controller** — a
  factory call `0x102301fa(id=0x01250013)`, counter `this+0xa8`, and **virtual draws with resource IDs**
  (`0x01120000`) via `this+0xd0`/`this+0x64` vtables. Its MI-idiom calls are **widget/resource**
  virtual calls (the "id" is `0x01120000`, not a keycode), **not** `event->isKey()`.
- **`0x1053bac2`**: a **capture control** — references the video-ISO gate `0x104f786e` and the mode
  array getter `0x1048b8b0` ([[k5ii-fr-emulator]]); checks key `0x1a` (a non-arrow button).

## Why static identification fails (the precise blocker)
The UI framework is **uniformly C++-virtual**, so the MI-dispatch idiom (`extsh r4; ld @(4,r12)`) is
used identically by `event->isKey()` and by widget/resource virtual calls — it **cannot distinguish an
input handler from a widget call**. Combined with: **no string/class-tag anchor** for the menu; the
**resource IDs** (`0x012xxxxx`) are **unresolvable to names** without the external localised resource
(M9.1); and the candidates are **singletons** whose navigation needs their initialised state (resource
objects, the item model). Every sharp static signal is either too common or ambiguous.

## Precise missing runtime dependency (what would unblock it)
A **RAM dump taken with the real menu open** (via the firmware's SD debug channel —
[[k5ii-sd-debug-channel]]) resolves all three unknowns at once:
1. the **active controller object's address + vtable** (which of the candidates is the live menu);
2. its **initialised state** (resource objects, selection, item model) to feed the handler in `fr_emu`;
3. with the resource-name map, the controller's **identity** (Rec/Play/Setup/Custom).
With those, the controller's genuine handler executes exactly as the Development-menu handler did in M8
(directional event → firmware instruction modifies the selection). This is the same runtime-state
blocker already on the roadmap — now shown to gate the consumer menu specifically.

## Status vs M9.2 goals
- **Minimum (credible controller + instruction-level evidence): PARTIAL** — credible app-layer
  controllers isolated and characterised, but not a *confirmed* photography-menu controller.
- **Full (execute a navigation transition): NOT met** — blocked on the runtime anchor above; not faked.
- **Stretch: not attempted.**
Delivered: a reproducible search, a characterised candidate short-list, the verified framework link,
and the precise unblocking dependency. The executed genuine-menu result remains the M8 service menu.

## Boundary
Offline only; ROM + private emulated RAM. No camera writes, no modified firmware.
