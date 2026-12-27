# Hanshow Nebular Pro 437Q-N — handoff (OpenDisplay on Telink TLSR8258)

Living handoff. Update after every important stage and before stopping. Last update: 2026-12-27.
No physical tag, programmer, erase, write, OTA or flash operation was run for this work.

## NEXT AGENT — START HERE

1. **Current code commit:** `13413532579800429470ac1cdfe99b24a74b3ca5`
   (`feat(telink): enable B5E3 drive config generator and 0x0085 path`), branch
   `feature/hanshow-437qn` in `nadialedzs/Firmware_Unified` (fork of OpenDisplay).
   This handoff file is added by the docs commit right after that commit; use
   `git log -1 -- docs/ports/HANSHOW_437QN_HANDOFF.md` for its exact SHA. Check
   `git status` first; do not push to `OpenDisplay/Firmware_Unified`.
2. **Environment (WSL Ubuntu 24.04):**
   ```bash
   sudo apt-get update && sudo apt-get install -y libssl-dev
   export TC32_DIR=/opt/tc32
   export TELINK_SDK_DIR=/opt/telink_sdk/tc_ble_single_sdk
   ```
   If the checkout came from Windows with CRLF line endings in scripts, run the build from a
   LF copy (see "Recreating the environment").
3. **Run tests now:**
   ```bash
   cd Firmware_Unified
   python3 -m unittest tests/host/test_hanshow_b5e3.py -v
   cmake -S tests/host -B ~/fu-build -DCMAKE_BUILD_TYPE=Debug
   cmake --build ~/fu-build -j"$(nproc)" --target od_hanshow_437qn_test od_drive_pin_check_test od_epd_lut_test
   ctest --test-dir ~/fu-build -R '^(drive_pin_check|epd_lut|hanshow_437qn)$' --output-on-failure
   ```
4. **Build firmware:**
   ```bash
   TC32_DIR=/opt/tc32 TELINK_SDK_DIR=/opt/telink_sdk/tc_ble_single_sdk \
     bash targets/telink-tlsr/build.sh
   ```
   Last result: **PASS**, `opendisplay_tlsr.bin` = 182116 B, only **156 B** below the
   182272-byte claim cap. Read "Known problems" before adding code.
5. **Most important unresolved problem:** temperature is read fresh only at START (one mode
   check). The reference `panel_probe.c` reads the sensor and selects the B5E3 record **for
   each phase**, after each reset. OpenDisplay currently uses one mode/table pair for both
   passes and does not re-check the sensor before pass 1. Implement and test per-phase
   temperature handling (re-read between passes, select the correct phase table for the new
   band, or refuse safely before pass 1 if that cannot be done without protocol/config
   changes). Start in `shared/core/od_epd_cfg.c` (`od_epd_cfg_begin_drive_pass`,
   `od_epd_cfg_begin_pass`), `shared/core/od_epd.c` (`prepare_pass`), and
   `targets/telink-tlsr/src/od_tlsr_display.c` (`bus_reset`, `panel_read_temperature`,
   `od_drive_app_temp_c`). See also `docs/ports/HANSHOW_437QN_MULTIPASS_DESIGN.md`.
   Do not trust the current implementation on glass until this and the hardware checks below
   are resolved.
6. **Next command after reading:** run step 3 above and inspect `git show --stat 1341353`.
   Do not ask the user for earlier history.

---

## 1. Goal and final state

Port the Hanshow Nebular Pro 437Q-N (TLSR8258 / HS9118, 480 × 176 BWRY glass, 21120-byte
frame, two-phase B5E3 waveform) to the OpenDisplay Telink target using the standard
config-driven path:

- B5E3 waveform records carried as 0xAF LUT slots (not embedded in the image, not at
  `0x78000`), with 0xAE mode sequences and 0x0085 `CMD_DRIVE_WRITE_START` two-pass transfers.
- Correct temperature-band selection per phase, phase pixel mapping on the host, phase-specific
  `0x50` value, and the reference init/refresh sequence.
- Host tests and TC32 build artifacts, with a safe deployment procedure.
- Final state still requires physical verification on a real tag and explicit user approval
  for any hardware operation. Physical behavior is **not** confirmed yet.

## 2. Repositories, branches, SHAs

| Item | Value |
|---|---|
| Work repo | `nadialedzs/Firmware_Unified` (fork; never push upstream OpenDisplay) |
| Branch | `feature/hanshow-437qn` |
| Implementation commit | `13413532579800429470ac1cdfe99b24a74b3ca5` |
| Previous commits | `1d1edb69` (B5E3 parser/generator), `d1a24722`, `1d1a2963`, `feeca368`, `bdfdc943` |
| Reference lab | `nadialedzs/hanshow-437qn-lab` — read-only material, do not modify |
| Reference waveform | lab `artifacts/waveforms/waveform_b5e3_0x78000_0x7afff.bin`, 12288 B, SHA-256 `35bc814db8347ef8e85305895e798e20566c7c9dfbf69249405563fd07e528d3` |

Working tree at last check: clean except the untracked/ignored raw binaries in
`docs/ports/hanshow-437qn-progress-2026-12-27/` if not force-added.

## 3. Development environment

- OS: Ubuntu 24.04.5 LTS on WSL2 (host was Windows; use `wsl.exe -d Ubuntu-24.04 bash -lc ...`).
- Toolchain: TC32 `tc32-elf-gcc 4.5.1.tc32-elf-1.5` at `/opt/tc32`.
- SDK: Telink `tc_ble_single_sdk` tag `V3.4.3.0_Patch_0002` (patches 0001 and 0002 applied)
  at `/opt/telink_sdk/tc_ble_single_sdk`.
- CMake 3.28.3, Make 4.3, Python 3.12.3, OpenSSL headers installed with `libssl-dev`
  (host CMake tests require OpenSSL).
- Variables: `TC32_DIR=/opt/tc32`, `TELINK_SDK_DIR=/opt/telink_sdk/tc_ble_single_sdk`.

Build command:
```bash
TC32_DIR=/opt/tc32 TELINK_SDK_DIR=/opt/telink_sdk/tc_ble_single_sdk \
  bash targets/telink-tlsr/build.sh
```
Host test commands:
```bash
python3 -m unittest tests/host/test_hanshow_b5e3.py -v
cmake -S tests/host -B ~/fu-build -DCMAKE_BUILD_TYPE=Debug
cmake --build ~/fu-build -j"$(nproc)" --target od_hanshow_437qn_test od_drive_pin_check_test od_epd_lut_test
ctest --test-dir ~/fu-build -R '^(drive_pin_check|epd_lut|hanshow_437qn)$' --output-on-failure
```

Windows CRLF note: scripts in a Windows checkout may contain `\r\n`; `bash build.sh` then
fails with `set: pipefail\r: invalid option name`. Use a LF copy (as was done for the last
build) or strip CR in a temporary copy; do not commit line-ending churn.

## 4. Implementation state

### Implemented and host-tested

- `tools/hanshow_b5e3.py`:
  - existing B5E3 parser, descriptor selection, phase frame packing (23 base tests now 28 with
    config tests);
  - added `make_drive_sequence()` — one pass of `panel_probe.c` `init_white` + `draw_frame`
    using `LUT_SLICE` for record bytes and the phase-dependent bytes;
  - added `build_opendisplay_config()` — complete config blob with:
    - required 0x01 SystemConfig (Telink pins, rail PB5 active-low), 0x02, 0x04;
    - 0x20 DisplayConfig (480×176, BWRY, DIRECT_WRITE, pins PA1/PB5/PB6/PB7/PD2/PD4/PD7);
    - 0xB1 DisplayPanel (BUSY idle high, 45000 ms timeout, LUT_SUPPORTED, tail v1 lut_family
      `NONE`, timeout 45 s);
    - eight 0xAF compressed slots (slot 0..7), each 554 B raw = 552-byte record + phase byte
      `0x50` (`0x37`/`0x97`) + byte `0x82` (`wave[5] ^ 0x80`);
    - modes 1..4, each two-pass with slots `(0,1)`, `(2,3)`, `(4,5)`, `(6,7)` for B5E3
      descriptors 3..6; temperature windows [15,15], [16,20], [21,25], [26,30], policy
      REJECT (2); sequence compressed if smaller;
    - mode 0 is the required single-pass fallback (first band phase-0 slot, no window,
      ADVISORY). Mode 0 is **not** a correct two-phase B5E3 refresh.
  - Config size from the real waveform: **3002 B** (limit 4096 B).
- `tests/host/test_hanshow_b5e3.py`: 28 Python tests PASS (5 new config tests cover framing,
  compressed slots/CRC, temperature windows, sequence reuse, LUT_SLICE offsets).
- `tests/host/hanshow_437qn_config.inc` (generated) and `tests/host/gen_hanshow_config_inc.py`.
- `tests/host/hanshow_437qn_test.c`: 76 checks PASS. Covers config parsing, drive-data
  recognition, mode 0 single pass, modes 1..4 two-pass temperature selection and refusal
  outside windows, mode 2 compressed slot load, two-pass streaming, two resets, phase bytes
  `0x50` `37`/`97`, init/refresh commands, two 21120-byte frames.
- Target enabling in `targets/telink-tlsr/CMakeLists.txt`:
  - `OD_CAP_DRIVE_WRITE=1`;
  - `OD_EPD_LUT_CACHE=2`;
  - selective `-Os -fno-jump-tables` on display/config/transfer control sources to fit the
    182272-byte claim cap (crypto, radio and target hot code stay -O2).
- RAM: on TC32, `s_cache`, `s_inf`, and `s_seq_buf` are placed in `.data_no_init` so they do
  not consume the 32 KB deep-retention bank. They are initialised on use.
- `targets/telink-tlsr/src/od_tlsr_display.c`:
  - added `od_xfer_app_displayed_etag` / `od_xfer_app_set_displayed_etag` for 0x0085;
  - `od_drive_app_temp_c()` performs a short rail-up/read/rail-down cycle when no display
    session is active, so START mode selection uses a fresh sensor reading instead of the
    one-hour cache.

### Partial / unverified

- **Per-phase temperature selection is not implemented.** START reads temperature fresh and
  picks the requested mode (host must request mode 1..4 for the temperature band). Pass 1
  reuses the same mode and slots; there is no second sensor read or band remap between
  phases. Out-of-band requests are rejected, but temperature drift between phases is not
  detected.
- Standard 0x70/0x71/0x72 uploads and boot screen use the single-pass mode 0 fallback,
  which only runs phase 0 of the first band and is not a complete B5E3 two-phase refresh.
  Full refresh requires 0x0085 with mode 1..4 and two phase frames (`make_frames`).
- Physical timing/reset equivalence with `panel_probe.c` is not confirmed:
  - target `bus_reset` toggles reset three times with 10 ms; the reference uses different
    power-up delays and a rail off/on cycle between phases;
  - the sequence ends with `0x07 0xA5` and the next pass is restarted by hardware reset
    without a 10 ms rail-off pulse;
  - OpenDisplay BUSY steps do not enforce `panel_probe`'s minimum 1 ms / “saw BUSY + 10 ms”
    conditions.
- No `0xB0` display calibration packet is emitted (host colour/palette workflow not wired).
- No physical tag test, flash procedure, backup or restore has been run.

## 5. Architecture

| File / function | Role |
|---|---|
| `tools/hanshow_b5e3.py` `parse_waveform`, `select_phase_record`, `make_frames` | Reference B5E3 parser, temperature `(min,max]` selection, host phase frame mapping `{1,1,3,2}` / `{1,0,1,1}` |
| `tools/hanshow_b5e3.py` `build_opendisplay_config`, `make_drive_sequence` | Config blob + 0xAE/0xAF generator |
| `shared/core/od_epd_cfg.c` `od_epd_cfg_load/view`, `begin_drive_pass`, `stream_write` | Parses config, resolves mode/slots, runs pass sequence, splits 2×21120 stream, transitions passes |
| `shared/core/od_epd.c` `prepare_pass`, `run_sequence`, `stream_lut` | Executes steps/escapes (`IMAGE`, `BUSY`, `LUT_SLICE`), picks `lut_slot[pass]` |
| `shared/core/od_epd_lut.c` | Raw-deflate inflater, LUT family lint (`NONE` accepts 554 B), 2-entry cache |
| `shared/core/od_cmd_drive.c` | 0x0085 START/DATA/END, inline LUT, multi-pass expected size, ETAG |
| `shared/core/od_display.c` | SESSION_DRIVE and 0x70/71/72 sessions; mode 0 single-pass invariant |
| `targets/telink-tlsr/src/od_tlsr_display.c` | Telink pins, bit-bang SPI, rail PB5 active-low, BUSY/GPIO, temperature cache and fresh temp cycle, transfer seams |
| `tests/host/drive_fixture.h` | Config builder, NVS fake, recording panel bus |

Data flow for 0x0085: host selects mode 1..4 from its own temperature reading → START
(5-byte header + optional compressed tail) → od_epd_cfg loads compressed slots into LUT
cache → `prepare_pass` resets panel and runs init steps from 0xAE up to IMAGE → host streams
two 21120-byte frames (phase 0 then phase 1) → pass boundary finishes pass 0 tail, resets,
runs init for pass 1 with slot 2/3 etc → END finishes final tail, sleep and rail down.

## 6. Important technical decisions

- **Slots 554 B, family NONE, compressed:** 552-byte record + phase-specific `0x50` byte at
  offset 552 + `0x82` byte at 553. `LUT_SLICE` reads these bytes. Family `NONE` accepts up to
  1024 B; all commands in the sequence avoid the forbidden OTP/vendor-test list
  (`0x90/0x91/0xA0..0xA3/0x8F/0xFB/0xFF`). `JD_BWRY` family was rejected because the B5E3
  record is not its 6×8×11 structure.
- **Compressed 0xAF slots (W2):** eight records raw would exceed 4096 B; deflate gives
  ~2 KB payload, config 3002 B total. Requires `OD_EPD_LUT_CACHE>0`; cache/inflater/seq
  buffer moved to `.data_no_init` to keep retention under `0x8000`.
- **Mode split:** mode 0 must stay single-pass for the mode-0 invariant / ordinary uploads;
  modes 1..4 carry the real two-pass B5E3 bands. `(min,max]` B5E3 windows converted to exact
  inclusive whole-degree windows with REJECT outside.
- **No waveform at `0x78000` and no flash layout change:** waveform lives only in config
  banks (`0x6D000/0x6F000`) managed by OpenDisplay; `0x73000+` is untouched.
- **Selective `-Os`:** global `-Os` on all of `od_shared` caused TC32 LTO-style helper
  conflicts (`__clzsi2` / `div` relocation); selective source properties fit cap with -O2
  kept on hot code.

## 7. Test results (2026-12-27)

- `python3 -m unittest tests/host/test_hanshow_b5e3.py -v` → **28 tests, PASS**
  (23 original + 5 config tests).
- `ctest --test-dir ~/fu-build -R '^(drive_pin_check|epd_lut|hanshow_437qn)$' --output-on-failure`
  → **3/3 PASS**:
  - `drive_pin_check` — existing 0x0085/0x0084 suite (cache build), PASS;
  - `epd_lut` — 409 checks, 0 failures;
  - `hanshow_437qn` — 76 checks, 0 failures.
- TC32 build command above → **PASS**, exit 0; `tlsr_image.py check` reports both images ok;
  RAM install check and FIFO check passed.
- Not run: full host test suite, browser/hardware tests, any tag operation, on-glass timing.
- Build log is in `docs/ports/hanshow-437qn-progress-2026-12-27/tlsr-build.log`.

## 8. Firmware state and artifacts

Artifacts directory: `docs/ports/hanshow-437qn-progress-2026-12-27/`. `*.bin/*.elf/*.map`
are ignored by `.gitignore`; the committed directory has `SHA256SUMS.txt` and
`tlsr-build.log`, and the raw files exist in the working tree (force-add if they must be in
git; baseline artifacts are in the private lab).

| Artifact | Size (bytes) | SHA-256 |
|---|---:|---|
| `opendisplay_tlsr.bin` (sealed) | 182116 | `28b1e0341e8554555b47423d1f46fa7a55a02c692fda6ad7fdeed62dabb9404e` |
| `opendisplay_tlsr_probe.bin` (sealed) | 45156 | `d88de902096494cbccbafc6352ed8566630dc3f93b960793e3ba6aab51fe1394` |
| `opendisplay_tlsr.elf` | 388897 | `56bccfb61146c988952788cf6236e9ac7060f1e3fa383ee8d74691c369394f0c` |
| `opendisplay_tlsr.elf.map` | 624582 | `337978625eb23457ff72825cd712a0fa5e41be05eeecda7ad892f8fb3a714e02` |
| `tlsr-build.log` | 17759 | `5868e727acfdae2f73f8ccadf9d4293f31024f7d94e1e15452db3dc0ad5489cc` |

- Sealed `opendisplay_tlsr.bin`: 182116 B; **156 B** below the 182272-byte claim limit
  (`CLAIM_IMAGE_MAX`), 2204 B below `OD_TLSR_IMAGE_MAX` 184320 B.
- `tc32-elf-size`: text 161876, data 20052, bss 5456, dec 187384.
- Map: `.text` at `0x7e00` size `0x22c60`; `.rodata` at `0x2aa60` size `0x1cd4`;
  `.data_no_init` at `0x848700` size `0x1550`; `_ram_use_end_ = 0x849c50`;
  `_retention_size_ = 0x7d50` (32080 B, 688 B below `0x8000`); both linker asserts passed.
- Baseline for comparison (commit `feeca368`): bin 180820 B, retention `0x7d30`, map in
  `docs/ports/hanshow-437qn-baseline/`.

## 9. Known problems and risks

1. **Per-phase temperature is not implemented** (highest priority): one fresh read at START,
   one mode for both passes. Drift across a band boundary between pass 0 and pass 1 uses the
   old table; reference code re-reads and re-selects each phase. Needs design, code and a host
   test (e.g. mode selection/refusal with simulated temperature change before pass 1).
2. **Mode 0 fallback is not a correct 437Q-N refresh**: single pass, phase 0 only, first band.
   Ordinary 0x70/0x71/0x72 and boot screen therefore do not produce a proper two-phase image.
   Full refresh needs a host that sends 0x0085 (mode 1..4) and both `make_frames` frames.
3. **Reset/rail/BUSY timing vs reference**: no rail-off 10 ms between phases, reset pulse
   timings differ, BUSY steps lack minimum-duration/saw-busy checks. Unverified on glass.
4. **Donor waveform uncertainty**: B5E3 comes from J663 donor / legacy image; compatibility
   with the exact 437Q-N glass is not proven by the archive. J663/437Q-N controller identity
   remains unconfirmed.
5. **Tiny flash margin (156 B)**: any added code/config must preserve the selective `-Os`
   list or reduce code elsewhere. Verify `opendisplay_tlsr.bin` on every build.
6. **`NONE` family bypasses `od_lut_never_send`**: current sequence was manually checked
   against the forbidden command list, but any future sequence edit must be audited.
7. **Compressed slots need cache and RAM scratch**: moving scratch to `.data_no_init` works
   on TC32 because `.data_no_init` is NOLOAD and outside retention; verify map after changes.
8. **Fresh temp read does an extra rail cycle** in `od_drive_app_temp_c()` before START
   validation (because drive_begin reads temp before panel_up and existing tests require no
   power-up on refusal). Check power/BUSY behavior on hardware; a cleaner ordering may be
   possible without breaking host tests.
9. No `0xB0` calibration data; host palette/rendering path for BWRY not validated end to end.
10. Raw `*.bin/*.elf/*.map` in artifact directory are ignored by git; do not assume they are
    in a fresh clone.

## 10. Hardware and safety limits

- **Do not** read, erase, write, program, OTA, or experiment on the physical label without
  separate explicit user approval, a double-read verified full backup, and an accepted
  sector-level write/restore plan.
- **Do not** modify `nadialedzs/hanshow-437qn-lab`.
- **Never** write `0x73000+`: SMP `0x74000`, MAC `0x76000`, RF calibration `0x77000`, master
  pairing `0x78000`, factory identity/recovery; never put waveform under `0x78000`.
- Do not change Wemos/legacy firmware or use the stale Wemos diagnostic path (CRC AD 06) on
  the tag.
- Do not push to upstream `OpenDisplay/Firmware_Unified`; branch work stays on the fork.
- No secrets, tokens, MACs or private data in this document or commits.

## 11. Exact next step

**Task:** implement per-phase temperature handling for B5E3 multi-pass.

Open:
- `shared/core/od_epd_cfg.c`: `od_epd_cfg_begin_drive_pass` / `od_epd_cfg_begin_pass`,
  `od_epd_cfg_stream_write` (pass boundary), mode headers/slots.
- `shared/core/od_epd.c`: `prepare_pass` (currently resolves `m->lut_slot[pass]` and resets).
- `targets/telink-tlsr/src/od_tlsr_display.c`: `bus_reset`, `panel_read_temperature`,
  `od_drive_app_temp_c`, `od_drive_app_phase`.
- `shared/core/od_drive_app.h`, `shared/core/od_epd_cfg.h` for seam/API options.
- `docs/ports/HANSHOW_437QN_MULTIPASS_DESIGN.md` sections 3 and 4 for the constraints.

Recommended approach: after pass 0 tail and before pass 1 sequence starts, re-read the panel
sensor; if the temperature is in a different B5E3 band than the mode's window, either remap
pass 1 to the correct band's phase-1 slot (requires a config-supported mapping or a small
shared/target hook) or fail the transfer safely before starting pass 1. Add a host test that
simulates temperature change between passes and asserts either correct slot selection or
refusal with no wrong-waveform output. Then rebuild TC32 and check the 156 B flash margin.
Run:
```bash
python3 -m unittest tests/host/test_hanshow_b5e3.py -v
cmake --build ~/fu-build -j"$(nproc)" --target od_hanshow_437qn_test
ctest --test-dir ~/fu-build -R '^(hanshow_437qn|drive_pin_check|epd_lut)$' --output-on-failure
TC32_DIR=/opt/tc32 TELINK_SDK_DIR=/opt/telink_sdk/tc_ble_single_sdk bash targets/telink-tlsr/build.sh
```
After that, prepare (but do not execute) a hardware verification checklist covering: config
upload via 0x0085 only, temperature at 15/16/20/21/25/26/30 °C, BUSY timing, rail/reset between
phases, and a full backup/restore plan; obtain explicit approval before touching hardware.

## 12. Recreating the environment

```bash
# WSL Ubuntu 24.04 (root or sudo user)
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y libssl-dev cmake build-essential python3
# Toolchain and SDK: place TC32 at /opt/tc32 and tc_ble_single_sdk (tag V3.4.3.0_Patch_0002
# with patches 0001/0002 applied) at /opt/telink_sdk/tc_ble_single_sdk.
export TC32_DIR=/opt/tc32
export TELINK_SDK_DIR=/opt/telink_sdk/tc_ble_single_sdk

# Windows CRLF workaround: build from an LF copy
rm -rf ~/fu-src && cp -a /mnt/c/.../Firmware_Unified ~/fu-src
find ~/fu-src -name '*.sh' -o -name '*.py' | xargs sed -i 's/\r$//'
cd ~/fu-src
bash targets/telink-tlsr/build.sh

# Host tests (from the repo or LF copy)
python3 -m unittest tests/host/test_hanshow_b5e3.py -v
cmake -S tests/host -B ~/fu-build -DCMAKE_BUILD_TYPE=Debug
cmake --build ~/fu-build -j"$(nproc)" --target od_hanshow_437qn_test od_drive_pin_check_test od_epd_lut_test
ctest --test-dir ~/fu-build -R '^(drive_pin_check|epd_lut|hanshow_437qn)$' --output-on-failure

# Regenerate the committed C fixture (needs the B5E3 waveform, default lab path or env var)
HANSHOW_437QN_WAVEFORM=/path/to/waveform_b5e3.bin \
  python3 tests/host/gen_hanshow_config_inc.py
```
The TC32 build requires `/opt/tc32/bin/tc32-elf-gcc` and the patched SDK; baseline hashes and
SDK patch guidance are in `docs/ports/HANSHOW_437QN_BASELINE_BUILD.md`.
