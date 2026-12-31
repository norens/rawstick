<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
  <img src="docs/assets/logo-light.svg" alt="Rawstick" width="380">
</picture>

**Fly and watch a Betaflight drone from your computer, over ExpressLRS.**<br>
A program may steer. Only a person has the key.

[Get started](#get-started) · [Your own program](docs/programs.md) · [Safety](docs/safety.md) · [How it works](docs/how-it-works.md) · [What was tested](docs/tested.md)

[![Tests](https://img.shields.io/github/actions/workflow/status/norens/rawstick/test.yml?style=flat-square&label=tests)](https://github.com/norens/rawstick/actions/workflows/test.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-101311?style=flat-square)
![macOS and Linux](https://img.shields.io/badge/macOS%20%C2%B7%20Linux-101311?style=flat-square)
[![MIT licence](https://img.shields.io/badge/licence-MIT-101311?style=flat-square)](LICENSE)

<img src="docs/assets/demo.gif" width="880" alt="The motors are started by holding a button, the 3D drone tilts with the sticks, then the Advanced tab with live charts, and Esc stops the motors">

<sub>A simulated drone. The page is the real one.</sub>

</div>

> [!WARNING]
> **For the bench, without propellers. It has made only a few short flights.** The motors run for at most 15 seconds, at up to
> 20 % throttle, until you set your own limits in `config.toml`. Read the [safety rules](docs/safety.md) first.

You plug an ExpressLRS module into USB. Rawstick owns the radio link, checks every rule before a motor may turn, and
shows you what the drone and the module really say.

- **Everything, raw.** 16 channels, both antennas, SNR, every type of frame in hex, charts, all of it as JSON.
- **Why it won't arm.** The reasons come from Betaflight itself, over the radio: `THROTTLE`, `CALIB`, `RXLOSS`.
- **Any stick.** Keyboard, a radio or gamepad on USB, or your own program over HTTP.
- **A log of every run.** Each start, stop and refusal with its reason, in charts and CSV.
- **Any channel order.** Several drones in one file, chosen by name, never guessed.
- **Small.** Two Python files, two pages, one dependency: pyserial. No build, no account, no cloud.

## When it goes wrong

<img src="docs/assets/stops.png" width="880" alt="How long until the drone itself said its motors had stopped. Tab closed: 0.22 s after the stop was sent. Radio unplugged: 0.17 s after half a second of silence from the page. The 15 s limit: 0.34 s, cut at 15.000 s. Module unplugged: stopped by the drone's own failsafe, seen but not timed. Real BetaFPV Air65, one try each.">

The page only asks. The program next to the module decides: link at least 70 %, fresh telemetry, the right flight
mode, throttle at zero, the drone lying flat. On the bench any doubt stops the motors, and you have to let go of the button before the next start.
[Every rule and its test](docs/safety.md).

## Get started

With [uv](https://docs.astral.sh/uv/):

```sh
git clone https://github.com/norens/rawstick && cd rawstick
cp config.example.toml config.toml   # then describe your drone in it
uv run bridge.py
```

Open http://localhost:8075. The page works before you plug anything in, and finds the module by itself.

`config.toml` has to match your Betaflight: with the wrong channels the sticks do the wrong things.
[How to set it up](docs/setup.md), which module it was made on, and how to run it without uv.

## Steer it from your own program

```python
import time
from sway import Rawstick  # examples/sway.py, one small class to copy

pilot = Rawstick("my autopilot")
while True:
    state = pilot.send(roll=0.5, throttle=0)
    print(state["motors"]["against"])  # every reason why the motors can't start now
    time.sleep(0.05)
```

Choose **Program** on the page, and these sticks go to the drone. Silent for half a second? The motors stop. Any
language with HTTP will do: [the whole API](docs/programs.md).

## See everything

<img src="docs/assets/advanced.png" width="880" alt="The Advanced tab: ten charts of the last minute, sixteen channels in microseconds and raw, the radio link, the drone, and the answers from Betaflight">

## How it fits together

```mermaid
flowchart LR
  K[Keyboard] --> P[Page in the browser]
  J[Radio or gamepad on USB] --> P
  P -->|asks| B[bridge.py<br>decides]
  A[Your program] -->|steers, can't start| B
  B <-->|CRSF over USB| M[ExpressLRS module]
  M <-->|radio| D[Drone, Betaflight]
  B --> L[(Logs)]
```

## Documentation

| | |
|---|---|
| [Set up](docs/setup.md) | Hardware, `config.toml`, running it, a module on another computer |
| [Use it](docs/use.md) | Keys, joysticks, the tabs, the logs |
| [Your own program](docs/programs.md) | The HTTP API, and what will stay compatible |
| [How it works](docs/how-it-works.md) | The parts, the log format, questions to Betaflight |
| [Safety](docs/safety.md) | Every rule, and the test that covers it |
| [What was tested](docs/tested.md) | On what hardware, with what result, and what wasn't |
| [Troubleshooting](docs/troubleshooting.md) | What you see, and what to try |

Tried it with another module or drone? That is the most useful thing you can tell us: [contributing](.github/CONTRIBUTING.md).

## Credits

`crsf.py` is adapted from autonomous-drone by Benjamin Risbey, [MIT](THIRD-PARTY-NOTICES.md).
[elrs-joystick-control](https://github.com/kaack/elrs-joystick-control) also sends a gamepad to an ExpressLRS module.

[MIT licence](LICENSE).
