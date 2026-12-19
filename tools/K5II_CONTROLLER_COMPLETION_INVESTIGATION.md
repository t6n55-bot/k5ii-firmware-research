
## 14. M28 — the two runs: markers set (`_m28m`) and markers + device event (`_m28g`) (EXECUTED)

Host steps (both RECONSTRUCTED, both switchable by environment variable, `p3ntax_m28.py`):

* `P3NTAX_MARKERS=1` — at the controller's startup classification (`0x105e81b4`, first hit) the three marker words of the
  settings object `0xc0405fe0` (`+0x1c/+0x20/+0x24`, before: `0xffffffff` ×3) and of its backing copy `0xc005a790`
  (`+8/+0xc/+0x10`) are written with `0xa55a5aa5` — "camera already set up".
* `P3NTAX_DEVICE_GO=1` — at the display device task's first-start wait (`0x105340ca`, flag object `0xc0452950` = flag 61,
  pattern 4) the host sets that bit once.

**Run `_m28m` (markers only, 668 s).**  `0x105eb54a` reads the markers valid; the classification predicate `0x105e8cce`
is now true and the result-1 handler `0x105e8bb4` runs (cause 0, `info+0x50` 0, keys idle); `0x105eb484(holder)` returns
nonzero (settings id `0x191` / store byte `0x10496462(.., 0x30)`), so the mode code is **2** and the controller's first
transition is **`[1, 0x30001]`** (task 61 at t 44175159, consumed by the dispatcher task 59 at 44347936).  The display
manager's mapping gives state `0x30001` → screen **0x12** (`0x102aa0b2`: `cmp 0x1071a8f0`), the same screen the
initial-setup state falls through to once all three markers are set — the normal shooting screen (INFERRED).  The stop
handshake is unchanged: `0x2000` re-posted 5645 times, device task 45 still at its bit-2 wait, no UI task.

**Run `_m28g` (markers + device event, 470 s).**  With the bit set at t 70841755 the device task enters its event loop
`0x10534130` (6 iterations: self-posted bit 1 and bit 22 requests from the manager); at t 75833985 the display manager
posts the stop (`0x105331fa`, flag 61 bit 0) **once** (re-post `0x102b050e` hit once instead of thousands of times); the
device handles it (`+0x418 |= 1`, `0x10536fce`, `0x105597b4(*(dev+0x34))`, `+0x405/+0x418/+0x2518/+0x404 := 0` at
`0x10534358`) and notifies its owner with request **`0x01110002`** (`vt+0x3c` of the manager → handler `0x102b0d80`); on
the next `0x2000` pass `dev+0x404 == 0`, the handler takes the exit path `0x102b053e` → `0x102b0580` and the loop function
**returns** — the display manager then acknowledges on flag 89 (`clr 0xc`, `set 0x10`) and waits flag 89 bit 1 for its
next command; the dispatcher task 59 leaves its flag-89 wait, posts mailbox 3 (task 5) and mailbox 6 (the CPUCOM worker
task 10) and keeps running.  The flag-61 sets in this run: the manager's bits 22 and 0, the device's own bits 1 and 2
(request/notify), and the one host set.

**What follows (the new boundary).**  After the handshake the transition proceeds into a sub-CPU exchange: the console
prints, repeatedly, `CPUCOM ERROR Out = Code:00000007, Cmd:02, Size:14 / In = Cmd:02, Size:1 / Current Protocol = 1`,
and task 10 re-posts transition records (`0x105e5f1c`, zeros) in a retry loop; the UI task 73 is not created and the go
command `0x101f41ce` is not reached.  Code 7 is the frame checker's mismatch result (`0x104911d8/0x10491244`,
`K5II_CPUCOM_LINK_INVESTIGATION.md`): command `0x02` is now sent with a 14-byte payload and the link model's 1-byte
acknowledgement does not satisfy it.  So the chain "markers → mode `0x30001` → display handshake → dispatcher" is
EXECUTED end to end with two RECONSTRUCTED memory/event steps, and the firmware's own screen for the mode is now gated by
the sub-CPU reply to command `0x02` (M29 #1).  The captured frame of the runs (`m26_frame_m28g.png`) is still the M26
experiment's Development Menu, i.e. the mode screen was not drawn.

**Screen requests seen.**  `0x102b1e3a` (pending open: id → `this+0x3ac`, consumed by the event loop at `0x102b01d0`
through the factory `0x102b1c96`) was called with ids 0x1a (t 69732705, after the mapping `0x102a9efc` was invoked with
state 0) and 0xab (t 70909273) — the manager's mode-0/splash screens; the `0x30001` screen 0x12 was not requested yet.
