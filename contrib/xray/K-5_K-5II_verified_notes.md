# K-5 and K-5 II / IIs: notes checked against the firmware files

These notes compare the `K-5.jpg` and `K5ii and iis.jpg` diagrams with the official update files (K-5 1.16, K-5 II 1.07, K-5 IIs 1.07, downloaded from Ricoh Imaging and decoded offline). No camera was modified.

Labels: **FILE** = read from the update files named above. **EMULATED** = the K-5 II 1.04 firmware ran this way in an emulator. **BOARD** = read from teardown photos. **INFERRED** = best reading, could be wrong.

## Suggested corrections

| Diagram says | What we find | Basis |
|---|---|---|
| Firmware file is `fwdc205b.bin` (both diagrams) | K-5: `fwdc209b.bin`; K-5 II: `fwdc216b.bin`; K-5 IIs: `fwdc218b.bin` | FILE |
| One K-5 II / IIs firmware, model `DSC_K-5_II` | Two separate files. The IIs has its own model string, `DSC_K-5_II_s`, and model id | FILE |
| 512-byte plain header, obfuscated payload from `0x200` | The plain header is 256 bytes; obfuscation starts at `0x100` | FILE |
| One payload with one main CPU | The file holds a main image and a second, complete FR image for a sub-CPU. The K-5 II / IIs files add a third, ARM Cortex-M image | FILE |
| SR servo is part of the main RTOS code (~6.5 MB) | On the K-5 II / IIs the Cortex-M image is the shake-reduction controller's firmware. The K-5 1.16 file has no such image, so this says nothing about the K-5 | FILE (image), INFERRED (role) |
| 256 MB RAM in total, split into fixed partitions | The firmware's own pool table gives the main heap alone 502.5 MiB. The partition sizes in the diagram do not appear in it | FILE (table), INFERRED (that all of it is backed by RAM) |
| DDR2 SDRAM | The K-5 II board carries two SK hynix `H5TQ4G83AFR` DDR3 chips (4 Gbit each) and two CHIPSIP memory modules. Which processor uses which is not established | BOARD |

16 MB of NOR flash fits: the board has two ST `M29W640GB` chips of 64 Mbit each (BOARD). An FR main CPU running a uITRON kernel fits too (EMULATED). "Milbeaut M-5" is also our best guess, but the exact part is unknown because the package lid is marked only "PENTAX" (INFERRED).

We found nothing in the files that confirms or rules out the FR-V DSP cores, or the burst-buffer and Live View buffer sizes. If you have a source for these, we would like to know it.

## Update-file layout

| File offset | Content |
|---|---|
| `0x000000–0x000100` | Plain header: model id at `0x14`, version at `0x1c`, copyright at `0x24` |
| `0x000100–0xa00000` | Main CPU image, runs at `0x10000000` + file offset. Decoded, the 32-bit big-endian words of `0x0–0xa00000` sum to zero |
| `0xa00000–0xa00100` | Plain header of the second image |
| `0xa00100–0xa80000` | Sub-CPU image, linked at `0x80000` |
| `0xa80000–0xac0000` | K-5 II / IIs only: Cortex-M image, obfuscated separately |

| | K-5 1.16 | K-5 II 1.07 | K-5 IIs 1.07 |
|---|---|---|---|
| File | `fwdc209b.bin` | `fwdc216b.bin` | `fwdc218b.bin` |
| Size | 11,010,048 bytes | 11,272,192 bytes | 11,272,192 bytes |
| Model id | `0x00012e76` | `0x00012f70` | `0x00012f71` |
| Main reset vector | `0x100f04ae` | `0x100f04ae` | `0x100f04ae` |
| Sub-CPU reset vector | `0x0008b100` | `0x0008b55c` | `0x0008b55c` |
| Cortex-M stack / reset | none | `0x200037b8` / `0x231` | `0x200037b8` / `0x231` |
| Pool table address | `0x106ebd54` | `0x106f1d8c` | `0x106f1d90` |

SHA-256 of the update files:

```
ac347bdcc9f80cce63fe13f7546223616f29812eafec8aaf95ce14da12b7bfd6  fwdc209b.bin
661f84e0b5de45c082f8b0cbb11124509f6690777fe79747bc03fb71bd4c2d04  fwdc216b.bin
36b626a9ecd02e22161a1f3ef4e764f7641c2565bb82c866977aeb9eaad5ac97  fwdc218b.bin
```

## Runtime memory (main CPU)

The RTOS pool table is identical in all three files:

| Pool | Address range | Size | Use on the K-5 II |
|---|---|---|---|
| 0 | `0xe0000000–0xffffffff` | 512 MiB | unknown |
| 1 | `0xc0980000–0xdfffffff` | 502.5 MiB | main heap, including display buffers |
| 2 | `0xc0900000–0xc097ffff` | 512 KiB | unknown |
| 3 | `0x80700000–0x808fffff` | 2 MiB | unknown |
| 4 | `0x80300000–0x806fffff` | 4 MiB | small C++ objects |
| 5 | `0x80200000–0x802fffff` | 1 MiB | task stacks |
| 6 | `0x6a015800–0x6a016fff` | 6 KiB | on-chip RAM |
| 7 | `0x6a017000–0x6a02ffff` | 100 KiB | on-chip RAM |

Ranges and sizes are FILE; the uses are EMULATED on 1.04. Pools 3 to 5 sit in the uncached view (`0x80000000`) of the memory at `0xc0000000`, so the sizes must not simply be added up.

## Reproduce

[`tools/xray_check.py`](https://github.com/t6n55-bot/k5ii-firmware-research/blob/15fc6fdbcda4544498ec5e036777764603487734/tools/xray_check.py) in [k5ii-firmware-research](https://github.com/t6n55-bot/k5ii-firmware-research), run as `python3 -I tools/xray_check.py <update files>`, prints every FILE value above. The wider findings are in that repository's `KNOWLEDGE_BASE.md`, and the board photo sources are in `pcb-atlas/`. No firmware is included in either place.
