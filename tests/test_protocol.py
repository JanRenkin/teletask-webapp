from app import protocol
from app.protocol import Command, Function


def test_event_frame_matches_reference_capture():
    # Captured MICROS+ event from the reference implementation: relay 3 off
    assert protocol.event(Function.RELAY, 3, 0) == bytes.fromhex("02 09 10 01 01 00 03 00 00 20")


def test_set_frame_encodes_two_byte_output_number_and_checksum():
    message = protocol.set_state(Function.DIMMER, 300, 60)
    assert message == bytes([2, 8, 7, 1, 2, 1, 44, 60, (2 + 8 + 7 + 1 + 2 + 1 + 44 + 60) & 0xFF])


def test_log_and_keep_alive_frames():
    assert protocol.log(Function.RELAY) == bytes([2, 5, 3, 1, 255, (2 + 5 + 3 + 1 + 255) & 0xFF])
    assert protocol.keep_alive() == bytes([2, 4, 11, 1, 18])


def test_parser_handles_acks_split_frames_and_garbage():
    parser = protocol.Parser()
    raw = protocol.event(Function.DIMMER, 5, 70)
    assert parser.feed(bytes([0x0A, 0xFF]) + raw[:4]) == ["ack"]
    items = parser.feed(raw[4:])
    assert items == [(Command.EVENT, raw[3:-1])]
    assert protocol.parse_event(items[0][1]) == protocol.Event(Function.DIMMER, 5, 70)


def test_parser_skips_frame_with_bad_checksum():
    bad = bytearray(protocol.event(Function.RELAY, 1, 255))
    bad[-1] ^= 1
    good = protocol.event(Function.RELAY, 2, 255)
    assert [protocol.parse_event(p) for _, p in protocol.Parser().feed(bytes(bad) + good)] == [
        protocol.Event(Function.RELAY, 2, 255)
    ]
