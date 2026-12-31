# Rawstick

Fly and watch a Betaflight drone from a computer, through an ExpressLRS module on USB. One program owns the link and the safety rules; the keyboard, a joystick and other programs are just inputs to it.

It is for specialists with different drones and needs. Nothing about one drone goes into the code, it goes into `config.toml`. The interface shows as much raw data as it can, rather than explanations. Everything is in English.

## The code
- `bridge.py` owns the module, the rules (`Motors`, `Drone`), the log and the local server. `crsf.py` is the protocol. `index.html` and `logs.html` are the pages, without a build step or libraries.
- Python 3.11 with pyserial only, on macOS and Linux. `examples/` also has to run on older Python.
- `/v1/` stays compatible: fields may be added, none removed or changed. See `docs/programs.md`.
- Tests: `uv run --no-project --with pytest --with pyserial python -m pytest`. Every safety rule has one, and is listed in `docs/safety.md`.
- `docs/tested.md` says plainly what was tested, how, and what wasn't. A simulated drone is called simulated.

## Commits and releases
- `type(scope): what changes`, in the imperative, up to about 70 characters. Types: feat, fix, docs, test, refactor, perf, ci, chore. Scopes: bridge, crsf, page, logs, safety, api, examples.
- The body says what was wrong or missing, what happens now, and how it was checked: tests, a simulated drone or real hardware.
- One change is one branch (`fix/module-reconnect`) and one pull request, squashed into `main` when the tests pass.
- A release is a tag `v0.7.0` with notes: what is new, what was tried on real hardware, what wasn't.

## Safety
- Propellers off and battery out unless the person at the drone has just said otherwise. Never send a motor start to a powered drone from a script: a person presses the button. Scripts first check that the voltage is under 2 V.
- The program on the module's computer decides, never the page: link at least 70 %, fresh telemetry, the flight mode asked for, throttle at zero, drone lying flat, one page only. On the bench any doubt stops the motors; in flight it only warns, because a stop is a fall. Stop, the arm switch, a silent page or an unplugged joystick or module always stop them. After any stop the button has to be let go before a new start.
- Programs can steer and stop, never start the motors.
- Without limits in `config.toml` they are for the bench: 20 % throttle, 15 s. A specialist can lift them there; don't add restrictions beyond `docs/safety.md` unasked.
- Betaflight is only read (`crsf.QUESTIONS`), and never while the motors run: asking stretched the longest telemetry gap from 0.48 to 0.83 s, and at 1 s the rules stop the motors.
- Listens on 127.0.0.1 only; checks Host and a header, so that other sites can't move the sticks.
- Easter eggs never touch the motors, the sticks, a warning or a reason, and never hide the truth while the motors run.

## Learned on the hardware
- ExpressLRS sends RSSI as a signed byte, unlike TBS's specification. On EU_CE firmware "downlink quality" is how often the air was free (LBT). Without a link the module sends no link statistics, only `0x3A` timing frames.
- Telemetry 1:8 at 250 Hz: attitude, battery and mode come about every 0.3 s, link statistics every 0.24 s.
- RTS restarts the HappyModel ES24TX Pro, then it needs 1.5 s. Its CP2102 refuses 400000 baud.
- On USB without a battery Betaflight refuses to arm (DSHOT_TELEM), because the motors don't answer.
