# K5II — Object model and vtables (M20)

Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. Database tables `vtables` (1 738 found statically),
`vtable_slots` (19 864), `classes` (19 curated layouts), `static_rows` (259), `global_objects`; CLI `class <name|vt>`,
`vtable <addr>`, `object <addr>`.

## 1. ABI facts (STATIC/HIGH, confirmed by execution)

* Fujitsu FR: r15 stack, r14 frame, r4–r7 arguments, r4 result, RP return register (`st rp,@-r15` prologue `0x1781`),
  delayed transfers execute the following instruction.
* **vtable layout**: header `[offset-to-top @+0][rtti @+4]`, then 8-byte entries `[16-bit this-adjustor<<16 @+8+8k][fn @+0xc+8k]`.
  A virtual call loads the adjustor halfword, sign-extends it (`extsh`), adds it to `this`, and calls the function:
  `ldi:8 #0x10,r0; addn r0,r12; lduh @r12,r0; ldi:8 #4,r13; extsh r0; ld @(r13,r12),r12; addn r0,r4; call @r12`
  (boot task, slot1). The r13 displacement in that idiom is **not** the slot index (base register already advanced) — the
  atlas records such sites as `indirect-indexed` with the displacement only.
* The **vtable pointer is not always at +0**: UI elements keep it at **+0x58** (base ctor `0x1060ca62`); sessions,
  managers, storage objects keep it at +0; secondary interfaces exist (FAT volume `0x107c820c` primary / `0x107c82e4`
  secondary at volume+0xc; service-command screen +0x6c/+0x70).
* Static instances are declared in `.data` rows `{0, 0, obj, installer, self}` (259 found; e.g. row `0xc00045e0`:
  obj `0xc000a27c`, installer `0x1048189c`), and every framework object pushes itself onto the global object registry
  `0xc00778cc` (`0x106f0b6a`; 227 pushes during the 40 init routines, 471 static callers).
* Dynamic objects come from `0x101f55ae` (operator-new-like, host-allocated in the harness) and from the pool helpers
  `0x101f55f0`/`0x101f5610` (pool 4).

## 2. Reference classes (curated layouts, `classes` table)

| class (analyst name) | vtable | ctor | size | vptr | key fields | key slots | evidence |
|---|---|---|---|---|---|---|---|
| UiElementBase | `0x1079efe0` | `0x1060ca62` | — | +0x58 | — | 0 default handler `0x106f0b20` | EXECUTED |
| DevMenu1 | `0x1079fcf0` | `0x10611458` | 0x6c | +0x58 | +0x04 display, +0x08 prev, +0x0c next, +0x14 settings svc, +0x3c/+0x40 repeat counters, +0x4c/+0x50 min/max, **+0x54 selection**, +0x5e.. toggles, +0x64 closing | 0 handler `0x1061152a`, 1 onOpen `0x10611674`, 2 onClose `0x106116ac`, 3 dtor `0x106114c2` | EXECUTED |
| DevMenu2..5 | `0x1079fedc / 0x107a000c / 0x107a0178 / 0x107a0298` | — | 0x6c | +0x58 | as above | handlers `0x10611cee / 0x106122c0 / 0x10612924 / 0x10612d98` | EXECUTED |
| ScreenSession | `0x1079ecb0` | `0x1060beac` | 0xb4 | +0 | +0x08 mode, +0x3c exit receiver, +0x50 active screen, +0x54 KeyEvent, +0x9c display, +0xa0 flag id, +0xa9 opened, +0xac surface | 1 init `0x1060c00e`, 5 post_event `0x1060c06a` | EXECUTED |
| ScreenManager | `0x1079eeb0` | `0x1060c6b4` | — | +0 | +4 session | 1 create session `0x1060c45a` | EXECUTED |
| KeyEvent | `0x107810d4` | `0x104b724c` | 0x48 | +0 | +4 level array, +0x15 edge array, +0x26, +0x37 | 3 isKeyPressed `0x104b73f6` | EXECUTED |
| ServiceCommandScreen | `0x1079f630` | `0x1060f300` | — | +0x58 | +0x39 handshake, +0x5c task, +0x74 flag obj, +0x7c done, +0x7d request[0x2d], +0xac child | 0 `0x1060f50a`, 1 `0x1060f56e`, 2 `0x1060f5b6`, 5 task body `0x1060f704` | EXECUTED |
| BootManager | `0x10778a08` | — | — | +0 | — | 1/2/4 = boot phases | EXECUTED (M20) |
| FileManager | `0x1079424c` | — | — | +0 | +8 KB-store volume, +0x10 FS | 1 init `0x1058f040`, 2 start `0x1058f182` | EXECUTED |
| StorageManager | `0x107c8680` | — | — | +0 | +4 drive table, +8 FAT volume, +0x10 FS | 1 init `0x106c1d32` | EXECUTED |
| FileSystem | `0x107c85d4` | `0x106c0ddc` | — | +0 | +8 drive table, +0xc volume iface, +0x14 drive array, +0x20 status | +0x28 open, +0x30 close, +0x38 read | EXECUTED |
| FatVolume (+secondary) | `0x107c820c` / `0x107c82e4` | `0x106be640` | — | +0 / +0xc | — | +0x18 register cbs, +0x20 open, +0x30 read, +0x78 stat | EXECUTED |
| SensorRegisterCommand | `0x1077d71c` | `0x104965b2` | — | +0 | — | — | STATIC |
| TextWidget | `0x107997f8` | — | — | +0 | — | 4 drawText `0x105daa42` | STATIC |
| ServiceFileLogger | `0x1078c5bc` | — | — | +0 | — | 8 log `0x105145ba` | STATIC |

## 3. Generated inventory (STATIC)

The vtable scanner accepts a table only when at least two of its first four slots are independently discovered functions,
then validates further slots on demand; 1 738 vtables / 19 864 slots in `0x106f0000..0x10800000`. Constructors are
candidates where a function references the vtable address (`data_references.value = vt`, shown by `vtable <addr>`).
Class names exist only for the 19 curated layouts; the rest are addressed by vtable. 72 plain function-pointer tables
(≥4 entries) are listed separately (`fnptr_tables`). Not every pointer table is a vtable: the pool table `0x106f14f8` and
the kernel configuration are excluded by construction (test O4).

## 4. Open

Base/derived relations beyond the UI family (rtti words are present but not decoded); object sizes for most classes;
the task objects' class hierarchy (task object layout: kernel id @+0, vtable @+0x10, body = slot1 — recorded per task in `tasks`).
