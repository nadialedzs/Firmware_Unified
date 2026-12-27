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
