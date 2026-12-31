# Safety rules

The program on the module's computer decides, never the page. After any stop the button has to be let go before
the motors can start again.

**Two sets of rules.** Without limits in `config.toml` it is for the **bench**: 20 % throttle, 15 s, and any doubt
stops the motors. With `max_throttle` over 20 or `max_seconds` over 15 (or 0, no limit) it is for **flight**: a doubt
only warns, because a stop would drop the drone.

**On the bench the propellers are off.** Nothing here can check that. Rawstick has flown nothing yet, so whoever
lifts the limits is the first to try.

Tests are in `test_bridge.py`.

| Rule | Limit | Test |
|---|---|---|
| Good link: to start, and on the bench to go on | at least 70 %, heard in the last second | `test_motors_start_only_when_all_is_well`, `test_motors_stop_and_stay_off…`, `test_in_flight…` |
| Fresh angles and flight mode: the same | heard in the last second | the same |
| The drone is in the flight mode it was asked for: to start in it, and on the bench to go on | after a change it has 1.5 s and may be in no third mode; failsafe is a wrong one | `test_motors_start_in_any_mode…`, `test_the_drone_has_to_follow_the_flight_mode` |
| Horizon and Acro only if `config.toml` has them. A program always flies in Angle | everything else is Angle | `test_an_unknown_mode_is_angle`, `test_the_keyboard_changes…`, `test_a_mode_that_is_not_in_the_setup…`, `test_flight_modes_have_to_be_apart…` |
| To start: throttle at zero, motors off, drone not refusing, and flat unless `start_flat = false` | 0.45 rad, about 26° | `test_motors_start_only_when_all_is_well`, `test_the_time_limit_and_the_flat_start…` |
| The drone says that it armed. In flight too: if it says that it is off, so is the button | within 2 s, and all the time after | `test_motors_stop_and_stay_off…`, `test_in_flight_these…` |
| Time | 15 s, or `max_seconds` | `test_motors_stop_and_stay_off…`, `test_the_time_limit…` |
| The button has to be let go before a new start | | `test_a_button_down_from_the_beginning_starts_nothing`, and the two above |
| Throttle and sticks | throttle 20 %, roll and pitch 40 %, yaw 50 %, or what `config.toml` says | `test_no_request_passes_the_limits`, `test_the_limits_come_from_the_setup…`, `test_wrong_limits…` |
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
- **In flight a stop is a fall.** The page stops the motors when it is closed or loses the focus, when the joystick is
  unplugged, or when it is silent for 0.5 s. So run Rawstick and the browser on the computer that has the module, not
  through a network.
- In flight nobody here acts on a lost link: Betaflight's failsafe does. Set it up and try it first.
- Once the motors run, tilting the drone doesn't stop them.
- In Acro nothing levels the drone, and in Horizon a full stick flips it. The limits on the sticks are the same in every mode. A key is all or nothing, so with the keyboard that is hard to fly.

## Before the battery goes in

1. Propellers off, all four.
2. The drone lies flat, and nothing can touch the motors.
3. The page says `Waiting for the drone`, and only one page is open.
4. You know where Esc is, and you can reach the battery.
