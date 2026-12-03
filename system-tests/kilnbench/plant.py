# SPDX-FileCopyrightText: 2026 Bitcrush Testing
# SPDX-License-Identifier: GPL-3.0-or-later
"""A kiln for the DUT to heat: bench change B4.

A firing whose thermocouples never move latches stuck sensor (SWR-SAF-06), so
the simulated couples have to follow the heat. This is a first-order model on
the host, fed with the duty the DUT reports and writing both couples through
fixtureaction once a second.

Deliberately simple. The test concept (section 5.2) wants this to be kiln_sim,
the plant the integration tests run, so that a bench scenario and a host one can
be the same scenario; that needs kiln_sim callable from Python. None of the
tests that use this one is about control quality.

The default parameters are chosen so that a firing *exercises* the output
stage: at 80 degC with a 300 degC full-power rise, holding temperature needs
about 18 % duty, comfortably inside the window where the SSR switches every
window rather than rounding to fully off or on (SWR-CTL-08).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class PlantParams:
    ambient_c: float = 25.0
    full_power_rise_c: float = 300.0  # equilibrium rise above ambient at 100 % duty
    tau_s: float = 300.0
    start_c: float = 80.0
    period_s: float = 1.0
    tc2_offset_c: float = 0.0  # the second couple, relative to the first


@dataclass
class PlantSample:
    t: float  # time.monotonic()
    temp_c: float
    duty: float
    state: int | None
    fault: dict | None


def step(temp_c: float, duty: float, dt: float, p: PlantParams) -> float:
    """dT/dt = (rise * duty - (T - ambient)) / tau, one explicit Euler step."""
    duty = min(max(duty, 0.0), 1.0)
    return temp_c + dt * (p.full_power_rise_c * duty - (temp_c - p.ambient_c)) / p.tau_s


@dataclass
class Plant:
    fixture: Any
    dut: Any
    params: PlantParams = field(default_factory=PlantParams)
    tc: tuple[str, str] = ("tc1", "tc2")
    log: list[PlantSample] = field(default_factory=list)

    def __post_init__(self):
        self.temp_c = self.params.start_c
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._error: BaseException | None = None

    def write(self) -> None:
        self.fixture.call("thermocouple.set", channel=self.tc[0], celsius=round(self.temp_c, 2))
        self.fixture.call(
            "thermocouple.set",
            channel=self.tc[1],
            celsius=round(self.temp_c + self.params.tc2_offset_c, 2),
        )

    def start(self) -> None:
        self.write()
        self._thread = threading.Thread(target=self._run, name="plant", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=10)
        if self._error:
            raise RuntimeError("the plant loop failed") from self._error

    def temp_at(self, t: float) -> float | None:
        """The model's temperature at host time t (the sample before it)."""
        before = [s for s in self.log if s.t <= t]
        return before[-1].temp_c if before else None

    def _run(self) -> None:
        last = time.monotonic()
        try:
            while not self._stop.wait(self.params.period_s):
                now = time.monotonic()
                st = self.dut.status()
                duty = st.get("duty_permille", 0) / 1000.0 if st.get("heat_authorised") else 0.0
                self.temp_c = step(self.temp_c, duty, now - last, self.params)
                last = now
                self.write()
                self.log.append(
                    PlantSample(now, self.temp_c, duty, st.get("state_code"), st.get("fault"))
                )
        except BaseException as e:  # surfaced by stop()
            self._error = e
