# Hanshow 437Q-N — analiza architektoniczna multi-pass B5E3

Dokument analizy, bez implementacji. Data: 2026-12-27. Branch: `feature/hanshow-437qn`.
Commit bazowy kodu: `11ba5ee5a56ea1fa88b410d681546a3da47cd1cd`. Nie zmieniono firmware,
CMake, capability, konfiguracji targetu, protokołu, mapy flash ani waveformu. Nie wykonano
operacji na fizycznej etykiecie ani programatorze.

Oznaczenia w tekście: **[F] fakt** — potwierdzony w kodzie lub w danych z repozytorium;
**[H] hipoteza** — wymaga testu hostowego lub decyzji; **[N] niewiadoma** — brak danych.

## 0. Materiał dowodowy

- Baseline build: `docs/ports/HANSHOW_437QN_BASELINE_BUILD.md`, commit `feeca368`;
  surowe artefakty: `docs/ports/hanshow-437qn-baseline/`, oraz repozytorium
  `nadialedzs/hanshow-437qn-lab`, katalog `reports/baseline-build-2026-12-27/`.
- Hashe z baseline (potwierdzone ponownie w clean clone + `git lfs pull`, raport
  `[FREEBUFF-REPORT]` w PR #1, komentarz `8126310066`, commit lab
  `d6d30ef5d45cc7951e63ab3bb5a77396e272cb6b`):
  `opendisplay_tlsr.bin` 180820 B / `37a8b05c46d1f5ee4563ed3ff125d25dce6316daf107030698deabb4b09215cb`;
  `opendisplay_tlsr_probe.bin` 45156 B / `99ebbb8586f7dc003ebab1ed88d57b2af778e9b23361e8af2718b6e4db1c30ac`;
  `opendisplay_tlsr.elf` 381822 B / `43603138426b5862efc32056a2ce5288efd992509ae1a856d598ed20f786068c`;
  `opendisplay_tlsr.elf.map` 633867 B / `78fe35994ce3d5a0beab9c0965f8a957ec95d2ca692f2c4879dc88453c902426`.
- Kod źródłowy: `shared/core/*`, `targets/telink-tlsr/*` z commita `11ba5ee5`.
- Archiwum laboratoryjne: `hanshow-437qn-lab/source-archive/Nowy folder/ram/panel_probe.c`
  (367 linii) oraz `hanshow-437qn-lab/docs/WAVEFORM_NOTES.md`,
  `hanshow-437qn-lab/artifacts/waveforms/waveform_b5e3_0x78000_0x7afff.bin`
  (12288 B, SHA-256 `35bc814db8347ef8e85305895e798e20566c7c9dfbf69249405563fd07e528d3`).
- Plik waveformu przeanalizowano wyłącznie do odczytu (CRC16, deskryptory, offsety rekordów).
  Nie zmieniono pliku. Pochodzenie z dawcy J663 dla konkretnej szyby 437Q-N pozostaje
  **[N]** niepotwierdzone (`hanshow-437qn-lab/docs/PROJECT_STATE.md:29-34`).

---

## 1. Rzeczywista ścieżka `CMD_DRIVE_WRITE_START (0x0085)`

### 1.1 Dispatch i brama capability

- **[F]** Ramka BLE trafia do `od_dispatch_frame()` z
  `targets/telink-tlsr/src/od_tlsr_ble.c:553`.
- **[F]** Tabela tras `shared/core/od_dispatch_ops.h:46-51` wstawia wiersz
  `CMD_DRIVE_WRITE_START -> od_cmd_app_drive_write_start` tylko gdy
  `#if OD_CAP_DRIVE_WRITE`. Bez tej flagi opcode nie jest routowany i przechodzi przez
  ścieżkę „unknown opcode” (`shared/core/od_dispatch.c:211,222,399,445`).
- **[F]** Na targetcie Telink `targets/telink-tlsr/CMakeLists.txt:79` ustawia
  `OD_CAP_DRIVE_WRITE=0`. Zatem `0x0085` **nie jest obsługiwane** na tym targetcie.
- **[F]** Ciało handlera jest wycięte preprocesorem: `shared/core/od_cmd_drive.c:35`
  (`#if OD_CAP_DRIVE_WRITE`) do linii 409. Funkcja `od_xfer_adopt_full()` też jest pod
  `#if OD_CAP_DRIVE_WRITE` (`shared/core/od_xfer_direct.c:159-220`).
- **[F]** Mimo to `shared/core/od_cmd_drive.c` jest kompilowany jako pusty obiekt, bo target
  włącza `${OD_SHARED_SOURCES_APP_DRIVE}` (`targets/telink-tlsr/CMakeLists.txt:139`).
  Obecność pliku źródłowego nie oznacza aktywacji funkcji.

### 1.2 `od_cmd_app_drive_write_start()` — START

Kolejność w `shared/core/od_cmd_drive.c`:

1. **[F]** Walidacja nagłówka START (5 B: `mode`, `refresh`, `flags`, dwa bajty rezerwy/
   inline_len) i flag: `od_cmd_drive.c:311-359`.
   - `DRIVE_WRITE_FLAG_STORE_ONLY` jest tu odrzucane, jeśli `OD_IMGSTORE_GROUPS`
     (`:325-329`; na Telink `OD_CAP_IMGSTORE=0`).
   - `DRIVE_WRITE_FLAG_INLINE_LUT (0x04)` zamienia dwa bajty na `inline_len: u16 LE`
     (`:336-345`).
   - `DRIVE_WRITE_FLAG_PIPELINED` jest odrzucane w `drive_begin()` jako
     `OD_ERR_DRIVE_UNSUPPORTED` (`:209-213`).
   - Flagi ETAG/RECT są zdejmowane z ogona strumienia przez `od_drive_etag_take`/
     `od_drive_rect_take` (`:362-371`); RECT na Telink jest i tak odrzucany w
     `drive_begin()` (`:228-267`, `OD_EPD_WITH_WINDOW=0`).
2. **[F]** `drive_begin()` (`od_cmd_drive.c:189-310`):
   - `od_drive_app_panel_busy()` (`:218`) → `OD_ERR_DRIVE_PANEL_BUSY`;
   - `od_xfer_replace_active()` i `od_drive_app_abort()` (`:220-222`);
   - `od_epd_cfg_load_for_drive(d, od_drive_app_bus())` (`:223`);
   - temperatura: `*temp_c = od_drive_app_temp_c()` (`:227`);
   - `od_epd_cfg_prepare_mode(mode, *temp_c, &hdr, &asked_hdr)` (`:229`);
   - `od_epd_cfg_select(*mode, NULL)` (`:270`);
   - `od_drive_app_panel_up(d)` (`:290`) — zasilanie, piny, odczyt temperatury sensora;
   - `od_epd_cfg_begin_drive_pass(0u)` (`:296`) — otwiera pass 0 i zatrzymuje sekwencję
     na markerze obrazu;
   - `od_drive_app_adopt(geom, hdr.passes, compressed, tail)` (`:302`).
   - `*passes = hdr.passes` (`:307`).
3. **[F]** `od_drive_app_adopt()` na Telink to
   `targets/telink-tlsr/src/od_tlsr_display.c:535-539` →
   `od_display_adopt_drive()` (`shared/core/od_display.c:244-256`) →
   `od_epd_cfg_stream_init()` (`shared/core/od_epd_cfg.c:2007-2044`). Sesja dostaje stan
   `SESSION_DRIVE` (`od_display.c:254`).
4. **[F]** Po `drive_begin()` handler liczy
   `expected = geom.total_bytes * passes + inline_len` (`od_cmd_drive.c:390`), zapisuje
   `geom.total_bytes = expected`, dla kompresowanego START usuwa z ogona 4-bajtowe
   `uncompressed_size` (`:393-395`), rejestruje transfer przez
   `od_xfer_adopt_full(&ctx->rp, &geom, expected, compressed, tail, &err)` (`:396`),
   a potem wysyła ACK `[RESP_ACK, RESP_DRIVE_WRITE_START, mode, passes, temp_c]`
   (`:399-406`).
5. **[F]** `od_xfer_adopt_full()` (`shared/core/od_xfer_direct.c:160-220`) ustawia
   `state->mode = OD_XFER_DIRECT_FULL`, `state->drive = true`, `expected_bytes`, `compressed`
   i `geometry`; dla kompresowanego START wciska bajty inline do strumienia
   (`:189-204`), dla niekompresowanego START z bajtami inline wywołuje
   `od_xfer_app_write(0u, inline_data)` (`:205-216`).

### 1.3 Wybór trybu i temperatury

- **[F]** `od_epd_cfg_prepare_mode()` (`shared/core/od_epd_cfg.c:1688-1716`) czyta
  nagłówek 0xAE trybu i sprawdza okno temperatury:
  `mode_temp_ok()` = brak okna (min=max=0) albo `min <= t <= max` (`:1671-1674`).
  Poza oknem: `REJECT` → `OD_ERR_DRIVE_TEMP_RANGE`; `SUBSTITUTE` → tylko tryb 0, gdy
  okno trybu 0 obejmuje odczyt (`:1699-1710`); `ADVISORY` przechodzi.
- **[F]** `OD_EPD_CFG_TEMP_UNKNOWN = 0x7F` pomija sprawdzanie okna (`:1699`).
- **[F]** Tryb jest wybierany **raz**, na START, na podstawie temperatury
  `od_drive_app_temp_c()`. Na Telink (`targets/telink-tlsr/src/od_tlsr_display.c`):
  -   `panel_power_up()` (`:463-490`) wywołuje `panel_read_temperature()` (`:393-414`),
    które wysyła `0x40` i czyta 2 bajty, a wynik buforuje w `s_temp_c` z TTL 1 h
    (`TEMP_TTL_MS`, `:373-377`, `:416-423`);
  - `od_drive_app_temp_c()` (`:544-549`) zwraca ten **buforowany** odczyt albo
    `OD_DRIVE_TEMP_UNKNOWN`;
  - w `drive_begin()` temperatura jest czytana (`:227`) **przed**
    `od_drive_app_panel_up()` (`:290`), więc dotyczy poprzedniego panel-up (albo jest
    `0x7F` po pierwszym starcie).
- **[F]** Tryb 0 musi być zgodny z inwariantem mode-0 (single-pass, schemat panelu):
  `docs/CONFIG_DRIVEN_DISPLAY.md`, sekcja „mode-0 invariant”; dla B5E3 full refresh jest
  2-pass, więc nie może być trybem 0. Zwykły upload `0x70/0x71/0x72` i boot screen używają
  trybu 0 (`od_display.c:154-169, 305-360`).

### 1.4 DATA / END i faktyczne przejścia między passami

- **[F]** Niekompresowane DATA: `od_xfer_direct_data_impl()`
  (`shared/core/od_xfer_direct.c:222-293`) liczy `remaining` z `state->written_bytes`,
  bierze prefiks i wywołuje `od_xfer_sink(state->written_bytes, prefix)` (`:264-277`).
  `od_xfer_sink` to `od_xfer_app_write()` (`shared/core/od_xfer_internal.h:19-25`).
- **[F]** Kompresowane DATA:   `od_xfer_stream_push(body, false)` (`od_xfer_direct.c:254`);
  inflater także kieruje wynik do `od_xfer_sink` (`shared/core/od_xfer.c:749,1010`).
- **[F]** Na Telink: `od_xfer_app_write()`
  (`targets/telink-tlsr/src/od_tlsr_display.c:907-914`) → `od_display_write()`
  (`shared/core/od_display.c:259-264`) → `od_epd_cfg_stream_write()`
  (`shared/core/od_epd_cfg.c:2046-2156`).
- **[F]** `od_epd_cfg_stream_write()`:
  - dzieli strumień na ramki o granicach `frame_end = (s->pass + 1) * s->frame_bytes`
    (`od_epd_cfg.c:2104-2110`);
  - przy wyczerpaniu budżetu markera obrazu woła `od_epd_cfg_next_plane()`
    (`:2113-2118`);
  - przekazuje porcję do `od_epd_cfg_write()` (`:2130`);
  - **gdy koniec porcji wypada dokładnie na `frame_end` i to nie jest ostatni pass**
    (`:2135-2150`): `phase(true)` → `od_epd_cfg_finish()` (ogon passu: komendy
    odświeżania i BUSY z sekwencji) → `s->pass++` → `od_epd_cfg_begin_drive_pass(s->pass)`
    (reset panelu i ponowne przejście sekwencji do markera obrazu) → nowy
    `marker_end` → `phase(false)`.
  - Ostatni pass **nie** kończy się w DATA; jego ogon wykonuje dopiero END.
- **[F]** END: `od_xfer_direct_end_impl()` (`od_xfer_direct.c:386-411`) domyka strumień
  kompresowany (`:395-403`), sprawdza `written_bytes == expected_bytes` (`:404-408`)
  i woła `finish_refresh()` (`:295-384`). To wywołuje
  `od_xfer_app_before_refresh()` (`:329`), `od_xfer_refresh_call()`
  (`:339`; `shared/core/od_xfer.c:97-112`) → `od_xfer_app_refresh()`
  (`targets/telink-tlsr/src/od_tlsr_display.c:943-950`) → `od_display_refresh()`
  (`shared/core/od_display.c:274-297`). Dla sesji `SESSION_DRIVE` woła
  `od_epd_cfg_finish()` (ostatni ogon), potem `end_session()` (`od_display.c:43-53`)
  wykonuje `od_epd_cfg_sleep()` i `od_drive_app_panel_down()`.
- **[F]** ACK porcji DATA, która kończy pass, powstaje po powrocie z
  `od_xfer_app_write()`, czyli po zakończeniu blokującego `finish()` + `begin_drive_pass()`
  następnego passu. Jest to zarazem flow-control (komentarz
  `shared/core/od_epd_cfg.h:226-229`).
- **[F]** `od_display_app_phase()` na Telink tylko czyści watchdog (`od_tlsr_display.c:499-503`);
  fazy `stream_phase()` → `OD_DISPLAY_PHASE_REFRESH/STREAM` (`od_display.c:29-35, 262-264`).
- **[F]** INLINE_LUT: gdy `OD_EPD_LUT_CACHE=0`, `od_epd_cfg_inline_expect()` zwraca
  `false` (`od_epd_cfg.c:1931-1938`), więc START z flagą 0x04 kończy się
  `OD_ERR_DRIVE_UNSUPPORTED` (`od_cmd_drive.c:278-288`). Do tego wymaga
  `OD_CAP_DRIVE_WRITE` i tak.

---

## 2. Semantyka passów w OpenDisplay a ramki

- **[F]** Nagłówek 0xAE (`shared/protocol/opendisplay_structs.h:1760-1773`) ma:
  `passes` (1..8) — „how many frames one transfer streams; the device re-runs the
  sequence per pass”; `temp_min_c/temp_max_c/temp_policy`; `lut_slot[8]` (slot na pass);
  `vsn1[8]` (patch bajtu 3 slotu na pass); `seq_len`.
- **[F]** Jeden transfer `0x0085` to `passes` **kolejnych pełnych ramek** jednego
  geometrycznego rozmiaru. `od_epd_cfg_stream_init()` liczy
  `total = frame->total_bytes * passes + prefix` (`od_epd_cfg.c:2012-2014`), a dla
  kompresowanego START wymaga, by zadeklarowany rozmiar był równy `total`
  (`:2018-2026`). `od_cmd_drive.c:390` liczy to samo jako `expected`.
- **[F]** Każdy pass dostaje tę samą sekwencję trybu; różnić się mogą wybór slotu LUT
  (`lut_slot[pass]`, `resolve_lut()` `shared/core/od_epd.c:1199-1221`) i patch bajtu 3
  slotu (`vsn1[pass]`, `stream_lut()` `od_epd.c:709-731`). Nie ma osobnej sekwencji per
  pass ani osobnego `temp_policy` per pass.
- **[F]** Ramki są przesyłane bez bufora ramki w firmware (`docs/CONFIG_DRIVEN_DISPLAY.md`:
  „Firmware holds no panel table and no framebuffer”); bajty idą z hosta przez
  `stream_write()` do `od_epd_cfg_write()`.
- **[F]** Geometria BWRY: `OD_COLOR_LAYOUT_PACKED_ROWS`, 2 bpp, 1 część
  (`shared/core/od_color.c:67-75`); szerokość/ wysokość pochodzą z `DisplayConfig`
  (`od_color.c:217-263`). Dla 480 × 176, 2 bpp:
  - wiersz: `480 * 2 / 8 = 120 B`;
  - ramka jednego passu: `120 * 176 = 21120 B`;
  - dwa passy: `2 * 21120 = 42240 B` (bez prefiksu INLINE_LUT);
  - z prefiksem inline: `42240 + inline_len`; deklarowany rozmiar strumienia
    kompresowanego = ta sama suma (`od_epd_cfg.c:2012-2026`).
- **[H]** Zgodność liczby passów (`2` w OpenDisplay i `2` fazy w B5E3) jest tylko
  numeryczna. Dwa passy OpenDisplay **nie** odpowiadają automatycznie dwóm fazom B5E3:
  trzeba odwzorować osobny rekord LUT per faza, różnicę komendy `0x50`, odczyt temperatury
  per faza i odmienne pakowanie pikseli per faza (sekcja 3). Bez tego B5E3 nie zadziała.

---

## 3. B5E3 a mode/sequence/LUT OpenDisplay

### 3.1 Co robi archiwalny `panel_probe.c` (fakty)

- **[F]** Nagłówek waveformu: 392 B; pętla deskryptorów:
  `for (unsigned i = 0; i < 20; ++i) { desc = header + 0x5c + 20*i; ... }`
  (`panel_probe.c:200-206`). Wybór temperatury:
  `if (temperature <= (int16_t)le16(desc+2) || temperature > (int16_t)le16(desc+4)) continue;`
  (`:202-203`). `length` dla fazy 0: `desc+7`, offset `desc+9` (u32 LE);
  dla fazy 1: `length` `desc+14`, offset `desc+16` (`:204-206`).
  Wymagane `length == 552`, adres w `[0x78188, 0x7B000-552]` (`:206`).
  Spójność rekordu: `le16(wave+535)==15`, `wave[537]==6`, `wave[538]==7`,
  `wave[546]==0x65`, `wave[547]==4` (`:213-214`).
- **[F]** Rekord 552 B jest używany w `init_white()` (`panel_probe.c:225-252`):
  - `write_data(wave, 5)` po komendach `transfer(1,0); transfer(7,1)` (`:236-239`);
  - `command_block(6, wave+539, 7)` (`:241`);
  - `command_data(0x30, wave[6])` (`:242`);
  - `command_data(0x50, phase ? 0x97 : 0x37)` (`:243`) — **wartość zależna od fazy,
    zakodowana w kodzie, nie w rekordzie**;
  - `command_block(0x65, wave+548, 4)` (`:246`);
  - `command_data(0x82, wave[5] ^ 0x80)` (`:247`);
  - `command_block(0x20, wave, 535)` (`:251`) — pierwsze 535 B rekordu.
- **[F]** Piksele: `make_plane_byte(pixels, phase)` bierze 2-bitowe wartości wejściowe
  (`pixels >> 6`), mapuje przez `codes[] = {5, 4, 13, 9}` i wybiera 2 bity:
  faza 0 `(code >> 2) & 3`, faza 1 `code & 3` (`panel_probe.c:254-263`).
  Dla wejść 0,1,2,3 daje to odpowiednio: faza 0 → `{1,1,3,2}`,
  faza 1 → `{1,0,1,1}` (wyliczone z kodu). Ramka ma
  `176 * 480 / 4 = 21120` bajtów (`:270-272`).
- **[F]** `run_panel()` (`panel_probe.c:288-329`): `passes = draw ? 2 : 1` (`:300`);
  dla każdej fazy: `reset_panel()` (`:303`), `read_temperature()` (`:305`),
  bramka `temperature < 15 || temperature > 30` → błąd `0xe4` (`:311-313`),
  `select_waveform(100 * temperature, phase)` (`:315`), `draw_frame(phase, wave, frame)`
  (`:321`), znacznik postępu `result[0] = 0x20 + phase` (`:320`).
  Po `draw_frame()` `R8(0x58b) |= panel_power`, 10 ms (`:325-326`).
- **[F]** Analiza odczytu pliku `waveform_b5e3_0x78000_0x7afff.bin`:
  - 12288 B; pierwsze 2 bajty `E3 B5`; CRC16 `0xB5E3` zgadza się z
    `crc_hqx(data[2:], 0x1D0F)`;
  - 9 wypełnionych okien: `(-128,2]`, `(2,6]`, `(6,9]`, `(9,15]`, `(15,20]`,
    `(20,25]`, `(25,30]`, `(30,35]`, `(35,127]` (w setnych °C);
  - deskryptory 9..14 są zerowe; deskryptory 15..19 (offset 0x188..0x1EC) nakładają
    się na pierwszy rekord, który zaczyna się pod `0x188` (=392). Pętla `i < 20`
    czyta więc dane rekordu jako deskryptory, ale przy bramce 15–30 °C wybór trafia
    wcześniej w okna 3..6. To **[F]** rozbieżność w archiwalnym kodzie, nie poprawiana;
  - 18 rekordów (9 okien × 2 fazy) po 552 B; wszystkie 18 mają identyczny 17-bajtowy
    ogon `535..551`: `0f0006070f033f15372329650400200000`;
  - nazwane zakresy adresów rekordów: `0x78188` .. `0x7A858` wewnątrz 12288 B.
- **[F]** Bramka `temperature < 15 || temperature > 30` (`panel_probe.c:311-313`)
  akceptuje temperatury 15..30 °C włącznie (odczyt `int8`, całe °C). Wybór deskryptora
  daje wtedy **4 okna**: deskryptor 3 przy dokładnie 15.00 °C (okno `(9,15]`),
  deskryptor 4 dla 16..20 °C `(15,20]`, deskryptor 5 dla 21..25 °C `(20,25]`,
  deskryptor 6 dla 26..30 °C `(25,30]`. Zakres ścisły `(15,30]` (bez 15.00 °C)
  używa tylko deskryptorów 4..6, czyli 3 okien.
- **[F]** Liczba rekordów dla zakresu: pełny `[15,30]` → 4 okna × 2 fazy = **8 rekordów**;
  ograniczony `(15,30]` → 3 okna × 2 fazy = **6 rekordów**. Wszystkie 8 rekordów pełnego
  zakresu mają różne SHA-256 (0 wspólnych); w całym pliku 17 z 18 rekordów jest różnych.
  Nie wolno zakładać współdzielenia rekordów na podstawie identycznych ogonów.

### 3.2 Porównanie z mechanizmami OpenDisplay

| Element B5E3 | Mechanizm OpenDisplay | Można odwzorować bez zmian? |
|---|---|---|
| 2 pełne passy na ramkę | `passes` 1..8, `passes * frame_bytes`, granica passu w `stream_write` (`od_epd_cfg.c:2104,2135-2150`) | **[F] Tak** dla liczby passów i strumienia 2 × 21120 B; **nie** dla treści faz (niżej) |
| Osobny rekord 552 B na fazę | `lut_slot[pass]` (0xAE) + 0xAF slot, `LUT`/`LUT_SLICE` (`od_epd.c:709-731,977-999`) | **[F] Częściowo**: 552 ≤ 1024 (`OD_LUT_MAX_BYTES`, `od_epd_lut.h:35`). Rodzina `JD_BWRY` wymaga **nie tylko długości 535 B** (`family_len_ok()`, `od_epd_lut.c:37-44`): `od_lut_lint_feed()`/`od_lut_lint_done()` (`:65-129`) sprawdzają strukturę 6 bloków × 8 wierszy × 11 B, czasy wierszy, znaczniki końca bloku i `M=0`. Wynik `od_lut_lint(JD_BWRY, ...)` dla pierwszych 535 B rekordów B5E3 jest **nierozstrzygnięty** — bez PASS wariant W1-A jest niepotwierdzony. Rodzina `NONE` przyjmuje ≤1024 B (`:43`), ale omija też listę zakazanych komend: `od_lut_never_send()` zwraca `false` dla `NONE` (`:134-140`). 552/553 B w jednym slocie wymaga `lut_family=0` i audytu komend |
| Kolejność inicjalizacji i komendy | sekwencja 0xAE `[len][cmd][data]` + escape (`od_epd.c:897-1050`, gramatyka `opendisplay_structs.h` okolice 1645-1695) | **[F] Tak** dla większości komend (stałe i dane z rekordu przez `LUT`/`LUT_SLICE`, limit 128 kroków, okno 128 B; `docs/CONFIG_DRIVEN_DISPLAY.md` §Limits) |
| `0x50` = `0x37`/`0x97` zależne od fazy (`panel_probe.c:243`) | Jedna sekwencja na wszystkie passy; `vsn1[pass]` patchuje **tylko bajt 3 slotu LUT** (`od_epd.c:715-723`), a nie stałe komendy | **[F] Nie wprost**. [H] Obejście bez zmiany protokołu: krok samej komendy `0x50` (`len=1` w gramatyce, `step_decode` `od_epd.c:302-307`) + `LUT_SLICE` pojedynczego bajtu ze slotu per faza (slot 553 B z bajtem fazy; rodzina `NONE`). Wymaga testu hostowego i hostowego generatora; alternatywa to rozszerzenie protokołu o patch stałej per pass |
| Piksele: różne mapowanie dla faz (`panel_probe.c:254-263`) | Host wysyła bajty ramki passu; `code_map` nie jest stosowany (`docs/CONFIG_DRIVEN_DISPLAY.md` §code_map, `od_epd_cfg_code_map()` `od_epd_cfg.c:1612-1618`). `PIXEL_XFORM` jest tylko 1bpp→2bpp i wyłączony na Telink (`OD_EPD_WITH_CANDIDATE_ESC` domyślnie 0, `od_epd.h:177-178`) | **[F] Tylko hostowo**: host musi wysłać osobną ramkę 21120 B dla fazy 0 i fazy 1 według tabel `{1,1,3,2}` / `{1,0,1,1}`. Protokół na to pozwala (passes=2); firmware nie transformuje 2bpp per pass |
| Temperatura: 9 okien, wybór **przy każdej fazie** po jej resecie (`panel_probe.c:300-315`) | Tryb wskazuje host na START (`od_cmd_drive.c:227-233`); `od_epd_cfg_prepare_mode()` tylko waliduje wskazany tryb (brak automatycznego wyboru pasma); okno trybu `min <= t <= max` (`od_epd_cfg.c:1671-1674`); `TEMP_UNKNOWN` pomija okno (`:1699-1701`); brak ponownego odczytu temperatury między passami; `temp_policy` działa tylko na START; `SUBSTITUTE` do mode-0 to single-pass | **[F] Nie wprost**. [H] Dla pełnego `[15,30]` trzeba 4 trybów: 15.00 °C (deskryptor 3), 16..20 (4), 21..25 (5), 26..30 (6); dla `(15,30]` 3 trybów (4..6). Strefy brzegowe B5E3 `(min,max]` kontra OpenDisplay domknięte `[min,max]`; przy 15/20/25/30 °C trzeba dobrać okna lub zaakceptować różnicę. Odczyt temperatury w targetcie jest buforowany z poprzedniego `panel_up` (TTL 1 h, `od_tlsr_display.c:373-421,544-548`), a START czyta go przed `panel_up` — host musi znać temperaturę przed START |
| Reset panelu i sekwencja między fazami | `od_epd_begin_pass` woła `io->reset(10)` (`od_epd.c:1399`); target `bus_reset()` (3 × 10 ms, `od_tlsr_display.c:241-252`); `panel_probe` ma własne `reset_panel()` z dłuższymi czasami i cyklem zasilania (`panel_probe.c:146-160`) | **[N] Nie potwierdzono** zgodności czasów ani zachowania zasilania między fazami; wymaga decyzji i testu sprzętowego w przyszłości |
| 9 okien × 2 faz = 18 rekordów; zakres [15,30] = 8 rekordów, (15,30] = 6 | Maks. 16 slotów 0xAF (`OD_LUT_SLOT_MAX=16u`, `od_epd_lut.h:32`); cały config ≤ 4096 B (`OD_CONFIG_MAX_SIZE`, `CMakeLists.txt:63`) | **[F] Wszystkie 18 rekordów nie zmieszczą się w 16 slotach**. Dla pełnego `[15,30]`: 8 rekordów = 8 slotów, ale surowo **8×552 = 4416 B** lub **8×535 = 4280 B** — oba przekraczają 4096 B jeszcze przed nagłówkami i sekwencją. Dla `(15,30]`: 6 rekordów = 6 slotów, surowo 3312 B (552 B) lub 3210 B (535 B); koszt nagłówków/sekwencii jest **niezmierzony**, więc zmieszczenie w 4096 B nie jest potwierdzone |
| Tryb 0 dla zwykłego uploadu/boot | Inwariant mode-0: single-pass, schemat panelu (`docs/CONFIG_DRIVEN_DISPLAY.md`) | **[F]** Dwupassowy pełny tryb B5E3 nie może być trybem 0; pełny refresh wymaga `0x0085` (albo osobnej ścieżki), a `0x70` pozostaje single-pass dla trybu 0 |

Podsumowanie: bez zmian protokołu da się odwzorować **szkielet** (2 passy, 2 ramki po
21120 B, osobny slot LUT na pass, sekwencję rejestrów, `LUT`/`LUT_SLICE`). Wymagają
decyzji lub rozszerzenia: stała komendy `0x50` per faza (albo sprawdzone obejście
komenda + `LUT_SLICE`), selekcja temperatury per faza i semantyka progów okien,
wpływ buforowanego odczytu temperatury, dokładny reset/zasilanie między fazami oraz
aktywacja `OD_CAP_DRIVE_WRITE` na Telink. Nie wolno zakładać, że `passes=2` załatwia B5E3.

---

## 4. Stan targetu Telink

| Element | Stan | Dowód |
|---|---|---|
| `OD_CAP_DRIVE_WRITE` | **0** (brak routingu 0x0085; puste ciało handlera) | `targets/telink-tlsr/CMakeLists.txt:79`; `shared/core/od_dispatch_ops.h:46-51`; `od_cmd_drive.c:35,409`; `od_xfer_direct.c:159-220` |
| `OD_CAP_PARTIAL` | **0** | `CMakeLists.txt:71`; target `partial_enabled=false` (`od_tlsr_display.c:889`) |
| `OD_CAP_IMGSTORE` | **0** | `CMakeLists.txt:77` |
| `OD_EPD_WITH_WINDOW` | **0** | `CMakeLists.txt:93` |
| `OD_EPD_LUT_CACHE` | **0** | `CMakeLists.txt:94`; kompresowane sloty czytane jako nieobecne (`od_epd_cfg.c:450-470`); INLINE_LUT odrzucany (`od_epd_cfg.c:1931-1938`) |
| `OD_CONFIG_MAX_SIZE` | **4096** | `CMakeLists.txt:63` |
| `OD_EPD_WITH_ASYNC` | **1** | `CMakeLists.txt:89` |
| `OD_EPD_WITH_CANDIDATE_ESC` | domyślnie **0** (TEMP_PATCH/PIXEL_XFORM niedostępne) | `shared/core/od_epd.h:177-178` |
| Źródła shared drive | **skompilowane**, ale martwe bez flagi | `CMakeLists.txt:139`; `od_cmd_drive.c:35` |
| Seam `od_drive_app_*` | **obecny**: display/bus/abort/panel_up/down/adopt/panel_busy/temp_c | `od_tlsr_display.c:505-549`; deklaracje `shared/core/od_drive_app.h:28-46` |
| `od_xfer_app_*` dla drive | **obecny**: write/refresh/before_refresh/abort/now_ms | `od_tlsr_display.c:907-952`; `shared/core/od_xfer_app.h:74-109` |
| `od_display_adopt_drive` i stream | **obecny** w shared | `shared/core/od_display.c:244-264`; `od_epd_cfg.c:2007-2156` |
| Pamięć retention | statyki w `.retention_data`; limit 0x8000 | `targets/telink-tlsr/tools/retention_link.py:1-23`; mapa `:9736-9737` |

**Obecność kodu a aktywacja [F]:** shared ma kompletną ścieżkę multi-pass i seam targetu
jest wypełniony, ale na Telink funkcja jest **nieaktywna** (0x0085 nieroutowane, brak
flagi, brak konfiguracji z pakietami drive, brak cache LUT). Brakuje też zachowań
specyficznych dla B5E3: per-fazowego odczytu temperatury (target czyta raz na panel-up i
buforuje), potwierdzonego resetu/zasilania między fazami oraz transformacji pikseli
per faza (tej nie ma w firmware; musi ją wykonać host).

---

## 5. Budżet flash i RAM

### 5.1 Flash — stan z mapy i layoutu

| Obszar | Zakres / rozmiar | Przeznaczenie i stan | Dowód |
|---|---|---|---|
| Running image | `[0x00000, 0x2D000)` = 184320 B (`OD_TLSR_IMAGE_MAX`) | obraz sealed 180820 B; **3500 B** do `OD_TLSR_IMAGE_MAX` | `od_tlsr_layout.h:29,41`; baseline |
| Limit obrazu z claim | 182272 B (`CLAIM_IMAGE_MAX`) | obraz 180820 B; **1452 B** zapasu | `targets/telink-tlsr/tools/tlsr_image.py:27`; `targets/telink-tlsr/README.md:79`; baseline |
| Update staging | `[0x40000, 0x6D000)` = 0x2D000 (184320 B) | obraz kandydata OTA; nie wolno traktować jako magazynu waveformu | `od_tlsr_layout.h:14,30` |
| Config bank A/B | `0x6D000`, `0x6F000`, po 0x2000 (8192 B) | rekord configu (limit protokołu 4096 B) + nagłówek rekordu; zapis w granicach banku | `od_tlsr_layout.h:32-34`; `od_tlsr_store.c:92`; `CMakeLists.txt:63` |
| Secrets A/B | `0x71000`, `0x72000`, po 0x1000 | sekrety SEC2; nie na waveform | `od_tlsr_layout.h:35-37` |
| Luka `0x2D000–0x3FFFF` | nie w zakresie zapisywalnym | mapa opisuje „(not written)”; poza `[0,0x2D000)` i `[0x40000,0x73000)`; **nie zakładać, że jest wolna** | `od_tlsr_layout.h:12,41-43`; `od_tlsr_flash.c` (odmowa poza zakresami) |
| `>= 0x73000` | read-only / zarezerwowane | SMP pairing `0x74000`, MAC `0x76000`, RF calibration `0x77000`, master pairing `0x78000`, a w archiwum także factory identity/recovery `0x7E000`; **całkowity zakaz zapisu** | `od_tlsr_layout.h:4-8,46`; `hanshow-437qn-lab/docs/WAVEFORM_NOTES.md` |

- **[F]** Waveform B5E3 ma 12288 B. Nie mieści się w zapasie obrazu 1452 B ani
  3500 B, ani w limicie configu 4096 B. Nie mieści się też jako 18 rekordów × 552 B
  (9936 B).
- **[F]** Pełny aktualny zakres `[15,30]` wymaga 8 rekordów (4 okna × 2 fazy):
  **8×552 = 4416 B** lub **8×535 = 4280 B** — oba przekraczają 4096 B jeszcze przed
  nagłówkami 0xAF, pakietem 0xAE/0xB1/0x20 i sekwencją. Ograniczenie do `(15,30]` daje
  3 okna × 2 = 6 rekordów: **6×552 = 3312 B** lub **6×535 = 3210 B** surowo. Koszt
  nagłówków i sekwencji jest **niezmierzony**; nie wiadomo, czy zmieści się w 4096 B.
  Nie wolno tego zakładać bez pomiaru.
- **[F]** Nie wolno użyć `0x78000` ani przenieść tam danych legacy; to obszar master
  pairing i poza zakresem zapisu OpenDisplay. Nie wolno też utożsamiać dawcy J663 z
  potwierdzoną zgodnością szyby 437Q-N.

### 5.2 RAM / retention (mapa linkera baseline)

| Pozycja | Wartość | Dowód |
|---|---|---|
| `.ram_code` | 0x1b0 / 0x2d70 (11632 B) | mapa `:4660`; baseline |
| `.retention_data` | start `_retention_data_start_` 0x842f20; `.data`/`.bss` w retention | mapa `:4782`; `retention_link.py:1-23` |
| `_retention_data_end_` | 0x847d2c | mapa `:5487` |
| `_retention_size_` | 0x7d30 = 32048 B, limit assert `< 0x8000` (32768 B) | mapa `:9736-9737`; baseline |
| Zapas retention | **720 B** (0x8000 − 0x7d30) | wyliczone z mapy |
| `.text` | 0x7e00 / 0x22480 (140416 B) | mapa `:5492`; baseline |
| `.rodata` | 0x2a280 / 0x1fa8 (8104 B) | mapa `:9287`; baseline |
| `.data` | 0x848700 / 0 B | mapa `:9694`; baseline |
| `.bss` | puste / 0 w mapie; statyki w `.retention_data` | mapa `:9705`; `retention_link.py` |
| `.data_no_init` | 0x848700 / 0x300 (768 B) | mapa `:9712`; baseline |
| `_ram_use_end_` | 0x848a00 | mapa `:9723` |
| SRAM wg komentarza targetu | 64 KB | `targets/telink-tlsr/CMakeLists.txt:57-63` |

- **[F]** Retention ma tylko 720 B zapasu. `od_lut_cache_entry_t` ma `data[1024]` plus
  pola (`od_epd_lut.h:119-124`), a `s_cache[OD_EPD_LUT_CACHE]` jest statykiem w
  `.retention_data` (przez `retention_link.py`). Włączenie domyślnego cache 2 dodałoby
  około 2 KB i przekroczyło limit retention bez przeniesienia statyków poza retention
  lub zmniejszenia cache. To nie jest darmowa zmiana.
- **[F]** Ramka 21120 B nie jest buforowana w firmware (streaming); nie ma istniejącego
  bufora ramki do ponownego użycia.
- **[H]** Nad `_ram_use_end_` (0x848a00) pozostaje adresowo 0x7600 = 30208 B do końca
  64 KB SRAM od 0x840000, ale to **nie** jest zatwierdzony budżet: linker script i
  assert odnoszą się do `__SRAM_SIZE`/retention, a umieszczenie tam nowych statyków
  wymaga weryfikacji mapy i ewentualnej zmiany linkowania. Nie zakładać dostępności.

---

## 6. Warianty transportu/przechowywania waveformu

Tylko warianty z potwierdzonym supportem w istniejącym kodzie shared; żaden nie jest
jeszcze włączony w targetcie Telink. `0x78000` jest jawnie odrzucone we wszystkich.

| Wariant | Zakres temperatur | Okna × fazy | Rekordy | Bajty surowe (552 / 535 B) | Koszt nagłówków | Werdykt względem 4096 B |
|---|---|---|---|---|---|---|
| W1-A/W1-B uncompressed | pełny `[15,30]` | 4 × 2 | **8** | **4416 / 4280 B** | niezmierzony (dochodzi) | **przekracza 4096 B już surowo** — odrzucone dla pełnego zakresu |
| W1-A/W1-B uncompressed | ograniczony `(15,30]` | 3 × 2 | **6** | **3312 / 3210 B** | niezmierzony | surowo < 4096 B, ale brak dowodu po nagłówkach; **niezatwierdzone** |
| W2 compressed (payload raw deflate zmierzony offline) | pełny `[15,30]` / `(15,30]` | 4×2 / 3×2 | 8 / 6 | payload **1882 / 1711 B** (8 rec.) i **1420 / 1291 B** (6 rec.) | niezmierzony | payload < 4096 B, ale wymaga cache > 0 i RAM; **brak dowodu** (target cache=0, retention 720 B) |
| W3 INLINE_LUT | per transfer 2 aktywne fazy | 2 | 2 | 1104 / 1070 B + narzut inline | niezmierzony; config bez waveformu też niezmierzony | blokada cache=0 i RAM; **nierozstrzygnięte** |

Uwaga do W2: podane liczby to zmierzony offline (Python `zlib`, raw deflate poziom 9)
rozmiar payloadu samych rekordów; **nie** obejmują nagłówków pakietów 0xAF, CRC ani
ramek configu i nie są pomiarem firmware. Nie zastępują pomiaru configu.

### W1-A. Sloty 0xAF 535 B (rodzina `JD_BWRY`) + stały ogon w sekwencji

- **Mechanizm [F]:** 0xAF display_lut przechowuje sloty do 1024 B; `od_epd_cfg.c`
  `stored_waves()`/`io_lut_read()` czytają je z configu (`shared/core/od_epd_cfg.c:450-470,
  1469-1493`); sekwencja wysyła slot przez `LUT` lub `LUT_SLICE`
  (`shared/core/od_epd.c:709-731,977-999`). Slot może być wskazywany per pass przez
  `lut_slot[pass]` (`od_epd.c:1384`). Rodzina `JD_BWRY` wymaga dokładnie 535 B
  (`od_epd_lut.c:41`).
- **Mapowanie B5E3 [F]:** slot 535 B niesie tabelę dla komendy `0x20` (`wave[0..534]`).
  Stały 17-bajtowy ogon `535..551` (`0f0006070f033f15372329650400200000`) nie jest jedną
  komendą: `wave[535..538]` służy walidacji, `wave[539..545]` (7 B) jest danymi komendy
  `0x06`, `wave[548..551]` (4 B) danymi `0x65`, a `wave[546..547]` są sprawdzane; ponadto
  `0x30` używa `wave[6]`, a `0x82` używa `wave[5] ^ 0x80` (`panel_probe.c:213-214,225-251`).
  Ponieważ ogon jest identyczny we wszystkich 18 rekordach, może być stałymi sekwencji.
- **Limity [F]:** pełny `[15,30]` to 8×535 = **4280 B** > 4096 B już przed nagłówkami —
  W1-A nie mieści się dla pełnego zakresu. Ograniczony `(15,30]` to 6×535 = **3210 B**
  surowo; nagłówki 0xAF/0xAE/0xB1/0x20 i sekwencje **niezmierzone**, więc zmieszczenie
  w 4096 B jest niepotwierdzone. Slotów ≤ 16 (8 lub 6 mieści się), limit 128 kroków /
  128 B okna sekwencji nadal obowiązuje.
- **Lint [F]/[N]:** długość 535 B to nie wszystko. `od_lut_lint_feed()`/`od_lut_lint_done()`
  (`od_epd_lut.c:65-129`) sprawdzają strukturę 6 bloków × 8 wierszy × 11 B, czasy,
  znacznik końca bloku i `M=0`. **Nie ma wyniku PASS** dla pierwszych 535 B rekordów
  B5E3; dopóki `od_lut_lint(JD_BWRY, ...)` nie przejdzie, W1-A jest niepotwierdzony.
- **0x50 per faza [N]:** 535-bajtowy slot **nie dostarcza automatycznie** bajtu
  `0x37/0x97` zależnego od fazy (`panel_probe.c:243`); potrzebny jest konkretny,
  dodatkowy mechanizm (np. osobny krok komendy i `LUT_SLICE` albo rozszerzenie per-pass).
  W1-A nie jest więc pełnym rozwiązaniem B5E3 bez tego mechanizmu.
- **RAM:** 0 B na cache (odczyt z configu na żądanie); statyki bez zmian.
- **Ryzyko:** lint i 0x50 nierozstrzygnięte; pełny zakres przekracza 4096 B; brak
  per-fazowej temperatury; wymaga aktywacji `OD_CAP_DRIVE_WRITE` i hostowego generatora.

### W1-B. Sloty 0xAF 552/553 B z `lut_family=NONE`

- **Mechanizm [F]:** rodzina `NONE` przyjmuje ≤ 1024 B (`od_epd_lut.c:43`), więc slot
  może przechować całe 552 B rekordu (lub 553 B z bajtem fazy `0x50`) i odtwarzać go
  przez `LUT`/`LUT_SLICE`; może też przechować bajt fazy do wysłania przez `LUT_SLICE`
  (mechanizm do zaprojektowania).
- **Limity [F]:** pełny `[15,30]` to 8×552 = **4416 B** > 4096 B przed nagłówkami —
  odrzucone dla pełnego zakresu. Ograniczony `(15,30]` to 6×552 = **3312 B** surowo;
  nagłówki i sekwencje **niezmierzone**, zmieszczenie w 4096 B niepotwierdzone.
- **Ryzyko rodziny `NONE` [F]:** `od_lut_never_send()` zwraca `false` dla
  `OD_LUT_FAMILY_NONE` (`od_epd_lut.c:134-140`), więc W1-B omija nie tylko strukturalny
  lint, ale także listę zakazanych komend (`0x90/0x91/0xA0..0xA3/0x8F/0xFB/0xFF`).
  To **nie jest automatycznie bezpieczne**: wymagany jest audyt wszystkich komend
  sekwencji i ich parametrów przed użyciem. Rodzina `NONE` nie daje PASS linu `JD_BWRY`.
- **RAM:** 0 B na cache; statyki bez zmian. Brak per-fazowej temperatury.

### W2. Sloty 0xAF kompresowane (deflate, bit 7 slotu)

- **Mechanizm [F]:** format 0xAF ma bit 7 `OD_LUT_SLOT_COMPRESSED` (`od_epd_lut.h:26`);
  inflate działa tylko przy `OD_EPD_LUT_CACHE > 0` (`od_epd_cfg.c:428-470`); bez cache
  slot jest nieobecny. Stałe `OD_LUT_MAX_BYTES=1024` dotyczą też wyniku inflacji
  (`od_epd_lut.h:25-35`).
- **Pomiar offline [F]:** payload raw deflate (poziom 9) dla 8 rekordów wynosi
  **1882 B** (rekordy 552 B) lub **1711 B** (535 B); dla 6 rekordów **1420 B** / **1291 B**.
  To payload bez nagłówków 0xAF/CRC/ramek configu (niezmierzonych), więc nie jest
  dowodem zmieszczenia się configu w 4096 B.
- **Minusy/ryzyko [F]:** target ma `OD_EPD_LUT_CACHE=0`; włączenie cache domyślnie 2
  (~2 KB statyków w retention) przekracza 720 B zapasu retention (sekcja 5.2) — wymaga
  zmiany rozmieszczenia RAM lub zmniejszenia cache, czego nie rozwiązano. Nawet jeśli
  payload się kompresuje, W2 nie jest dowodem rozwiązania bez pomiaru configu i RAM;
  lint/rodzina i problemy per-pass/temperatura pozostają jak w W1.

### W3. INLINE_LUT w strumieniu 0x0085 (bez zapisu do flash)

- **Mechanizm [F]:** flaga `DRIVE_WRITE_FLAG_INLINE_LUT (0x04)` + `inline_len: u16 LE`;
  strumień zaczyna się od `inline_len` bajtów `[slot][len:2][crc16:2][table]`, potem
  ramki; tabele przykrywają sloty na czas transferu i nie są zapisywane do flash
  (`od_epd_lut.h:55-70`; `od_cmd_drive.c:278-288,336-345`;
  `od_epd_cfg.c:2046-2088`). Rozmiar strumienia = `passes*frame + inline_len`
  (`od_epd_cfg.c:2012-2026`). Wsparcie w shared istnieje.
- **Stan targetu [F]:** `od_epd_cfg_inline_expect()` zwraca `false` przy
  `OD_EPD_LUT_CACHE=0` (`od_epd_cfg.c:1931-1938`), więc START dostaje
  `OD_ERR_DRIVE_UNSUPPORTED`. Wymaga włączenia cache i miejsca w RAM (patrz W2).
- **Plusy:** brak trwałego magazynu waveformu; host może wysłać tylko 2 aktywne tabele
  (2 × 552 = 1104 B lub 2 × 535 = 1070 B) na transfer; config nie musi mieścić 8 rekordów,
  ale nadal musi mieścić tryby/sekwencje/pakiety (rozmiar **niezmierzony**).
- **Ryzyko:** RAM cache (retencja 720 B), konieczność wysyłania tabel przy każdym
  transferze, nadal limit 1024 B/slot i lint/rodzina (`JD_BWRY` PASS nierozstrzygnięty,
  `NONE` omija listę zakazanych komend), narzut `inline_len` niezmierzony; host musi
  wspierać nową flagę.

### W4. Odrzucone / bez potwierdzonego wsparcia

- **Obraz jako `const` tablica:** brak miejsca (1452 B do limitu 182272 B; 3500 B do
  0x2D000) wobec 12288 B; wymagałoby zmiany obrazu i limitu — bez potwierdzonego
  wsparcia. Odrzucone.
- **Staging `[0x40000,0x6D000)`:** zarezerwowany na obraz OTA; wspólne użycie łamie
  aktualizację. Odrzucone.
- **Luka `0x2D000–0x3FFFF`:** poza zakresem zapisywalnym, „(not written)”; brak
  potwierdzenia, że wolna i bezpieczna. Odrzucone bez osobnej decyzji i zmiany layoutu.
- **`>= 0x73000`, w szczególności `0x78000`:** dane fabryczne/parowanie; bezwzględnie
  odrzucone (`od_tlsr_layout.h:4-8,46`; `WAVEFORM_NOTES.md`).

---

## 7. Kierunek, warunki wstępne i kolejność testów hostowych

### 7.1 Stan architektury i rekomendacja

**[F]** Dla pełnego zakresu `[15,30]` W1-A/W1-B (nieskompresowane) przekraczają 4096 B
już na surowych rekordach: 8×535 = 4280 B lub 8×552 = 4416 B. W2 ma zmierzony payload
raw deflate 1711/1882 B (8 rekordów), ale wymaga `OD_EPD_LUT_CACHE > 0`, którego target
nie ma, a domyślny cache 2 (~2 KB) przekracza 720 B zapasu retention; nagłówki i rozmiar
configu są niezmierzone. W3 wymaga tego samego cache/RAM i ma niezmierzony rozmiar
configu bez waveformu i narzut inline.

**[N] Architektura pozostaje nierozstrzygnięta.** Wycofuję rekomendację W1 jako
„minimalnej”: nie ma dowodu, że W1 mieści się w 4096 B dla pełnego zakresu, a lint
`JD_BWRY` i mechanizm `0x50` per faza są nierozstrzygnięte. Nie należy wymyślać obejścia
ani ogłaszać W1 gotowym do implementacji. Ograniczenie do `(15,30]` (6 rekordów,
surowo 3210/3312 B) jest **świadomą zmianą obsługi temperatury**, a nie pełnym
odwzorowaniem B5E3, i nadal nie ma pomiaru nagłówków/konfiguracji.

### 7.2 Warunki wstępne do rozstrzygnięcia przed kodowaniem

1. **Zakres temperatur i 15.00 °C:** pełny `[15,30]` z 8 rekordami nie mieści się
   surowo w 4096 B dla W1-A/W1-B. Ograniczenie do `(15,30]` wyklucza dokładnie
   15.00 °C (B5E3 wybiera wtedy deskryptor 3, okno `(9,15]`); to świadoma zmiana
   zachowania, nie pełny port. Ustalić zachowanie dla 15.00 °C oraz dla
   `TEMP_UNKNOWN` (`0x7F`): `od_epd_cfg_prepare_mode()` pomija sprawdzanie okna przy
   `UNKNOWN` (`od_epd_cfg.c:1699-1701`), więc tryb zostanie przyjęty.
2. **Kto wybiera tryb i skąd host zna temperaturę:** tryb 1/2/3 wskazuje host w
   0x0085; `od_epd_cfg_prepare_mode()` tylko waliduje wskazany tryb i nie wybiera
   automatycznie pasma. START czyta temperaturę **przed** `panel_up`
   (`od_cmd_drive.c:227` vs `:290`), więc jest to poprzedni buforowany odczyt albo
   `UNKNOWN` przy pierwszym uruchomieniu. Host musi jakoś znać temperaturę przed START
   (np. z wcześniejszego ACK/odczytu — źródło do potwierdzenia). `SUBSTITUTE` do
   mode-0 (single-pass invariant) **nie może** być traktowany jako poprawny fallback
   dla dwufazowego B5E3; ustalić politykę `REJECT`/błąd zamiast mode-0.
3. **`0x50 = 0x37/0x97` per faza:** W1-A nie dostarcza automatycznie bajtu fazy
   (`panel_probe.c:243`); potrzebny konkretny mechanizm (osobny krok komendy +
   `LUT_SLICE` albo rozszerzenie per-pass). W1-B może zmieścić bajt fazy w slocie
   i użyć `LUT_SLICE`, ale podlega ryzyku rodziny `NONE` (punkt 5).
4. **Lint `JD_BWRY`:** W1-A wymaga PASS `od_lut_lint(JD_BWRY, ...)` dla pierwszych
   535 B każdego rekordu, z pełną strukturą bloków/wierszy/czasów i znaczników końca
   (`od_epd_lut.c:65-129`), nie tylko długości 535 B (`:37-44`). Brak wyniku PASS
   oznacza, że W1-A jest niepotwierdzony.
5. **Konsekwencje rodziny `NONE` (W1-B):** `od_lut_never_send()` zwraca `false` dla
   `OD_LUT_FAMILY_NONE` (`od_epd_lut.c:134-140`), więc W1-B omija strukturalny lint
   i listę zakazanych komend; wymagany jest audyt wszystkich komend sekwencji i ich
   parametrów przed użyciem. Nie twierdzić, że to automatycznie bezpieczne.
6. **Konfiguracja i sloty:** dla W1 pełny zakres to 8 rekordów = 8 slotów (≤16), a nie
   18; ograniczony `(15,30]` to 6 rekordów = 6 slotów. Tryby 1..N muszą wskazywać parę
   slotów na pass (`lut_slot[0]`, `lut_slot[1]`), a mode-0 pozostaje single-pass.
   Wymagany jest **pomiar** całego configu z nagłówkami 0xAF/0xAE/0xB1/0x20 i sekwencjami
   w limicie 4096 B; rozmiar nagłówków jest niezmierzony.
7. **W2/W3:** kompresja (payload 1882/1711 B dla 8 rekordów lub 1420/1291 B dla 6)
   albo INLINE_LUT wymagają `OD_EPD_LUT_CACHE > 0`; target ma cache=0, a domyślny cache 2
   (~2 KB w retention) przekracza 720 B zapasu. Potrzebna decyzja o rozmieszczeniu RAM
   i pomiar configu; bez tego W2/W3 są nierozstrzygnięte, nie gotowe.
8. **Reset/zasilanie między fazami:** porównać z `panel_probe.c:146-160` i target
   `bus_reset()`/`panel_power_up()`; nie potwierdzono zgodności.
9. **Pochodzenie waveformu:** J663 nie jest potwierdzonym dawcą dla 437Q-N.

### 7.3 Kolejność przyszłych testów hostowych (jeszcze nie implementowane)

1. **Parser i deskryptory B5E3:** nagłówek 392 B, CRC16 `0xB5E3`, 9 wypełnionych okien,
   zero w 9..14, kolizja 15..19 z rekordem (test na dokładnych offsetach), pola
   `length/address` dla obu faz, walidacja `length==552`, granice adresów
   `[0x78188, 0x7B000-552]`, pola kontrolne rekordu (`535..538`, `546..547`), stały
   ogon 17 B.
2. **Temperatura i wybór:** 15.00 °C → deskryptor 3 (okno `(9,15]`); 16..20 → 4;
   21..25 → 5; 26..30 → 6; 30.00 °C → 6; poniżej 15 i powyżej 30 odrzucane przez
   bramkę (`panel_probe.c:311-313`). Zakres `(15,30]` wyklucza 15.00 °C. Testować
   `TEMP_UNKNOWN` `0x7F`, polityki `REJECT`/`SUBSTITUTE`/`ADVISORY` i to, że
   `SUBSTITUTE` do mode-0 nie jest użyty jako fallback dla dwufazowego B5E3.
3. **Mapowanie rekordu i sekwencji:** W1-A 535 B → slot `JD_BWRY` z testem
   `od_lut_lint`; W1-B 552/553 B → slot `NONE` z audytem komend; kolejność komend
   względem `init_white()` (`0x4d`, `0xae`, `0xbd`, `0xb0`, `0xad`, `0xb6`, `0xba`,
   `0x01/0x07`, `0x03`, `0x06`, `0x30`, `0x50`, `0xf0`, `0x61`, `0x65`, `0x82`,
   `0xe3`, `0xe7`, `0xe9`, `0x20`); `0x20` używa `wave[0..534]`, `0x06` używa
   `wave[539..545]` (7 B), `0x65` używa `wave[548..551]` (4 B), `0x30` używa
   `wave[6]`, `0x82` używa `wave[5] ^ 0x80`; `0x50` to `0x37`/`0x97` per faza
   (`panel_probe.c:225-251`); granulacja `LUT` (64 B, `od_epd.c:37,709-731`), test
   mechanizmu `0x50` przez `LUT_SLICE`.
4. **Mapowanie pikseli:** tabela faz 0/1 z `make_plane_byte()` (`{1,1,3,2}` vs
   `{1,0,1,1}` dla wejść 0..3), 480×176 2 bpp → 21120 B/pass, 42240 B/2 passy,
   porównanie strumienia bajtów z `panel_probe.c` dla tej samej ramki wejściowej.
5. **Granice passów:** `passes=2`; porcja DATA kończąca się dokładnie na 21120 B;
   porcja przez granicę (część w passie 0, część w passie 1); END po ostatniej ramce;
   kompresowany strumień z `uncompressed_size=42240` (+ prefix); błąd `finish()` na
   granicy przerywa transfer i nie otwiera następnego passu; brak bufora ramki.
6. **Błędne wejścia, rozmiar configu i odmowy:** zły nagłówek/CRC, złe długości,
   skrócony/za długi strumień, brak markera obrazu, zły slot `lut_slot`, `LUT_SLICE`
   poza zakresem, nieznana rodzina/lint, INLINE_LUT przy `OD_EPD_LUT_CACHE=0`
   (`UNSUPPORTED`), wygenerowany config 8-rekordowy (pełny) i 6-rekordowy (ograniczony)
   zmierzony względem 4096 B (oba z nagłówkami i sekwencjami), START zbyt duży dla
   configu, kody NACK `0x03/0x04/0x06/0x07/0x08`, brak routingu `0x85` na obecnym
   targetcie.
7. **Dopiero po przejściu 1–6 i rozstrzygnięciu 7.2:** decyzja o włączeniu
   `OD_CAP_DRIVE_WRITE` w `targets/telink-tlsr/CMakeLists.txt` i wygenerowaniu
   hostowego configu; potem build i weryfikacja mapy/rozmiaru; bez żadnych operacji na
   fizycznej etykiecie.

### 7.4 Nierozstrzygnięte ryzyka

- Brak potwierdzenia, że przebieg z `panel_probe.c` odtwarza się na konkretnej szybie
  437Q-N z B5E3 (J663 niepotwierdzony).
- Rozbieżność liczby deskryptorów (pętla 20 vs nagłówek 392 B i nakładanie 15..19).
- Pełny zakres `[15,30]` = 8 rekordów: 8×552 = 4416 B lub 8×535 = 4280 B surowo,
  czyli **>4096 B przed nagłówkami**; W1 uncompressed nie mieści się dla pełnego
  zakresu. Ograniczenie `(15,30]` = 6 rekordów (3312/3210 B surowo) to zmiana obsługi
  15.00 °C, a nagłówki/rozmiar configu są niezmierzone.
- Kompresja W2: zmierzony payload 1882/1711 B (8 rec.) i 1420/1291 B (6 rec.) nie
  obejmuje nagłówków; W2/W3 wymagają cache > 0, a target ma cache=0 i tylko 720 B
  zapasu retention — bez rozmieszczenia RAM i pomiaru configu nie ma rozwiązania.
- Brak PASS `od_lut_lint(JD_BWRY, ...)` dla pierwszych 535 B; bez tego W1-A
  niepotwierdzony. Rodzina `NONE` w W1-B omija lint i listę zakazanych komend
  (`od_lut_never_send()`), więc wymaga audytu komend.
- `0x50` per faza nierozstrzygnięte w W1-A; W1-B może przechować bajt fazy, ale z
  ryzykiem rodziny `NONE`.
- Wybór trybu przez hosta, źródło temperatury przed START, zachowanie 15.00 °C i
  `TEMP_UNKNOWN`; `SUBSTITUTE` do mode-0 (single-pass) nie jest poprawnym fallbackiem
  dla dwufazowego B5E3. Mode-0 pozostaje single-pass; tryby 1..N wskazują pary slotów.
- 18 rekordów nie mieści się w 16 slotach; 8 slotów (pełny) lub 6 (ograniczony)
  mieści się w limicie slotów.
- Różnica resetu/zasilania per faza między probe a targetem.
- `0x0085` nie jest routowane na Telink do czasu świadomej aktywacji; brak zmian
  w tym dokumencie.
