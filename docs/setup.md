# Set up

## What you need

- A drone with Betaflight and an ExpressLRS receiver, bound to the module, with telemetry on.
- An ExpressLRS transmitter module that speaks CRSF over USB at 115200 baud.
- A computer with macOS or Linux and Python 3.11 or newer, and a USB cable **with data wires**.

It was made on this hardware, and nothing else has been tried:

| Part | Version |
|---|---|
| Module | HappyModel ES24TX Pro, ExpressLRS 3.6.4 EU_CE_2400, DIP switches 5 and 6 on |
| Its USB port | CP2102, 115200 baud (it refuses 400000). CRSF: RX pin 3, TX pin 1, Backpack off |
| Drone | BetaFPV Air65, Betaflight 2026.6.2, ExpressLRS 3.4.3 |

The major versions of ExpressLRS on the module and on the drone must match: 3 and 4 don't talk to
each other.

## Describe your drone

Every drone has its channels in its own order, so Rawstick doesn't start until you describe yours:

    cp config.example.toml config.toml

| In `config.toml` | Where to look in Betaflight |
|---|---|
| `channels = "AETR"` | Receiver tab, Channel Map: its first four letters |
| `arm = 1` | Modes tab: the AUX channel of ARM. It has to be on at 2000 and off at 1000 |
| `angle = 2` | Modes tab: the AUX channel of ANGLE. It has to be on at 2000 |
| `horizon = 1500`, `acro = 1000` | optional. Modes tab: where the channel of ANGLE has to be for the other flight modes, in µs. Acro is where neither ANGLE nor HORIZON is on |
| `port`, `baud` | your module; see the comments in the file |

### Limits

Without these lines the limits are for the bench. For flying read the [safety rules](safety.md) first.

| In `config.toml` | Without it |
|---|---|
| `max_throttle`, `max_tilt`, `max_yaw` | 20, 40 and 50 percent of the full stick, up to 100. Tilt is roll and pitch |
| `max_seconds` | 15. 0 is no limit |
| `start_flat` | `true`: the motors start only when the drone lies flat |

With `max_throttle` over 20 or `max_seconds` over 15 a doubt, such as a pause in telemetry, only warns.

**Several drones?** Give each its own part with a name in `config.toml`, as at the end of the example, and start
with that name: `uv run bridge.py whoop`. Without a name it doesn't start, it never guesses. The name is at the
top of the page and in the log: check it before you start the motors.

All other AUX channels are always sent at 1000, so nothing dangerous may be on there, such as turtle mode.
Failsafe in Betaflight must stop the motors: it is what is left if the computer dies.

Then, **propellers off**, connect the battery and compare: tilt the drone by hand, the model has to tilt the
same way. Press the arrows with the motors off and watch the channels in Betaflight's Receiver tab.

## Run it

**Take the propellers off.** With [uv](https://docs.astral.sh/uv/):

    uv run bridge.py

Or with plain Python:

    python3 -m venv .venv
    .venv/bin/pip install pyserial
    .venv/bin/python bridge.py

Then open http://localhost:8075. The page works without the module too, and the program connects to it as soon
as it is plugged in, also again after it was unplugged. It finds a CP2102 by itself. For any other port, name it
in `config.toml`: something like `/dev/ttyUSB0` on Linux, `/dev/cu.usbserial-0001` on macOS.

If the module is on another computer, run the program there and open a tunnel to it:

    ssh -L 127.0.0.1:8075:127.0.0.1:8075 THAT_COMPUTER
