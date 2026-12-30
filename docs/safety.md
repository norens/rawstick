# Safety rules

The program on the module's computer decides, never the page. Any doubt stops the motors, and the
button has to be let go before they can start again.

**Propellers off.** Nothing here can check that. Flying with propellers is not supported: it needs its
own limits and its own checklist.

Tests are in `test_bridge.py`.

| Rule | Limit | Test |
|---|---|---|
| Good link, to start and to go on | at least 70 %, heard in the last second | `test_motors_start_only_when_all_is_well`, `test_motors_stop_and_stay_off…` |
| Fresh angles and flight mode, to start and to go on | heard in the last second | the same two |
| Angle mode, to start and to go on | failsafe counts as not Angle | the same two |
| Horizon and Acro only if `config.toml` has them, only from a joystick, only while the motors run | everything else is Angle | `test_motors_start_only_in_angle`, `test_anything_else_stays_in_angle`, `test_a_mode_that_is_not_in_the_setup…`, `test_flight_modes_have_to_be_apart…` |
| The drone has to follow a change of flight mode | within 1.5 s, and be in no third one meanwhile | `test_the_drone_has_to_follow_the_flight_mode` |
| To start: drone flat, throttle at zero, motors off, drone not refusing | 0.45 rad, about 26° | `test_motors_start_only_when_all_is_well` |
| The drone has to confirm that it armed | within 2 s, and all the time after | `test_motors_stop_and_stay_off…` |
| Time | 15 s | `test_motors_stop_and_stay_off…` |
| The button has to be let go before a new start | | `test_a_button_down_from_the_beginning_starts_nothing`, and the two above |
| Throttle and sticks | throttle 20 %, roll and pitch 40 %, yaw 50 % | `test_no_request_passes_the_limits` |
| The page has to keep asking | 0.5 s, then the motors stop and the sticks go to the middle | `test_a_page_that_is_gone…` |
| One page only | another page seen in the last 3 s prevents a start, and can't disturb running motors | `test_two_pages_cannot_start…` |
| However the program ends, it sends "stop" first | 10 frames | `test_however_the_program_ends…` |
| No start without the drone's own channels, checked | `config.toml` | `test_a_wrong_setup_starts_nothing`, `test_with_several_drones_it_takes_the_named_one_and_never_guesses`, `test_sticks_go_where_the_setup_says` |
| A program can't start the motors; two at once, 0.5 s of silence or its `stop` stop them | [programs](programs.md) | `test_a_program_…`, `test_trouble_with_a_program…`, `test_no_start_without_a_program…` |
| Nothing but telemetry on the link while the motors run | `Drone.question` | `test_no_question_while…`, `test_no_question_to_an_armed…`, `test_questions_only_read…` |
| A module that comes back doesn't start the motors: the button has to be let go first | `Drone.module` | `test_a_module_that_comes_back…` |
| One program per module | the serial port is locked | the same test |
| This computer only | listens on 127.0.0.1 | `test_other_sites_are_refused…` |
| No other site can move the sticks | checks Host and a header, can't be framed | the same test |

The page adds its own: a 2 second hold to start, or a joystick's switch that was seen off first, and it lets go of everything on Esc, when the window
loses focus, the tab is hidden or the joystick is unplugged or set up anew. These have no automatic test; they were tried by hand.

## What is left

- If the program is killed outright, the computer dies or the cable is pulled, nobody sends "stop".
  Then Betaflight's own failsafe has to do it. On the Air65 that took 1.5 seconds.
- Any program on the same computer can pretend to be the page, and so start the motors. The limits still hold.
- Once the motors run, tilting the drone doesn't stop them.
- In Acro nothing levels the drone, and in Horizon a full stick flips it. The limits on the sticks are the same in every mode.

## Before the battery goes in

1. Propellers off, all four.
2. The drone lies flat, and nothing can touch the motors.
3. The page says `Waiting for the drone`, and only one page is open.
4. You know where Esc is, and you can reach the battery.
