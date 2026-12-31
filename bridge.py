# /// script
# requires-python = ">=3.11"
# dependencies = ["pyserial"]
# ///
"""Connects the page to a real drone: sticks go out over the ELRS module, telemetry comes back.

Motors decides here, not in the page, when the motors may start and when they have to stop. Without
other limits in config.toml they run for a few seconds at low throttle: for the bench, without propellers.
Runs on the computer that has the module, and listens on that computer only.
"""

import json
import math
import re
import signal
import sys
import threading
import time
import tomllib
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import SimpleQueue

import crsf

VERSION = "0.7 Waiting Room"  # a joke that is true: it waits for the module as long as it takes
PORT = 8075
LOGS = Path(__file__).with_name("logs")
HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
LOW, MIDDLE, HIGH = 1000.0, 1500.0, 2000.0
BENCH = {"roll": 0.4, "pitch": 0.4, "yaw": 0.5, "throttle": 0.2}  # share of the full stick, unless config.toml says more
PAGE_GONE_S = 0.5  # without news from the page the motors stop and the sticks go to the middle
PROGRAM_GONE_S = 0.5  # the same for a program, when it is the one that flies
OTHER_PAGE_S = 3.0  # a page in the background asks only once a second
RUN_S = 15
NO_LIMIT_S = 86400  # no time limit: a day, so that "seconds left" stays a number for programs
ANSWER_S = 2.0  # how long the drone has to answer a question
QUIET_S = 30.0  # after no answer it isn't asked by itself for so long
STOPPED = "the program asked to stop"
TWICE = "this page is open twice, close the other one"
START_S = 2.0  # by then telemetry has to say that the motors run
LEAST_LINK = 70  # percent
NO_BATTERY_V = 2.0  # less than any battery: the drone runs on USB
MODE_S = 1.5  # how long the drone has to say that it changed its flight mode
MODES = {"angle": {"ANGL"}, "horizon": {"HOR"}, "acro": {"ACRO", "AIR"}}  # Betaflight's names in telemetry
LEVEL_RAD = 0.45  # it starts only when it lies about flat


@dataclass(frozen=True)
class Setup:
    """How the drone is set up, from config.toml. What it doesn't say about limits is for the bench."""

    channels: str  # Betaflight's map, such as TREA
    arm: int  # AUX channels, from 1
    angle: int
    port: str = ""
    baud: int = 115200
    name: str = ""
    horizon: int | None = None  # µs on the channel of angle, which itself is at 2000
    acro: int | None = None
    max_throttle: float = BENCH["throttle"] * 100  # percent of the full stick
    max_tilt: float = BENCH["roll"] * 100
    max_yaw: float = BENCH["yaw"] * 100
    max_seconds: float = RUN_S  # 0 is no limit
    start_flat: bool = True

    def __post_init__(self):
        if type(self.channels) is not str or sorted(self.channels) != list("AERT"):
            raise ValueError('channels must be the letters A, E, T and R in some order, like "AETR"')
        if any(type(aux) is not int or not 1 <= aux <= 12 for aux in (self.arm, self.angle)):
            raise ValueError("arm and angle must be AUX numbers from 1 to 12")
        if self.arm == self.angle:
            raise ValueError("arm and angle can't be the same AUX channel")
        us = list(self.modes().values())
        if any(type(v) is not int or not LOW <= v <= HIGH for v in us):
            raise ValueError("horizon and acro must be whole numbers from 1000 to 2000, in µs")
        if any(abs(a - b) < 200 for i, a in enumerate(us) for b in us[:i]):
            raise ValueError("angle (2000), horizon and acro must be at least 200 µs apart")
        if type(self.port) is not str or type(self.baud) is not int or self.baud <= 0:
            raise ValueError("port must be text and baud a number")
        if type(self.name) is not str:
            raise ValueError("name must be text")
        if any(type(v) not in (int, float) or not 0 < v <= 100
               for v in (self.max_throttle, self.max_tilt, self.max_yaw)):
            raise ValueError("max_throttle, max_tilt and max_yaw must be over 0 and up to 100, in percent")
        if type(self.max_seconds) not in (int, float) or not 0 <= self.max_seconds <= NO_LIMIT_S:
            raise ValueError("max_seconds must be a number of seconds, or 0 for no limit")
        if type(self.start_flat) is not bool:
            raise ValueError("start_flat must be true or false")

    def limits(self):
        """How far each stick goes, as a share of the full stick."""
        return {"roll": self.max_tilt / 100, "pitch": self.max_tilt / 100, "yaw": self.max_yaw / 100,
                "throttle": self.max_throttle / 100}

    def bench(self):
        """Whether it can't leave the bench. Else a stop is a fall, so a doubt only warns."""
        return self.max_throttle <= BENCH["throttle"] * 100 and 0 < self.max_seconds <= RUN_S

    def modes(self):
        """The flight modes this drone has, and where each is on the channel of angle, in µs."""
        said = {"angle": int(HIGH), "horizon": self.horizon, "acro": self.acro}
        return {mode: us for mode, us in said.items() if us is not None}

    def places(self):
        """What is on which channel, counted from 0."""
        names = {"A": "roll", "E": "pitch", "T": "throttle", "R": "yaw"}
        return {names[letter]: i for i, letter in enumerate(self.channels)} | {
            "arm": 3 + self.arm, "angle": 3 + self.angle}


def read_setup(path, wanted=None):
    """The drone that the file describes. When there are several, `wanted` has to name one: with the
    channels of another drone the sticks would do the wrong things, so it never guesses."""
    try:
        with open(path, "rb") as file:
            said = tomllib.load(file)
        drones = {name: value for name, value in said.items() if isinstance(value, dict)}
        if drones:
            shared = {key: value for key, value in said.items() if key not in drones}
            if extra := shared.keys() - {"port", "baud"}:
                raise ValueError(f"{', '.join(sorted(extra))} must be inside a [drone]")
            # All of them, so that a mistake shows before the day that drone is needed.
            setups = [Setup(**{**shared, **value, "name": name}) for name, value in drones.items()]
        else:
            setups = [Setup(**said)]
        found = [s for s in setups if wanted in (None, s.name)]
        if len(found) != 1:
            names = ", ".join(s.name or "one without a name" for s in setups)
            raise ValueError(f"which drone? Start with its name: bridge.py NAME. Here: {names}")
        return found[0]
    except FileNotFoundError:
        sys.exit(f"{path} isn't there. Copy config.example.toml to it and make it match your drone: "
                 "with the wrong channels the sticks would do the wrong things.")
    except (ValueError, TypeError) as problem:  # TOML's own errors are ValueErrors
        sys.exit(f"{path}: {problem}")


def clean(said, limits=BENCH):
    """The sticks a page asked for, within limits. Anything that isn't a number counts as 0."""
    sticks = {}
    for name, most in limits.items():
        value = said.get(name, 0) if isinstance(said, dict) else 0
        good = type(value) in (int, float) and abs(value) < 1e9  # false for NaN too
        value = max(-1.0, min(1.0, value)) if good else 0.0
        sticks[name] = (max(0.0, value) if name == "throttle" else value) * most
    return sticks


def fresh(heard, what, now, most_s=1.0):
    when, value = heard.get(what, (-math.inf, None))
    return value if now - when < most_s else None


class Motors:
    """Whether the arm channel is high. On the bench any doubt stops the motors, in flight it only warns.
    After any stop the page has to let go of its button before they can start again."""

    def __init__(self, seconds=RUN_S, flat=True, bench=True):
        self.run_s, self.flat, self.bench = seconds or NO_LIMIT_S, flat, bench
        self.until = None  # when they stop by themselves
        self.let_go = False
        self.why = ""
        self.wished = {"angle": -math.inf}  # flight mode: when it was last asked for
        self.refused = False  # why they didn't start, rather than why they stopped

    def stop(self, why):
        """And the button has to be let go before the next start."""
        if self.until is not None:
            self.why, self.refused = why, False
        self.until, self.let_go = None, False

    def refuse(self, why):
        if why != self.why:  # else it is what stopped them just now
            self.why, self.refused = why, True

    def step(self, now, asked, throttle, heard, mode="angle"):
        """`asked` is None when the page has gone quiet, which doesn't count as letting go.
        `heard` is what telemetry said, as what: (when, value)."""
        if asked is None:
            self.stop("the page went quiet")
            return False
        self.wished = (self.wished if self.until is not None else {}) | {mode: now}
        if not asked:
            self.until, self.let_go = None, True
            if self.refused and self.why not in self.against(now, throttle, heard):
                self.why = ""  # it is over; what stopped running motors stays
            return False
        why = next(iter(self.against(now, throttle, heard)), "")
        if self.until is None and self.let_go and not why:
            self.until = now + self.run_s
        if self.until is not None and now >= self.until:
            why = f"{self.run_s:g} seconds are over"
        if why and (self.until is not None or self.let_go):
            self.refused = self.until is None
            self.until, self.why = None, why
        elif self.until is not None:
            self.why = ""
        self.let_go = False
        return self.until is not None

    def doubts(self, now, heard):
        """What makes it unsure that the drone hears us and does what it is asked for."""
        link, mode, attitude = (fresh(heard, what, now) for what in ("link", "mode", "attitude"))
        running = self.until is not None
        why = []
        if not link or link["up_quality"] < LEAST_LINK:
            why.append("the link is weak or gone")
        if mode is None or attitude is None:
            why.append("the drone's telemetry stopped")
        # While they run the mode may change, and telemetry says so a little later.
        wished = max(self.wished, key=self.wished.get)
        allowed = [m for m, at in self.wished.items() if m == wished or running and now - at < MODE_S]
        if mode and not any(mode["name"] in MODES[m] for m in allowed):
            why.append(f"the drone isn't in {wished.capitalize()} mode")
        return why

    def warnings(self, now, heard):
        """The doubts that don't stop running motors, because the drone would fall."""
        return [] if self.bench or self.until is None else self.doubts(now, heard)

    def against(self, now, throttle, heard):
        """Every reason why the motors may not start, or may not go on if they run."""
        mode, attitude = fresh(heard, "mode", now), fresh(heard, "attitude", now)
        running = self.until is not None
        why = self.doubts(now, heard) if self.bench or not running else []
        if running:
            if mode and not mode["armed"] and now > self.until - self.run_s + START_S:
                why.append("the drone itself didn't start the motors, or stopped them")
            return why
        if mode and mode["armed"]:
            why.append("the drone says its motors are on already")
        if mode and mode["refuses"]:
            because = ", ".join((fresh(heard, "status", now, 4) or {"refuses": []})["refuses"])
            battery = fresh(heard, "battery", now, 4)
            if "DSHOT_TELEM" in because and battery and battery["volts"] < NO_BATTERY_V:
                because += " (no battery, the motors have no power)"
            why.append("the drone itself refuses to start" + (f": {because}" if because else ""))
        if self.flat and attitude and max(abs(attitude[0]), abs(attitude[1])) > LEVEL_RAD:
            why.append("lay the drone flat")
        if throttle > 0:
            why.append("the throttle isn't at zero")
        return why


def channels(setup, sticks, armed=False, mode="angle"):
    us, place = [LOW] * crsf.CHANNEL_COUNT, setup.places()
    for stick in ("roll", "pitch", "yaw"):
        us[place[stick]] = MIDDLE + 500 * sticks[stick]
    us[place["throttle"]] = LOW + 1000 * sticks["throttle"]
    us[place["angle"]] = setup.modes()[mode]
    us[place["arm"]] = HIGH if armed else LOW
    return [crsf.channel(v) for v in us]


class Drone:
    def __init__(self, setup, note=lambda what, value: None):
        self.setup = setup
        self.about = {"version": VERSION, "drone": setup.name, "places": setup.places(), "limits": setup.limits(),
                      "modes": setup.modes(), "seconds": setup.max_seconds, "bench": setup.bench()}
        note("setup", self.about)
        self.note, self.noted = note, {}  # note() writes to the log; what it was told last
        self.lock = threading.Lock()
        self.sticks, self.asked_at = clean({}), -math.inf
        self.start = False
        self.motors = Motors(setup.max_seconds, setup.start_flat, setup.bench())
        self.page, self.pages = None, {}  # who has the sticks, and when each page last asked
        self.mode = "angle"  # the flight mode the page wants
        self.by_program = False  # the page lets a program move the sticks
        self.programs = {}  # name: (when it last spoke, its sticks, whether it wants a stop)
        self.heard = {}  # what: (when, value)
        self.no_module = "looking for the module"  # why there is none now, or nothing
        self.answers = crsf.Answers()
        self.asks, self.asked, self.tries = deque(), None, 0  # questions; the open one: (what, when)
        self.quiet_until = -math.inf
        self.unanswered = []
        self.sent = channels(setup, self.sticks)
        self.frames = deque(maxlen=40)  # the last ones that came
        self.kinds = {}  # type: (how many came, when the last one came, its payload)
        self.written, self.read, self.damaged = 0, 0, 0  # frames, bytes, frames
        self.sent_at, self.gaps = None, deque(maxlen=1000)  # s between the frames we sent

    def ask(self, said):
        now = time.monotonic()
        page = str(said.get("page", ""))[:40] if isinstance(said, dict) else ""
        with self.lock:
            self.pages = {p: t for p, t in self.pages.items() if now - t < OTHER_PAGE_S} | {page: now}
            if self.motors.until is not None and page != self.page:
                return  # while the motors run only the page that started them is obeyed
            by_program = isinstance(said, dict) and said.get("source") == "program"
            if by_program != self.by_program:
                self.motors.stop("somebody else got the sticks")
            self.by_program = by_program
            self.page, self.sticks, self.asked_at = page, clean(said, self.setup.limits()), now
            # A program always flies in Angle: it hears the drone too seldom to level it by itself.
            mode = said.get("mode") if isinstance(said, dict) and not by_program else None
            self.mode = mode if type(mode) is str and mode in self.setup.modes() else "angle"
            self.start = isinstance(said, dict) and said.get("motors") is True
            if isinstance(said, dict) and said.get("question") is True and not self.asks:
                self.asks.extend(crsf.QUESTIONS)
                self.unanswered = []

    def steer(self, name, said):
        """A program's sticks. It can stop the motors, whoever flies, but never start them."""
        now, stop = time.monotonic(), said.get("stop") is True
        with self.lock:
            self.programs = {n: p for n, p in self.programs.items() if now - p[0] < PROGRAM_GONE_S}
            self.programs[name] = (now, clean(said, self.setup.limits()), stop)
            if stop:
                self.motors.stop(STOPPED)

    def _program(self, now):
        """The sticks of the program that flies, and why it may not."""
        here = [p for p in self.programs.values() if now - p[0] < PROGRAM_GONE_S]
        if len(here) != 1:
            return clean({}), "two programs send sticks" if here else "no program sends sticks"
        return here[0][1], STOPPED if here[0][2] else ""

    def wanted(self):
        """The sticks to send now, and whether the motors are to run."""
        now = time.monotonic()
        with self.lock:
            here = now - self.asked_at < PAGE_GONE_S
            sticks, why = self.sticks if here else clean({}), ""
            if not here:
                self.mode = "angle"
            if here and self.by_program:
                sticks, why = self._program(now)
            if self.motors.until is None and len(self.pages) > 1:
                why = TWICE
            if here and why:
                self.motors.stop(why)
                if self.start:
                    self.motors.refuse(why)
                return sticks, False
            on = self.motors.step(now, self.start if here else None, sticks["throttle"], self.heard,
                                  self.mode)
            return sticks, on

    def frame(self):
        """The next frame for the module."""
        sticks, on = self.wanted()
        now = time.monotonic()
        with self.lock:
            self.sent = channels(self.setup, sticks, on, self.mode)
            self.written += 1
            if self.sent_at is not None:
                self.gaps.append(now - self.sent_at)
            self.sent_at = now
            told = {"asked": self.start, "on": on, "why": self.motors.why, "mode": self.mode,
                    "warnings": self.motors.warnings(now, self.heard)}
        if self.by_program:
            told["programs"] = list(self.programs)
        for what, value in (("motors", told),
                            ("channels", [round(crsf.microseconds(v)) for v in self.sent])):
            if self.noted.get(what) != value:
                self.noted[what] = value
                self.note(what, value)
        return crsf.channels_frame(self.sent)

    def module(self, trouble):
        """The module is there, or what is wrong. What was heard through the old one is over."""
        with self.lock:
            changed, self.no_module = trouble != self.no_module, trouble
            if trouble:
                self.motors.stop("the module is gone")
                self.heard, self.asked, self.sent_at = {}, None, None
                self.asks.clear()
        if changed:
            self.note("module", trouble or "connected")
            print(trouble or "The module is connected.", flush=True)

    def question(self):
        """The next question for Betaflight, or nothing. Never while the motors run or may start to:
        a long answer holds up the telemetry that the safety rules need."""
        now = time.monotonic()
        with self.lock:
            mode_at, mode = self.heard.get("mode", (-math.inf, None))
            if self.start or self.motors.until is not None or now - mode_at > 1 or mode["armed"]:
                self.asks.clear()
                self.asked = None
                return b""
            if self.asked:
                what, at = self.asked
                if now - at < ANSWER_S:
                    return b""
                self.asked = None
                if self.tries < 2:
                    self.asks.appendleft(what)  # a frame can get lost, so once more
                else:
                    self.tries, self.quiet_until = 0, now + QUIET_S
                    self.unanswered.append(what)
            if not self.asks and mode["refuses"] and now > self.quiet_until:
                if now - self.heard.get("status", (-math.inf,))[0] > 2:
                    self.asks.append("status")  # it says why
            if not self.asks:
                return b""
            self.asked, self.tries = (self.asks.popleft(), now), self.tries + 1
            return crsf.question(self.asked[0])

    def hear(self, kind, payload):
        now = time.monotonic()
        with self.lock:
            told = self.answers.feed(payload) if kind == crsf.MSP_ANSWER else crsf.telemetry(kind, payload)
            if kind == crsf.MSP_ANSWER and told and self.asked and self.asked[0] == told[0]:
                self.asked, self.tries = None, 0
            self.kinds[kind] = (self.kinds.get(kind, (0,))[0] + 1, now, payload.hex(" "))
            if kind != crsf.TIMING:  # 125 a second, they would push out all others
                self.frames.append((now, kind, payload.hex(" ")))
            if told:
                self.heard[told[0]] = (now, told[1])
        if told and kind != crsf.TIMING:
            self.note(*told)

    def state(self, advanced=False):
        now = time.monotonic()
        with self.lock:
            told = {k: {"value": v, "age": round(now - t, 2)} for k, (t, v) in self.heard.items()}
            left = self.motors.until and max(0.0, round(self.motors.until - now, 1))
            sticks, why = self._program(now) if self.by_program else (self.sticks, "")
            against = self.motors.against(now, sticks["throttle"], self.heard)
            if why:
                against.insert(0, why)
            if self.no_module:
                against.insert(0, "there is no module")
            if left is None and len(self.pages) > 1:
                against.insert(0, TWICE)
            told["motors"] = {"asked": self.start, "left": left, "why": self.motors.why,
                              "against": against, "mode": self.mode,
                              "warnings": self.motors.warnings(now, self.heard)}
            told["programs"] = [{"name": n, "age": round(now - t, 2), "sticks": s, "stop": stop}
                                for n, (t, s, stop) in self.programs.items()
                                if now - t < PROGRAM_GONE_S]
            told["questions"] = {"open": len(self.asks) + (self.asked is not None),
                                 "unanswered": self.unanswered}
            told["no_module"] = self.no_module
            told["flies"] = "program" if self.by_program else "page"
            told["setup"] = self.about
            told["channels"] = [round(crsf.microseconds(v)) for v in self.sent]
            if advanced:
                told["values"] = self.sent
                told["serial"] = {
                    "written": self.written, "read_bytes": self.read, "damaged": self.damaged,
                    "worst_gap_ms": round(max(self.gaps, default=0) * 1000, 1),
                    "last": crsf.channels_frame(self.sent).hex(" ")}
                told["kinds"] = [{"type": k, "count": n, "age": round(now - t, 2), "payload": p}
                                 for k, (n, t, p) in sorted(self.kinds.items())]
                told["frames"] = [{"age": round(now - t, 2), "type": k, "payload": p}
                                  for t, k, p in reversed(self.frames)]
            return told


class Log:
    """One file for each run, a line for each thing that happened. It writes in its own thread, so
    that a slow or full disk never holds up the sticks."""

    def __init__(self, folder):
        self.lines, self.began = SimpleQueue(), time.monotonic()
        self.path = folder / f"{datetime.now():%Y-%m-%d_%H%M%S}.jsonl"
        self.thread = threading.Thread(target=self._write, daemon=True)
        self.thread.start()

    def note(self, what, value):
        self.lines.put({"t": round(time.monotonic() - self.began, 3), what: value})

    def close(self):
        self.lines.put(None)
        self.thread.join(2)

    def _write(self):
        try:
            self.path.parent.mkdir(exist_ok=True)
            with open(self.path, "a", buffering=1) as file:  # each line at once, to survive a kill
                while (line := self.lines.get()) is not None:
                    file.write(json.dumps(line) + "\n")
        except OSError as problem:
            print(f"The log stopped, the rest goes on: {problem}", flush=True)
            while self.lines.get() is not None:
                pass


def find_port():
    from serial.tools import list_ports

    found = [p.device for p in list_ports.comports() if (p.vid, p.pid) == (0x10C4, 0xEA60)]
    if len(found) != 1:
        raise OSError(f"Found {len(found)} CP2102 serial ports {found}. "
                      "Check the cable, or name the port in config.toml.")
    return found[0]


def talk(drone, port):
    import serial

    link = serial.Serial()
    link.port, link.baudrate = port, drone.setup.baud
    link.timeout, link.write_timeout = 0, 0.5
    link.exclusive = True  # two programs would fight over the motors
    link.dtr = link.rts = False
    link.open()
    try:
        _talk(drone, link)
    finally:  # or it couldn't come back under the same name
        link.close()


def _talk(drone, link):
    link.rts = True  # restarts the module, which else may still be asleep
    time.sleep(0.1)
    link.rts = False
    time.sleep(1.5)
    drone.module("")
    reader, due = crsf.Reader(), time.monotonic()
    try:
        while True:
            link.write(drone.frame())
            if question := drone.question():
                link.write(question)
            data = link.read(link.in_waiting or 0)
            drone.read += len(data)
            for kind, payload in reader.feed(data):
                drone.hear(kind, payload)
            drone.damaged = reader.damaged
            due = max(due + 0.008, time.monotonic() - 0.05)
            time.sleep(max(0.0, due - time.monotonic()))
    finally:  # however it ends, tell the drone to stop rather than wait for its failsafe
        for _ in range(10):
            link.write(crsf.channels_frame(channels(drone.setup, clean({}))))
            time.sleep(0.008)


def keep_talking(drone):
    """Talks to the module, and waits for it whenever there is none."""
    while True:
        try:
            port = drone.setup.port or find_port()
            talk(drone, port)
        except OSError as problem:  # what pyserial raises too
            drone.module(str(problem))
        time.sleep(1)


def handler(drone, logs):
    pages = {"/": "index.html", "/logs": "logs.html"}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def reply(self, code, kind, body):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")  # no other site may put it under a click
            try:
                self.end_headers()
                self.wfile.write(body)
            except ConnectionError:  # the page was closed or reloaded meanwhile
                self.close_connection = True

        def ours(self):
            # Another site open in the browser can't send this header, so it can't move the sticks.
            return self.headers.get("Host") in HOSTS and self.headers.get("X-Drone-Page") == "1"

        def state(self, advanced):
            self.reply(200, "application/json", json.dumps(drone.state(advanced)).encode())

        def do_GET(self):
            if self.path == "/v1/state" and self.ours():
                return self.state(True)
            if self.headers.get("Host") in HOSTS and self.path == "/coffee":
                return self.reply(418, "text/plain", b"I'm a drone, not a teapot. Too heavy anyway.")
            if self.path.startswith("/logs/") and self.ours():
                return self.log(self.path.removeprefix("/logs/"))
            if self.headers.get("Host") not in HOSTS or self.path not in pages:
                return self.reply(404, "text/plain", b"not found")
            page = Path(__file__).with_name(pages[self.path])
            self.reply(200, "text/html; charset=utf-8", page.read_bytes())

        def log(self, name):
            if not name:
                names = sorted((p.name for p in logs.glob("*.jsonl")), reverse=True)
                return self.reply(200, "application/json", json.dumps(names).encode())
            try:  # the name can't lead out of the folder
                if not re.fullmatch(r"[\w-]+\.jsonl", name, re.ASCII):
                    raise FileNotFoundError
                self.reply(200, "application/jsonl", (logs / name).read_bytes())
            except OSError:
                self.reply(404, "text/plain", b"no such log")

        def do_POST(self):
            size = self.headers.get("Content-Length", "")
            known = self.path in ("/sticks", "/v1/program")
            if not self.ours() or not known or not size.isdigit() or int(size) > 1000:
                self.close_connection = True
                return self.reply(403, "text/plain", b"refused")
            try:
                said = json.loads(self.rfile.read(int(size)))
            except (ValueError, RecursionError):
                return self.reply(400, "text/plain", b"not JSON")
            if self.path == "/v1/program":
                name = said.get("name") if isinstance(said, dict) else None
                if type(name) is not str or not 1 <= len(name) <= 40:
                    return self.reply(400, "text/plain", b"a name of 1 to 40 letters is missing")
                drone.steer(name, said)
                return self.state(False)
            drone.ask(said)
            self.state(isinstance(said, dict) and said.get("advanced") is True)

        def log_message(self, *_):
            pass

    return Handler


def serve(drone, port=PORT, logs=LOGS):
    server = ThreadingHTTPServer(("127.0.0.1", port), handler(drone, logs))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main():
    for ending in (signal.SIGTERM, signal.SIGHUP):  # so that talk() can stop the motors first
        signal.signal(ending, lambda *_: sys.exit(1))
    here = Path(__file__).parent
    if len(sys.argv) > 2:
        sys.exit("Only the name of a drone can follow bridge.py. With spaces it needs quotes.")
    setup = read_setup(here / "config.toml", *sys.argv[1:])
    log = Log(LOGS)
    drone = Drone(setup, log.note)
    try:
        serve(drone)
    except OSError as problem:
        sys.exit(f"Can't open the page on port {PORT}, Rawstick may be running already: {problem}")
    print(f"Rawstick {VERSION}: {setup.name or 'your drone'}, http://localhost:{PORT}, log in {log.path}", flush=True)
    try:
        keep_talking(drone)
    except KeyboardInterrupt:
        pass
    finally:
        log.close()


if __name__ == "__main__":
    main()
