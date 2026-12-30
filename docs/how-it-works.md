# How it works

    page in the browser  --sticks, 20 times a second-->  bridge.py  --CRSF over USB-->  module  --radio-->  drone
                         <--state of the drone---------             <--telemetry------          <--------

| File | What it does |
|---|---|
| `index.html` | The page: keys or a radio, the button, the 3D drone, Advanced. It only asks |
| `config.toml` | Which channel does what on your drone. The limits aren't there on purpose |
| `bridge.py` | Owns the module, limits the sticks, decides about the motors, serves the page |
| `crsf.py` | The CRSF protocol: makes and finds frames, reads telemetry |

`bridge.py` has two parts that run at once. `talk()` sends a frame with all 16 channels every 8 ms and
reads what the module says. The web server takes `POST /sticks` from the page and answers with the
state. They meet in `Drone`, behind one lock. For each frame, `Motors.step()` decides anew whether the
arm channel may be high.

Your own program can move the sticks too: [Fly from your own program](programs.md). Its sticks go straight to
`bridge.py`, which uses them only while the page has chosen Program.

## The log

Each run writes `logs/DATE_TIME.jsonl`, one JSON object a line. `t` is seconds since the start.

    {"t": 0.0, "setup": {"version": "0.7 Waiting Room", "drone": "whoop", "places": {"throttle": 0, ...}, "limits": {...}}}
    {"t": 12.31, "motors": {"asked": true, "on": false, "why": "lay the drone flat"}}
    {"t": 12.31, "channels": [1000, 1500, 1500, 1500, 1000, 2000, ...]}
    {"t": 12.45, "battery": {"volts": 4.1, "amps": 0.3, "mah": 12, "percent": 95}}

`setup` comes once, and says which channel is which (`places`, from 0); logs before 0.4 don't have it.
`module` says that it was connected, or what is wrong. `motors` and `channels` are written when they change, telemetry (`link`, `battery`, `attitude`, `mode`) and answers (`status`, `escs`, ...)
each time it comes. A disk that is slow or full never holds up the sticks: then only the log stops.
Old logs aren't deleted by the program.

`logs.html` shows them. A hole in a line means that nothing was heard for more than a second. Opening it from
the page takes the focus away, so that stops the motors, like any other tab.

## Questions to Betaflight

Telemetry comes by itself. For the rest `bridge.py` asks, with MSP inside CRSF, as a radio's scripts do: the
firmware, the craft name, the status with **every reason why Betaflight refuses to start the motors**, and what
the ESCs say. **Ask now** in Advanced asks all of it. While the drone refuses, the status is asked every 2 s, and
the reasons are shown and logged.

- Only the five questions in `crsf.py` can be asked, and none of them changes anything on the drone.
- Never while the motors run or are asked to: answers hold up the telemetry. On an Air65 the longest gap grew from 0.48 to
  0.83 s, and after 1 s the safety rules stop the motors. So
  the rpm shown here is that of motors at rest.
- A question without an answer in 2 s is asked once more. Then the program doesn't ask by itself for 30 s.
- The reasons have their names only when the drone knows as many of them as Betaflight 2026.6.2. Else their numbers
  are shown, because another version may count them differently.

## What the numbers mean

- **Channels** are what the program sends to the module. Over the air ExpressLRS may round the AUX
  channels or leave out the last ones, depending on its packet rate and switch mode.
- **Quality up** is the share of stick packets that reach the drone.
- **Quality down** on EU firmware (EU_CE_2400) isn't quality: ExpressLRS puts there how often the air
  was free to send. This is in `tx_main.cpp` of 3.6.4.
- **Antennas** are the signal at the drone. ExpressLRS sends dBm as a signed byte and TBS's
  specification has it without the minus; the program reads both.
- **Packet rate** uses the numbering of ExpressLRS 3.6.4. Another version may number it differently.
- **Program answers** is the time from the page to `bridge.py` and back. It doesn't include the radio.
- **Heard** is how old the last telemetry of that kind is. About 0.3 s is normal at 1:8 and 250 Hz.
- **Frames** of type `0x3a` come with every frame we send, so they are only in the table of types. They say how
  often the module wants the sticks and how early (positive) or late ours came.
- **Worst gap** is the longest time between two frames we sent, of the last 1000. We aim at 8 ms.
- A frame of an unknown type is counted and shown raw.

When the link is lost the module just stops sending link statistics, so an old value never counts:
the age of every reading is checked.
