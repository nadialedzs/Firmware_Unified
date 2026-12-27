# Hanshow 437Q-N — initial port audit

Status: documentation/bootstrap only. No firmware source has been changed. No physical device operation has been performed.

## Target and objective

Add support for Hanshow Nebular Pro 437Q-N (TLSR8258 / HS9118, 512 KiB flash, 480 × 176 BWRY panel) to the existing OpenDisplay TLSR825x target.

The project has two distinct deliverables:
1. A panel configuration/drive implementation that can reliably refresh this exact glass.
2. A safe image/build/install path that preserves the device's factory identity, calibration, pairing and recovery data.

The earlier custom Hanshow BLE firmware and its successful four-colour test are useful reference material, but they are not an OpenDisplay port and do not prove this target works.

## Current repository findings

The fork has a provisional `targets/telink-tlsr` target. Its README says it builds and has run on OD05B911; it also documents an OD060F40 panel. It is not listed as a fully verified production target in `docs/HARDWARE_MATRIX.md`.

Relevant implementation facts from the current branch base:
- `targets/telink-tlsr/src/od_tlsr_display.c` drives panels through shared config drive packets, using bit-banged SPI, configured pins and a panel rail.
- Current target profile sets `OD_CAP_DRIVE_WRITE=0` and `OD_CAP_PARTIAL=0`.
- `targets/telink-tlsr/src/od_tlsr_layout.h` limits writes to `[0x00000, 0x2D000)` and `[0x40000, 0x73000)`.
- The same layout explicitly leaves `0x73000+` untouched and names `0x78000` as master-pairing data. The old Hanshow waveform candidate was historically associated with `0x78000`. These layouts must not be conflated: do not write the waveform at its legacy address.
- The Telink README says the sealed enabled image must fit in 182272 bytes.
- Build requires TC32 4.5.1 and Telink `tc_ble_single_sdk` tag `V3.4.3.0_Patch_0002`. `build.sh` uses Bash, CMake, Unix Makefiles and `nproc`; prepare/verify WSL2/Linux rather than assuming native PowerShell can build it.

## Hardware facts to verify against the newly uploaded archive

- MCU/flash identity: TLSR8258 / HS9118; nominal flash 512 KiB.
- Panel: 480 × 176, BWRY, 2 bpp packed; 21,120-byte frame.
- Wemos D1 mini V4.0 / CH340 via SWS is the programmer interface.
- Do not use RP2040 or ST-Link for this tag.
- The pin map previously recorded for a compatible-looking tag (RESET PD4, BUSY PA1, DC PB7, CS PD2, MOSI PB6, CLK PD7, rail PB5) is a candidate reference only until local board evidence confirms it.

## Waveform issue — blocking design question

The B5E3 candidate is 12 KiB, SHA-256 `35bc814db8347ef8e85305895e798e20566c7c9dfbf69249405563fd07e528d3`. It includes `S437` and `J663` markers, but J663 donor-panel compatibility has not been established.

The candidate's old location `0x78000` conflicts with the current OpenDisplay layout's explicit reservation of that address for master pairing. Do not copy it there. Audit whether the waveform can be embedded in the image (subject to image-size headroom), carried by a proper config/drive-data mechanism, or stored in another demonstrably safe region. Do not assume gaps in the flash map are unused.

## Work stages

### A. Source audit (first)
- Inspect the entire private ZIP extraction and generate a SHA-256 manifest.
- Compare local Hanshow sources against the previous BLE repository and current OpenDisplay TLSR target.
- Extract panel identification, waveform parsing, record sizes, temperature windows and command sequences.
- Map all flash consumers, including ROM/multiboot, legacy firmware, OpenDisplay updater, pairing, MAC and RF calibration.
- Determine whether the exact 437Q-N board and panel controller are identified by source evidence.

### B. Build baseline
- Verify WSL2/Linux, TC32 and Telink SDK versions.
- Build untouched `telink-tlsr` with the documented command.
- Save the complete log, image hash, map file, image size and host-test results.
- Do not connect this build to a physical install step.

### C. Port design
- Write a design note with panel config, drive packets/pass sequence, waveform storage, temperature handling, BUSY timing, rail control, RAM/flash budget and fallback behavior.
- Keep changes as small as possible and test parser/drive logic on host first.

### D. Implementation and review
- Implement on this branch only.
- Each checkpoint records commit SHA, changed files, commands, test output and unresolved risks.
- Open a Draft PR into this fork's `main` for review. Never push to upstream OpenDisplay.

### E. Hardware testing — separate approval required
No read/write/program/erase/OTA/flash command may be run against the physical label without the user's separate explicit approval, a double-read verified full backup and an accepted sector-by-sector write/restore plan.

## First checkpoint

Repository scaffolding is complete. Next action is to ingest the ZIP into the private lab, hash and inventory everything, then perform the source audit.