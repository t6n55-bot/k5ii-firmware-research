# K5II photography-menu subsystem — map & feasibility (M9)

> **M9.1 CORRECTION (2026-10-21):** blocker (1) below ("resources compressed/external") is **partly
> refuted**. The UI **icon/status resources — including photographic labels like `ISO AUTO`, `Bulb`,
> `AUTO` — are in the MAIN IMAGE** (descriptor table `0x10100008` + source `0x10103E78`), and the
> genuine resource-loader `0x104054D2` was executed and verified. The packed tail is DSP firmware, not
> UI resources. The menu-page *item names* and *page structure* remain unlocated, and the controller
> blocker (2) stands. See [[K5II_resource_architecture_M9_1]].


Investigation of the consumer Rec/Playback/Setup/Custom menu, and an honest verdict on executing it
offline. **Verified facts and hypotheses are labelled.** Reproduce with
`interfaces-branch/tools/p3ntax_photo_menu_probe.py` (4/4 findings). 2026-10-21. Offline; no camera writes.

## Verdict (up front)
**The minimum M9 goal — execute one photography-menu state transition by original firmware — is NOT
achievable from this static image alone**, for two independent, verified reasons:
1. the menu's **resource data is compressed/external** (not in the decoded image), and
2. the menu **controller is a display-framework "view" with no static anchor**, so it cannot be
   located or given a valid state without the runtime object graph.

This is the same class of blocker already on the roadmap (runtime state / full-system emulation), now
confirmed specifically for the consumer menu. The executed genuine-menu result from M8 (the service
menu) stands; the consumer menu needs an additional input we do not have offline (see "next step").

## What was established

### Display / text framework — MAPPED (verified, partly from prior MASTER notes)
- **ScreenControl** domain ~`0x104a8000–0x104ae000`; a ScreenControl method at `0x104a8c44` logs the
  tag `"(ScreenControl)"` (`0x10780a3f`). Display completion events `0x80000026/27/28`; LCD buffer
  getters `0x104ac144 = *(*(disp+0xc4)+0x40)`.
- **Text draw path**: display text-widget class **vtable `0x107997f8`**, slot[4] (`+0x2c`) =
  `0x105daa42` (drawText) → `0x105dad76` → the **string renderer `0x10483544`** (the same one executed
  in M7). So menu text is drawn *through the framework*, not through code we can anchor.
- A **family of display view/widget classes** sits at vtables `0x1079a5c4 … 0x1079be80` (13–33 slots,
  methods in `0x105e****`, the display library around the display-coordination secondary `0x105ec648`).
  The consumer menu is one such view — but which one, and its state, are runtime facts.

### The consumer menu is SEPARATE from the executed service engine — verified
- The service-menu UP/DOWN matchers `0x1060c824/0x1060c888` are referenced **only** from the
  service-menu code region (`0x1060e000–0x10614000`), so the consumer menu does **not** use that
  engine (probe finding 3).

### The resources are not in this image — verified
- **No** photographic menu-item text (`Custom Image`, `Image Tone`, `White Balance`, `Distortion`,
  `Shake Reduction`, …) appears in the image as ASCII **or** UTF-16 (probe finding 1).
- The **packed tail `0xa80000–0xac0000` is high-entropy** (dominant byte 2.5% → compressed; probe
  finding 2). This holds the DSP firmware and, almost certainly, the compressed UI/localisation
  resources. It is not decoded ([[k5ii-fr-emulator]] "packed tail" open item). Menu labels are
  therefore unavailable offline, and the menu model the controller reads (item lists, counts, pages)
  is built from this data at runtime.

## Why static-only execution fails (the mechanism)
Unlike the service menu — a small object with ASCII labels, a selection at `this+0x54`, and a handler
we could call with a reconstructed struct — the consumer menu:
- has **no string/class-tag anchor** to find its controller among hundreds of display-view classes;
- is driven by a **menu model loaded from the compressed resources**, so even *navigation* needs the
  item count / page structure that model supplies; a reconstructed struct would be guesswork, and
  guessing it would violate "do not substitute Python logic for firmware" (we will not fake it);
- is **dispatched by the display framework** to whichever view is active — a runtime fact.

## Hypotheses (NOT verified)
- The consumer menu view is probably one of the large display-view classes (e.g. the 33-slot vtable
  `0x1079b560`); its nav handler likely consumes the same abstract keycodes via `event.isKey`.
- The MENU button likely has its own keycode (the arrows are `0x11–0x14`); the entry handler that
  activates the menu view was not located.
These are leads, not findings; they are not asserted as true.

## Concrete next step to unblock (hybrid, not pure-offline)
1. **Runtime RAM dump** while the real menu is open, via the firmware's own SD debug channel
   (`C:\Debug.txt` / service dumps; DEBUG MODE flag `0xc000468c` — [[k5ii-sd-debug-channel]]). Find the
   active menu-view object + its vtable in the dump, then execute its handler statically in `fr_emu`
   exactly as we did for the service menu. This converts the unanchored static search into a located
   object, and supplies the runtime menu model.
   *and/or*
2. **Decompress the packed tail** `0xa80000+` to recover the UI/localisation resources (needs the
   compression/format, currently unknown).

Either supplies the missing input (object identity + model, or the resources). Without one of them,
executing a genuine photo-menu transition offline is not possible, and we do not fabricate one.

## Status vs the M9 goals
- **Minimum (execute a photo-menu transition): BLOCKED** — reasons above; next step identified.
- **Full / Stretch: not attempted** — gated on the minimum.
- Delivered instead: a verified subsystem map, the precise twin blocker, a reproducible probe, and a
  concrete unblocking path. The genuine executed-menu result remains the M8 service menu
  ([[K5II_menu_emulation_M8]]).

## Boundary
Offline only; ROM image + private emulated RAM. No camera writes, no modified firmware.
