import struct

import pytest

import crsf


def test_checksum_and_packing_match_the_specification():
    assert crsf.crc8(b"123456789") == 0xBC  # the published check value of CRC-8/DVB-S2
    made = crsf.channels_frame([992] * 16)
    assert made[:3] == bytes((0xEE, 24, 0x16)) and len(made) == 26
    assert made[3:25] == bytes.fromhex("e0031ff8c0073ef0810f7ce0031ff8c0073ef0810f7c")
    for wrong in ([992] * 15, [992] * 15 + [2048], [-1] + [992] * 15):
        with pytest.raises(ValueError):
            crsf.channels_frame(wrong)


def test_channels_and_microseconds():
    assert [crsf.channel(us) for us in (0, 988, 1500, 2012, 9999)] == [172, 172, 992, 1811, 1811]
    assert abs(crsf.microseconds(crsf.channel(1200)) - 1200) < 1


def test_reader_finds_frames_in_pieces_noise_and_damage():
    good, bad = crsf.frame(0x21, b"ANGL*\0", 0xEA), bytearray(crsf.frame(0x21, b"AIR\0"))
    bad[4] ^= 1
    reader, got = crsf.Reader(), []
    for byte in b"ESP boot log\xc8\xff" + good + bytes(bad) + good + good[:5]:
        got += reader.feed(bytes((byte,)))
    assert got == [(0x21, b"ANGL*\0")] * 2 and reader.damaged >= 1
    assert list(reader.feed(good[5:])) == [(0x21, b"ANGL*\0")]


def test_link():
    # ExpressLRS sends dBm as a signed byte, TBS's specification without the minus.
    for up, down in ((256 - 60, 256 - 71), (60, 71)):
        what, link = crsf.telemetry(crsf.LINK, struct.pack(
            ">BBBbBBBBBb", up, 0, 99, -5, 1, 7, 2, down, 88, 9))
        assert what == "link" and link == {
            "up_quality": 99, "up_dbm": [-60, None], "up_snr": -5, "antenna": 1, "rate": "250 Hz",
            "power_mw": 25, "down_quality": 88, "down_dbm": -71, "down_snr": 9}
    strange = crsf.telemetry(crsf.LINK, bytes((0, 0, 0, 0, 0, 200, 200, 0, 0, 0)))[1]
    assert strange["rate"] == "unknown (200)" and strange["power_mw"] is None


def test_battery_and_attitude():
    assert crsf.telemetry(crsf.BATTERY, bytes.fromhex("0029 000f 000102 37")) == (
        "battery", {"volts": 4.1, "amps": 1.5, "mah": 258, "percent": 55})
    assert crsf.telemetry(crsf.ATTITUDE, struct.pack(">hhh", 1000, -2000, 0)) == (
        "attitude", [0.1, -0.2, 0.0])


@pytest.mark.parametrize("text, name, armed, refuses", [
    (b"ANGL*\0", "ANGL", False, False), (b"ANGL!\0", "ANGL", False, True),
    (b"ANGL?\0", "ANGL", False, False), (b"ANGL\0", "ANGL", True, False),
    (b"!FS!\0", "!FS!", True, False)])
def test_flight_mode(text, name, armed, refuses):
    assert crsf.telemetry(crsf.FLIGHT_MODE, text) == (
        "mode", {"name": name, "armed": armed, "refuses": refuses})


def test_short_and_unknown_frames_say_nothing():
    for kind in (crsf.BATTERY, crsf.LINK, crsf.ATTITUDE, 0x3A):
        assert crsf.telemetry(kind, b"\1\2") is None


def pieces(command, data, first=0, size=58):
    """An answer as Betaflight sends it: sendMspReply() of msp_shared.c."""
    data, seq, out = bytes((len(data), command)) + data, first, []
    while data or not out:
        status = 0x20 | seq & 15 | (0x10 if not out else 0)
        out.append(bytes((0xEA, 0xC8, status)) + data[: size - 1])
        data, seq = data[size - 1 :], seq + 1
    return out


STATUS = bytes.fromhex("7d00 0000 2100 03000000 01 0c00 04 02 01 00 1e 80001000 01 2b00 04 03 00")


def test_questions_only_read_and_look_like_a_radio():
    assert crsf.question("status") == crsf.frame(0x7A, bytes((0xC8, 0xEA, 0x30, 0, 150)), 0xEE)
    # Read commands of msp_protocol.h. Adding one that writes has to be a decision, not a slip.
    assert set(crsf.QUESTIONS.values()) == {2, 3, 10, 139, 150}
    with pytest.raises(KeyError):
        crsf.question("reboot")


def test_answers_whole_and_in_pieces():
    escs = bytes((4,)) + b"".join(struct.pack("<IHBHHH", 20000 + i, 125, 30, 4, 5, 6) for i in range(4))
    answers = crsf.Answers()
    for size in (58, 12, 6):
        for first in (0, 14):  # the count goes round from 15 to 0
            *rest, last = pieces(139, escs, first, size)
            assert all(answers.feed(p) is None for p in rest)
            what, got = answers.feed(last)
            assert what == "escs" and [e["rpm"] for e in got] == [20000, 20001, 20002, 20003]
            assert got[0]["invalid_percent"] == 1.25 and got[3]["mah"] == 6
    say = lambda command, data: answers.feed(pieces(command, data)[0])
    assert say(2, b"BTFL") == ("variant", "BTFL") and say(10, b"") == ("craft", "")
    assert say(3, bytes((26, 6, 2)) + b"\x082026.6.2") == ("version", "2026.6.2")
    assert say(3, bytes((4, 5, 1))) == ("version", "4.5.1")


def test_status_says_why_it_refuses():
    what, status = crsf.Answers().feed(pieces(150, STATUS)[0])
    assert what == "status" and status == {
        "refuses": ["THROTTLE", "DSHOT_TELEM"], "loop_us": 125, "i2c_errors": 0, "sensors": 33,
        "modes": 3, "pid_profile": 2, "rate_profile": 3, "load_percent": 12, "reboot_needed": True,
        "celsius": 43}
    other = STATUS.replace(b"\x1e\x80", b"\x1a\x80")  # a version with fewer reasons
    assert crsf.Answers().feed(pieces(150, other)[0])[1]["refuses"] == ["reason 7", "reason 20"]


def test_a_broken_answer_says_nothing():
    first, second, third = pieces(150, STATUS, size=12)[:3]
    answers = crsf.Answers()
    assert answers.feed(second) is None  # without its start
    assert answers.feed(first) is None and answers.feed(third) is None  # one is lost
    assert answers.feed(pieces(150, STATUS, size=12)[1]) is None
    failed = bytearray(pieces(2, b"\2")[0])
    failed[2] |= 0x80
    for bad in (b"", b"\xea\xc8\x30", bytes(failed), pieces(150, STATUS[:9])[0], pieces(139, b"\4")[0],
                pieces(99, b"abc")[0], b"\xea\xc8\x30\xff\x96\x10\x27"):
        assert crsf.Answers().feed(bad) is None
