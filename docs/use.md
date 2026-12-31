# Use it

The line at the top is always there: what the drone is doing, why the motors stopped, what you fly with, and
the button that starts and stops the motors.

| Fly with | Start | Stop | Sticks |
|---|---|---|---|
| **Keyboard** | hold the button 2 s | the button or Esc | W and S throttle, which stays where you leave it; A and D turn; arrows tilt |
| **Joystick**: a radio | arm switch up | arm switch down, the button or Esc | the radio's own |
| **Program** | hold the button 2 s | the button, Esc or the program | [your own program](programs.md)'s |
| **Joystick**: a gamepad | hold the right shoulder button | let it go, the button or Esc | left: throttle and yaw, right: pitch and roll |

Changing between them stops the motors, and so does leaving the window. The browser remembers the choice.

**For the radio**, connect it by USB to the computer with the browser, in joystick mode, with the model that
flies this drone: then its channels are in the drone's order and nothing has to be set. Click the page and move
a stick. If something else moves, or for any other device, open the **Joystick** tab: choose the device, press
Find and move the stick you want. The browser remembers it for each device. The switch has to
be seen down before it can start anything: after connecting, after any stop, and after leaving the window. Turn off the radio's own transmitter if it could reach the drone.

**Angle, Horizon, Acro**: with `horizon` or `acro` in [config.toml](setup.md) the buttons under Mode change the flight
mode at any time, with the keyboard or a joystick. A radio also does it with the switch you fly with, as long as its
channel is among the axes; for anything else choose an axis or a button in the **Joystick** tab (a gamepad button needs
*Turn round*, so that letting it go means Angle). What you did last counts, the button or the switch. The motors start
in any mode, once the drone says that it is in it. Programs stay in Angle.

**Limits** are for the bench until [config.toml](setup.md#limits) says more. Then the line at the top shows them, and
warnings next to MOTORS ON while they run.

**Fly** shows the drone in 3D and the sticks as they are sent; the grey field is how far the limits let them go.
**Advanced** shows everything there is, raw: charts of the last minute, all channels, the link, the serial port,
the radio's axes, and every type of frame the module sends, known or not. "Copy everything as JSON" is the best
thing to attach to a bug report.

Each run writes a log to `logs/`: [what is in it](how-it-works.md#the-log). **Logs** at the top of the page
shows each start and refusal with its reason, charts of everything, and saves CSV. It needs neither the drone nor
the module: open `logs.html` from the disk and choose a file.
