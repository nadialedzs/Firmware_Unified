# Hanshow 437Q-N — baseline build of untouched `targets/telink-tlsr`

Result: **PASS (BUILD)**. Date: 2026-12-27. No firmware source, target configuration,
build script or flash map was changed. No physical tag or programmer operation was run.

Raw artifacts (logs, linker map, sealed images, SHA-256 list) are stored in the private lab
repository `nadialedzs/hanshow-437qn-lab` at `reports/baseline-build-2026-12-27/`
(commit `1c29077`), with a copy of the logs and map in
`docs/ports/hanshow-437qn-baseline/` on this branch.

## Baseline state

- Repository: `nadialedzs/Firmware_Unified`, branch `feature/hanshow-437qn`.
- Base commit: `11ba5ee5a56ea1fa88b410d681546a3da47cd1cd`.
- `git status`: clean before the build (fresh clone of the branch on Linux).
- Unchanged after the build: `git diff` empty; no files under `targets/`, `shared/` or
  `panels/` differ from `11ba5ee5`.

Confirmed untouched:

- `targets/telink-tlsr/CMakeLists.txt`: `OD_CAP_DRIVE_WRITE=0`, `OD_CAP_PARTIAL=0`.
- `targets/telink-tlsr/src/od_tlsr_layout.h`: `OD_TLSR_IMAGE_MAX=0x2D000`,
  `OD_TLSR_STAGE_BASE=0x40000`, `OD_TLSR_WR1_END=0x73000`; writes limited to
  `[0x00000, 0x2D000)` and `[0x40000, 0x73000)`; `0x78000` stays reserved as master pairing.

## Environment

| Item | Value |
|---|---|
| OS | Ubuntu 24.04.5 LTS on WSL2 (kernel 6.18.33.2-microsoft-standard-WSL2, x86_64) |
| Bash | GNU bash 5.2.21 |
| CMake | 3.28.3, generator `Unix Makefiles` |
| Make | GNU Make 4.3 |
| Python | 3.12.3 |
| TC32 | `tc32-elf-gcc (Telink TC32 version 2.0 build) 4.5.1.tc32-elf-1.5`, from `tc32_gcc_v2.0.tar.bz2`, SHA-256 `33b854be3e3db3dba4b4dacdda2cd4ea1c94dfd4d562864a095956de7991b430` |
| SDK | `telink-semi/tc_ble_single_sdk` tag `V3.4.3.0_Patch_0002` (commit `b91ac0f8365e8e5864bc50429d89073ec3485a15`), patches `patch_0001_20260509` and `patch_0002_20260630` applied by their `Patch_Guide.txt` |

After patches: `proj_lib/liblt_825x.a` SHA-256
`2c92a8ef8d754648ce8d1213a19e96ca688c2d633ddf69d9a73f65e52ca2dac3`,
`proj_lib/liblt_general_stack.a` SHA-256
`8b298c783fcd511325572b142ab9c49583718d9a41f940e784d2da326348bdf4`.

## Command

```bash
export TC32_DIR=/opt/tc32
export TELINK_SDK_DIR=/opt/telink_sdk/tc_ble_single_sdk
targets/telink-tlsr/build.sh
```

Exit code: `0`.

## Artifacts

| Artifact | Size (bytes) | SHA-256 |
|---|---:|---|
| `opendisplay_tlsr.bin` (sealed) | 180820 | `37a8b05c46d1f5ee4563ed3ff125d25dce6316daf107030698deabb4b09215cb` |
| `opendisplay_tlsr_probe.bin` (sealed) | 45156 | `99ebbb8586f7dc003ebab1ed88d57b2af778e9b23361e8af2718b6e4db1c30ac` |
| `opendisplay_tlsr.elf` | 381822 | `43603138426b5862efc32056a2ce5288efd992509ae1a856d598ed20f786068c` |
| `opendisplay_tlsr.elf.map` | 633867 | `78fe35994ce3d5a0beab9c0965f8a957ec95d2ca692f2c4879dc88453c902426` |

- `opendisplay_tlsr.bin`: 180820 bytes sealed, 1452 bytes below the 182272-byte limit.
- `opendisplay_tlsr_probe.bin`: 45156 bytes sealed, 139164 bytes below the limit.
- `tlsr_image.py check`: both images `ok`.
- `check_ram_install.py`: install routine RAM-resident in `[0x0, 0x2f20)`.
- `tc32-elf-size`: text 160584, data 20016, bss 768, dec 181368.

## Linker map summary (`opendisplay_tlsr.elf.map`)

| Section | Address | Size |
|---|---|---:|
| `.ram_code` | `0x1b0` | `0x2d70` (11632 B) |
| `.retention_data` | `0x842f20` | ends at `_retention_size_` = `0x7d30` (32048 B), limit `0x8000` (32768 B) |
| `.text` | `0x7e00` | `0x22480` (140416 B) |
| `.rodata` | `0x2a280` | `0x1fa8` (8104 B) |
| `.data` | `0x848700` | 0 B (load address `0x2c228`) |
| `.data_no_init` | `0x848700` | `0x300` (768 B) |
| `_ram_use_end_` | `0x848a00` | — |

Linker assertions passed: retention RAM size `< 0x8000`, RAM use end `<_ram_use_end_`
limit.

## Warnings and errors

- Build errors: none.
- Warnings: 11 lines, all in existing code, none fatal:
  - `shared/core/od_cfg_index.c`: `missing braces around initializer` at lines 373, 604,
    632, 716, 717.
  - `<stdin>`: `declaration does not declare anything` (preprocessor check in
    `tools/check_static_assert.sh`).

## Not run

- Host tests: NOT RUN (not required for this baseline task).
- Physical tag or programmer operations: NOT RUN (not authorized).
