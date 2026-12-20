"""VM201 binary protocol framing and state decoding."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Literal

STX = 0x02
ETX = 0x03
CMD_AUTH_REQUIRED = 0x58
CMD_USERNAME = 0x55
CMD_PASSWORD = 0x57
CMD_AUTH_OK = 0x4C
CMD_DISCONNECT = 0x43
CMD_CHANNEL_NAME = 0x4E
CMD_STATUS_REQUEST = 0x52
CMD_STATUS_PUSH = 0x53

ChecksumMode = Literal["twos", "sum"]


class Vm201ProtocolError(Exception):
    """The VM201 returned invalid binary protocol data."""


def sanitize_ascii(value: str, length: int) -> bytes:
    if length <= 0:
        raise ValueError("length must be positive")
    cleaned = "".join(char for char in value if 0x20 <= ord(char) <= 0x7E)[:length]
    return cleaned.encode("ascii").ljust(length, b"\x00")


def compute_checksum(body: bytes, mode: ChecksumMode) -> int:
    total = sum(body)
    return (-total) & 0xFF if mode == "twos" else total & 0xFF


def build_frame(
    command: int, payload: bytes = b"", mode: ChecksumMode = "twos"
) -> bytes:
    if not 0 <= command <= 0xFF:
        raise ValueError("command must fit in one byte")
    size = 5 + len(payload)
    if size > 0xFF:
        raise ValueError("frame payload is too large")
    body = bytes((STX, size, command)) + payload
    return body + bytes((compute_checksum(body, mode), ETX))


def expected_frame_size(frame: bytes) -> int:
    return frame[1]


def checksum_matches(frame: bytes, mode: ChecksumMode) -> bool:
    return len(frame) >= 5 and frame[-2] == compute_checksum(frame[:-2], mode)


def detect_checksum(frame: bytes) -> ChecksumMode | None:
    if checksum_matches(frame, "twos"):
        return "twos"
    if checksum_matches(frame, "sum"):
        return "sum"
    return None


def extract_frames(buffer: bytearray) -> Iterator[bytes]:
    while True:
        start = buffer.find(bytes((STX,)))
        if start < 0:
            buffer.clear()
            return
        if start:
            del buffer[:start]
        end = buffer.find(bytes((ETX,)), 1)
        if end < 0:
            return
        frame = bytes(buffer[: end + 1])
        del buffer[: end + 1]
        if len(frame) < 5:
            continue
        declared = expected_frame_size(frame)
        if declared != len(frame) and frame[2] != CMD_CHANNEL_NAME:
            continue
        yield frame

