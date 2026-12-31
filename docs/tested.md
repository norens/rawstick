# What was tested

Rawstick has made a few short flights, by one person with one drone. This is everything that was tried, on what, and
what came out of it.

| What | How | Result |
|---|---|---|
| Flying in Acro with a radio, full limits | real Air65 with propellers, TBS Mambo on a Mac, module and program on Linux, Wi-Fi between them, 2026-12-31, from the log and the pilot | three runs of 3 to 7 s, up to 53 % throttle: it flies, but reacts late. In one it tumbled and Betaflight switched itself off; the program followed |
| A pause in the network | the same, on the ground | half a second without the page stopped the motors. In the air that is a fall |
| Flying in Angle with the keyboard, full limits | the same drone, 2026-12-31, from the log | four runs of 3 to 9 s, up to 54 % throttle. An arrow is a full tilt: it turned over |
| Every safety rule of the program | `pytest`, with a simulated drone, on macOS and Linux | passes |
| Questions to Betaflight | real Air65, 2026-12-30, from the log | all five answered; right after the battery it refused because of RXLOSS, BOOTGRACE, CALIB. The ESCs of the Air65 give no temperature, volts or amps |
| The page's tab is closed while the motors run | real Air65, 2026-12-30, from the log | stopped; the drone confirmed it 0.22 s later |
| The radio is unplugged while the motors run | the same | stopped, because the page went quiet for half a second; the drone confirmed it 0.17 s later |
| The module is unplugged while the motors run | real Air65, 2026-12-30, seen by eye | they stopped at once, by the drone's own failsafe |
| USB power, a flat battery, a full one | Chrome on macOS, 2026-12-30, with a **simulated** drone | the page says that the motors have no power, warns, and is ready |
| Changing the flight mode, full limits | Chrome on macOS, 2026-12-31, with a **simulated** radio and drone | the switch and the buttons on the page change it, before and after a start, the last one counts; full sticks reach the drone; a drone that doesn't follow, or falls silent, gives a warning in flight |
| Looking at logs | Chrome on macOS, 2026-12-30, with the four logs of the real module and drone | the same starts, stops and reasons as read by hand |
| A program that steers, to the real module | `examples/sway.py` on a Mac, module on Linux, no drone, 2026-12-30, from the log | the roll channel went from 1400 to 1600 µs, the limit |
| A program that steers | `examples/sway.py`, Chrome on macOS, 2026-12-30, with a **simulated** drone | steers; only the button starts the motors |
| Module, without a drone | Linux, 2026-12-30: this version, arm channel low | port found, frames arrive, none damaged |
| Page | Chrome on macOS, 2026-12-30, with a simulated drone | start, stop, Esc and leaving the window work |
| Radio on USB | TBS Mambo, Firefox on macOS, 2026-12-30, **without a drone** | sticks and arm switch arrive, limits hold |
| Radio on USB | Chrome on macOS, 2026-12-30, with a **simulated** radio and drone | start, stop, unplugging, lost focus and the 15 s limit work |
| Motors from a radio * | TBS Mambo on a Mac, module and program on Linux, real Air65, 2026-12-30, from the log | two starts and stops; the drone confirmed each stop within 0.35 s |
| Real Air65 * | Linux, 2026-12-30: tilt by hand, start, Esc, the 15 s limit | works; the log shows the motors stop after 15.000 s |

\* The propellers were on, against the rule above. The drone didn't take off at the 20 % limit, with the battery
about 21 % full. That is one observation, not a safe limit: a full battery pushes harder.

**Not tested:** Horizon and a change of flight mode in the air on a real drone, a longer flight, flying with everything on one computer, a program that steers a real drone, a real gamepad (only a simulated one), any channel order but
TREA on a drone, the module on macOS, a link lost by distance while the motors run, any other drone or
module, Windows.
