# Fly from your own program

An autopilot, hand gestures, a test script: anything that speaks HTTP and JSON can move the sticks. Rawstick
keeps the radio link and every [safety rule](safety.md).

**A program steers, a person has the key.** A program can never start the motors. A person chooses **Program**
on the page and holds the button for 2 seconds. Both can stop them.

Try it: start `bridge.py`, run `python3 examples/sway.py`, choose **Program** on the page and watch the sticks.
The class `Rawstick` in that file is all a Python program needs; copy it.

## Move the sticks

    POST http://localhost:8075/v1/program
    X-Drone-Page: 1

    {"name": "sway", "roll": 0.5, "pitch": 0, "yaw": 0, "throttle": 0}

| Field | |
|---|---|
| `name` | who you are, 1 to 40 letters. Always needed |
| `roll`, `pitch`, `yaw` | -1 to 1. Right, forward and clockwise are positive on a drone set up the usual way |
| `throttle` | 0 to 1 |
| `stop` | `true` stops the motors at once, whoever flies, and prevents a start while you keep saying it |

The numbers are shares of the drone's limits, `setup.limits`: on the bench throttle 1 is 20 % on the drone, with
`max_throttle = 100` it is all of it. What you leave out, or what isn't
a number, is 0. The body may have 1000 bytes. The header is there so that a site in the browser can't do this.

The motors stop, and the person has to let go of the button and hold it again, when:

- you are silent for **0.5 s**. Send 20 to 50 times a second, also when nothing changes
- a second program sends sticks under another name
- the page is closed, loses the focus or gives the sticks to somebody else
- any other [safety rule](safety.md) says so: on the bench the link, telemetry, Angle mode and 15 s

To start, the throttle has to be 0.

## What comes back

    {"attitude": {"value": [0.02, -0.01, 1.57], "age": 0.12},
     "battery": {"value": {"volts": 4.1, "amps": 0.3, "mah": 12, "percent": 95}, "age": 0.2},
     "motors": {"asked": true, "left": 11.4, "why": "", "against": []}, "flies": "program", ...}

- `age` is seconds since it was heard. **Check it:** a value stays there after the drone has gone. About 0.3 s
  is normal. What was never heard is missing.
- `attitude` is pitch, roll and yaw in radians. `link`, `battery` and `mode` are as in `crsf.py`.
- `motors.left` is how many seconds they may still run, or `null` when they are off. Without a time limit it counts
  down from a day; `setup.seconds` is 0 then. `against` is every reason
  why they can't start now, `why` is why they stopped last,
  or why they didn't start, as long as that is still so.
- `motors.mode` is the flight mode asked for, always `angle` when a program flies.
- `motors.warnings` is what would stop them on the bench, but in flight doesn't. `setup.bench` says which it is.
- `flies` is `program` or `page`: whether your sticks are used.
- `channels` is what is sent to the drone, in µs.

`GET /v1/state`, with the same header, gives this and all the raw data of Advanced without sending anything.

Errors: 400 is a body that isn't JSON or has no name, 403 a wrong header, address or size.

## What will stay

Within `/v1/` fields may be added, but none is removed or changes its meaning. Anything else, such as
`/sticks`, belongs to the page and can change at any time.

## What to expect

The drone is heard about 3 times a second through the radio at 1:8 and 250 Hz. That is enough to watch it and
to steer in Angle mode, which levels by itself, but far too slow to stabilise a drone from the computer.
