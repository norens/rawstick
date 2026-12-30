# Troubleshooting

| You see | Try |
|---|---|
| Which drone? | There are several in `config.toml`, or the name is wrong. Start with one of the names it shows |
| config.toml isn't there | See [Set up your drone](setup.md) |
| Found 0 CP2102 serial ports | The cable may have no data wires. Try another one, then name the port in `config.toml` |
| Permission denied on the port (Linux) | Add yourself to the group that owns it (`uucp` or `dialout`), then log in again |
| Could not exclusively lock the port | Another program holds the module. Close it |
| Address already in use | Rawstick is already running |
| Waiting for the drone | Is the drone powered and bound? Do the major versions of ExpressLRS match? |
| Linked, waiting for telemetry | Turn on telemetry in Betaflight, and a telemetry ratio such as 1:8 in the module |
| The drone itself refuses to start | The page says why, in Betaflight's own words, such as THROTTLE or CALIB. On USB without a battery it always refuses, because the motors don't answer |
| BATTERY LOW | Betaflight says that 10 % or less is left. It works that out from its own battery settings, so if the battery is full, check those |
| The drone isn't in Angle mode | The AUX channel you named as `angle` has to turn on Angle mode at 2000 |
| Choose Angle mode to start | The flight mode switch of the joystick isn't at Angle |
| The drone isn't in Horizon or Acro mode | It didn't follow within 1.5 s. Compare `horizon` and `acro` in `config.toml` with Betaflight's Modes tab |
| This page is open twice | Close the other one. After a reload, wait 3 seconds |
| No joystick | Choose joystick mode on the radio, click the page, move a stick. Advanced shows what the browser sees |
| No answer from the program | It has ended, or the tunnel has. Look at its terminal |

Still stuck? Open an issue with **Copy everything as JSON** from the Advanced tab, or the log of that run.
