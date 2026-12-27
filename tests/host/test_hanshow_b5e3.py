#!/usr/bin/env python3
"""Host tests for the B5E3 reference parser and two-phase frame generator.

    python3 -m unittest tests/host/test_hanshow_b5e3.py

The real waveform is read from the read-only lab repository when present; all
other cases are self-contained synthetic waveforms with recomputed CRCs.
"""

from __future__ import annotations

import binascii
import hashlib
import os
import struct
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import hanshow_b5e3 as B  # noqa: E402

LAB_WAVEFORM = Path(
    os.environ.get(
        "HANSHOW_437QN_WAVEFORM",
        REPO.parent / "hanshow-437qn-lab" / "artifacts" / "waveforms"
        / "waveform_b5e3_0x78000_0x7afff.bin",
    )
)
REAL_SHA256 = "35bc814db8347ef8e85305895e798e20566c7c9dfbf69249405563fd07e528d3"
WINDOWS_CENTI = (
    (-12800, 200), (200, 600), (600, 900), (900, 1500), (1500, 2000),
    (2000, 2500), (2500, 3000), (3000, 3500), (3500, 12700),
)


_PATCH_MAP = None


def _crc_step(crc: int, byte: int) -> int:
    crc ^= byte << 8
    for _ in range(8):
        crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def _patch_map():
    global _PATCH_MAP
    if _PATCH_MAP is None:
        mapping = {}
        for value in range(0x10000):
            crc = _crc_step(0, value >> 8)
            crc = _crc_step(crc, value & 0xFF)
            mapping[crc] = value
        assert len(mapping) == 0x10000
        _PATCH_MAP = mapping
    return _PATCH_MAP


def _fix_crc(buf: bytearray) -> bytearray:
    """Keep the stored CRC at 0xB5E3 by patching two unused tail bytes."""
    buf[WAVEFORM_TAIL:WAVEFORM_TAIL + 2] = b"\x00\x00"
    state = binascii.crc_hqx(bytes(buf[2:WAVEFORM_TAIL]), B.CRC_INIT)
    state0 = _crc_step(_crc_step(state, 0), 0)
    patch = _patch_map()[B.CRC_EXPECTED ^ state0]
    buf[WAVEFORM_TAIL] = patch >> 8
    buf[WAVEFORM_TAIL + 1] = patch & 0xFF
    assert binascii.crc_hqx(bytes(buf[2:]), B.CRC_INIT) == B.CRC_EXPECTED
    struct.pack_into("<H", buf, 0, B.CRC_EXPECTED)
    return buf


def _make_record(seed: int) -> bytearray:
    rec = bytearray(((seed * 37 + i * 11) & 0xFF) for i in range(B.RECORD_SIZE))
    struct.pack_into("<H", rec, 535, 15)
    rec[537] = 6
    rec[538] = 7
    rec[546] = 0x65
    rec[547] = 4
    return rec


def _make_synthetic() -> bytearray:
    """Nine descriptors, 18 records, same layout as the reference bank."""
    buf = bytearray(B.WAVEFORM_SIZE)
    struct.pack_into("<H", buf, 0, B.CRC_EXPECTED)
    next_address = B.WAVEFORM_BANK_BASE + HEADER_RECORD_START
    for index, (tmin, tmax) in enumerate(WINDOWS_CENTI):
        desc = B.DESCRIPTOR_TABLE_OFFSET + index * B.DESCRIPTOR_SIZE
        struct.pack_into("<hh", buf, desc + 2, tmin, tmax)
        buf[desc + 6] = 1
        addresses = []
        for phase in (0, 1):
            address = next_address
            addresses.append(address)
            rec = _make_record(index * 2 + phase)
            offset = address - B.WAVEFORM_BANK_BASE
            buf[offset:offset + B.RECORD_SIZE] = rec
            next_address += B.RECORD_SIZE
        struct.pack_into("<H", buf, desc + 7, B.RECORD_SIZE)
        struct.pack_into("<I", buf, desc + 9, addresses[0])
        buf[desc + 13] = 2
        struct.pack_into("<H", buf, desc + 14, B.RECORD_SIZE)
        struct.pack_into("<I", buf, desc + 16, addresses[1])
    return _fix_crc(buf)


HEADER_RECORD_START = 0x188  # first record starts exactly at the end of the header
WAVEFORM_TAIL = 12286  # two unused tail bytes, after all descriptor records


def _mutate_valid(mutator) -> bytearray:
    buf = _make_synthetic()
    mutator(buf)
    return _fix_crc(buf)


def _reference_plane_byte(pixels: int, phase: int) -> int:
    mapping = (1, 1, 3, 2) if phase == 0 else (1, 0, 1, 1)
    out = 0
    for shift in (6, 4, 2, 0):
        out = (out << 2) | mapping[(pixels >> shift) & 3]
    return out


def _reference_frame(image: bytes, phase: int) -> bytes:
    return bytes(_reference_plane_byte(value, phase) for value in image)


class ParserTests(unittest.TestCase):
    def test_synthetic_valid_parse(self):
        raw = _make_synthetic()
        wave = B.parse_waveform(raw)
        self.assertEqual(wave.crc, 0xB5E3)
        self.assertEqual(len(wave.header), 392)
        self.assertEqual(len(wave.descriptors), 15)
        self.assertEqual(sum(d is not None for d in wave.descriptors), 9)
        self.assertEqual(wave.overlapping_indices, (15, 16, 17, 18, 19))
        self.assertEqual(wave.overlap_bytes, (0x188, 0x1EC))
        for index in range(9):
            desc = wave.descriptors[index]
            self.assertIsNotNone(desc)
            self.assertEqual(desc.index, index)
            self.assertEqual((desc.temperature_min_centi, desc.temperature_max_centi),
                             WINDOWS_CENTI[index])
            self.assertEqual(desc.length_phase0, 552)
            self.assertEqual(desc.length_phase1, 552)
            self.assertEqual(desc.address_phase0, B.WAVEFORM_BANK_BASE + 0x188 + (index * 2) * 552)
            self.assertEqual(desc.address_phase1, B.WAVEFORM_BANK_BASE + 0x188 + (index * 2 + 1) * 552)
        for index in range(9, 15):
            self.assertIsNone(wave.descriptors[index])

    def test_overlap_entries_are_not_parsed_as_descriptors(self):
        # Craft the first record bytes (which sit under descriptor indices 15..19)
        # to look like a matching descriptor for 25 C, then remove real descriptor 5.
        buf = _make_synthetic()
        real_record0 = _make_record(0)

        def mutate(b):
            b[HEADER_RECORD_START:HEADER_RECORD_START + len(real_record0)] = real_record0
            struct.pack_into("<hh", b, 0x5C + 20 * 15 + 2, 2400, 2600)
            # Empty descriptor 5 so a selector that scans bytes at 0x188 would match.
            desc5 = 0x5C + 20 * 5
            b[desc5:desc5 + 20] = b"\x00" * 20

        raw = _mutate_valid(mutate)
        wave = B.parse_waveform(raw)
        selection = B.select_phase_record(wave, 25, 0)
        self.assertEqual(selection.status, B.SelectionStatus.NO_MATCH)
        self.assertIsNone(selection.record)

    def test_wrong_sizes(self):
        valid = _make_synthetic()
        for data in (b"", valid[:-1], valid + b"\x00"):
            with self.assertRaises(B.WaveformError) as cm:
                B.parse_waveform(data)
            self.assertEqual(cm.exception.code, "size")

    def test_truncated_header_is_rejected(self):
        with self.assertRaises(B.WaveformError) as cm:
            B.parse_waveform(b"\xE3\xB5" + b"\x00" * 389)
        self.assertEqual(cm.exception.code, "size")

    def test_bad_magic_and_bad_crc(self):
        buf = _make_synthetic()
        buf[0] ^= 1
        with self.assertRaises(B.WaveformError) as cm:
            B.parse_waveform(bytes(buf))
        self.assertEqual(cm.exception.code, "magic")

        buf = _make_synthetic()
        buf[100] ^= 0x40
        with self.assertRaises(B.WaveformError) as cm:
            B.parse_waveform(bytes(buf))
        self.assertEqual(cm.exception.code, "crc")

        buf = _make_synthetic()
        buf[0] = 0xE2
        with self.assertRaises(B.WaveformError) as cm:
            B.parse_waveform(bytes(buf))
        self.assertEqual(cm.exception.code, "magic")

    def test_wrong_type(self):
        with self.assertRaises(TypeError):
            B.parse_waveform("not bytes")  # type: ignore[arg-type]

    def test_bad_descriptor_lengths_and_offsets(self):
        desc = 0x5C + 20 * 3
        cases = [
            ("record_length", lambda b: struct.pack_into("<H", b, desc + 7, 551)),
            ("record_length", lambda b: struct.pack_into("<H", b, desc + 14, 553)),
            ("record_offset", lambda b: struct.pack_into("<I", b, desc + 9, 0x78187)),
            ("record_offset", lambda b: struct.pack_into("<I", b, desc + 16, 0x7B000 - 552 + 1)),
            ("record_offset", lambda b: struct.pack_into("<I", b, desc + 9, 0x78100)),
            ("record_offset", lambda b: struct.pack_into("<I", b, desc + 9, 0x7AFFF)),
            ("record_offset", lambda b: struct.pack_into("<I", b, desc + 16, 0xFFFFFFFF)),
        ]
        for code, mutate in cases:
            with self.subTest(code=code):
                with self.assertRaises(B.WaveformError) as cm:
                    B.parse_waveform(bytes(_mutate_valid(mutate)))
                self.assertEqual(cm.exception.code, code)

    def test_bad_descriptors(self):
        desc = 0x5C + 20 * 4
        def partial_descriptor(b):
            b[desc:desc + 20] = b"\x00" * 20
            b[desc] = 1  # non-zero blob, but min=max=0 and no lengths/offsets

        cases = [
            lambda b: struct.pack_into("<hh", b, desc + 2, 2000, 2000),
            lambda b: struct.pack_into("<hh", b, desc + 2, 2500, 2000),
            partial_descriptor,
            lambda b: struct.pack_into("<H", b, 0x5C + 20 * 9, 1),  # descriptor 9 no longer empty
        ]
        for mutate in cases:
            with self.subTest(mutate=str(mutate)):
                with self.assertRaises(B.WaveformError) as cm:
                    B.parse_waveform(bytes(_mutate_valid(mutate)))
                self.assertEqual(cm.exception.code, "descriptor")

    def test_bad_record_markers(self):
        record_offset = HEADER_RECORD_START + 3 * 2 * 552  # descriptor 3, phase 0
        mutations = (
            lambda b: struct.pack_into("<H", b, record_offset + 535, 16),
            lambda b: b.__setitem__(record_offset + 537, 5),
            lambda b: b.__setitem__(record_offset + 538, 6),
            lambda b: b.__setitem__(record_offset + 546, 0x64),
            lambda b: b.__setitem__(record_offset + 547, 5),
        )
        for mutate in mutations:
            with self.subTest(mutate=str(mutate)):
                with self.assertRaises(B.WaveformError) as cm:
                    B.parse_waveform(bytes(_mutate_valid(mutate)))
                self.assertEqual(cm.exception.code, "record_marker")


class TemperatureTests(unittest.TestCase):
    def setUp(self):
        self.wave = B.parse_waveform(_make_synthetic())

    def test_boundaries_and_windows(self):
        expected = {15: 3, 16: 4, 20: 4, 21: 5, 25: 5, 26: 6, 30: 6}
        for temperature, descriptor_index in expected.items():
            for phase in (0, 1):
                with self.subTest(temperature=temperature, phase=phase):
                    selection = B.select_phase_record(self.wave, temperature, phase)
                    self.assertEqual(selection.status, B.SelectionStatus.OK)
                    self.assertEqual(selection.descriptor_index, descriptor_index)
                    self.assertEqual(selection.phase, phase)
                    self.assertEqual(selection.temperature_c, temperature)
                    desc = self.wave.descriptors[descriptor_index]
                    self.assertIsNotNone(desc)
                    self.assertGreater(temperature * 100, desc.temperature_min_centi)
                    self.assertLessEqual(temperature * 100, desc.temperature_max_centi)
                    self.assertEqual(len(selection.record), 552)

    def test_out_of_range_gate(self):
        for temperature in (-128, 0, 10, 14, 31, 35, 126):
            for phase in (0, 1):
                with self.subTest(temperature=temperature, phase=phase):
                    selection = B.select_phase_record(self.wave, temperature, phase)
                    self.assertEqual(selection.status, B.SelectionStatus.TEMP_OUT_OF_RANGE)
                    self.assertIsNone(selection.record)

    def test_unknown(self):
        for temperature in (None, B.TEMP_UNKNOWN):
            for phase in (0, 1):
                with self.subTest(temperature=temperature, phase=phase):
                    selection = B.select_phase_record(self.wave, temperature, phase)
                    self.assertEqual(selection.status, B.SelectionStatus.TEMP_UNKNOWN)
                    self.assertIsNone(selection.record)
                    self.assertIsNone(selection.descriptor_index)

    def test_separate_records_for_phases(self):
        for temperature in (15, 20, 25, 30):
            a = B.select_phase_record(self.wave, temperature, 0)
            b = B.select_phase_record(self.wave, temperature, 1)
            self.assertEqual(a.status, B.SelectionStatus.OK)
            self.assertEqual(b.status, B.SelectionStatus.OK)
            self.assertEqual(a.descriptor_index, b.descriptor_index)
            self.assertNotEqual(a.record, b.record)
            desc = self.wave.descriptors[a.descriptor_index]
            self.assertIsNotNone(desc)
            self.assertNotEqual(desc.address_phase0, desc.address_phase1)
            for selection, address in ((a, desc.address_phase0), (b, desc.address_phase1)):
                offset = address - B.WAVEFORM_BANK_BASE
                self.assertEqual(selection.record, self.wave.data[offset:offset + 552])

    def test_no_match_when_descriptor_absent(self):
        buf = _mutate_valid(lambda b: b.__setitem__(slice(0x5C + 20 * 5, 0x5C + 20 * 6), b"\x00" * 20))
        wave = B.parse_waveform(buf)
        selection = B.select_phase_record(wave, 25, 0)
        self.assertEqual(selection.status, B.SelectionStatus.NO_MATCH)

    def test_invalid_phase_and_temperature_type(self):
        with self.assertRaises(ValueError):
            B.select_phase_record(self.wave, 20, 2)
        with self.assertRaises(ValueError):
            B.select_phase_record(self.wave, 20, -1)
        with self.assertRaises(TypeError):
            B.select_phase_record(self.wave, 20.0, 0)  # type: ignore[arg-type]


class FrameTests(unittest.TestCase):
    def test_phase_mapping_all_four_pixel_values(self):
        # Input 0x1B = pixels 00,01,10,11 -> phase 0 {1,1,3,2} = 0x5E;
        # phase 1 {1,0,1,1} = 0x45.
        self.assertEqual(B.make_plane_byte(0x1B, 0), 0x5E)
        self.assertEqual(B.make_plane_byte(0x1B, 1), 0x45)
        # 0xE4 = pixels 11,10,01,00 -> phase 0 {2,3,1,1} = 0xB5;
        # phase 1 {1,1,0,1} = 0x51.
        self.assertEqual(B.make_plane_byte(0xE4, 0), 0xB5)
        self.assertEqual(B.make_plane_byte(0xE4, 1), 0x51)
        # Uniform pixels 0..3.
        self.assertEqual([B.make_plane_byte(v * 0x55, 0) for v in range(4)],
                         [0x55, 0x55, 0xFF, 0xAA])
        self.assertEqual([B.make_plane_byte(v * 0x55, 1) for v in range(4)],
                         [0x55, 0x00, 0x55, 0x55])

    def test_every_byte_matches_reference_model(self):
        for phase in (0, 1):
            for value in range(256):
                self.assertEqual(B.make_plane_byte(value, phase),
                                 _reference_plane_byte(value, phase),
                                 f"phase {phase}, byte 0x{value:02X}")

    def test_frame_size_and_total(self):
        image = bytes((i * 13 + 7) & 0xFF for i in range(B.FRAME_BYTES))
        frame0, frame1 = B.make_frames(image)
        self.assertEqual(len(frame0), 21120)
        self.assertEqual(len(frame1), 21120)
        self.assertEqual(len(frame0) + len(frame1), 42240)
        self.assertEqual(frame0, _reference_frame(image, 0))
        self.assertEqual(frame1, _reference_frame(image, 1))

    def test_row_and_byte_order(self):
        # Only the first byte of row 0 is non-zero; row 175 is separate.
        image = bytearray(B.FRAME_BYTES)
        image[0] = 0x1B
        image[-1] = 0xE4
        frame0, frame1 = B.make_frames(image)
        self.assertEqual(frame0[0], 0x5E)
        self.assertEqual(frame1[0], 0x45)
        self.assertEqual(frame0[-1], 0xB5)
        self.assertEqual(frame1[-1], 0x51)
        self.assertEqual(frame0[121], 0x55)
        self.assertEqual(frame1[121], 0x55)
        # Each row is 120 bytes and rows stay on the same byte boundaries.
        for row in range(B.FRAME_HEIGHT):
            start = row * B.BYTES_PER_ROW
            self.assertEqual(frame0[start:start + B.BYTES_PER_ROW],
                             _reference_frame(image[start:start + B.BYTES_PER_ROW], 0))
        self.assertEqual(B.BYTES_PER_ROW, 120)

    def test_invalid_frame_inputs(self):
        for data in (b"", b"\x00" * 21119, b"\x00" * 21121):
            with self.subTest(length=len(data)):
                with self.assertRaises(ValueError):
                    B.make_frame(data, 0)
        with self.assertRaises(ValueError):
            B.make_frame(b"\x00" * B.FRAME_BYTES, 2)
        with self.assertRaises(TypeError):
            B.make_frame("x" * B.FRAME_BYTES, 0)  # type: ignore[arg-type]
        for value, phase in ((-1, 0), (256, 0), (1.0, 0), (True, 0), (0, 2)):
            with self.subTest(value=value, phase=phase):
                with self.assertRaises((ValueError, TypeError)):
                    B.make_plane_byte(value, phase)  # type: ignore[arg-type]


@unittest.skipUnless(LAB_WAVEFORM.exists(), f"reference waveform not found: {LAB_WAVEFORM}")
class ReferenceWaveformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = LAB_WAVEFORM.read_bytes()
        cls.wave = B.parse_waveform(cls.raw)

    def test_reference_file_identity_and_crc(self):
        self.assertEqual(len(self.raw), 12288)
        self.assertEqual(hashlib.sha256(self.raw).hexdigest(), REAL_SHA256)
        self.assertEqual(self.raw[:2], b"\xE3\xB5")
        self.assertEqual(B.parse_waveform(self.raw).crc, 0xB5E3)
        self.assertEqual(len(self.wave.descriptors), 15)
        self.assertEqual([i for i, d in enumerate(self.wave.descriptors) if d is not None],
                         list(range(9)))

    def test_reference_temperature_selection_and_addresses(self):
        expected = {
            15: (3, 0x78E78, 0x790A0),
            20: (4, 0x792C8, 0x794F0),
            25: (5, 0x79718, 0x79940),
            30: (6, 0x79B68, 0x79D90),
        }
        for temperature, (index, address0, address1) in expected.items():
            desc = self.wave.descriptors[index]
            self.assertIsNotNone(desc)
            self.assertEqual((desc.address_phase0, desc.address_phase1),
                             (address0, address1))
            for phase, address in ((0, address0), (1, address1)):
                selection = B.select_phase_record(self.wave, temperature, phase)
                self.assertEqual(selection.status, B.SelectionStatus.OK)
                self.assertEqual(selection.descriptor_index, index)
                offset = address - B.WAVEFORM_BANK_BASE
                self.assertEqual(selection.record, self.raw[offset:offset + 552])

    def test_reference_frame_generation(self):
        image = bytes(((row * 17 + col * 9) & 0xFF)
                      for row in range(176) for col in range(120))
        frame0, frame1 = B.make_frames(image)
        self.assertEqual(len(frame0), 21120)
        self.assertEqual(len(frame1), 21120)
        self.assertEqual(frame0, _reference_frame(image, 0))
        self.assertEqual(frame1, _reference_frame(image, 1))


if __name__ == "__main__":
    unittest.main()


class ConfigTests(unittest.TestCase):
    """drive packet generator: 8 compressed slots, temperature modes and phase bytes."""

    @classmethod
    def setUpClass(cls):
        import zlib
        cls.wave = B.parse_waveform(bytes(_make_synthetic()))
        cls.cfg = B.build_opendisplay_config(cls.wave)
        raw = cls.cfg.blob
        assert raw[:3] == bytes((0, 0, B.OPEN_DISPLAY_CONFIG_VERSION))
        cls.packets = []
        o = 3
        while o < len(raw) - 2:
            num, pid = raw[o], raw[o + 1]
            o += 2
            if pid >= 0x80:
                ln = struct.unpack_from("<H", raw, o)[0]
                o += 2
            else:
                ln = {0x01: 22, 0x02: 22, 0x04: 30, 0x20: 46}[pid]
            body = raw[o:o + ln]
            o += ln
            cls.packets.append((pid, body))
        assert o == len(raw) - 2
        cls.crc_ok = struct.unpack_from("<H", raw, o)[0] == B._crc16(raw[:-2])

    def test_size_and_framing(self):
        self.assertTrue(self.crc_ok)
        self.assertLessEqual(self.cfg.size, B.CONFIG_MAX_SIZE)
        ids = [p[0] for p in self.packets]
        self.assertEqual(ids[:5], [0x01, 0x02, 0x04, 0x20, 0xB1])
        self.assertEqual(ids.count(0xAF), 8)
        self.assertEqual(ids.count(0xAE), 5)
        self.assertEqual([p[0] for p in self.packets[5:]], [0xAF] * 8 + [0xAE] * 5)

    def test_slots_are_compressed_554_byte_records_with_phase_bytes(self):
        import zlib
        slots = [b for pid, b in self.packets if pid == 0xAF]
        for i, body in enumerate(slots):
            self.assertEqual(body[0], 0)
            self.assertEqual(body[1], 0x80 | i)
            stored = body[4:]
            self.assertEqual(struct.unpack_from("<H", body, 2)[0], B._crc16(stored))
            raw = zlib.decompress(stored, -10)
            self.assertEqual(len(raw), 554)
            self.assertEqual(raw, self.cfg.slot_raw[i])
            phase = i & 1
            self.assertEqual(raw[552], 0x97 if phase else 0x37)
            self.assertEqual(raw[553], raw[5] ^ 0x80)

    def test_modes_and_temperature_windows(self):
        modes = [(m["index"], m["passes"], m["slots"], m["tmin"], m["tmax"], m["policy"])
                 for m in self.cfg.modes]
        self.assertEqual(modes[0], (0, 1, (0,), 0, 0, 0))
        self.assertEqual(modes[1:], [
            (1, 2, (0, 1), 15, 15, 2),
            (2, 2, (2, 3), 16, 20, 2),
            (3, 2, (4, 5), 21, 25, 2),
            (4, 2, (6, 7), 26, 30, 2),
        ])

    def test_every_mode_carries_the_same_valid_sequence(self):
        import zlib
        seqs = [b for pid, b in self.packets if pid == 0xAE]
        for body in seqs:
            passes = body[15]
            v = struct.unpack_from("<H", body, 35)[0]
            stored = v & 0x7FFF
            seq = body[37:37 + stored]
            if v & 0x8000:
                seq = zlib.decompress(seq, -10)
            self.assertEqual(seq, self.cfg.sequence)
            self.assertEqual(seq.count(bytes((0, 0x03))), 1)  # one IMAGE marker per pass
            self.assertEqual(passes, 1 if body[1] == 0 else 2)
            self.assertEqual(body[14], 0xFF)
            slots = body[19:27]
            if passes == 2:
                self.assertEqual(body[27:35], bytes(8))
                self.assertEqual(body[18], B.TEMP_POLICY_REJECT)
            self.assertNotEqual(slots[0], 0xFF)

    def test_slot_slices_cover_phase_and_lut(self):
        seq = self.cfg.sequence
        slices = []
        i = 0
        while i < len(seq):
            n = seq[i]
            if n:
                i += 1 + n
                continue
            e = seq[i + 1]
            if e == 0:
                break
            if e == 0x0B:
                slices.append(struct.unpack_from("<HH", seq, i + 2))
                i += 6
            elif e in (1, 3, 4):
                i += 2
            elif e in (5, 7):
                i += 4
            else:
                self.fail(f"unexpected escape {e:#x}")
        self.assertEqual(slices, [(0, 5), (539, 7), (6, 1), (552, 1), (548, 4),
                                  (553, 1), (0, 535)])
