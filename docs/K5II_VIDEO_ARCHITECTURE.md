# K5II — Video subsystem architecture (M20)

Long-term P3NTAX research priority. Nothing here is a modification; it is a dependency map. Labels **EXECUTED / STATIC /
RECONSTRUCTED / INFERRED / UNKNOWN**. Database: `subsystem video`, findings VID-001/VID-002, `strings MOVIE`,
`callers 0x104f786e`.

## 1. Verified anchors (STATIC/HIGH; M3 + master §7–§8, re-read against the ROM in M20)

| element | address | note |
|---|---|---|
| **video-ISO gate** | `0x104f786e` | `obj = 0x1048a186(); obj = *(obj+4); r4 = 0x1048b8b0(obj, 3)` — entry 3 of a per-mode table at obj+0x14 (index clamped to 0x58), then `0x104841e4(r4)`, `0x10483eea()`. A *runtime state query*, not a constant: **91 distinct static callers** across capture, movie and UI code (`callers 0x104f786e`; M20 reported 140 before the M21 de-duplication of call edges). M3's reading (gates the gain override in movie) stands; the runtime value is UNKNOWN (U-07). |
| gain override + clamp | `0x10679d50`, `0x1067ba84`; clamp `r10<<13` at `0x10679d52`, computed gain clamp `0x10679d04` | the ceiling is mode-dependent; lifting the software gate does **not** create sensor modes the hardware lacks |
| movie controller dispatcher | `0x104208b2` (`MOVIE START` / `STOP` / `FORCE MOVIE END`, `AE LOCK` logging; controller ≈ `0x10420800+`) | recording-state transitions |
| AVI/RIFF muxer | header builder `0x106253de`, template `0x107a1d30` (`RIFF…AVI…vids mjpg MJPG…auds…idx1`) | Motion-JPEG in AVI, with audio stream |
| resolution LUT | `0x104ffae0` (size code → W×H: 3584×2016, 3072×1728, 2560×1440, 2048×1152 …) | resolution selection |
| MJPEG quality | base quant `0x1078da20`, scaler `0x10521326` (`scaled = base×scale/100` → `0x1078da60`, scale = movie-config +0x20) | encoding quality |
| frame interval | `0x10553fda` (20 000 µs LV preview; `[Vsync time us]` `0x107ba860` derived) | no settable fps parameter found |
| drivers (by class tag) | `CVideoDmaDriver`, `MovieDigitalFilterParamServer` strings | recording buffers via DMA (INFERRED) |
| telemetry | `C:\LvGn####.txt` per-frame gain | observation channel on the card |

## 2. Dependency map

```
movie mode entry (UI, consumer screens — UNKNOWN entry point U-03)
   └─ movie controller 0x104208b2 ── state transitions (START/STOP/FORCE END) ── AE LOCK
        ├─ exposure: gain-calc 0x106792b2 ← gate 0x104f786e (+ SYSPARAM present-check 0x104a5a76) ← clamp r10<<13
        │     └─ sensor register commands 0x104965b2 / 0x10493972 (hardware write)
        ├─ sensor readout / frame rate: LV interval 0x10553fda; resolution LUT 0x104ffae0
        ├─ encoder: MJPEG quant 0x1078da20 × scaler 0x10521326 (DSP does the compression — INFERRED)
        ├─ audio capture: 'auds' stream in the AVI template (driver UNKNOWN)
        ├─ buffers: CVideoDmaDriver (DMA; pools 1/3 — INFERRED)
        ├─ file writing: AVI builder 0x106253de → storage stack (EXECUTED up to the FAT library; write callback never run)
        └─ termination: FORCE MOVIE END (thermal/time limits: getter 0x1048b6f0 / caller 0x105eb382 skip a temperature
           block when a flag is set — master §15; not verified dynamically)
```

## 3. What is EXECUTED so far

Nothing of the movie pipeline has executed in fr_emu. The storage stack it writes through is EXECUTED (reads), the display
planes it would preview into are EXECUTED (image plane YCbCr 4:2:0, double-buffered), and the boot trace creates the tasks
and services the movie controller will look up (ids unknown by role).

## 4. Most promising entry points for future work (ranked)

1. **Task identification**: among the 60 boot-created tasks, find the movie/capture task by its object vtable and the
   strings its slot functions reference (`MOVIE START`); run it under a two-task scheduler (backlog #1).
2. **Mode-config object**: `[modeconfig+0x18]` (native video-ISO ceiling) — locate the config object via the state query
   `0x1048a186` executed on the boot-built object graph (U-07).
3. **Encoder boundary**: confirm whether MJPEG compression is DSP-side by tracing the quant table's consumers.
4. **Audio**: locate the `auds` producer.

## 5. Risk statement

Do not infer that a changed limit yields a working mode: the gate feeds a clamp tied to the sensor mode table, and the
DSP/sensor side is outside the FR firmware. M20 implements no video modification.
