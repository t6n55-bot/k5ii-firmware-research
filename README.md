# Pentax K-5 II firmware research

An offline study of the Pentax K-5 II main firmware (version 1.04). It includes a Python emulator that boots the original firmware, draws its screens, walks its menus and plays back photographs, all without a camera attached.

The aim is to give Pentax DSLRs the groundwork that CHDK and Magic Lantern gave other brands: a mapped firmware, an emulator that runs the original code, and documented configuration channels that can be undone.

<p>
<img src="images/K5II_M35_version_screen_ui_session.png" width="32%" alt="version screen rendered by the emulator">
<img src="images/K5II_M39_status_screen_presented_109_shots.png" width="32%" alt="status screen rendered by the emulator">
<img src="images/K5II_M37_menu_rec_page1_text.png" width="32%" alt="Rec menu rendered by the emulator">
</p>

*Screens drawn by the camera's own firmware running in the emulator.*

## Start here

- **[`KNOWLEDGE_BASE.md`](KNOWLEDGE_BASE.md)**: the summary. It covers the hardware, the tool chain, the firmware map, the link to the sub-CPU, the image and display units, the channels that can be undone, the open questions and related work.
- [`docs/K5II_ROADMAP.md`](docs/K5II_ROADMAP.md): the direction of the work and a dated entry for every milestone (M1–M69).
- [`docs/K5II_MOD_GUIDE.md`](docs/K5II_MOD_GUIDE.md): development mode, the manual video-exposure mod confirmed on a camera, disabled features, and the 60-parameter SYSPARAM catalogue.

## Key results

- **Manual video exposure on the K-5 II.** The camera never shipped this feature. It is reached through the camera's own text configuration file on the SD card, which is read into RAM, so the flash is never written (see `KNOWLEDGE_BASE.md` §8).
- **A working emulator.** It consists of a Fujitsu FR interpreter, a µITRON kernel model and models of nine image and display units. The firmware's own boot, its 60 tasks, the menus, key and dial input, and JPEG playback all run.
- **Custom Image colour tables found (K-5 IIs 1.07).** The preset colour matrices and tone curves are plain tables in the main ROM, reached through pointers in RAM. This corrects our earlier view that they sit in the DSP. The 22 tone curves and six matrices are byte-identical to the Pentax KP's. Custom looks are possible in principle, but there is no known way to load them without flashing. See [`docs/K5IIS_107_CUSTOM_IMAGE_COLOUR_TABLES.md`](docs/K5IIS_107_CUSTOM_IMAGE_COLOUR_TABLES.md).
- **Hardware identity.** The main processor is a Fujitsu Milbeaut chip with an FR control core. The most likely generation is M-5, the same "PRIME II" family as the K-7. The exact part number is unknown. It is *not* the ARM-based MB91696AM; see [`interfaces/findings/soc_identity_findings.md`](interfaces/findings/soc_identity_findings.md). The second processor is a Fujitsu MB95F698K (an 8-bit F2MC-8FX MCU) that talks to the main CPU over a framed serial link.
- **External interfaces.** USB, debug UART (output only), grip, hot shoe, PC sync and lens mount are each mapped, with evidence labels.

## Layout

| folder | content |
| --- | --- |
| `KNOWLEDGE_BASE.md` | the consolidated summary |
| `docs/` | milestone reports M21–M69 and their backlogs, architecture documents, master reference, mod guide, feasibility studies, related-work notes |
| `tools/` | Python sources: FR interpreter `fr_emu.py`, kernel model `p3ntax_rtos.py`, hardware models, milestone pipelines, atlas builder, codecs, tests; atlas CSV/JSON exports and small execution traces |
| `interfaces/` | the external-interface study: synthesis, per-interface findings, evidence excerpts |
| `pcb-atlas/` | mainboard photo atlas: test-pad candidates and per-source notes with links (photos not included) |
| `images/` | a few emulator screenshots |

Evidence labels are used throughout. **EXECUTED** means it ran in the emulator; **STATIC** means it was read from the bytes; **RECONSTRUCTED**, **INFERRED** and **UNKNOWN** mean what they say. *Confirmed* is reserved for results seen on a real camera.

## What is not in this repository

- **No firmware.** The update file and the decoded ROM are Ricoh Imaging's copyright. Download the official 1.04 update yourself and decode it with `tools/k5ii_fw.py`. Then place the decoded image at `tools/k5ii.rom` and check its SHA-256 against `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. The recipe is in `docs/K5II_MASTER_REFERENCE.md` §1.
- **No material extracted from the firmware**, such as the full string dump, the icon and font sheets, or most rendered screens. The tools regenerate them from your own ROM. The reports still name the PNGs they produced; only the few in `images/` are included.
- **No third-party photographs.** The PCB notes link every source instead.
- The rebuildable atlas database (`python3 tools/build_p3ntax_atlas.py`, about 2.5 minutes with the ROM present) and the multi-gigabyte run traces.
- A K-5 IIs 1.07 hand-off from another researcher. It is not ours to publish; our verified reply is in `docs/K5II_REPLY_TO_K5IIS_107.md`.

## Running the tests

They need Python 3, Pillow and the ROM:

```
cd tools
python3 fr_emu_tests.py
python3 p3ntax_rtos_tests.py
```

## Boundary and disclaimer

All of this work is offline. The original firmware ran only in private emulated memory: nothing was written to a camera, nothing was flashed, no firmware was modified and no destructive service command was used. The confirmed video mod uses the camera's own configuration file, read into RAM.

If you try anything on a real camera, you do so at your own risk. Service and debug paths exist in this firmware that can write to flash and could brick a body. The documents mark them.

This project is not affiliated with, authorised by or endorsed by Ricoh Imaging, Pentax or Fujitsu/Socionext. Product names are trademarks of their owners and are used here only to identify the hardware studied.

## Credits and related work

This work builds on what others found and published first. Thank you to:

- **Solunax** on [pentaxians.de](https://www.pentaxians.de/) for the forum post "DEBUG MENU für Pentax K5, K5II, K5IIs erstellen (und ältere)" (24 Sep 2023, section *Tipps und Tricks*). It describes the `DEVELOP.MOD` file and the `00077680.536` service script that opened development mode, which was this project's way in.
- **xxxizum1kxxx** for [rev_k52s](https://github.com/xxxizum1kxxx/rev_k52s), a static study of the K-5 IIs firmware 1.07 (factory script, debug menu, sub-CPU firmware). Our assessment is in `docs/K5II_RELATED_WORK_rev_k52s.md`. That repository has no license, so nothing from it is copied here; we only cite it.
- **A fellow K-5 IIs 1.07 researcher**, who sent us a hand-off of their findings in November 2026. It covered the boot block's SD recovery loader and the Display Color theme tables, plus a correction of our timer reading. Their hand-off is not published here, and they will be credited by name if they wish. Our verified reply is in `docs/K5II_REPLY_TO_K5IIS_107.md`.
- **Andrew Thompson (Penth4x)** for the K10D work: [k10d-firmware-c](https://github.com/Penth4x/k10d-firmware-c) and the FR QEMU fork [Penth4x/qemu](https://github.com/Penth4x/qemu) (branch `frn-publish`). They confirmed the shared Milbeaut memory map, kernel and image units. See `docs/K5II_RELATED_WORK_K10D_REPOS.md`.
- **The Nikon Hacker project** ([nikon-firmware-tools](https://github.com/simeonpilgrim/nikon-firmware-tools)) for its Expeed/Milbeaut emulator, an independent reading of the same resize and image units.
- **[pentax-hack.info](http://www.pentax-hack.info/)** for the Pentax processor-generation table (K10D = Milbeaut M-4, K-7 = M-5) and the long history of Pentax firmware research.
- **Sven Peter and bootcoder** for [ptxfwtool](https://github.com/svenpeter42/pfwtool) (`ptxfwtool.c`, GPL-2.0), the Pentax firmware-container tool. `tools/k5ii_fw.py` is a Python port of its key schedule and XOR transform and is therefore GPL-2.0 too. Thanks also to MooseV2 and Tao Wang (twang2218) for the related pfwtool work.
- **RiceHigh** ([ricehigh.blogspot.com](http://ricehigh.blogspot.com/)) for the K-5 teardown and Milbeaut write-ups.
- **[PHDK](https://github.com/i-am-shodan/PHDK)** (K-30) and **[pkTriggerCord](https://github.com/asalamon74/pktriggercord)** for prior art on Pentax code execution and USB control.
- **Everyone whose teardown, repair or IR-conversion photos** made the PCB atlas possible. Each image record in `pcb-atlas/notes/` names and links its source, among them stellacasse (宇宙船の窓), DIGI SERVICE, photogem on PentaxForums and RiceHigh.

If we have missed or misattributed your work, please open an issue.

## License

- Documentation (everything except `tools/`): [CC BY 4.0](LICENSE-docs). Credit: ptxhx.
- Code in `tools/`: [MIT](LICENSE), except `tools/k5ii_fw.py`, which is [GPL-2.0](LICENSES/GPL-2.0.txt) because it is derived from ptxfwtool.

Corrections and findings from other bodies (K-7, K-5, K-5 IIs, K-r, K-x, 645D) are welcome as issues or pull requests.

Created and maintained with the help of agentic ai coding tools.
