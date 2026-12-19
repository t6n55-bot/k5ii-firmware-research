# K5II menu show — call graph with evidence labels (M14)

> **Correction (M47 pass, 2026-11-14):** the four-way key codes are **0x11 UP, 0x12 DOWN, 0x13 RIGHT, 0x14 LEFT** (the menu's tab stepping, the K-5 manual layout and the isUp/isDown/isRight/isLeft order agree, `K5II_M47_REPORT.md`); where this document says LEFT = 0x13 / RIGHT = 0x14 read the two swapped.

Edge labels: **E** = executed in `fr_emu` (PC recorded in `menu_show_trace.txt` / `menu_show_state.json`),
**S** = static (disassembly), **?** = not traced.

```
[command layer]  0x105e8232 / 0x105e830c / 0x105e8cce ──S──> 0x105e4a54 / 0x105e4a78
   └S> 0x105e4b84(ctx, 2) ──S──> 0x105e3ad2 (case 2 ──S──> manager open 0x1060c428 → 0xc006bbfc)
   └S> 0x1060c0d0(_, out): *out=0; 0x1060f4d8 (service open); 0x1060f5d4 (command send) → *out=1
   └S> 0x1060c0f8(_, obj): obj->iface slot1(6) / slot1(0xa)

[screen manager 0xc006bbfc, vtable 0x1079eeb0]   (open 0x1060c428: guard 0xc006bc04, ctor 0x1060c6b4, registry push)
   slot1 0x1060c45a  create session ─────────────────────────────────────────── E
      ├E> alloc 0x101f55ae (0xb4)                     [harness bump allocator]
      ├E> 0x1060beac → 0x1060bf6a   session ctor: vtables 0x1079ecb0 @+0 (writer 0x1060bee2), 0x1079ed98 @+4,
      │     0x1079edb8 @+0x18 (thread iface: 0x1060c1c6 exit, 0x101f43b6/ba), 0x1079ede8 @+0x2c, 0x1079ee00 @+0x30
      │     (post-event iface: 0x1060c064 opened?, 0x1060c06a post), 0x1079ee20 @+0x34, 0x1079ee80 @+0x38, 0x1079ee98 @+0x48
      │     ├E> 0x101f4dbe (+0xa0 flag init), 0x104b724c (KEY-EVENT ctor @+0x54, vtable 0x107810d4, writer 0x104b71dc),
      │     │   0x101f4b20 (+0x44), 0x101f367c (RTOS active-object base: vtables 0x106f0e44.., 0x101f7550/4adc/4928/57c8/40e6/48ac/359c)
      ├E> 0x104a8b14 → display handle 0xc005ca18 → session+0x9c
      ├E> session iface(+0) slot1 = 0x1060c00e  init: 0x101f57e8 (task @+0x1c), 0x101f4dde (flag @+0xa0), 0x101f4b40 (sem @+0x44); +0x50 = 0x1060d1b4()
      ├E> 0x1060f4d8 (service-command screen 0xc006c090: ctor 0x1060f300, push 0xc0006ea8)
      ├E> 0x10613476, 0x1060d3e2, 0x1060cc0e, 0x1061400e, 0x1060d1b4
      ├E> 0x106114f8 ×5 (Development menu 0xc006c148; guard 0xc006c1b4; ctor 0x10611458 → vtable 0x1079fcf0 @+0x58)
      ├E> 0x10611cbc (0xc006c1b8), 0x1061228e (0xc006c21c), 0x106128f2 (0xc006c280), 0x10612d66 (0xc006c2e4)
      └E> ring links: dev+8 = 0xc006c2e4, dev+0xc = 0xc006c1b8 (and the siblings' +8/+0xc)
   slot2 0x1060c5d8 → session iface slot2 ; slot3 0x1060c5fa → session slot3 + slot0(3) (teardown) ; slot4 0x1060c63c (teardown of all screens)

[session, vtable 0x1079ecb0 @+0]   slots: 0 0x1060bf6a ctor, 1 0x1060c00e init, 4 0x1060c064 (+0xa9 opened), 5 0x1060c06a post-event,
                                   12 0x1060c14a task body, 25 0x1060c13c (+0x4c=1), 26 0x1060c1c6 (flag bit0 = exit), 27 0x1060c1dc
   task body 0x1060c14a ──S──> SHOW 0x1060c212(this, *(this+8))
      loop: 0x101f4e50 wait +0xa0 ; 0x101f4e30 clear ; bit0 → DISPATCH(this,1,0) ; 0x1060c320 ; bit2 → DISPATCH(this,2,this+0x54)

   SHOW 0x1060c212(session, mode) ─────────────────────────────────────────────── E (mode 3)
      ├E> 0x104a9486(display,0)        [STUBBED: boot-registered observer is NULL → call @0 at 0x10621268]
      ├E> 0x104ac14e → 0x1061b89a → +0xb0 ; 0x104ac144 → 0x1061b89a → +0xac ; 0x1060c3d2 (if both ≠0: 0x1060c402, 0x104ac6f2)
      ├E> mode 3: 0x106114f8 @0x1060c296 → r4 = 0xc006c148 → session+0x50 @0x1060c29c
      ├E> 0x1060c2b4..0x1060c2c2: vt=*(0xc006c148+0x58)=0x1079fcf0; fn=*(vt+0x14)=0x10611674; adj=*(vt+0x10)=0
      │      call:d @r12 → ONOPEN 0x10611674(this=0xc006c148)  [return address 0x1060c2c6]
      │         ├E> 0x1060c9ec, 0x10611c28, 0x106116d4 (settings getters 0x10615fca..), +0x64=0
      │         ├E> 0x1060c730 (display on → 0x104a8f0e; RTOS wait 0x101f551e/0x101f552e modelled)
      │         ├E> 0x10611b9e, 0x10611734 draw builder → 0x1060c77c ×N → 0x10483512 / 0x10483544 (string renderer, M7)
      │         │     → 0x104835ca per glyph ; value formatting 0x106ee182 → 0x106ee7e8 (needs bandl/bandh — fr_emu ISA gap closed)
      │         └E> returns this
      ├E> session+0x50 = next @0x1060c2cc ; next == screen → session+0xa9 = 1 @0x1060c304
      └S> (switch path: onClose slot2 @0x1060c2de, next->onOpen @0x1060c2fa, loop)

   DISPATCH 0x1060c332(session, phase, event) ──────────────────────────────────── E (phase 2, event = session+0x54)
      ├E> 0x1060c342..0x1060c350: vt=*(screen+0x58); fn=*(vt+0xC); adj=*(vt+8)=0; call:d @r12 → HANDLER
      │      HANDLER 0x1061152a(this=0xc006c148, phase=2, event)
      │         phase 1 → return 0 (close) ; phase 2 with +0x64 set → return this
      │         ├E> isUp 0x1060c824 → event slot3 0x104b73f6(ev,0x11) / slot1 0x104b734a (auto-repeat, counter +0x3c)
      │         │      sel>2: sel-1 @0x1061157a → redraw 0x10611734 → return this ; sel≤2: page=*(this+8); page+0x54=*(page+0x50); return page
      │         ├E> isDown 0x1060c888 → slot3/slot1 (0x12)
      │         │      sel<8: sel+1 @0x106115a8 → redraw → return this ; sel≥8: page=*(this+0xc); page+0x54=*(page+0x4c); return page
      │         ├E> isRight 0x1060c8ec (0x14) → 0x10611ba6(this, sel, 0) → redraw ; isLeft 0x1060c950 (0x13) → 0x10611ba6(this, sel, 1)
      │         ├E> event slot3(6) [OK] → 0x10611b90 + redraw ; event slot3(7) [MENU] → return 0 (close)
      │         └E> e-dial 0x1060c9d0 → event slot6 0x104b7480(ev,0x2b) signed delta: >0 → *(this+0xc), <0 → *(this+8)
      ├E> session+0x50 = next ; next == screen → done, returns 1
      └S> switch: onClose @0x1060c36c, next->onOpen @0x1060c388 ; +0x50==0 → 0x101f37f4(session,0)

   POST_EVENT 0x1060c06a(session, keyrec) ──────────────────────────────────────── E
      copies keyrec[+4..+0x14] → ev+4, [+0x15..] → ev+0x15, [+0x26..] → ev+0x26, [+0x37..] → ev+0x37 ; 0x101f4e18(+0xa0, 4)

[key-event object, vtable 0x107810d4]   0 0x104b724c ctor (RTOS base 0x101f4a36) ; 1 0x104b734a level/delta ; 2 0x104b739e ;
   3 0x104b73f6 pressed-edge (+0x15) ; 4 0x104b7424 (+0x26) ; 5 0x104b7452 ; 6 0x104b7480 dial delta ; key table 0x104b7280 →
   0x1077bf18 (k<0x2c) / 0x10781084 (k≥0x2c), entry {u32 byte-index, u32 mask (top byte used)}
   keycodes: 0x11..0x14 UP/DOWN/LEFT/RIGHT = byte 3 bits 01/02/04/08 ; 6/7 = byte 0 bits 40/80 (OK/MENU — INFERRED from handler use) ;
   0x2a/0x2b = bytes 9/10 (e-dial deltas, INFERRED from 0x1060c9b4/0x1060c9d0 use)

[service-command screen 0xc006c090]  (S — reached by SHOW mode 1 / the OPEN_DEBUG_MENU text path; not executed in M14)
   vtables 0x1079f630 @+0x58 (0 handler 0x1060f50a, 1 onOpen 0x1060f56e, 2 onClose 0x1060f5b6, 3 0x1060f464, 4 0x1060f700, 5 task 0x1060f704),
   0x1079f668 @+0x6c, 0x1079f680 @+0x70
   onOpen 0x1060f56e: 0x1060c730 ; +0xac=0 ; 0x1060f75a(this,&req) ; ok → +0xb0/+0x7c/+0x39=0 ; 0x101f4e18(+0x74, 1) → wakes task
   task 0x1060f704: 0x101f4e50 wait +0x74 ; 0x101f4e30 ; EXECUTOR 0x10610068(ctx, ctx+0x7d) → ctx+0xac @0x1060f750 ; +0x7c=1
   EXECUTOR 0x10610068: enter #280 ; r8=ctx r9=req ; chain `ldub @(r9+k); beq; action; jmp 0x106113d8` (178 calls)
      req[0x23] (OPEN_DEBUG_MENU, set at 0x1061005a by the strcmp cascade 0x1060f9aa/0x1060fe94): 0x1061111a..0x1061112e → 0x106114f8
      tail 0x106113d8: st r4,@(r14,-276) ; spin on ctx+0x39 (set by handler phase 1) ; 0x1061144a returns local[-276] ; epilogue 0x1061144e..56
   handler 0x1060f50a: phase 2 → event slot5 queries (0 / 1) → +0xb0=1 ; if +0x7c → return *(ctx+0xac) (the opened child) ; phase 1 → +0x39=1
```

Unknown (?) edges: the input-task producer that calls the session's post-event interface; the reader of
table `0x1000d388`; the boot-registered display observer `*(state+4)`.
