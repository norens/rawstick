"""CRSF, the language ExpressLRS modules speak over a serial port: sticks go out as sixteen
channels, telemetry comes back.

Adapted from autonomous-drone (MIT, see THIRD-PARTY-NOTICES.md). The meaning of the fields was
checked against ExpressLRS 3.6.4 and Betaflight 2026.6.2.
"""

import struct

SYNC, TO_MODULE = 0xC8, 0xEE
STARTS = (SYNC, TO_MODULE, 0xEA)  # what a frame may begin with
MOST_BYTES = 64
BATTERY, LINK, CHANNELS, ATTITUDE, FLIGHT_MODE = 0x08, 0x14, 0x16, 0x1E, 0x21
MSP_ASK, MSP_ANSWER = 0x7A, 0x7B
TIMING = 0x3A  # the module says when it wants the next sticks, with every frame it gets
CHANNEL_COUNT, CHANNEL_BITS = 16, 11
LOWEST, MIDDLE, HIGHEST = 172, 992, 1811  # 988, 1500 and 2012 microseconds
STEP_US = 1024 / (HIGHEST - LOWEST)

POWER_MW = (0, 10, 25, 100, 500, 1000, 2000, 250, 50)
# expresslrs_RFrates_e of ExpressLRS 3.6.4. Other versions may number them differently.
RATES = ("4 Hz", "25 Hz", "50 Hz", "100 Hz", "100 Hz 8ch", "150 Hz", "200 Hz", "250 Hz",
         "333 Hz 8ch", "500 Hz", "D250", "D500", "F500", "F1000", "D50", "200 Hz 8ch",
         "DK500", "K1000", "K1000 900 MHz", "K1000 900 MHz 8ch")


def crc8(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc << 1 ^ (0xD5 if crc & 0x80 else 0)) & 0xFF
    return crc


def frame(kind, payload, start=SYNC):
    body = bytes((kind,)) + payload
    return bytes((start, len(body) + 1)) + body + bytes((crc8(body),))


def channel(us):
    """The channel value for a servo pulse of so many microseconds, as Betaflight counts it."""
    return max(LOWEST, min(HIGHEST, round(MIDDLE + (us - 1500.0) / STEP_US)))


def microseconds(value):
    """channel() backwards."""
    return 1500.0 + (value - MIDDLE) * STEP_US


def channels_frame(values):
    """The frame that tells the module where all the sticks and switches are."""
    if len(values) != CHANNEL_COUNT:
        raise ValueError(f"CRSF has {CHANNEL_COUNT} channels, not {len(values)}")
    bits = 0
    for i, value in enumerate(values):
        if not 0 <= value < 1 << CHANNEL_BITS:
            raise ValueError(f"channel {i + 1} can't be {value}")
        bits |= value << (CHANNEL_BITS * i)
    return frame(CHANNELS, bits.to_bytes(CHANNEL_COUNT * CHANNEL_BITS // 8, "little"), TO_MODULE)


class Reader:
    """Finds the frames in what a serial port delivers, in whatever pieces it comes."""

    def __init__(self):
        self._waiting = bytearray()
        self.damaged = 0  # frames that failed their checksum

    def feed(self, data):
        """The type and payload of each whole frame there is by now."""
        waiting = self._waiting
        waiting += data
        while len(waiting) >= 2:
            size = waiting[1] + 2
            if waiting[0] not in STARTS or not 4 <= size <= MOST_BYTES:
                del waiting[0]
                continue
            if len(waiting) < size:
                return
            body, check = bytes(waiting[2 : size - 1]), waiting[size - 1]
            if crc8(body) != check:
                self.damaged += 1
                del waiting[0]  # the true start may be inside what looked like a frame
                continue
            del waiting[:size]
            yield body[0], body[1:]


def _dbm(byte):
    """TBS's specification has dBm without the minus, ExpressLRS sends a signed byte. 0 is none."""
    return (byte - 256 if byte > 127 else -byte) or None


def telemetry(kind, payload):
    """What a frame says, as (what, value), or None if it says nothing we use."""
    if kind == BATTERY and len(payload) >= 8:
        volts, amps = struct.unpack(">Hh", payload[:4])
        return "battery", {"volts": volts / 10, "amps": amps / 10,
                           "mah": int.from_bytes(payload[4:7], "big"), "percent": payload[7]}
    if kind == LINK and len(payload) >= 10:
        up1, up2, up_quality, up_snr, antenna, rate, power, down, down_quality, down_snr = (
            struct.unpack(">BBBbBBBBBb", payload[:10]))
        return "link", {
            "up_quality": up_quality, "up_dbm": [_dbm(up1), _dbm(up2)], "up_snr": up_snr,
            "antenna": antenna, "rate": RATES[rate] if rate < len(RATES) else f"unknown ({rate})",
            "power_mw": POWER_MW[power] if power < len(POWER_MW) else None,
            "down_quality": down_quality, "down_dbm": _dbm(down), "down_snr": down_snr}
    if kind == ATTITUDE and len(payload) >= 6:  # pitch, roll, yaw in rad
        return "attitude", [v / 10000 for v in struct.unpack(">hhh", payload[:6])]
    if kind == TIMING and len(payload) >= 11 and payload[2] == 0x10:  # both in steps of 0.1 us
        every, late = struct.unpack(">Ii", payload[3:11])
        return "timing", {"interval_us": every / 10, "offset_us": late / 10}
    if kind == FLIGHT_MODE:
        name = payload.split(b"\0")[0].decode("ascii", "replace")
        # With its motors off, Betaflight puts * behind the mode if it is ready to start them,
        # ! if it refuses to, and ? if only its GPS rescue isn't ready. !FS! is failsafe: whether
        # the motors run isn't said, so take the worse.
        if name == "!FS!" or not name.endswith(("*", "!", "?")):
            return "mode", {"name": name, "armed": True, "refuses": False}
        return "mode", {"name": name[:-1], "armed": False, "refuses": name.endswith("!")}
    return None


# ---- Questions to Betaflight: MSP inside CRSF ----
# Only these can be asked, and none of them changes anything on the drone. Numbers and fields are
# from msp_protocol.h, msp.c, msp_shared.c and runtime_config.c of Betaflight 2026.6.2.
QUESTIONS = {"variant": 2, "version": 3, "craft": 10, "status": 150, "escs": 139}
REFUSALS = ("NOGYRO", "FAILSAFE", "RXLOSS", "NOT_DISARMED", "BOXFAILSAFE", "RUNAWAY", "CRASH",
            "THROTTLE", "ANGLE", "BOOTGRACE", "NOPREARM", "LOAD", "CALIB", "CLI", "CMS", "BST", "MSP",
            "PARALYZE", "GPS", "RESCUE_SW", "DSHOT_TELEM", "REBOOT_REQD", "DSHOT_BBANG", "NO_ACC_CAL",
            "MOTOR_PROTO", "FLIP_SWITCH", "ALT_HOLD_SW", "POS_HOLD_SW", "AUTOPILOT_SW", "ARM_SWITCH")
_FIRST, _FAILED, _VERSION_1 = 0x10, 0x80, 1 << 5


def question(what):
    """The frame that asks Betaflight for one of QUESTIONS, as if from a radio."""
    return frame(MSP_ASK, bytes((SYNC, 0xEA, _FIRST | _VERSION_1, 0, QUESTIONS[what])), TO_MODULE)


class Answers:
    """Puts together the answers to question(), which come in pieces."""

    def __init__(self):
        self._command, self._size, self._data, self._next = None, 0, b"", 0

    def feed(self, payload):
        """(what, value) when an answer is whole, else None."""
        if len(payload) < 4:
            return None
        status, piece = payload[2], payload[3:]
        if status & _FIRST:
            self._command = None
            if len(piece) < 2 or status & (_FAILED | 0x60) != _VERSION_1 or piece[0] == 0xFF:
                return None
            self._size, self._command, self._data = piece[0], piece[1], piece[2:]
        elif self._command is None or status & 0x0F != self._next:
            self._command = None  # a piece was lost
            return None
        else:
            self._data += piece
        self._next = (status + 1) & 0x0F
        if len(self._data) < self._size:
            return None
        command, self._command = self._command, None
        what = next((name for name, number in QUESTIONS.items() if number == command), None)
        try:
            return what and (what, _answer(what, self._data[: self._size]))
        except (struct.error, IndexError):  # shorter than this version of Betaflight makes it
            return None


def _answer(what, data):
    if what in ("variant", "craft"):
        return data.decode("ascii", "replace")
    if what == "version":  # 2026.6.2 comes as 26, 6, 2, and 4.5.1 as it is
        return f"{data[0] + 2000 if data[0] > 20 else data[0]}.{data[1]}.{data[2]}"
    if what == "escs":
        found = []
        for i in range(data[0]):
            rpm, invalid, heat, volts, amps, used = struct.unpack_from("<IHBHHH", data, 1 + 13 * i)
            found.append({"rpm": rpm, "invalid_percent": invalid / 100, "celsius": heat,
                          "volts_raw": volts, "amps_raw": amps, "mah": used})
        return found
    loop, i2c, sensors, modes, profile, load, _, rates = struct.unpack_from("<HHHIBHBB", data)
    at = 16 + (data[15] & 0x0F)  # more mode bits, which we don't need
    count, flags = struct.unpack_from("<BI", data, at)
    # Another version may number the reasons differently, and then their number is different too.
    named = count == len(REFUSALS)
    refuses = [REFUSALS[i] if named else f"reason {i}" for i in range(count) if flags >> i & 1]
    value = {"refuses": refuses, "loop_us": loop, "i2c_errors": i2c, "sensors": sensors,
             "modes": modes, "pid_profile": profile + 1, "rate_profile": rates + 1, "load_percent": load}
    if len(data) >= at + 8:
        reboot, heat = struct.unpack_from("<BH", data, at + 5)
        value |= {"reboot_needed": bool(reboot & 1), "celsius": heat}
    return value
