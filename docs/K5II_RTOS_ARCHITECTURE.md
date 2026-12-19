# K5II — RTOS architecture (M20)

The K-5 II firmware runs on a **µITRON 4.0-style kernel** in ROM (`0x100f0000..0x100ff000`). Labels **EXECUTED / STATIC /
RECONSTRUCTED / INFERRED / UNKNOWN**. Database: `python3 p3ntax_atlas.py rtos`, `tasks`, tables `syscall_table`,
`syscall_wrappers`, `rtos_objects`, `event_flags`, `memory_pools`, `interrupts`; findings RTOS-001..006, BOOT-006.

## 1. Service-call mechanism (STATIC/HIGH; modelled by M19/M20 at the gate)

* Application code never calls the kernel directly: a **wrapper** loads the kernel entry into **r12** with `ldi:32` and
  executes **`int #0x40`** (vector 64 → gate `0x100f9442`). 190 wrappers found statically (`syscall_wrappers`); the M19
  model dispatches on r12 at the gate — the wrapper code is original, the kernel's own tables/dispatcher are not emulated.
* **Service-call table** `0x100fe0f4..0x100fe27c`: 49 pairs `{kernel entry, function code}`. Standard µITRON function codes
  identify (table RTOS-001): `cre_tsk −5 0x100f924e`, `sta_tsk −9 0x100f93b6`, `cre_flg −0x29 0x100f9f8c`, `set_flg −0x2b
  0x100fad28`, `clr_flg −0x2c 0x100f9f20`, `twai_flg −0x2f 0x100fc2c4` (M19's `wai_flg` with a timeout on the stack),
  `cre_sem −0x21 0x100fa124`, `sig_sem −0x23 0x100faecc`, `twai_sem −0x27 0x100fc40c`, `cre_mbx −0x3d 0x100fa000`,
  `snd_mbx −0x3f 0x100fafac`, `dly_tsk −0x19 0x100fa2b8`, `get_pri −0x0e`, `ref_tsk −0x0f`, `ref_flg −0x30`, `ref_mbx −0x44`,
  `set_tim −0x4d`, `get_tim −0x4e`, `cre_cyc −0x51`, `ref_cyc −0x55`, `cre_alm −0x56`, `ref_alm −0x5a`, `acre_tsk −0xc1
  0x100f9c28`, `acre_sem −0xc2 0x100f9b88`, `acre_flg −0xc3 0x100f98e8`, `acre_mbx −0xc5 0x100f9968`, `acre_mtx −0xc6
  0x100f9ae8`, `acre_mpl −0xca 0x100f9a10`, `acre_cyc −0xcb 0x100f9840`, `acre_alm −0xcc 0x100f97c8`. The entries M19 named
  by behaviour (acre_flg, cre_flg, set_flg, clr_flg, wai_flg, acre_mpl) all agree with their codes.
* **Implementation-specific codes** (vendor extension; names UNKNOWN, U-13): `−0xa3 0x100faa14` (= M19 `rel_mpl` by
  behaviour), `−0xa6 0x100fd83c` (= `pget_mpl`), `−0xa2 0x100fa22c`, `−0xa8 0x100fa7b4`, `−0xab 0x100fb138`, `−0xac
  0x100fbee0`, `−0x81 0x100fa090`, `−0x83 0x100fc500` (used by the mutex-unlock wrapper `0x101f5524`), `−0x87 0x100fbfe4`
  (mutex-lock wrapper `0x101f5510`), `−0x50`, `−0x5d`, `−0x7d`, `−0x42`, `−0x43`, `−0x44`, `−0x4d/−0x4e`, `−0x59`, `−0x5a`.
  `0x100f9356` (3 wrappers; the task trampoline calls it after the body returns) = `ext_tsk` (INFERRED/HIGH; not in the table).
* Kernel configuration block `0x100fdf08..0x100fe0f4`: initialisation hook `0x100f24e0` (word `0x100fdf1c`), two static
  task definitions, object-count limits (`0x100fe03a..0x100fe04e`: 0x1f tasks, 0x64, 0x64, 0x8c, 0, 0x3c, 0x64, 0, 0xa, 0xa,
  0x14, 0x28 — class assignment INFERRED), kernel object pools in SRAM (`0x6a010838..0x6a012048`), cre_tsk/config pointers
  (`0x100fdfa0..`). Kernel vendor/version UNKNOWN (U-09).

## 2. Interrupts (STATIC/HIGH)

TBR = `0x10001c00`. Vector 0 → reset `0x100f04ae`; 14 → `0x100f9704`; 16..61 → 40-byte stubs at `0x1069f628+0x28k`
(application-level IRQ entry stubs; vector 24 → `0x100f251a`, a save-all-registers trampoline to `0x106ca9a0` ending in
`reti`); 63 → `0x100f8ee4`; **64 → `0x100f9442` (int #0x40 gate)**; 206 vectors → default `0x100fa348`. The kernel's tick
source and the ISR that sets the status bit the boot task waits for are UNKNOWN (U-01).

## 3. Tasks (EXECUTED creation, no scheduling)

* **Static tasks** (kernel config): kernel-internal `0x100fbd90` (stack 0x100 @ `0x6a014620`) and the **boot task**
  `0x10481cf8` (stack 0x1000 @ `0x6a014720`).
* **Dynamic tasks**: all 60 tasks created during the executed boot go through the C++ helper `task_create_b 0x101f57e8`
  → `acre_tsk`; every packet has the form `{0, task object, trampoline 0x101f5944, attr (0x100000 / 0x140000 / 0x60000),
  stack size, stack base in pool 5 (0x80200000..), ?, stack size}` (layout INFERRED from the 60 packets). The common
  trampoline `0x101f5944` (STATIC) reads the task object's **vtable at +0x10** (the kernel task id is stored at +0),
  loads the adjustor at vt+0x10 and calls **slot1** (`*(vt+0x14)`) with `this` adjusted, then issues `int #0x40` with
  `0x100f9356` — `ext_tsk` (INFERRED: it follows every task body's return and ends the boot task; `ext_tsk` has no entry
  in the function-code table because it never returns). The `tasks` table records each boot task's body function
  (read from the object after boot), stack and packet; the screen session (body `0x1060c14a`, M14) and the service-command
  screen (body `0x1060f704`, M19) create their tasks later, when their screens are constructed.
* Priorities: not decoded (UNKNOWN which word; attr values 0x100000/0x140000/0x60000 probably carry them — INFERRED).
* The kernel scheduler never runs in the emulator: M14–M19 call task bodies from the host (RECONSTRUCTED boundary
  "task scheduler"); a two-task scheduler is backlog #1.

## 4. Synchronisation objects (EXECUTED counts from trace `boot`)

| kind | created | creator helper | notes |
|---|---|---|---|
| event flags | 96 (`acre_flg`) | `eventflag_object_ctor 0x101f4d98` → wrappers `0x101f4efc/0x101f4dde` | set/clr/wai wrappers `0x101f4e18/0x101f4e30/0x101f4e50`; the session flag (+0xa0) and the service screen flag (+0x74) are among them |
| semaphores | 52 | `0x101f5678` | acquire/release wrappers `0x101f56a0/0x101f5688` |
| mutexes | 70 | `0x101f5500` | lock/unlock wrappers `0x101f5510/0x101f5524` (465/464 calls in the boot trace) |
| mailboxes | 39 | `0x101f4fa2` (+ helper `0x101f51b6`) | message queues of the controller model (`0x101f523e` worker, master §3) |
| alarms | 23 | trampoline `0x101f4bbc` | |
| cyclic handlers | 9 | trampoline `0x101f4d7c` | periods seen: 5, 1000 (packet word 3) |
| memory pools | 8 (`acre_mpl`) | pool manager ctor `0x101f53b0` from table `0x106f14f8` | pool 1 main heap, pool 4 small objects, pool 5 task stacks, pools 6/7 SRAM |

## 5. The 21 foreign acknowledgements (RTOS-006)

In the M19 run, 21 `wai_flg` calls waited on flags never set by executed code and were answered without a pattern. They
come from the display-notify path (the display task acknowledges a notify from the UI task) and the storage start. The
boot trace now shows the producer side exists: the display task is created (its object vtable is in `tasks`) but is never
scheduled. Resolution = schedule it (backlog #1); until then the acknowledgement stays a labelled boundary, not a success.

## 6. Boundaries of the RTOS model (RECONSTRUCTED)

Flags: µITRON semantics (OR-wait when mode bit0), BLOCK when the scheduled task's own flag is unsatisfied; pools: bump
allocation inside the declared ranges, `rel_mpl` no-op; `acre_*`: ids assigned by the host; all other kernel entries return 0.
