# SPDX-FileCopyrightText: 2026 Bitcrush Testing
# SPDX-License-Identifier: GPL-3.0-or-later
"""The knob, operated through fixtureaction.

The local input is the only way to start or abort a firing (SWR-WEB-26), so the
tests turn and press it. The menu paths are those of
firmware/controller/components/kiln_hmi/src/hmi.cpp:

    start:  press (menu)  press (programs)  n detents  press (confirm: NO)
            one detent (YES)  press
    abort:  press (menu)  two detents (Abort)  press (confirm: NO)
            one detent (YES)  press

Every confirmation defaults to NO, and one detent toggles it, so a miscounted
detent starts or aborts nothing. That makes a retry safe.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

# A detent is one full quadrature cycle, four edges (ENC_COUNTS_PER_DETENT in
# hal_input.cpp). At 5 Hz fixtureaction's quadrature puts its four edges at
# 100, 150, 200 and 250 ms (each period starts low), and the next at 300 ms;
# stopping at 275 ms leaves exactly one detent with 25 ms either side.
DETENT_HZ = 5
DETENT_STOP_MS = 275

PRESS_MS = 100  # well past the 20 ms debounce, well short of a 400 ms long press
LONG_PRESS_MS = 600
SETTLE_S = 0.35  # the HMI runs at 10 Hz; let it see and act on each event


@dataclass
class PanelLog:
    presses: int = 0
    long_presses: int = 0
    detents: int = 0  # commanded, either direction


class Panel:
    def __init__(self, fixture, button: str = "enc_btn", encoder: str = "enc"):
        self.f = fixture
        self.button = button
        self.encoder = encoder
        self.log = PanelLog()

    def press(self) -> None:
        self.f.call("digital.pulse", channel=self.button, level="low", width_ms=PRESS_MS)
        self.log.presses += 1
        time.sleep(PRESS_MS / 1000 + SETTLE_S)

    def long_press(self) -> None:
        self.f.call("digital.pulse", channel=self.button, level="low", width_ms=LONG_PRESS_MS)
        self.log.long_presses += 1
        time.sleep(LONG_PRESS_MS / 1000 + SETTLE_S)

    def turn(self, detents: int = 1) -> None:
        """Clockwise for positive, anticlockwise for negative."""
        for _ in range(abs(detents)):
            self.f.call(
                "sequence.run",
                steps=[
                    {
                        "at_ms": 0,
                        "method": "freq.quadrature",
                        "params": {
                            "channel": self.encoder,
                            "hz": DETENT_HZ,
                            "reverse": detents < 0,
                        },
                    },
                    {
                        "at_ms": DETENT_STOP_MS,
                        "method": "freq.stop",
                        "params": {"channel": self.encoder},
                    },
                ],
            )
            self.log.detents += 1
            time.sleep(DETENT_STOP_MS / 1000 + SETTLE_S)

    def home(self) -> None:
        """Back to the main screen from anywhere on the start and abort paths."""
        for _ in range(3):
            self.long_press()

    def start_program(self, index: int = 0) -> None:
        self.press()
        self.press()
        if index:
            self.turn(index)
        self.press()
        self.turn(1)
        self.press()

    def abort(self) -> None:
        self.press()
        self.turn(2)
        self.press()
        self.turn(1)
        self.press()
