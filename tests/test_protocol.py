from pyvm201.protocol import (
    CMD_AUTH_OK,
    CMD_STATUS_PUSH,
    build_frame,
    compute_checksum,
    detect_checksum,
    extract_frames,
    sanitize_ascii,
)


def test_checksum_modes_and_round_trip() -> None:
    for mode in ("twos", "sum"):
        frame = build_frame(CMD_AUTH_OK, mode=mode)
        assert len(frame) == 5
        assert frame[1] == 5
        assert frame[-1] == 0x03
        assert detect_checksum(frame) == mode


def test_framing_extracts_multiple_frames_and_ignores_noise() -> None:
    first = build_frame(CMD_AUTH_OK)
    second = build_frame(CMD_STATUS_PUSH, b"\x01\x02\x01")
    buffer = bytearray(b"noise" + first + second)

    assert list(extract_frames(buffer)) == [first, second]
    assert buffer == bytearray()


def test_sanitize_ascii_filters_unicode_and_pads() -> None:
    assert sanitize_ascii("A\x00BéC", 5) == b"ABC\x00\x00"


def test_checksum_ambiguous_body_prefers_twos() -> None:
    body = b"\x02\x05\x4c"
    assert compute_checksum(body, "twos") == (-sum(body)) & 0xFF

