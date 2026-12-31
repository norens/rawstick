# Contributing

**The most useful thing: try it on other hardware.** Rawstick was made on one module and one drone. Tell us in an issue
what you have, what worked and what didn't. [What was tested](../docs/tested.md) is the list to extend.

## Changing the code

```sh
uv run --no-project --with pytest --with pyserial python -m pytest
```

- Every safety rule has a test, and a row in [docs/safety.md](../docs/safety.md). A change to a rule changes all three.
- Nothing about one drone goes into the code. It goes into `config.toml`.
- One dependency, pyserial, and no build step for the pages.
- `/v1/` stays compatible: fields may be added, none removed or changed.
- Say what you tried on real hardware and what only in a simulation.

Name commits and pull requests like `fix(bridge): close the port when the module is unplugged`. The types are feat, fix,
docs, test, refactor, perf, ci and chore. One change per pull request; it is squashed into one commit.

Open an issue before a large change, and before anything that raises the default limits or writes to the drone.

**Propellers off** for every test with motors.
