# K5II — The input-event producer (M21 investigation, unknown U-12)

How button, dial, door and lens state reach the UI framework. Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED /
UNKNOWN**. Database: `function 0x104b7c8c`, `vtable 0x1078121c`, `strings SetCpuSwitch`.

## 1. The chain (STATIC unless marked)

```
sub-CPU (switches, dials, door, lens, strobe, AE/AF data)          -- CPUCOM serial link, not modelled --
  -> InformationData dispatcher 0x10495462 (table 0x1077bd84, ids 0x000a00xx)
  -> SetCpuSwitchInformationData 0x104955f4 (assert string 0x1077ded4): toggles a double-buffer index (+0x114),
     then calls the registered receiver object  obj+0xd4+idx*4  -> vtable slot (vt+0x40/+0x44), data in r5
  -> input object (class vtable 0x1078121c; ctor 0x104b7904 builds a KeyEvent 0x104b724c):
       slot 5  0x104b7a2a  and  slot 7  0x104b7c74  SET the object's flag (obj+0x20c)           <- producers
       slot 2  0x104b7616  reads the key table 0x1077bf18 (switch bits -> key record)
       slot 8  0x104b7c8c  = the INPUT TASK BODY (one of the 60 boot-created tasks, pri 11, attr 0xb0000)
  input task 0x104b7c8c(obj):  loop { w_wai_flg(obj+0x20c, ptn 3, OR, forever); clr;
                                      bit0 -> 0x104b7cee(obj) (build key record from switch state) ; 0x104b855e(obj, obj+0xa0)
                                      bit1 -> 0x104b863e(obj) }
  -> 0x104b855e(obj, record) delivers the record to the active session: ScreenSession slot 5 post_event 0x1060c06a
     (copies the 0x48-byte record into session+0x54 and sets session flag bit 4)                      (EXECUTED in M14/M21)
  -> session task 0x1060c14a wakes (bit 4 of its flag), DISPATCH(phase 2) -> screen handler (EXECUTED in M14/M15/M21)
```
The delivery function `0x104b855e` and `0x104b863e` were not executed in M21 (the input task never received a switch
event: no CPUCOM frames exist in the emulator) — the post_event target and the session wake-up are EXECUTED through the
host-posted record instead (the host plays the input task, labelled RECONSTRUCTED in the M21 run).

## 2. What M21 established by execution

* The input task object is among the 60 tasks created by the boot task (body `0x104b7c8c`, see `m21_summary.json`
  `activation.task_table`); started under the kernel it runs `Task::run`, acknowledges, and blocks in its own
  `twai_flg(obj+0x20c, 3)` — exactly the loop above. No fault, no hardware access before the wait.
* The session task consumes key records only through `post_event` + flag bit 4 (EXECUTED): the host-posted DOWN record
  woke the session task in the kernel run (producer recorded as host).

## 3. The remaining boundary

The CPUCOM receive path (serial frames from the sub-CPU → `0x10495462`) is hardware. A **virtual input event** would
enter at the dispatcher (`0x10495462(id, data)`) or at the switch receiver `0x104955f4` — the firmware code from there
to the screen handler is complete and executable. The stretch goal "virtual input event → original input task →
original event record → session task → screen handler → display task" needs: (1) the input task running under the
kernel (done), (2) a host-injected CPUCOM frame at `0x104955f4` (RECONSTRUCTED boundary), (3) the display chain (see
`K5II_DISPLAY_TASK_INVESTIGATION.md`). Not completed in M21: time went to the display chain; the entry points are now
documented and executable (backlog M22 #3).

## 4. Related

Key table `0x1077bf18` (byte index, mask) is read by `0x104b7280` (lookup), `0x104b7616`, `0x104b7b04/0x104b7b3e`
(input object) and `0x10495f60/0x10496364/0x10496382` (CPUCOM switch decoding). The record layout is the M14 one
(+4 level array, bit set = key up; +0x15 pressed-edge array).

## 5. M23 — a virtual CPUCOM frame runs the input task to the controller interface (EXECUTED)

The boundary of §3 was moved to the sub-CPU side. In `p3ntax_m21.py` (CPUCOM phase) a 16-byte switch image is handed
to the firmware's InformationData dispatcher `0x10495462(store, 18, frame)` — index 18 = id `0xa0015` "switch
information" in table `0x1077bd84`; the store object (class vtable `0x1077d674`) is found by scanning RAM, not
constructed. The firmware then did, with no host help:

1. `SetCpuSwitchInformationData 0x104955f4` stored the frame and called the listener `0x104b7a2a` (input object, class
   vtable `0x1078121c`), which set bit 0 of the input task's flag object (`obj+0x20c`).
2. The input task (`0x104b7c8c`, waiting `ptn 3`) woke, built its record in `0x104b7cee` from the 16-byte switch image
   and five GPIO switch bytes read through the hal `0x1067d1d0`, and delivered it with `0x104b855e`.
3. Delivery entered the **command layer** `0x105e562e → 0x105e5a64 → 0x105ebbdc`, which set flag 94 bit 5, signalled
   semaphore 52 and **waited on semaphore 50** for the controller task's answer.

That is 31 006 instructions of original code from the CPUCOM boundary to the controller interface. The answer does not
come because the controller has no power-on state (no transition has been posted; see `K5II_SCHEDULER_REPORT.md`
§10). `post_event` to the session is therefore still host-posted for the DOWN frame comparison. The input chain is
proven to the controller, not to the screen. Idle image: `0xff × 16`; DOWN: byte 3 with bit 1 cleared (bit set = key
up, as in the M14 record layout).
