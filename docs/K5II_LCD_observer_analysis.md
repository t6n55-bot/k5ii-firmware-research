# K5II LCD observer analysis (M16)

## The NULL call at 0x10621268 (and 0x106212a8)
`0x1062122e(this, mode)` is a method of the **display-state object** (service id `0xe8`): it locks
`this+0x30`, checks flags `this+0x10/+0x18`, and notifies the listener `*(this+4)` through its vtable slot2
(`+0x18`) — `call @r12` at `0x10621268` (mode 1) / `0x106212a8` (mode 0). STATIC.

**Why it was NULL (EXECUTED):** the caller `0x104af704` passes `*(display+0x50)`; `display+0x50` is filled by the
display's slot1 from the service registry (`find(0xe8)`), and nothing had registered `0xe8`. So `this` itself was
NULL and `*(0+4)` read 0 — the "missing observer" was a missing **display-state object**.

## Who installs it (EXECUTED)
Module init `0x10621852` (vtable `0x107a16c0` slot1; instance `0xc006c710`, row `0x1000d770`): allocates a
0x14-byte sub-object (vtables `0x107a16f0/0x107a1718`, field `+0x10 = 0x5c009000` — the LCD window address),
looks up services `0xe7, 0x7c, 0xab, 0xe, 0x16` into `+0x14/+0x18/+0x10/+0x1c`, sets the listener `+4` (via
`0x106a759a` and a virtual call at `0x106218ca`), and **registers the object as `0xe8`** (`0x1062192e`) — only
if `+4` is non-NULL (`0x10621924`). Registration therefore happens during module init, i.e. at boot in the
camera; here it happens when the init is executed in the provider chain.

## What the observer does (EXECUTED, not stubbed)
With the chain executed, the notify sites call **`0x10620d1c`** (from `0x10621268`, once) and **`0x106a9fc2`**
(from `0x106212a8`, twice) during display bring-up and SHOW. The calls return normally; the frames rendered with
the M14 stub in place and without it are byte-identical (sha `050d05ba57fc…`), so for the menu path the
notification is **not required for rendering** (INFERRED: notification-only). Whether the listener owns or
modifies surfaces elsewhere (e.g. live view) is **UNKNOWN**.

## Consequence
The `0x104a9486` display-notify stub inherited from M14/M15 is **removed** in the LCD backend; the only stub
left is the allocator. The I/O model (`0xa2` handshake bit) and the RTOS syscall model are the remaining host
boundaries, both logged (N9).
