# SPDX-FileCopyrightText: 2026 Bitcrush Testing
# SPDX-License-Identifier: GPL-3.0-or-later
"""The common states of 10_system_tests.sdoc section 0, as code."""

from __future__ import annotations

import statistics
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .dut import STATE_IDLE, Dut
from .signals import decode_sup_stream, decode_uart

# fixtureaction channel ids, from its examples/safekiln/config.json.
SUPPLY, LID, TC1_WIRE, TC2_WIRE = "supply", "lid", "tc1_wire", "tc2_wire"
TC1, TC2 = "tc1", "tc2"
CT, CT_IDLE = "ct", "ct_idle"

# Bench change B2: CURR_SENSE about its 1.65 V mid-rail. The DUT reads 120 A/V
# (current.ct_a_per_v), so 0.25 V rms is 30 A, its nominal current.
CT_MID_V = 1.65
CT_LOAD_PEAK_V = 0.35
CT_IDLE_PEAK_V = 0.003  # above one ADC count rms, below 0.5 A: set at commissioning


def channel_ids(fixture: Any) -> set[str]:
    """fixtureaction's system.channels, whichever shape it answers in."""
    res = fixture.call("system.channels")
    items = res.get("channels", res) if isinstance(res, dict) else res
    if isinstance(items, dict):
        return set(items)
    return {str(c["id"]) for c in items if isinstance(c, dict) and "id" in c}


def power_off(fixture: Any) -> None:
    fixture.call("system.safe")


def bring_to_idle(
    fixture: Any,
    dut: Dut,
    temp_c: float = 25.0,
    boot_timeout_s: float = 90.0,
    before_power: Callable[[Any], None] | None = None,
) -> dict[str, Any]:
    """SAFE to IDLE.

    The couples are written and connected *before* the supply: the modules are
    powered from the fixture, so they already hold `temp_c`, and the supervisor
    never sees an open couple or a fresh MCP4725's 680 degC at its start-up.
    `before_power` runs in the same gap, for anything else the DUT must find in
    place when it boots, such as the current gate's noise floor: going safe
    first switches every output off, so it cannot be set up before this call.
    """
    fixture.call("system.safe")
    if before_power is not None:
        before_power(fixture)
    fixture.call("thermocouple.set", channel=TC1, celsius=temp_c)
    fixture.call("thermocouple.set", channel=TC2, celsius=temp_c)
    fixture.call("relay.set", channel=TC1_WIRE, closed=True)
    fixture.call("relay.set", channel=TC2_WIRE, closed=True)
    fixture.call("relay.set", channel=LID, closed=True)
    fixture.call("relay.set", channel=SUPPLY, closed=True)
    return dut.wait_for(
        lambda s: s.get("state_code") == STATE_IDLE and s.get("fault") is None,
        timeout_s=boot_timeout_s,
        poll_s=0.5,
    )


def start_current_gate(fixture: Any) -> None:
    """Bench change B2: the large sine passes when the SSR conducts and the coil is
    on; the idle one is the noise floor of a present CT carrying nothing."""
    missing = {CT, CT_IDLE} - channel_ids(fixture)
    if missing:
        raise LookupError(
            f"fixtureaction has no channel {sorted(missing)}: bench change B2 (the current gate) "
            "is not in its config.json"
        )
    fixture.call(
        "analog.wave",
        channel=CT,
        shape="sine",
        hz=50,
        min_v=CT_MID_V - CT_LOAD_PEAK_V,
        max_v=CT_MID_V + CT_LOAD_PEAK_V,
    )
    fixture.call(
        "analog.wave",
        channel=CT_IDLE,
        shape="sine",
        hz=50,
        min_v=CT_MID_V - CT_IDLE_PEAK_V,
        max_v=CT_MID_V + CT_IDLE_PEAK_V,
    )


def cold_junction_from_frames(logic: Any, directory: Path, seconds: float = 2.0) -> float:
    """The supervisor reports its cold junction in every frame; the simulated
    couples have to subtract exactly that, not room temperature."""
    rec = logic.snapshot(seconds, directory, "cold-junction")
    ch = logic.cfg.channel("SUPERVISOR_TX")
    stream = decode_sup_stream(decode_uart(rec["SUPERVISOR_TX"], ch.uart_baud))
    if not stream.frames:
        raise RuntimeError("no supervisor frame in the cold-junction snapshot")
    return statistics.median(f.cj_c for f in stream.frames)


def set_cold_junction(fixture: Any, cj_c: float, temp_c: float) -> None:
    for tc in (TC1, TC2):
        fixture.call("thermocouple.set", channel=tc, celsius=temp_c, cold_junction_c=round(cj_c, 1))
