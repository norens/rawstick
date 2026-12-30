# Security

Report it privately, with [a security advisory](https://github.com/norens/rawstick/security/advisories/new), not in an issue. Most
serious is anything that starts the motors, or keeps them running, against the [safety rules](../docs/safety.md).

What Rawstick protects against: it listens on 127.0.0.1 only, and other sites open in the browser can't move the sticks
or read the logs.

What it doesn't: another program on the same computer can pretend to be the page, and so start the motors.
