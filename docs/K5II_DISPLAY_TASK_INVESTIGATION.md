# K5II — The display task(s) and the acknowledgement chain (M21 investigation)

Goal: find the firmware task that answers display requests, run its original body under the strict kernel, and see
whether it produces the acknowledgements M19 synthesised (21 "foreign acks" per run). Labels **EXECUTED / STATIC /
RECONSTRUCTED / INFERRED / UNKNOWN**. Evidence: `m21_traces/m21_kernel.json` (event trace), `m21_summary.json`,
`python3 p3ntax_atlas.py m21 tasks|sync|irq`.

## 1. What M19 synthesised (EXECUTED, M19 model)

The UI syscall probe (M21) re-ran the M16 path under the M19 model and found the 19 acknowledged waits all concern **one
flag** (the first created in the bring-up), pattern 1 (18×) and 2 (1×), waited by **`0x104b2870`** (site `0x104b2974`)
and **`0x104b29bc`** — the display request function that formats a draw/notify packet, posts it with **`snd_mbx`**
(19 posts ≈ 19 waits) and waits for completion. So "display task" = the task that receives that mailbox.

## 2. The chain found by execution under the kernel (EXECUTED, strict)

```
screen session task (tid 62, pri 14, body 0x1060c14a)        SHOW -> display notify 0x104a9486
   └─ tloc_mtx(display lock, mutex 65)   ...blocked: owner = task 58
task 58 (pri 16, LCD/display manager task; functions 0x104ad92a notify dispatcher, 0x104b2870 request+wait,
         0x1069d3d0/0x1069f1e8 LCD driver, 0x104ae4da, 0x10623f16)
   ├─ acquired mutex 65, posted a message to MAILBOX 22 (snd_mbx at 0x101f500e)         -> woke task 26
   └─ waits flag 66 pattern 1 (the M19 "foreign ack" wait), forever
task 26 (pri 14, generic queue_worker 0x101f523e on mailbox 22; handler functions 0x10526b3c, 0x105269fe,
         0x104ff480, 0x1051e374, 0x104d50a2, 0x106963ea.. = display DMA / LCD transfer driver)
   ├─ received the message (wake producer: task 58, firmware pc 0x101f500e), cleared flag 38, locked/unlocked mutex 45
   └─ waits flag 38 pattern 0x03050001 (OR), forever          <- the real hardware dependency
```
Every arrow above is original firmware code; the only host acts are the task **start** and the **"go" bit** (see
`K5II_SCHEDULER_REPORT.md`). Zero compat acknowledgements were issued (strict mode).

## 3. What sets flag 38 (STATIC + injected execution)

* The driver that owns task 26's handler registers **interrupt handlers for vectors 20, 22, 24–29** on one handler object
  (`0xc0424604`) through the IRQ runtime `0x101f46f6` (registration sites `0x1051e144..0x1051e1a6`, in the same module as
  the handler functions). The IRQ runtime: vector stub `0x1069f628+0x28k` → `0x101f4698` (manager) → `0x101f46ca(vector)`
  → `table[0xc000a0ec + 4·vector]` → handler object slot 1.
* **Injected** (hardware event RECONSTRUCTED, handler code EXECUTED): firing those eight vectors runs the firmware handlers;
  they **poll interrupt-status registers** — vector 20: `0x40000006 / 0x40004006 / 0x40008006` and `0x4000c210..0x4000e112`
  (read, then write to acknowledge); vector 22: `0x40060010/0x40060012`; vectors 24–29: I/O bytes `0x580..0x594` — find
  nothing pending (the I/O model reads 0) and **signal nothing** (791 / 82 / 110 instructions each, no wake-up).
* Therefore flag 38 is set only after the controller reports completion of the transfer task 26 started (registers in
  the `0x4000xxxx` DMA block and `0x40060010`); the completion itself is **UNKNOWN hardware behaviour** (no datasheet).

## 4. Outcome against the brief

| requirement | result |
|---|---|
| identify the display task | **task 58** (display manager/notify task) and **task 26** (DMA/LCD worker on mailbox 22); both among the 60 boot-created tasks; priorities 16 / 14; stacks in pool 5; message source mailbox 22; synchronisation flags 66 (ack to 58) and 38 (hardware completion to 26); mutexes 65 (display lock) and 45 |
| execute its original body | yes: both ran under the kernel to their first hardware-dependent wait (580 / 980 instructions after the go signal) |
| does it produce the M19 acknowledgement? | **not yet**: the acknowledgement (flag 66 bit 0) is produced after task 26 completes a transfer whose completion interrupt is hardware; without it task 26 waits on flag 38, task 58 on flag 66, the session on mutex 65 — a faithful, documented deadlock instead of a synthesised ack |
| producer → request → sync object → wake → processing → completion → resume | traced up to "processing" (task 26 handler) with producers recorded for each wake-up; "completion" blocked at the interrupt-status boundary |

## 5. Separately labelled experiment: forced interrupt status

`python3 p3ntax_m21.py --force-irq-status` makes the polled status registers read all-ones *only while an injected
handler runs* (RECONSTRUCTED hardware state) and lets the firmware handlers run with "everything pending". Result: see
`m21_traces/m21_summary_forced.json` (`irq_experiment`) and the addendum below. Whatever it shows, it is not evidence of
camera behaviour; it tells whether the firmware chain downstream of the interrupt is complete in the emulator.

## 6. Addendum — forced-status experiment result

**Result of the forced-status experiment (RECONSTRUCTED, `m21_summary_forced.json`):** with every polled status register
reading all-ones, the eight handlers ran far longer (vector 20: 8 864 instructions; 22: 683; 24–29: 2 535 each) and
acknowledged/cleared registers across all three LCD-controller blocks (`0x40040006`, `0x40040806`, `0x4005000a`,
`0x40030402/0x40030ff6`, `0x400c0006`, `0x40060012`, the `0x4000c212..` DMA channel registers) — **but woke no task**:
no `set_flg` reached flag 38 or any other flag. The completion callbacks behind these handlers therefore depend on
per-channel driver bookkeeping (a transfer marked active with a completion target) that the display worker's request
path had not established in the emulator, not merely on a status bit. Conclusion: the acknowledgement chain cannot be
completed by forcing interrupt status; it needs the DMA channel semantics of the controller (register writes by the
worker → channel state → completion callback), which are UNKNOWN. The strict result stands: session blocked on the
display mutex, worker blocked on flag 38, zero synthesised acknowledgements.


## 7. M22 — the chain completes (EXECUTED with one device model)

With the DMA completion modelled (`DmaIrqModel`: `0x40060010` enable, `0x40060012` status, completion → vector 22 —
`K5II_M22_REPORT.md` §2) the firmware's own interrupt handler sets flag 38, task 26 finishes each transfer and **sets
flag 66 itself**, task 58 wakes (producer task 26, pc `0x101f4e22`), releases the display mutex and the session task
continues: 20 firmware-produced wake-ups of the session task, 0 compat events, SHOW completed (`+0xa9 = 1`), and the
rendered frame equals the M16 frame byte for byte (initial `050d05ba…`, after DOWN `64ce00ff…`, 235 008 pixel writes
from `0x104837da..`). The acknowledgement M19 synthesised is now produced by original firmware code; the remaining
reconstruction is the DMA completion event itself. Task 58's last wait (flag 92) and the LCD frame interrupts
(vectors 24–29) are not needed for the menu path.
