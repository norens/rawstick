"""Rocks the drone's roll stick from side to side for ten seconds, with the throttle at zero.

The smallest program that steers through Rawstick. Start bridge.py, run this, choose Program on
the page, and watch the sticks. It can't start the motors: only a person can, on the page.
"""

import http.client
import json
import math
import time


class Rawstick:
    def __init__(self, name, host="localhost:8075"):
        self.name, self.link = name, http.client.HTTPConnection(host, timeout=1)

    def send(self, **sticks):
        """Says where the sticks go and returns what the drone says. Call it 20 times a second."""
        self.link.request("POST", "/v1/program", json.dumps({"name": self.name, **sticks}),
                          {"X-Drone-Page": "1"})
        answer = self.link.getresponse()
        body = answer.read()
        if answer.status != 200:
            raise RuntimeError(f"Rawstick refused: {body.decode()}")
        return json.loads(body)


def sway(pilot, seconds=10):
    began, told = time.monotonic(), -1
    try:
        while time.monotonic() - began < seconds:
            t = time.monotonic() - began
            state = pilot.send(roll=0.5 * math.sin(2 * t), throttle=0)
            if int(t) > told:  # once a second is enough to read
                told = int(t)
                tilt = state.get("attitude", {}).get("value", "not heard")
                against = ", ".join(state["motors"]["against"]) or "nothing"
                print(f"{told:3} s  tilt: {tilt}  against the motors: {against}")
            time.sleep(0.05)
    finally:
        pilot.send(stop=True)


if __name__ == "__main__":
    sway(Rawstick("sway"))
