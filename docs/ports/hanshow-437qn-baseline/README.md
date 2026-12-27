# Hanshow 437Q-N — baseline build of untouched `targets/telink-tlsr`

Date: 2026-12-27. Branch: `feature/hanshow-437qn`. Commit built: `11ba5ee5a56ea1fa88b410d681546a3da47cd1cd`.
No firmware source was changed for this build. No operation was performed on a physical tag.

## Environment

| Item | Value |
|---|---|
| OS | Ubuntu 24.04.5 LTS on WSL2 (Linux 6.18.33.2-microsoft-standard-WSL2 x86_64) |
| Shell | GNU bash 5.2.21 |
| CMake | 3.28.3, generator Unix Makefiles |
| Make | GNU Make 4.3 |
| Python | 3.12.3 |
| TC32 | tc32-elf-gcc (Telink TC32 version 2.0 build) 4.5.1.tc32-elf-1.5, from `tc32_gcc_v2.0.tar.bz2`, SHA-256 `33b854be3e3db3dba4b4dacdda2cd4ea1c94dfd4d562864a095956de7991b430` |
| Telink SDK | `telink-semi/tc_ble_single_sdk` tag `V3.4.3.0_Patch_0002` (commit `b91ac0f8365e8e5864bc50429d89073ec3485a15`), patches `patch_0001_20260509` and `patch_0002_20260630` applied by their `Patch_Guide.txt` |

`liblt_825x.a` SHA-256 after patches: `2c92a8ef8d754648ce8d1213a19e96ca688c2d633ddf69d9a73f65e52ca2dac3`.
`liblt_general_stack.a` SHA-256 after patches: `8b298c783fcd511325572b142ab9c49583718d9a41f940e784d2da326348bdf4`.

## Commands

```bash
export TC32_DIR=/opt/tc32
export TELINK_SDK_DIR=/opt/telink_sdk/tc_ble_single_sdk
targets/telink-tlsr/build.sh
```

## Result: PASS (BUILD)

| Artifact | Size (bytes) | SHA-256 |
|---|---:|---|
| `opendisplay_tlsr.bin` (sealed) | 180820 | `37a8b05c46d1f5ee4563ed3ff125d25dce6316daf107030698deabb4b09215cb` |
| `opendisplay_tlsr_probe.bin` (sealed) | 45156 | `99ebbb8586f7dc003ebab1ed88d57b2af778e9b23361e8af2718b6e4db1c30ac` |
| `opendisplay_tlsr.elf` | 381822 | `43603138426b5862efc32056a2ce5288efd992509ae1a856d598ed20f786068c` |
| `opendisplay_tlsr.elf.map` | 633867 | `78fe35994ce3d5a0beab9c0965f8a957ec95d2ca692f2c4879dc88453c902426` |

- `opendisplay_tlsr.bin`: 180820 bytes sealed, 1452 bytes below the 182272-byte cap.
- `opendisplay_tlsr_probe.bin`: 45156 bytes sealed, 139164 bytes below the cap.
- `tlsr_image.py check`: both images `ok`.
- `check_ram_install.py`: install routine RAM-resident, range `[0x0, 0x2f20)`.
- Size: `opendisplay_tlsr.elf` text 160584, data 20016, bss 768, dec 181368.

Warnings (11 lines, all from existing code, none fatal): missing-braces initializer warnings in `shared/core/od_cfg_index.c` (lines 373, 604, 632, 716, 717) and one `declaration does not declare anything` emitted by the preprocessor check.

## Files

- `baseline_env.log` — tool versions and repository state.
- `baseline_build.log` — full build output (188 lines).
- `baseline_artifacts.log` — sizes and hashes of the build outputs.
- `opendisplay_tlsr.elf.map` — linker map.

## Not run

- No host tests were run (not required for the baseline build task).
- No physical tag operation; none was attempted.
