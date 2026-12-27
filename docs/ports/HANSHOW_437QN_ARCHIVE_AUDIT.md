# Hanshow 437Q-N — findings from the supplied source archive

Archive audited: Nowy folder(1).zip, 27 December 2026.

## Archive triage

- Original archive: 189,416,222 bytes compressed; 486,095,952 bytes expanded; 10,600 ZIP entries; CRC test passed.
- Curated import: 606 ZIP entries, including 603 retained source/reference/build/report files plus import notes, manifest, and extracted waveform; 14,785,335 bytes expanded; ZIP about 6.0 MiB; integrity test passed.
- Excluded generated Python virtual environments, PlatformIO cache/object files, duplicate TC32 distributions, CDP helpers and eight identical duplicate factory captures. Retained project sources, logs, useful build outputs/maps, SDK source references and key firmware images.

## Confirmed device and programmer

- Hanshow Nebular Pro 437Q-N, PCB HSEL4Q_04_37M_33, TLSR8258 / HS9118, 512 KiB flash.
- 480 × 176 BWRY panel, packed 2 bpp, 21,120-byte frame.
- Programmer path is Wemos D1 mini V4.0 / ESP8266 / CH340 over SWS. Do not substitute RP2040 or ST-Link.
- Board source and panel_probe agree on GPIO: RESET PD4, BUSY PA1, DC PB7, CS PD2, MOSI PB6, CLK PD7, panel rail PB5 active-low. These pin matches do not establish controller command/waveform compatibility.
- Factory record at 0x7E000 reports magic 6D A8, revision 02, model code 2B and geometry bytes B0 00 E0 01 B5 01 (176, 480, 437 little-endian).

## Current legacy BLE firmware state

- OEM dump HS9118_flash_1.bin SHA-256: 3059c5ce84c96511dfc8e15acccbf35f3283d06af2d4c042e058eaebcbee7c0f.
- Last reported image hanshow_ble_adv10s_full_512k.bin SHA-256: a67a0031c99d61f9ef431cb90ea417854664675edb848b386d404b9e4576bf05.
- Install report records verified=true and readback_sha256 equal to the image SHA; it also records restored flash protection 0x382C and reset verified.
- Source uses ATT MTU 247 and BLE advertising interval 16384 × 0.625 ms = 10.24 seconds.
- Legacy physical tests report four image variants with CRC OK and SHOWN 4/4. These facts apply to the existing BLE firmware, not OpenDisplay.

## Waveform and panel driver

- Extracted waveform B5E3 from the final image at [0x78000, 0x7B000): 12,288 bytes, SHA-256 35bc814db8347ef8e85305895e798e20566c7c9dfbf69249405563fd07e528d3.
- The same byte block is present in the 64 KiB donor fragment at its local offset 0x8000.
- ram/panel_probe.c interprets a 392-byte waveform header, 20 temperature descriptors (20 bytes each from offset 0x5C), and 552-byte records. The record selection is temperature-dependent, the driver supports a 15–30°C window, and a full refresh uses two phases with phase-specific image mapping.
- This is more detailed and more useful than assuming a single 535-byte LUT. The existing OpenDisplay panel schema has three-pass examples, but their 535-byte LUT layout is not this B5E3 format.

## Important inconsistencies and blocking constraints

1. src/sws.cpp testPanel(drawWhite=true) validates header/CRC AD 06 / 0x06AD, while ram/panel_probe.c, the final image and donor block use E3 B5 / 0xB5E3. Treat this Wemos diagnostic path as stale/unsafe until explained; do not run it on the device.
2. The legacy waveform is located at 0x78000, but the current OpenDisplay TLSR layout explicitly reserves 0x78000 as master-pairing data and prohibits writes above 0x73000. Never write the legacy waveform at its old address in the OpenDisplay port.
3. The provisional OpenDisplay TLSR target has OD_CAP_DRIVE_WRITE=0 and OD_CAP_PARTIAL=0. Shared code has a multi-pass path through CMD_DRIVE_WRITE_START (0x0085), but the target must be deliberately enabled/extended and tested. Normal full upload expects a single-pass mode.
4. Exact panel controller IC identity and donor J663 waveform compatibility are not proven by these files. ZBee437.bin has unknown provenance. The ATC Stellar-MN@ E31H reference is another display (250 × 122), not the target panel.

## Recommended next steps

- Work from panel_probe.c and the B5E3 binary format as the authoritative known-working reference.
- Trace the OpenDisplay multi-pass drive path and determine how two phase frames are sent/mapped by host and target.
- Design safe waveform transport/storage without using reserved 0x78000 master-pairing data; account for the 180 KiB image cap, config limits and RAM budget.
- Add host tests for waveform parsing, descriptor selection, phase pixel transforms and malformed inputs before changing hardware-facing code.
- Build the untouched TLSR target first using the documented TC32 and Telink SDK environment. The build script is Bash/CMake/Unix-Makefiles based, so use a verified WSL/Linux setup.

## Safety/status

No physical device commands were run during this archive audit. No firmware source files were changed in this PR. No erase, program, OTA or flash was performed. Any future physical write requires separate explicit user approval, a double-read verified full backup and a reviewed sector-level write/restore plan.

Private source archive, manifest, binary hashes and detailed project notes are in nadialedzs/hanshow-437qn-lab.