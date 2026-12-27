#!/usr/bin/env python3
"""Host-side B5E3 waveform parser and two-phase frame generator for Hanshow 437Q-N.

This is a reference model of the archived `ram/panel_probe.c` driver, not firmware.
It validates the 12 KiB waveform bank, selects a phase record using the same
temperature gate and `(min, max]` windows as `select_waveform()`, and packs a
480x176 2 bpp input image into the two 21120-byte frames sent by `draw_frame()`.

The waveform bank is a host-side input. Nothing in this module touches flash,
a label, or a programmer.
"""
from __future__ import annotations

import binascii
import struct
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Tuple

WAVEFORM_SIZE = 12288
WAVEFORM_BANK_BASE = 0x78000
HEADER_SIZE = 392
DESCRIPTOR_TABLE_OFFSET = 0x5C
DESCRIPTOR_SIZE = 20
# Descriptor indices 15..19 start at 0x188 and overlap the first record; only
# indices 0..14 fit inside the 392-byte header.
DESCRIPTOR_SLOTS_IN_HEADER = 15
OVERLAP_DESCRIPTOR_INDICES = tuple(range(15, 20))
OVERLAP_BYTE_RANGE = (0x188, 0x1EC)

RECORD_SIZE = 552
RECORD_DATA_SIZE = 535
RECORD_MIN_ADDRESS = 0x78188
RECORD_MAX_ADDRESS = 0x7B000 - RECORD_SIZE
CRC_INIT = 0x1D0F
CRC_EXPECTED = 0xB5E3

FRAME_WIDTH = 480
FRAME_HEIGHT = 176
FRAME_BYTES = FRAME_WIDTH * FRAME_HEIGHT * 2 // 8
BYTES_PER_ROW = FRAME_WIDTH * 2 // 8
TWO_PHASES_BYTES = FRAME_BYTES * 2

TEMP_MIN_C = 15
TEMP_MAX_C = 30
TEMP_UNKNOWN = 0x7F

# panel_probe.c:254 make_plane_byte(): codes[] = {5, 4, 13, 9}.
PIXEL_CODES = (5, 4, 13, 9)
PHASE_MAP = (
    ((code >> 2) & 3 for code in PIXEL_CODES),
    ((code >> 0) & 3 for code in PIXEL_CODES),
)
PHASE_MAP = tuple(tuple(mapping) for mapping in PHASE_MAP)


class WaveformError(ValueError):
    """Invalid B5E3 waveform data; `code` names the failed check."""

    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


@dataclass(frozen=True)
class B5E3Descriptor:
    index: int
    temperature_min_centi: int
    temperature_max_centi: int
    length_phase0: int
    address_phase0: int
    length_phase1: int
    address_phase1: int

    def address(self, phase: int) -> int:
        if phase == 0:
            return self.address_phase0
        if phase == 1:
            return self.address_phase1
        raise ValueError("phase must be 0 or 1")

    def length(self, phase: int) -> int:
        if phase == 0:
            return self.length_phase0
        if phase == 1:
            return self.length_phase1
        raise ValueError("phase must be 0 or 1")


@dataclass(frozen=True)
class B5E3Waveform:
    data: bytes
    header: bytes
    crc: int
    descriptors: Tuple[Optional[B5E3Descriptor], ...]
    overlapping_indices: Tuple[int, ...] = OVERLAP_DESCRIPTOR_INDICES
    overlap_bytes: Tuple[int, int] = OVERLAP_BYTE_RANGE

    def record(self, descriptor_index: int, phase: int) -> bytes:
        descriptor = self.descriptors[descriptor_index]
        if descriptor is None:
            raise WaveformError("descriptor", f"descriptor {descriptor_index} is empty")
        address = descriptor.address(phase)
        offset = address - WAVEFORM_BANK_BASE
        return self.data[offset:offset + RECORD_SIZE]


class SelectionStatus(Enum):
    OK = "ok"
    TEMP_UNKNOWN = "temp_unknown"
    TEMP_OUT_OF_RANGE = "temp_out_of_range"
    NO_MATCH = "no_match"


@dataclass(frozen=True)
class PhaseSelection:
    status: SelectionStatus
    phase: int
    temperature_c: Optional[int]
    descriptor_index: Optional[int] = None
    temperature_min_centi: Optional[int] = None
    temperature_max_centi: Optional[int] = None
    record: Optional[bytes] = None


def _read_descriptor(header: bytes, index: int) -> Optional[B5E3Descriptor]:
    offset = DESCRIPTOR_TABLE_OFFSET + DESCRIPTOR_SIZE * index
    if offset + DESCRIPTOR_SIZE > HEADER_SIZE:
        raise WaveformError("descriptor", f"descriptor {index} is outside the 392-byte header")
    raw = header[offset:offset + DESCRIPTOR_SIZE]
    if raw == b"\x00" * DESCRIPTOR_SIZE:
        return None

    temperature_min, temperature_max = struct.unpack_from("<hh", raw, 2)
    length0 = struct.unpack_from("<H", raw, 7)[0]
    address0 = struct.unpack_from("<I", raw, 9)[0]
    length1 = struct.unpack_from("<H", raw, 14)[0]
    address1 = struct.unpack_from("<I", raw, 16)[0]

    if temperature_min >= temperature_max:
        raise WaveformError(
            "descriptor",
            f"descriptor {index} has an empty or reversed temperature window",
        )
    for phase, length, address in ((0, length0, address0), (1, length1, address1)):
        if length != RECORD_SIZE:
            raise WaveformError(
                "record_length",
                f"descriptor {index} phase {phase} length is {length}, expected {RECORD_SIZE}",
            )
        if address < RECORD_MIN_ADDRESS or address > RECORD_MAX_ADDRESS:
            raise WaveformError(
                "record_offset",
                f"descriptor {index} phase {phase} address 0x{address:X} is outside "
                f"[0x{RECORD_MIN_ADDRESS:X}, 0x{RECORD_MAX_ADDRESS:X}]",
            )
        record_offset = address - WAVEFORM_BANK_BASE
        if record_offset < 0 or record_offset + RECORD_SIZE > WAVEFORM_SIZE:
            raise WaveformError(
                "record_offset",
                f"descriptor {index} phase {phase} record exceeds the waveform bank",
            )

    return B5E3Descriptor(
        index=index,
        temperature_min_centi=temperature_min,
        temperature_max_centi=temperature_max,
        length_phase0=length0,
        address_phase0=address0,
        length_phase1=length1,
        address_phase1=address1,
    )


def _validate_record(data: bytes, descriptor_index: int, phase: int, address: int) -> None:
    offset = address - WAVEFORM_BANK_BASE
    record = data[offset:offset + RECORD_SIZE]
    if len(record) != RECORD_SIZE:
        raise WaveformError(
            "record_offset",
            f"descriptor {descriptor_index} phase {phase} record is truncated",
        )
    if (
        struct.unpack_from("<H", record, 535)[0] != 15
        or record[537] != 6
        or record[538] != 7
        or record[546] != 0x65
        or record[547] != 4
    ):
        raise WaveformError(
            "record_marker",
            f"descriptor {descriptor_index} phase {phase} record markers do not match "
            "panel_probe.c's select_waveform() checks",
        )


def parse_waveform(data: bytes) -> B5E3Waveform:
    """Parse and validate the 12288-byte B5E3 waveform bank."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("waveform data must be bytes-like")
    raw = bytes(data)
    if len(raw) != WAVEFORM_SIZE:
        raise WaveformError("size", f"waveform is {len(raw)} bytes, expected {WAVEFORM_SIZE}")

    stored_crc = struct.unpack_from("<H", raw, 0)[0]
    if stored_crc != CRC_EXPECTED:
        raise WaveformError("magic", f"waveform header is 0x{stored_crc:04X}, expected 0x{CRC_EXPECTED:04X}")
    calculated_crc = binascii.crc_hqx(raw[2:], CRC_INIT)
    if calculated_crc != CRC_EXPECTED or calculated_crc != stored_crc:
        raise WaveformError(
            "crc",
            f"waveform CRC is 0x{calculated_crc:04X}, expected 0x{CRC_EXPECTED:04X}",
        )

    header = raw[:HEADER_SIZE]
    descriptors = tuple(_read_descriptor(header, index) for index in range(DESCRIPTOR_SLOTS_IN_HEADER))

    # Validate both phase records for every populated header descriptor. Descriptor
    # indices 15..19 are deliberately not parsed: their bytes are record data.
    for descriptor in descriptors:
        if descriptor is None:
            continue
        for phase, address in ((0, descriptor.address_phase0), (1, descriptor.address_phase1)):
            _validate_record(raw, descriptor.index, phase, address)

    return B5E3Waveform(data=raw, header=header, crc=calculated_crc, descriptors=descriptors)


def select_phase_record(
    waveform: B5E3Waveform,
    temperature_c: Optional[int],
    phase: int,
) -> PhaseSelection:
    """Mirror the panel_probe.c gate and select_waveform() for one phase.

    `temperature_c` is the whole-degree int8 reading used by panel_probe.c, which
    multiplies it by 100 before comparing against `(min_centi, max_centi]`.
    `None` and TEMP_UNKNOWN (0x7F) return TEMP_UNKNOWN without inventing a match.
    """
    if phase not in (0, 1):
        raise ValueError("phase must be 0 or 1")
    if temperature_c is None or temperature_c == TEMP_UNKNOWN:
        return PhaseSelection(status=SelectionStatus.TEMP_UNKNOWN, phase=phase, temperature_c=temperature_c)
    if isinstance(temperature_c, bool) or not isinstance(temperature_c, int):
        raise TypeError("temperature_c must be a whole-degree int, None, or TEMP_UNKNOWN")
    if temperature_c < TEMP_MIN_C or temperature_c > TEMP_MAX_C:
        return PhaseSelection(status=SelectionStatus.TEMP_OUT_OF_RANGE, phase=phase, temperature_c=temperature_c)

    temperature_centi = temperature_c * 100
    for descriptor in waveform.descriptors:
        if descriptor is None:
            continue
        if not (
            descriptor.temperature_min_centi < temperature_centi
            <= descriptor.temperature_max_centi
        ):
            continue
        return PhaseSelection(
            status=SelectionStatus.OK,
            phase=phase,
            temperature_c=temperature_c,
            descriptor_index=descriptor.index,
            temperature_min_centi=descriptor.temperature_min_centi,
            temperature_max_centi=descriptor.temperature_max_centi,
            record=waveform.record(descriptor.index, phase),
        )
    return PhaseSelection(status=SelectionStatus.NO_MATCH, phase=phase, temperature_c=temperature_c)


def make_plane_byte(pixels: int, phase: int) -> int:
    """Reproduce panel_probe.c:254 make_plane_byte() for one packed input byte."""
    if phase not in (0, 1):
        raise ValueError("phase must be 0 or 1")
    if isinstance(pixels, bool) or not isinstance(pixels, int) or not 0 <= pixels <= 0xFF:
        raise ValueError("pixels must be an int in 0..255")

    codes = PIXEL_CODES
    output = 0
    value = pixels
    shift = 0 if phase else 2
    for _ in range(4):
        code = codes[value >> 6]
        output = (output << 2) | ((code >> shift) & 3)
        value = (value << 2) & 0xFF
    return output


def make_frame(image: bytes, phase: int) -> bytes:
    """Pack a 21120-byte 480x176 2 bpp input image into one phase frame."""
    if phase not in (0, 1):
        raise ValueError("phase must be 0 or 1")
    if not isinstance(image, (bytes, bytearray, memoryview)):
        raise TypeError("image must be bytes-like")
    raw = bytes(image)
    if len(raw) != FRAME_BYTES:
        raise ValueError(f"image is {len(raw)} bytes, expected {FRAME_BYTES}")
    return bytes(make_plane_byte(byte, phase) for byte in raw)


def make_frames(image: bytes) -> Tuple[bytes, bytes]:
    """Return the phase-0 and phase-1 frames for one 21120-byte input image."""
    return make_frame(image, 0), make_frame(image, 1)


# ---------------------------------------------------------------------------
# OpenDisplay config generation (0xAE / 0xAF drive packets, 0x0085 multi-pass)

OPEN_DISPLAY_CONFIG_VERSION = 1
CONFIG_MAX_SIZE = 4096
BF1 = 0xFF  # 0xB1 tail v1 (lda panel tail: only lut_family and timeout_s are device fields)
LUT_SLOT_MAX = 16
MODE_SEQ_COMPRESSED = 0x8000
LUT_SLOT_COMPRESSED = 0x80
# Telink pin encoding: group * 8 + bit.
PINS = {
    "busy": 1,   # PA1
    "pwr": 13,   # PB5 (active low)
    "data": 14,  # PB6
    "dc": 15,    # PB7
    "cs": 26,    # PD2
    "reset": 28, # PD4
    "clk": 31,   # PD7
}
TEMP_POLICY_ADVISORY = 0
TEMP_POLICY_SUBSTITUTE = 1
TEMP_POLICY_REJECT = 2
PANEL_IC_UNDEFINED = 0
DISPLAY_TECH_E_PAPER = 1
COLOR_SCHEME_BWRY = 3
TRANSMISSION_MODE_DIRECT_WRITE = 1 << 3


def _crc16(data: bytes) -> int:
    return binascii.crc_hqx(data, 0xFFFF)


def _deflate_raw(data: bytes) -> bytes:
    import zlib

    co = zlib.compressobj(9, zlib.DEFLATED, -10, 9)
    out = co.compress(data) + co.flush()
    assert zlib.decompress(out, -10) == data
    return out


def _seq_cmd(cmd: int, *data: int) -> bytes:
    payload = bytes(data)
    if len(payload) > 254:
        raise ValueError("drive step too long")
    return bytes((1 + len(payload), cmd)) + payload


def _seq_escape(*args: int) -> bytes:
    return bytes((0, *args))


def _seq_lut_slice(offset: int, length: int) -> bytes:
    return _seq_escape(0x0B, offset & 0xFF, offset >> 8, length & 0xFF, length >> 8)


def make_drive_sequence() -> bytes:
    """One pass sequence: panel_probe.c init_white + draw_frame, no temperature.

    The two phase-dependent bytes (0x50 = 0x37/0x97 and 0x82 = wave[5] ^ 0x80)
    are read from slot offsets 552 and 553 with LUT_SLICE; the slot is selected
    per pass by 0xAE.lut_slot[]. Offsets 0..551 are the 552-byte B5E3 record.
    """
    out = bytearray()

    def cmd(c: int, *data: int) -> None:
        out.extend(_seq_cmd(c, *data))

    def slice_(off: int, length: int) -> None:
        out.extend(_seq_lut_slice(off, length))

    def busy() -> None:
        out.extend(_seq_escape(0x01))

    cmd(0x4D, 0x78)
    cmd(0xAE, 0xAF)
    cmd(0xBD, 0x80)
    cmd(0xB0, 0x13)
    cmd(0xAD, 0x17)
    cmd(0xB6, 0x0F)
    cmd(0xBA, 0x2A)
    cmd(0x00, 0x07, 0xA8)
    cmd(0x01, 0x07)
    slice_(0, 5)
    cmd(0x03, 0x10, 0x54, 0x44)
    cmd(0x06)
    slice_(539, 7)
    cmd(0x30)
    slice_(6, 1)
    cmd(0x50)
    slice_(552, 1)
    cmd(0xF0, 0x7D)
    cmd(0x61, 0x00, 0xB0, 0x01, 0xE0)
    cmd(0x65)
    slice_(548, 4)
    cmd(0x82)
    slice_(553, 1)
    cmd(0xE3, 0x22)
    cmd(0xE7, 0x1C)
    cmd(0xE9, 0x01)
    cmd(0x20)
    slice_(0, 535)
    busy()
    cmd(0x10)
    out.extend(_seq_escape(0x03))  # IMAGE
    cmd(0x04)
    busy()
    cmd(0x12, 0x00)
    busy()
    cmd(0x00, 0x27, 0xA9)
    cmd(0x02, 0x00)
    busy()
    out.extend(_seq_escape(0x05, 0x01, 0x00))  # 1 ms
    cmd(0x07, 0xA5)
    out.extend(_seq_escape(0x00))  # END
    return bytes(out)


def _slot_payload(record: bytes, phase: int) -> bytes:
    """A 554-byte slot: the raw B5E3 record plus the two phase bytes."""
    if len(record) != RECORD_SIZE:
        raise ValueError("record must be 552 bytes")
    return record + bytes((0x97 if phase else 0x37, record[5] ^ 0x80))


def _mode_body(instance: int, index: int, name: str, passes: int, slots: tuple[int, ...],
               tmin: int, tmax: int, policy: int, seq: bytes) -> bytes:
    if len(name) > 11:
        raise ValueError("mode name too long")
    slot_arr = list(slots) + [0xFF] * (8 - len(slots))
    vsn1 = [0] * 8
    head = bytearray(37)
    head[0] = instance
    head[1] = index
    head[2:14] = name.encode("ascii").ljust(12, b"\x00")[:12]
    head[14] = 0xFF  # inherit panel colour scheme
    head[15] = passes
    struct.pack_into("<bb", head, 16, tmin, tmax)
    head[18] = policy
    head[19:27] = bytes(slot_arr)
    head[27:35] = bytes(vsn1)
    stored = seq
    if len(seq) > 1024:
        raise ValueError("sequence too long")
    compressed = _deflate_raw(seq)
    if len(compressed) < len(seq):
        stored = compressed
        seq_len_word = len(stored) | MODE_SEQ_COMPRESSED
    else:
        seq_len_word = len(stored)
    struct.pack_into("<H", head, 35, seq_len_word)
    # 0xAE tail v1: experimental, cost 0, scrub none.
    return bytes(head) + stored + bytes((1, 0x01, 0, 0xFF))


def _packet(num: int, pid: int, body: bytes) -> bytes:
    if pid >= 0x80:
        return bytes((num & 0xFF, pid)) + struct.pack("<H", len(body)) + body
    return bytes((num & 0xFF, pid)) + body


def _band_windows(waveform: B5E3Waveform) -> list[tuple[int, int, int]]:
    """(descriptor_index, temp_min_c, temp_max_c) for every B5E3 band in 15..30 C.

    B5E3 selects on (min_centi, max_centi] with whole-degree readings; OpenDisplay
    compares inclusively. Compute the exact whole-degree intersection and use
    REJECT outside it, so the firmware never applies a neighbouring band's table.
    """
    out = []
    for desc in waveform.descriptors:
        if desc is None:
            continue
        lo = max(TEMP_MIN_C, desc.temperature_min_centi // 100 + 1)
        hi = min(TEMP_MAX_C, desc.temperature_max_centi // 100)
        if lo <= hi:
            out.append((desc.index, lo, hi))
    return out


@dataclass(frozen=True)
class B5E3Config:
    blob: bytes
    packets: tuple[bytes, ...]
    slot_raw: tuple[bytes, ...]
    modes: tuple[dict, ...]
    sequence: bytes
    size: int


def build_opendisplay_config(waveform: B5E3Waveform, *, instance: int = 0,
                             compress: bool = True) -> B5E3Config:
    """Build a complete OpenDisplay config blob for the Hanshow 437Q-N.

    Modes 1..N each describe one B5E3 temperature band and are two-pass:
    lut_slot[0] is that band's phase-0 record, lut_slot[1] its phase-1 record.
    Mode 0 is the single-pass fallback required by the mode-0 invariant, using
    the first band's phase-0 slot (no temperature window, ADVISORY policy).
    Slots are 554 bytes (552-byte record + 0x50 byte + 0x82 byte). They are
    usually deflated in the config (OD_EPD_LUT_CACHE > 0 on the target).
    """
    bands = _band_windows(waveform)
    if not bands:
        raise WaveformError("temperature", "waveform has no band inside 15..30 C")
    if 2 * len(bands) > LUT_SLOT_MAX:
        raise WaveformError("slots", "more records than the 16-slot limit")
    seq = make_drive_sequence()
    raw_slots: list[bytes] = []
    slot_packets: list[bytes] = []
    slot = 0
    for desc_idx, _lo, _hi in bands:
        for phase in (0, 1):
            raw = _slot_payload(waveform.record(desc_idx, phase), phase)
            raw_slots.append(raw)
            if compress:
                z = _deflate_raw(raw)
                body = struct.pack("<BBH", instance, LUT_SLOT_COMPRESSED | slot,
                                   _crc16(z)) + z
            else:
                body = struct.pack("<BBH", instance, slot, _crc16(raw)) + raw
            slot_packets.append(_packet(0, 0xAF, body))  # number fixed below
            slot += 1

    modes: list[dict] = []
    mode_packets: list[bytes] = []
    # Mode 0: single pass, first band phase 0, no window.
    mode_packets.append(_packet(0, 0xAE, _mode_body(instance, 0, "fallback", 1,
                                                    (0,), 0, 0, TEMP_POLICY_ADVISORY, seq)))
    modes.append({"index": 0, "name": "fallback", "passes": 1, "slots": (0,),
                  "tmin": 0, "tmax": 0, "policy": TEMP_POLICY_ADVISORY, "fallback": True})
    for band_no, (desc_idx, lo, hi) in enumerate(bands, start=1):
        slots = (2 * (band_no - 1), 2 * (band_no - 1) + 1)
        name = f"b5e3_{lo}"
        body = _mode_body(instance, band_no, name, 2, slots, lo, hi, TEMP_POLICY_REJECT, seq)
        mode_packets.append(_packet(0, 0xAE, body))
        modes.append({"index": band_no, "name": name, "passes": 2, "slots": slots,
                      "descriptor": desc_idx, "tmin": lo, "tmax": hi,
                      "policy": TEMP_POLICY_REJECT})

    # Legacy required singletons.
    sys = bytearray(22)
    struct.pack_into("<H", sys, 0, 0)  # no Telink enum value; config-driven path ignores it
    sys[2] = 0x01  # BLE
    sys[3] = 0x01 | 0x40  # PWR_PIN | PWR_PIN_ACTIVE_LOW
    sys[4] = PINS["pwr"]
    sys[20] = 0xFF
    sys[21] = 0xFF
    man = bytes(22)
    pwr = bytes(30)

    disp = bytearray(46)
    disp[0] = instance
    disp[1] = DISPLAY_TECH_E_PAPER
    struct.pack_into("<H", disp, 2, PANEL_IC_UNDEFINED)
    struct.pack_into("<H", disp, 4, FRAME_WIDTH)
    struct.pack_into("<H", disp, 6, FRAME_HEIGHT)
    disp[15] = PINS["reset"]
    disp[16] = PINS["busy"]
    disp[17] = PINS["dc"]
    disp[18] = PINS["cs"]
    disp[19] = PINS["data"]
    disp[20] = 0  # partial_update_support: none
    disp[21] = COLOR_SCHEME_BWRY
    disp[22] = TRANSMISSION_MODE_DIRECT_WRITE
    disp[23] = PINS["clk"]
    disp[24] = 0xFF  # cs_pin_2

    panel = bytearray(13)
    panel[0] = instance
    panel[1] = 0x01 | 0x02  # BUSY_USABLE | LUT_SUPPORTED
    panel[2] = 1  # BUSY idle high
    struct.pack_into("<H", panel, 3, 45000)
    struct.pack_into("<H", panel, 5, 0)
    panel[7:11] = bytes((0, 1, 2, 3))
    panel[11] = 1 + len(bands)  # mode_count
    panel[12] = 0  # sleep sequence empty; each pass sequence ends with 0x07 0xA5
    panel_tail = struct.pack("<BHHBBBB", 1, 0x0437, 1, 0, 0, 0, 0)
    panel_tail = panel_tail[:7] + bytes((0, 45))  # lut_family NONE, busy_timeout_s 45

    bodies = [
        (0x01, bytes(sys)),
        (0x02, man),
        (0x04, pwr),
        (0x20, bytes(disp)),
        (0xB1, bytes(panel) + panel_tail),
    ]
    for pkt in slot_packets:
        bodies.append((0xAF, pkt[4:]))
    for pkt in mode_packets:
        bodies.append((0xAE, pkt[4:]))
    numbered: list[bytes] = []
    for i, (pid, body) in enumerate(bodies):
        numbered.append(_packet(i, pid, body))
    blob_body = bytes((0, 0, OPEN_DISPLAY_CONFIG_VERSION)) + b"".join(numbered)
    blob = blob_body + struct.pack("<H", _crc16(blob_body))
    return B5E3Config(blob=blob, packets=tuple(numbered), slot_raw=tuple(raw_slots),
                      modes=tuple(modes), sequence=seq, size=len(blob))
