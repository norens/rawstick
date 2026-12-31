import http.client
import json
import struct
import sys
import types
import urllib.error
import urllib.request

import pytest

import bridge
import crsf

AIR65 = bridge.Setup("TREA", arm=1, angle=2)
THROTTLE, YAW, PITCH, ROLL, ARM, ANGLE = range(6)


def us(said):
    return [round(crsf.microseconds(v)) for v in bridge.channels(AIR65, bridge.clean(said))]


def test_sticks_go_to_the_channels_of_this_drone():
    assert us({})[:6] == [1000, 1500, 1500, 1500, 1000, 2000]
    got = us({"throttle": 1, "yaw": 1, "pitch": -1, "roll": 1})[:4]
    assert all(abs(a - b) <= 1 for a, b in zip(got, [1200, 1750, 1300, 1700]))


def test_no_request_passes_the_limits():
    for said in ({"arm": 1, "ARM": True}, {"throttle": 99, "roll": -99}, {"throttle": float("nan")},
                 {"throttle": "1"}, {"throttle": True}, {"throttle": 10**400}, {"throttle": -1}, [], None, 5):
        got = us(said)
        assert got[ARM] == 1000 and got[THROTTLE] <= 1201 and got[ROLL] >= 1299


def test_a_page_that_is_gone_lets_go_of_the_sticks():
    drone = bridge.Drone(AIR65)
    drone.ask({"throttle": 1})
    assert drone.wanted()[0]["throttle"] == 0.2
    drone.asked_at -= 1
    assert drone.wanted()[0]["throttle"] == 0


def heard(now, link=100, armed=False, name="ANGL", tilt=0.0, refuses=False):
    return {"link": (now, {"up_quality": link}), "attitude": (now, [tilt, 0.0, 0.0]),
            "mode": (now, {"name": name, "armed": armed, "refuses": refuses})}


def without(what, said):
    return {k: v for k, v in said.items() if k != what}


def started():
    motors = bridge.Motors()
    assert not motors.step(0, False, 0, heard(0))
    assert motors.step(0.1, True, 0, heard(0.1))
    return motors


@pytest.mark.parametrize("throttle, said, why", [
    (0.1, heard(1), "throttle"),
    (0, heard(1, link=69), "link"),
    (0, heard(1, link=0), "link"),
    (0, without("link", heard(1)), "link"),
    (0, heard(1) | {"link": (-1, {"up_quality": 100})}, "link"),
    (0, without("mode", heard(1)), "telemetry"),
    (0, without("attitude", heard(1)), "telemetry"),
    (0, heard(1) | {"attitude": heard(-1)["attitude"]}, "telemetry"),
    (0, heard(1) | {"mode": heard(-1)["mode"]}, "telemetry"),
    (0, heard(1, name="AIR"), "Angle"),
    (0, heard(1, name="!FS!", armed=True), "Angle"),
    (0, heard(1, armed=True), "already"),
    (0, heard(1, refuses=True), "refuses"),
    (0, heard(1, tilt=0.6), "flat"),
    (0, heard(1, tilt=-0.6), "flat"),
])
def test_motors_start_only_when_all_is_well(throttle, said, why):
    motors = bridge.Motors()
    motors.step(0.9, False, 0, heard(0.9))
    assert not motors.step(1, True, throttle, said)
    assert why in motors.why and motors.why in motors.against(1, throttle, said)
    assert not motors.step(1.1, True, 0, heard(1.1))  # not before the button is let go
    motors.step(1.2, False, 0, heard(1.2))
    assert motors.step(1.3, True, 0, heard(1.3, link=70))


def test_a_refusal_is_forgotten_when_it_is_over_but_not_why_the_motors_stopped():
    motors = bridge.Motors()
    motors.step(1, False, 0, heard(1))
    assert not motors.step(1.1, True, 0, heard(1.1, refuses=True))
    motors.step(1.2, False, 0, heard(1.2, refuses=True))
    assert "refuses" in motors.why
    motors.step(1.3, False, 0, heard(1.3))
    assert motors.why == ""
    assert motors.step(1.4, True, 0, heard(1.4))
    assert not motors.step(5, True, 0, heard(5, link=0))
    motors.step(5.1, False, 0, heard(5.1))
    assert "link" in motors.why


def test_what_stopped_a_program_stays_and_what_refused_it_goes():
    drone = bridge.Drone(AIR65)
    drone.heard = heard(bridge.time.monotonic())

    def turn(motors, sticks=True):
        drone.programs = {}
        if sticks:
            drone.steer("auto", {})
        drone.ask({"page": "a", "source": "program", "motors": motors})
        return drone.wanted()[1]

    assert not turn(False) and not turn(True, sticks=False)
    assert "no program" in drone.motors.why
    assert not turn(False) and drone.motors.why == ""
    assert turn(True) and not turn(True, sticks=False) and not turn(True, sticks=False)
    assert not turn(False) and "no program" in drone.motors.why


@pytest.mark.parametrize("volts, hint", [(0.7, True), (3.9, False), (None, False)])
def test_on_usb_it_says_that_the_motors_have_no_power(volts, hint):
    said = heard(1, refuses=True) | {"status": (1, {"refuses": ["DSHOT_TELEM"]})}
    if volts:
        said["battery"] = (1, {"volts": volts})
    why, = bridge.Motors().against(1, 0, said)
    assert "DSHOT_TELEM" in why and ("no battery" in why) == hint


def test_a_button_down_from_the_beginning_starts_nothing():
    assert not bridge.Motors().step(0, True, 0, heard(0))


def test_motors_run_on_when_all_is_well():
    motors = started()
    assert motors.step(1.5, True, 0, heard(1.5))  # telemetry is a little behind
    assert motors.step(5, True, 0.2, heard(5, armed=True, tilt=1.0))  # tilting it is fine now
    assert motors.step(15, True, 0.2, heard(15, armed=True))


@pytest.mark.parametrize("now, asked, said, why", [
    (5, False, heard(5, armed=True), ""),
    (5, None, heard(5, armed=True), "quiet"),
    (5, True, heard(5, link=69, armed=True), "link"),
    (5, True, heard(3, armed=True), "link"),
    (5, True, heard(5, armed=True) | {"attitude": heard(3)["attitude"]}, "telemetry"),
    (5, True, heard(5, name="AIR", armed=True), "Angle"),
    (5, True, heard(5, name="!FS!", armed=True), "Angle"),
    (5, True, heard(5), "didn't start"),
    (15.2, True, heard(15.2, armed=True), "15 seconds"),
])
def test_motors_stop_and_stay_off_until_the_button_is_let_go(now, asked, said, why):
    motors = started()
    assert not motors.step(now, asked, 0.1, said)
    assert why in motors.why
    if asked is not False:
        assert not motors.step(now + 0.1, True, 0, heard(now + 0.1))
    motors.step(now + 0.2, False, 0, heard(now + 0.2))
    assert motors.step(now + 0.3, True, 0, heard(now + 0.3))


def test_a_page_that_is_gone_stops_the_motors():
    drone = bridge.Drone(AIR65)
    drone.heard = heard(bridge.time.monotonic())
    drone.ask({})
    assert not drone.wanted()[1]
    drone.ask({"motors": "yes"})
    assert not drone.wanted()[1]
    drone.ask({"motors": True})
    assert drone.wanted()[1]
    drone.asked_at -= 1
    assert not drone.wanted()[1]
    drone.ask({"motors": True})
    assert not drone.wanted()[1]  # it is back, but nobody has let go of the button
    drone.ask({"motors": False})
    drone.wanted()
    drone.ask({"motors": True})
    assert drone.wanted()[1]


def test_two_pages_cannot_start_the_motors_or_disturb_the_one_that_did():
    drone = bridge.Drone(AIR65)
    drone.heard = heard(bridge.time.monotonic())
    for page, motors in (("a", False), ("b", False), ("a", True), ("b", False), ("a", True)):
        drone.ask({"page": page, "motors": motors})
        assert not drone.wanted()[1]
    assert "twice" in drone.motors.why
    assert "twice" in drone.state()["motors"]["against"][0]
    drone.pages = {}
    drone.ask({"page": "a"})
    drone.wanted()
    drone.ask({"page": "a", "motors": True})
    assert drone.wanted()[1]
    drone.ask({"page": "b", "throttle": 1})
    assert drone.wanted() == (bridge.clean({}), True)
    drone.ask({"page": "a"})
    assert not drone.wanted()[1]


def test_other_sites_are_refused_and_ours_hears_the_drone():
    drone = bridge.Drone(AIR65)
    drone.hear(crsf.ATTITUDE, struct.pack(">hhh", 1000, -2000, 0))
    server = bridge.serve(drone, 0)
    assert server.server_address[0] == "127.0.0.1"  # no other computer can reach it
    url = f"http://127.0.0.1:{server.server_port}/"

    def post(body=b'{"throttle": 1}', **headers):
        ask = urllib.request.Request(url + "sticks", body, {"Host": "localhost:8075", **headers})
        try:
            return json.load(urllib.request.urlopen(ask, timeout=3))
        except urllib.error.HTTPError as e:
            return e.code

    assert post() == 403
    assert post(**{"X-Drone-Page": "1", "Host": "evil.example"}) == 403
    assert drone.wanted()[0]["throttle"] == 0
    assert post(**{"X-Drone-Page": "1"})["attitude"]["value"] == [0.1, -0.2, 0.0]
    assert drone.wanted()[0]["throttle"] == 0.2
    for body in (b"{", b"[" * 999):
        assert post(body, **{"X-Drone-Page": "1"}) == 400
    assert post(b" " * 1001, **{"X-Drone-Page": "1"}) == 403
    assert "frames" not in post(**{"X-Drone-Page": "1"})
    more = post(b'{"advanced": true}', **{"X-Drone-Page": "1"})
    assert len(more["channels"]) == 16 and more["frames"][0]["type"] == crsf.ATTITUDE

    with pytest.raises(urllib.error.HTTPError):  # a name that somebody else points at this computer
        urllib.request.urlopen(urllib.request.Request(url, headers={"Host": "evil.example"}))
    ours = urllib.request.urlopen(urllib.request.Request(url, headers={"Host": "localhost:8075"}))
    assert ours.headers["X-Frame-Options"] == "DENY" and b"<title>Rawstick" in ours.read()
    with pytest.raises(urllib.error.HTTPError, match="418"):
        urllib.request.urlopen(urllib.request.Request(
            url + "coffee", headers={"Host": "localhost:8075"}))
    server.shutdown()


class FakePort:
    """The module and a drone on its battery, as the serial port shows them."""

    in_waiting = 999

    def __init__(self, each=lambda port: None):
        self.each, self.written = each, []

    def open(self):
        assert self.exclusive and self.baudrate == 115200

    def close(self):
        pass

    def channel(self, i):
        return self.written[-1] >> (11 * i) & 2047

    def write(self, data):
        (kind, payload), = crsf.Reader().feed(data)
        assert kind == crsf.CHANNELS
        self.written.append(int.from_bytes(payload, "little"))

    def read(self, _):
        self.each(self)
        armed = self.channel(ARM) > 1500
        return b"".join(crsf.frame(kind, payload, 0xEA) for kind, payload in (
            (crsf.LINK, struct.pack(">BBBbBBBBBb", 196, 194, 100, 9, 0, 7, 2, 190, 97, 8)),
            (crsf.BATTERY, bytes.fromhex("0029 0003 00000c 5f")),
            (crsf.ATTITUDE, struct.pack(">hhh", 300, -500, 1200)),
            (crsf.FLIGHT_MODE, b"ANGL\0" if armed else b"ANGL*\0")))


def talk_to(monkeypatch, drone, port):
    monkeypatch.setitem(sys.modules, "serial", types.SimpleNamespace(Serial=lambda: port))
    monkeypatch.setattr(bridge.time, "sleep", lambda _: None)
    bridge.talk(drone, "fake")


@pytest.mark.parametrize("ending", [KeyboardInterrupt, SystemExit, ValueError])
def test_however_the_program_ends_the_last_frames_stop_the_motors(monkeypatch, ending):
    drone, ran = bridge.Drone(AIR65), []

    def each(port):
        turn = len(port.written)
        drone.ask({"page": "a", "motors": turn > 5, "throttle": 1 if turn > 10 else 0})
        ran.append(port.channel(ARM) > 1500 and port.channel(THROTTLE) > 300)
        if turn == 20:
            raise ending

    port = FakePort(each)
    with pytest.raises(ending):
        talk_to(monkeypatch, drone, port)
    assert ran[-1] and drone.state()["battery"]["value"]["volts"] == 4.1
    assert len(port.written) == 30
    safe = crsf.channels_frame(bridge.channels(AIR65, bridge.clean({})))
    assert all(crsf.channels_frame([bits >> (11 * i) & 2047 for i in range(16)]) == safe
               for bits in port.written[-10:])


def test_everything_that_came_is_counted_and_shown():
    drone = bridge.Drone(AIR65)
    drone.hear(crsf.ATTITUDE, bytes(6))
    for _ in range(50):
        drone.hear(crsf.TIMING, bytes.fromhex("eaee1000009c40ffffde4a"))
    drone.hear(0x99, b"\1\2")  # a type nobody here knows
    drone.frame(), drone.frame()
    state = drone.state(True)
    assert [(k["type"], k["count"]) for k in state["kinds"]] == [
        (crsf.ATTITUDE, 1), (crsf.TIMING, 50), (0x99, 1)]
    assert [f["type"] for f in state["frames"]] == [0x99, crsf.ATTITUDE]  # timing would flood it
    assert state["serial"]["written"] == 2 and state["serial"]["last"].startswith("ee 18 16")
    assert state["timing"]["value"] == {"interval_us": 4000.0, "offset_us": -863.0}


def test_the_log_tells_the_whole_story(tmp_path):
    log = bridge.Log(tmp_path / "logs")
    drone = bridge.Drone(AIR65, log.note)
    for motors in (False, False, True, True, False, True):  # nobody hears the drone, so no start
        drone.ask({"motors": motors})
        drone.frame()
    drone.hear(crsf.TIMING, b"\1")
    drone.hear(crsf.BATTERY, bytes.fromhex("0029 0003 00000c 5f"))
    log.close()
    lines = [json.loads(line) for line in log.path.read_text().splitlines()]
    asked = [line["motors"]["asked"] for line in lines if "motors" in line]
    assert asked == [False, True, False, True]  # only changes
    assert "link" in lines[-2]["motors"]["why"] and lines[-1]["battery"]["volts"] == 4.1
    assert sum("channels" in line for line in lines) == 1
    assert all(line["t"] >= 0 for line in lines)


def test_a_log_that_cannot_be_written_disturbs_nothing(tmp_path):
    (tmp_path / "logs").write_text("a file where the folder should be")
    log = bridge.Log(tmp_path / "logs")
    drone = bridge.Drone(AIR65, log.note)
    for _ in range(100):
        assert len(drone.frame()) == 26
    log.close()
    assert not log.thread.is_alive() and log.lines.empty()


@pytest.mark.parametrize("order", ["AETR", "TAER", "TREA"])
def test_sticks_go_where_the_setup_says(order):
    setup = bridge.Setup(order, arm=4, angle=1)
    sticks = bridge.clean({"throttle": 1, "yaw": 1, "pitch": -1, "roll": 1})
    got = [round(crsf.microseconds(v), -1) for v in bridge.channels(setup, sticks, armed=True)]
    want = {"T": 1200, "R": 1750, "E": 1300, "A": 1700}
    assert got == [want[letter] for letter in order] + [2000, 1000, 1000, 2000] + [1000] * 8


@pytest.mark.parametrize("text", [
    "", 'channels = "TREA"', 'channels = "AETT"\narm = 1\nangle = 2',
    'channels = "aetr"\narm = 1\nangle = 2', 'channels = 5\narm = 1\nangle = 2',
    'channels = "AETR"\narm = 1\nangle = 1', 'channels = "AETR"\narm = 0\nangle = 2',
    'channels = "AETR"\narm = 1\nangle = 13', 'channels = "AETR"\narm = true\nangle = 2',
    'channels = "AETR"\narm = 1\nangle = 2\nthrottle_limit = 1', "not toml"])
def test_a_wrong_setup_starts_nothing(tmp_path, text):
    (tmp_path / "config.toml").write_text(text)
    with pytest.raises(SystemExit):
        bridge.read_setup(tmp_path / "config.toml")


def test_the_example_is_right_and_a_missing_setup_is_explained(tmp_path):
    example = bridge.Path(bridge.__file__).with_name("config.example.toml")
    assert bridge.read_setup(example) == bridge.Setup("AETR", arm=1, angle=2)
    with pytest.raises(SystemExit, match="config.example.toml"):
        bridge.read_setup(tmp_path / "config.toml")


def flown_by_program(**sticks):
    """A drone whose motors run while a program has the sticks."""
    drone = bridge.Drone(AIR65)
    drone.heard = heard(bridge.time.monotonic())
    for motors in (False, True):
        drone.steer("auto", sticks)
        drone.ask({"page": "a", "source": "program", "motors": motors, "throttle": 1, "roll": 1})
        drone.wanted()
    return drone


def test_a_program_moves_the_sticks_within_the_limits_and_the_page_has_the_motors():
    drone = flown_by_program()
    assert drone.wanted() == (bridge.clean({}), True)  # the page's own sticks don't count
    drone.steer("auto", {"throttle": 99, "roll": -99, "motors": False})
    assert drone.wanted() == ({"roll": -0.4, "pitch": 0, "yaw": 0, "throttle": 0.2}, True)
    drone.ask({"page": "a", "source": "program"})
    assert not drone.wanted()[1]


def test_a_program_cannot_start_the_motors_or_move_sticks_it_was_not_given():
    drone = bridge.Drone(AIR65)
    drone.heard = heard(bridge.time.monotonic())
    for motors in (False, True):
        drone.steer("auto", {"motors": motors, "source": "program", "roll": 1})
        assert drone.wanted() == (bridge.clean({}), False)  # no page at all
        drone.ask({"page": "a"})
        assert drone.wanted() == (bridge.clean({}), False)  # a page that flies by itself


@pytest.mark.parametrize("trouble, why", [
    (lambda d: d.programs.update(auto=(bridge.time.monotonic() - 0.6, bridge.clean({}), False)),
     "no program"),
    (lambda d: d.steer("another", {}), "two programs"),
    (lambda d: d.steer("auto", {"stop": True}), "asked to stop"),
    (lambda d: d.ask({"page": "a", "source": "keyboard", "motors": True}), "somebody else"),
    (lambda d: setattr(d, "asked_at", -100), "page went quiet"),
])
def test_trouble_with_a_program_stops_the_motors_until_the_button_is_let_go(trouble, why):
    drone = flown_by_program()
    assert drone.wanted()[1]
    trouble(drone)
    sticks, on = drone.wanted()
    assert not on and why in drone.motors.why and sticks["throttle"] == 0
    drone.programs = {}
    ask = {"page": "a", "source": "program"}
    for motors, starts in ((True, False), (False, False), (True, True)):
        drone.steer("auto", {})
        drone.ask(ask | {"motors": motors})
        assert drone.wanted()[1] == starts


def test_a_program_can_stop_the_motors_even_when_it_does_not_fly():
    drone = bridge.Drone(AIR65)
    drone.heard = heard(bridge.time.monotonic())
    for motors in (False, True):
        drone.ask({"motors": motors})
        drone.wanted()
    drone.steer("watchdog", {"stop": True})
    assert not drone.wanted()[1] and "asked to stop" in drone.motors.why


def test_no_start_without_a_program_or_with_its_throttle_up():
    for sticks, why in ((None, "no program"), ({"throttle": 0.1}, "throttle")):
        drone = bridge.Drone(AIR65)
        drone.heard = heard(bridge.time.monotonic())
        for motors in (False, True):
            if sticks:
                drone.steer("auto", sticks)
            drone.ask({"page": "a", "source": "program", "motors": motors})
            assert not drone.wanted()[1]
        assert why in drone.motors.why and why in " ".join(drone.state()["motors"]["against"])


def test_the_example_program_works_and_the_door_is_shut_for_others(monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(bridge.Path(bridge.__file__).with_name("examples")))
    import sway

    drone = bridge.Drone(AIR65)
    server = bridge.serve(drone, 0)
    host = f"127.0.0.1:{server.server_port}"
    with pytest.raises(RuntimeError, match="refused"):
        sway.Rawstick("sway", host).send()  # not the address the program was opened for
    monkeypatch.setattr(bridge, "HOSTS", {host})
    for name in ("", "x" * 41, 5):
        with pytest.raises(RuntimeError, match="name"):
            sway.Rawstick(name, host).send()
    drone.ask({"page": "a", "source": "program"})
    rolls = []
    monkeypatch.setattr(sway.time, "sleep", lambda s: rolls.append(drone.programs["sway"][1]["roll"]))
    sway.sway(sway.Rawstick("sway", host), seconds=0.3)
    assert max(rolls) > 0.05 and drone.programs["sway"][2] and "motors" in capsys.readouterr().out

    url = f"http://{host}/v1/state"
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(url)
    state = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"X-Drone-Page": "1"})))
    assert state["flies"] == "program" and "kinds" in state and len(drone.pages) == 1
    server.shutdown()


@pytest.mark.parametrize("bad", [None, {"stop": True}])
def test_a_button_pressed_while_the_program_is_not_ready_starts_nothing_later(bad):
    drone = bridge.Drone(AIR65)
    drone.heard = heard(bridge.time.monotonic())
    ask = {"page": "a", "source": "program"}
    drone.steer("auto", {})
    drone.ask(ask)
    drone.wanted()  # the button is up and all is well
    drone.programs = {}
    for _ in range(2):
        if bad:
            drone.steer("auto", bad)
        drone.ask(ask | {"motors": True})
        assert not drone.wanted()[1]
    drone.steer("auto", {})  # ready now, but the button was pressed before
    drone.ask(ask | {"motors": True})
    assert not drone.wanted()[1]


def test_a_program_that_wants_a_stop_prevents_a_start():
    drone = bridge.Drone(AIR65)
    drone.heard = heard(bridge.time.monotonic())
    drone.steer("auto", {"stop": True})
    for motors in (False, True):
        drone.ask({"page": "a", "source": "program", "motors": motors})
        assert not drone.wanted()[1]
    assert "asked to stop" in drone.motors.why


def test_logs_are_read_only_from_the_page_and_only_from_their_folder(tmp_path, monkeypatch):
    (tmp_path / "secret.jsonl").write_text("secret")
    logs = tmp_path / "logs"
    log = bridge.Log(logs)
    server = bridge.serve(bridge.Drone(AIR65, log.note), 0, logs)
    log.close()
    host = f"127.0.0.1:{server.server_port}"
    monkeypatch.setattr(bridge, "HOSTS", {host})

    def get(path, **headers):
        link = http.client.HTTPConnection(host, timeout=2)
        link.request("GET", path, headers=headers)
        answer = link.getresponse()
        return answer.status, answer.read()

    ours = {"X-Drone-Page": "1"}
    assert get("/logs")[0] == 200 and b"Rawstick logs" in get("/logs")[1]
    assert json.loads(get("/logs/", **ours)[1]) == [log.path.name]
    status, body = get(f"/logs/{log.path.name}", **ours)
    assert status == 200 and json.loads(body.splitlines()[0])["setup"]["places"]["throttle"] == 0
    assert get("/logs/")[0] == get(f"/logs/{log.path.name}")[0] == 404
    assert get(f"/logs/{log.path.name}", Host="evil.example", **ours)[0] == 404
    for path in ("../secret.jsonl", "..%2fsecret.jsonl", f"{tmp_path}/secret.jsonl", "none.jsonl"):
        status, body = get(f"/logs/{path}", **ours)
        assert status == 404 and b"secret" not in body
    server.shutdown()


TWO = """baud = 57600
[whoop]
channels = "TREA"
arm = 1
angle = 2
["five inch"]
channels = "AETR"
arm = 1
angle = 3
port = "/dev/other"
"""


def test_with_several_drones_it_takes_the_named_one_and_never_guesses(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(TWO)
    assert bridge.read_setup(path, "whoop") == bridge.Setup("TREA", 1, 2, "", 57600, "whoop")
    assert bridge.read_setup(path, "five inch") == bridge.Setup("AETR", 1, 3, "/dev/other", 57600, "five inch")
    for wanted in (None, "", "Whoop", "baud"):
        with pytest.raises(SystemExit, match="whoop, five inch"):
            bridge.read_setup(path, wanted)
    path.write_text(TWO.split('["five')[0])
    assert bridge.read_setup(path).name == "whoop"  # the only one needs no name
    path.write_text('name = "Air65"\nchannels = "TREA"\narm = 1\nangle = 2')
    assert bridge.read_setup(path) == bridge.read_setup(path, "Air65")
    with pytest.raises(SystemExit, match="Air65"):
        bridge.read_setup(path, "whoop")


@pytest.mark.parametrize("old, new", [
    ("baud = 57600", 'channels = "AETR"'),  # would silently serve a drone that forgot its own
    ('channels = "AETR"\n', ""), ("angle = 3", "angle = 1"), ("angle = 3", "angle = 3\nlimit = 1")])
def test_a_mistake_in_any_drone_starts_nothing(tmp_path, old, new):
    (tmp_path / "config.toml").write_text(TWO.replace(old, new))
    with pytest.raises(SystemExit):
        bridge.read_setup(tmp_path / "config.toml", "whoop")


def test_the_commented_drones_in_the_example_are_right(tmp_path):
    text = bridge.Path(bridge.__file__).with_name("config.example.toml").read_text()
    lines = text.split("# Then start with a name")[1].splitlines()[1:]
    (tmp_path / "config.toml").write_text("\n".join(line.removeprefix("#") for line in lines))
    assert bridge.read_setup(tmp_path / "config.toml", "whoop").channels == "TREA"


def asking(monkeypatch, mode=b"ANGL!\0"):
    """A drone on the ground, a clock to move, and what it asks over so many seconds."""
    clock = types.SimpleNamespace(now=1000.0)
    monkeypatch.setattr(bridge.time, "monotonic", lambda: clock.now)
    drone = bridge.Drone(AIR65)

    def asked(seconds, mode=mode, answer=None):
        got = []
        for _ in range(round(seconds * 10)):
            clock.now += 0.1
            drone.hear(crsf.FLIGHT_MODE, mode)
            if question := drone.question():
                got.append(question)
                if answer:
                    drone.hear(crsf.MSP_ANSWER, answer)
        return got
    return drone, asked


def test_it_asks_why_the_drone_refuses_and_says_so(monkeypatch):
    drone, asked = asking(monkeypatch)
    status = bytes.fromhex("eac830 1b96 7d000000210003000000010c000402 00 1e 80001000 00 2b00 04 0300")
    assert asked(0.1, answer=status) == [crsf.question("status")]
    assert any(w.endswith("refuses to start: THROTTLE, DSHOT_TELEM") for w in drone.state()["motors"]["against"])
    assert 4 <= len(asked(10, answer=status)) <= 5  # every 2 s
    asked(5, mode=b"ANGL*\0")
    assert asked(5, mode=b"ANGL*\0") == []  # nothing to explain
    drone.ask({"question": True})
    assert drone.state()["questions"]["open"] == len(crsf.QUESTIONS)


def test_a_drone_that_never_answers_is_left_alone(monkeypatch):
    drone, asked = asking(monkeypatch)
    assert len(asked(20)) == 2 and drone.state()["questions"] == {"open": 0, "unanswered": ["status"]}
    assert len(asked(20)) == 2  # once more after half a minute


@pytest.mark.parametrize("change", [
    lambda d: setattr(d.motors, "until", 1e9), lambda d: setattr(d, "start", True)])
def test_no_question_while_the_motors_run_or_may_start(monkeypatch, change):
    drone, asked = asking(monkeypatch)
    change(drone)
    drone.asks.append("escs")
    assert asked(5) == [] and not drone.asks


def test_no_question_to_an_armed_or_silent_drone(monkeypatch):
    drone, asked = asking(monkeypatch)
    drone.asks.append("escs")
    assert drone.question() == b"" and not drone.asks
    drone.asks.append("escs")
    assert asked(5, mode=b"ANGL\0") == []


def test_a_module_that_comes_back_is_found_and_does_not_start_the_motors(monkeypatch):
    """Unplugged while the motors run and the button is held; then no port; then back again."""
    drone, armed, closed, tries = bridge.Drone(AIR65), [[], []], [], []

    class Port(FakePort):
        def close(self):
            closed.append(self)

    def first(port):
        turn = len(port.written)
        drone.ask({"page": "a", "motors": turn > 5})
        armed[0].append(port.channel(ARM) > 1500)
        if turn > 20:
            assert drone.no_module == "" and any(armed[0])
            raise OSError("write failed")

    def second(port):
        turn = len(port.written)
        drone.ask({"page": "a", "motors": not 100 < turn < 105})  # still held, and let go only later
        armed[1].append(port.channel(ARM) > 1500)
        if turn == 1:
            assert drone.motors.why == "the module is gone"
        if turn == 200:
            raise KeyboardInterrupt

    ports = [Port(first), Port(second)]

    def find():
        tries.append(drone.no_module)
        if len(tries) == 2:
            assert drone.motors.until is None and "attitude" not in drone.heard
            assert "there is no module" in drone.state()["motors"]["against"]
            raise OSError("Found 0")
        return "fake"

    monkeypatch.setitem(sys.modules, "serial", types.SimpleNamespace(Serial=lambda: ports[len(closed)]))
    monkeypatch.setattr(bridge.time, "sleep", lambda _: None)
    monkeypatch.setattr(bridge, "find_port", find)
    with pytest.raises(KeyboardInterrupt):
        bridge.keep_talking(drone)
    assert tries == ["looking for the module", "write failed", "Found 0"] and closed == ports
    assert not any(armed[1][:100]) and any(armed[1][105:])


THREE = bridge.Setup("TREA", arm=1, angle=2, horizon=1500, acro=1000)


@pytest.mark.parametrize("wrong", [
    {"acro": 1900}, {"horizon": 1500, "acro": 1400}, {"acro": 900}, {"acro": 2100}, {"horizon": "1500"},
    {"horizon": True}, {"horizon": 1500.0}])
def test_flight_modes_have_to_be_apart_and_on_the_channel(wrong):
    with pytest.raises(ValueError):
        bridge.Setup("TREA", arm=1, angle=2, **wrong)


def flown(mode, was="ANGL", setup=THREE):
    """A drone whose motors run, in Angle until now, and what it is asked for next."""
    drone, now = bridge.Drone(setup), bridge.time.monotonic()
    drone.heard = heard(now)
    drone.ask({"page": "a", "source": "radio"})
    drone.wanted()
    drone.ask({"page": "a", "source": "radio", "motors": True})
    assert drone.wanted()[1]
    drone.heard = heard(now, armed=True, name=was)
    drone.ask({"page": "a", "motors": True, "source": "radio"} | mode)
    drone.frame()
    return drone, round(crsf.microseconds(drone.sent[ANGLE]))


def test_a_joystick_changes_the_flight_mode_of_running_motors():
    assert flown({"mode": "horizon"})[1] == 1500
    drone, us = flown({"mode": "acro"})
    assert us == 1000 and drone.motors.until and drone.state()["motors"]["mode"] == "acro"
    drone.asked_at -= 1  # the page is gone: stopped, and back in Angle
    drone.frame()
    assert not drone.motors.until and round(crsf.microseconds(drone.sent[ANGLE])) == 2000


@pytest.mark.parametrize("said", [
    {"mode": "turtle"}, {"mode": ["acro"]}, {"mode": 1000}, {}])
def test_an_unknown_mode_is_angle(said):
    assert flown(said)[1] == 2000


def test_the_keyboard_changes_the_flight_mode_and_a_program_stays_in_angle():
    assert flown({"mode": "acro", "source": "keyboard"})[1] == 1000
    drone = bridge.Drone(THREE)
    drone.steer("auto", {})
    drone.ask({"page": "a", "source": "program", "mode": "acro"})
    drone.frame()
    assert drone.mode == "angle" and round(crsf.microseconds(drone.sent[ANGLE])) == 2000


def test_a_mode_that_is_not_in_the_setup_stays_angle():
    assert flown({"mode": "acro"}, setup=AIR65)[1] == 2000


@pytest.mark.parametrize("mode, name", [("horizon", "HOR"), ("acro", "ACRO"), ("acro", "AIR")])
def test_the_drone_has_to_follow_the_flight_mode(mode, name):
    def fly(now, wanted, says):
        return motors.step(now, True, 0.1, heard(now, armed=True, name=says), wanted)

    motors = started()
    assert fly(5, "angle", "ANGL") and fly(5.1, mode, "ANGL")  # telemetry is a little behind
    assert fly(6, mode, name) and fly(9, mode, name)
    assert fly(9.1, "angle", name) and fly(10, "angle", "ANGL")
    assert not fly(12, "angle", name) and "Angle" in motors.why  # it fell back by itself

    motors = started()
    assert fly(5, "angle", "ANGL") and fly(5.1, mode, "ANGL") and fly(6.4, mode, "ANGL")
    assert not fly(6.6, mode, "ANGL") and mode.capitalize() in motors.why  # it didn't follow

    for says in ("!FS!", "RTH", "HOR" if mode == "acro" else "ACRO"):  # and no other one, at no time
        motors = started()
        assert fly(5, "angle", "ANGL") and not fly(5.1, mode, says)


@pytest.mark.parametrize("name, starts", [("AIR", True), ("ACRO", True), ("ANGL", False), ("HOR", False)])
def test_motors_start_in_any_mode_that_the_drone_is_in(name, starts):
    motors = bridge.Motors()
    motors.step(1, False, 0, heard(1, name=name), "acro")
    assert motors.step(1.1, True, 0, heard(1.1, name=name), "acro") == starts
    assert starts or "Acro" in motors.why


def test_the_drone_hears_the_flight_mode_before_the_motors_start():
    drone = bridge.Drone(THREE)
    drone.ask({"page": "a", "source": "radio", "mode": "acro"})
    drone.frame()
    assert [round(crsf.microseconds(drone.sent[i])) for i in (ARM, ANGLE)] == [1000, 1000]


def test_a_drone_that_does_not_follow_the_joystick_is_stopped():
    drone, _ = flown({"mode": "acro"})
    drone.motors.wished["angle"] -= 2  # it had its time, and still says Angle
    assert not drone.wanted()[1] and "Acro" in drone.motors.why


FLIGHT = bridge.Setup("TREA", arm=1, angle=2, horizon=1500, acro=1000, max_throttle=100, max_tilt=100,
                      max_yaw=100, max_seconds=0)


def test_the_limits_come_from_the_setup_and_no_request_passes_them():
    drone = bridge.Drone(bridge.Setup("TREA", 1, 2, max_throttle=60, max_tilt=70, max_yaw=80))
    want = {"roll": -0.7, "pitch": 0.7, "yaw": 0.8, "throttle": 0.6}
    sticks = {"roll": -9, "pitch": 9, "yaw": 1, "throttle": 1}
    drone.ask({"page": "a"} | sticks)
    assert drone.wanted()[0] == pytest.approx(want)
    drone.steer("auto", sticks)
    drone.ask({"page": "a", "source": "program"})
    assert drone.wanted()[0] == pytest.approx(want)
    assert drone.about["limits"] == {k: abs(v) for k, v in want.items()}


def test_without_limits_in_the_setup_they_are_those_for_the_bench():
    assert AIR65.limits() == bridge.BENCH and AIR65.max_seconds == 15 and AIR65.start_flat and AIR65.bench()
    for more in ({"max_throttle": 21}, {"max_seconds": 0}, {"max_seconds": 16}):
        assert not bridge.Setup("TREA", 1, 2, **more).bench()


@pytest.mark.parametrize("wrong", [
    {"max_throttle": 0}, {"max_throttle": 101}, {"max_tilt": -1}, {"max_yaw": "50"}, {"max_yaw": True},
    {"max_throttle": float("nan")}, {"max_seconds": -1}, {"max_seconds": float("inf")},
    {"max_seconds": False}, {"start_flat": 0}])
def test_wrong_limits_start_nothing(wrong):
    with pytest.raises(ValueError):
        bridge.Setup("TREA", 1, 2, **wrong)


def test_the_time_limit_and_the_flat_start_are_the_setups_own():
    motors = bridge.Motors(seconds=40, flat=False, bench=False)
    motors.step(0, False, 0, heard(0, tilt=2.0))
    assert motors.step(0.1, True, 0, heard(0.1, tilt=2.0))
    assert motors.step(40, True, 1, heard(40, armed=True))
    assert not motors.step(40.2, True, 1, heard(40.2, armed=True)) and "40 seconds" in motors.why


def in_flight(monkeypatch):
    """A drone without a time limit, ten minutes after its start."""
    clock = types.SimpleNamespace(now=1000.0)
    monkeypatch.setattr(bridge.time, "monotonic", lambda: clock.now)
    drone = bridge.Drone(FLIGHT)
    drone.no_module = ""

    def fly(said, **more):
        drone.heard = said(clock.now)
        drone.ask({"page": "a", "source": "radio", "mode": "angle", "motors": True, "throttle": 0.5} | more)
        return drone.wanted()[1]
    assert not fly(heard, motors=False, throttle=0) and fly(heard, throttle=0)
    clock.now += 600
    assert fly(lambda now: heard(now, armed=True)) and drone.state()["motors"]["warnings"] == []
    return drone, fly, clock


@pytest.mark.parametrize("said, warning", [
    (lambda now: {}, "telemetry"),
    (lambda now: heard(now - 30, armed=True), "telemetry"),
    (lambda now: heard(now, armed=True, link=10), "link"),
    (lambda now: heard(now, armed=True, name="HOR"), "Angle"),
])
def test_in_flight_a_doubt_only_warns(monkeypatch, said, warning):
    drone, fly, _ = in_flight(monkeypatch)
    assert fly(said)
    told = drone.state()["motors"]
    assert warning in " ".join(told["warnings"]) and told["against"] == [] and told["left"] > 0


@pytest.mark.parametrize("stop, why", [
    (lambda d, fly, clock: fly(lambda now: heard(now, armed=True), motors=False), ""),
    (lambda d, fly, clock: setattr(clock, "now", clock.now + 0.6), "page went quiet"),
    (lambda d, fly, clock: d.module("gone"), "module"),
    (lambda d, fly, clock: d.steer("watchdog", {"stop": True}), "asked to stop"),
    (lambda d, fly, clock: fly(heard), "drone itself"),
])
def test_in_flight_these_still_stop_the_motors_until_the_button_is_let_go(monkeypatch, stop, why):
    drone, fly, clock = in_flight(monkeypatch)
    stop(drone, fly, clock)
    assert not drone.wanted()[1] and why in drone.motors.why
    if why:
        assert not fly(heard, throttle=0)
    assert not fly(heard, motors=False, throttle=0) and fly(heard, throttle=0)


def test_in_flight_mode_a_start_still_needs_a_link_and_the_throttle_at_zero():
    for said, throttle in ((heard(1, link=10), 0), ({}, 0), (heard(1), 0.1)):
        motors = bridge.Motors(seconds=0, bench=False)
        motors.step(1, False, 0, heard(1))
        assert not motors.step(1.1, True, throttle, said)
