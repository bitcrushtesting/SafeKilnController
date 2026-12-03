# SPDX-FileCopyrightText: 2026 Bitcrush Testing
# SPDX-License-Identifier: GPL-3.0-or-later
"""ST-03: a firing started at the knob drives the heat chain.

The firing is started and aborted at the knob through fixtureaction, a host plant
keeps the couples following the heat, and a Saleae records the outputs for the
whole run. The assertions are on the recording, not on what the DUT says about
itself: the API is used only to know when to act, and to cross-check.

Measured numbers go into summary.json beside the capture, because SWR-TST-18
asks for numbers rather than verdicts.

@relation(ST-03, scope=file)
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict
from typing import Any

import pytest

from kilnbench import bench
from kilnbench.dut import STATE_RUNNING
from kilnbench.panel import Panel
from kilnbench.plant import Plant, PlantParams
from kilnbench.signals import (
    Spread,
    decode_sup_stream,
    decode_uart,
    intervals,
    off_multiple,
    sequence_gaps,
)

SAFETY_PERIOD_S = 0.100  # HEAT_EN toggles once per safety cycle
NFR02_MAX_DELAY_S = 0.050  # SWR-NFR-02: no cycle delayed more than 50 ms
WINDOW_TOLERANCE = 0.05  # SWR-CTL-07's windows, as whole multiples within 5 %
MIN_SUP_RATE_HZ = 4.0  # SYS-SAF-27
CHAMBER_TOLERANCE_C = 5.0
ABORT_TO_QUIET_MAX_S = 1.0
QUIET_AFTER_S = 3.0  # how long after the abort the outputs must stay still


def start_firing(panel: Panel, dut, attempts: int = 3) -> dict:
    """The FIRING sequence. A miscounted detent leaves the confirmation on NO,
    which starts nothing, so going home and trying again is safe."""
    for attempt in range(attempts):
        if attempt:
            panel.home()
        panel.start_program(0)
        try:
            return dut.wait_for(lambda s: s.get("state_code") == STATE_RUNNING, timeout_s=10)
        except TimeoutError:
            continue
    raise TimeoutError(f"the firing did not start in {attempts} attempts at the knob")


@pytest.mark.bench
def test_st03_a_firing_started_at_the_knob_drives_the_heat_chain(
    fixture, dut, logic, run_dir, request
):
    out = run_dir / "ST-03"
    out.mkdir(parents=True, exist_ok=True)
    summary: dict = {"test": "ST-03"}

    params = PlantParams()
    firing_s = request.config.getoption("--firing-seconds")

    # --- IDLE, with the bench changes this test needs ------------------------
    # B2, or a LookupError naming it. Set up before power, so the DUT boots
    # with a present CT rather than finding none.
    idle = bench.bring_to_idle(
        fixture, dut, temp_c=params.start_c, before_power=bench.start_current_gate
    )
    summary["dut"] = {"info": dut.info(), "idle_status": idle}
    cfg = dut.config()
    window_s = cfg["control.window_ms"] / 1000.0
    min_on_s = cfg["control.min_on_ms"] / 1000.0
    min_off_s = cfg["control.min_off_ms"] / 1000.0
    summary["config"] = {"window_s": window_s, "min_on_s": min_on_s, "min_off_s": min_off_s}

    cj = bench.cold_junction_from_frames(logic, out)
    bench.set_cold_junction(fixture, cj, params.start_c)
    summary["cold_junction_c"] = cj

    panel = Panel(fixture)
    plant = Plant(fixture, dut, params)

    # --- the firing -----------------------------------------------------------
    run = logic.start()
    try:
        time.sleep(1.0)  # a second of IDLE at the start of the recording
        plant.start()
        st = start_firing(panel, dut)
        summary["program"] = st.get("program")
        time.sleep(firing_s)
        panel.abort()
        dut.wait_for(lambda s: s.get("state_code") != STATE_RUNNING, timeout_s=10)
        time.sleep(QUIET_AFTER_S + 1.0)
    finally:
        try:
            rec = run.finish(out, "ST-03")
        finally:
            try:
                plant.stop()
            finally:
                bench.power_off(fixture)

    summary["plant"] = [asdict(s) for s in plant.log]
    summary["panel"] = asdict(panel.log)
    failures: list[str] = []

    def check(ok: bool, what: str) -> None:
        if not ok:
            failures.append(what)

    heat_en, ssr, permit = rec["HEAT_EN"], rec["SSR"], rec["COIL_PERMIT"]

    # --- the knob, as the DUT saw it -------------------------------------------
    presses = rec["ENC_BTN"].pulses(0)
    enc_edges = len(rec["ENC_A"].edges()) + len(rec["ENC_B"].edges())
    summary["knob"] = {"presses": len(presses), "encoder_edges": enc_edges}
    made = panel.log.presses + panel.log.long_presses
    check(len(presses) == made, f"{len(presses)} presses recorded, {made} made")
    check(
        enc_edges == 4 * panel.log.detents,
        f"{enc_edges} encoder edges recorded, {4 * panel.log.detents} expected "
        f"for {panel.log.detents} detents",
    )
    abort_t = presses[-1][1] if presses else rec.duration  # release of the last press

    # --- HEAT_EN: a square wave at the safety period while running ------------
    he = heat_en.edges()
    check(len(he) > 10, "HEAT_EN never toggled: the firing did not authorise heat")
    if len(he) > 10:
        run_t0, run_t1 = he[0], he[-1]
        gaps = intervals(he)
        s = Spread.of(gaps)
        summary["heat_en"] = {"first_edge_s": run_t0, "last_edge_s": run_t1, "interval": asdict(s)}
        check(
            abs(s.median - SAFETY_PERIOD_S) <= 0.1 * SAFETY_PERIOD_S,
            f"HEAT_EN median interval {s.median * 1e3:.1f} ms, expected 100 ms",
        )
        check(
            s.maximum <= SAFETY_PERIOD_S + NFR02_MAX_DELAY_S,
            f"HEAT_EN interval up to {s.maximum * 1e3:.1f} ms: a safety cycle "
            f"delayed more than 50 ms (SWR-NFR-02)",
        )
        stop_latency = run_t1 - abort_t
        summary["abort_to_heat_en_quiet_s"] = stop_latency
        check(
            stop_latency <= ABORT_TO_QUIET_MAX_S,
            f"HEAT_EN still toggling {stop_latency:.3f} s after the abort",
        )
        check(rec.duration - run_t1 >= QUIET_AFTER_S, "HEAT_EN did not stay quiet after the abort")
        check(not heat_en.edges("any", 0, 0.9), "HEAT_EN toggled before the firing was started")

        # --- SSR: whole windows, no pulse shorter than the minimum ------------
        rises = ssr.edges("rising", run_t0, run_t1)
        ssr_summary: dict[str, Any] = {"rising_edges": len(rises)}
        summary["ssr"] = ssr_summary
        check(
            len(rises) >= 3,
            f"only {len(rises)} SSR windows: duty never sat between full off and full "
            "on (plant parameters?)",
        )
        if len(rises) >= 3:
            gaps = intervals(rises)
            worst = max(off_multiple(g, window_s) for g in gaps)
            highs = [b - a for a, b in ssr.pulses(1, run_t0, run_t1)]
            lows = [b - a for a, b in ssr.pulses(0, rises[0], run_t1)]
            ssr_summary.update(
                {
                    "window_error_worst": worst,
                    "on": asdict(Spread.of(highs)),
                    "off": asdict(Spread.of(lows)),
                }
            )
            check(
                worst <= WINDOW_TOLERANCE,
                f"an SSR gap is {worst:.1%} of a window off a whole number of windows",
            )
            check(
                min(highs) >= min_on_s * (1 - WINDOW_TOLERANCE),
                f"an SSR on-time of {min(highs) * 1e3:.1f} ms, "
                f"under the {min_on_s * 1e3:.0f} ms minimum",
            )
            if lows:
                check(
                    min(lows) >= min_off_s * (1 - WINDOW_TOLERANCE),
                    f"an SSR off-time of {min(lows) * 1e3:.1f} ms, under the "
                    f"{min_off_s * 1e3:.0f} ms minimum",
                )
        check(not ssr.edges("any", 0, run_t0), "the SSR switched before HEAT_EN started")
        check(
            not ssr.edges("any", run_t1 + SAFETY_PERIOD_S), "the SSR switched after HEAT_EN stopped"
        )
        check(ssr.level_at(rec.duration - 0.001) == 0, "the SSR is still on at the end")

    # --- the supervisor: permitting throughout, and saying so at 10 Hz --------
    check(
        permit.initial == 1 and not permit.edges(),
        "COIL_PERMIT was not high for the whole recording",
    )
    tx = logic.cfg.channel("SUPERVISOR_TX")
    stream = decode_sup_stream(decode_uart(rec["SUPERVISOR_TX"], tx.uart_baud))
    frames = stream.frames
    rate = len(frames) / rec.duration if rec.duration else 0.0
    summary["supervisor"] = {
        "frames": len(frames),
        "rate_hz": rate,
        "discarded_bytes": stream.discarded_bytes,
        "framing_errors": stream.framing_errors,
        "sequence_gaps": sequence_gaps(frames),
    }
    check(rate >= MIN_SUP_RATE_HZ, f"supervisor frames at {rate:.2f} Hz, under 4 Hz (SYS-SAF-27)")
    check(
        stream.discarded_bytes == 0 and stream.framing_errors == 0,
        f"{stream.discarded_bytes} bytes failed to decode, {stream.framing_errors} framing errors",
    )
    check(sequence_gaps(frames) == 0, "the supervisor's sequence number skipped")
    check(all(f.version == 1 for f in frames), "a frame with an unknown version")
    check(
        all(f.permit and not f.tripped and f.reason == "none" for f in frames),
        "a frame reports the permit withdrawn or a trip",
    )

    # The chamber it reports against what the plant set, during the firing.
    deviations = []
    for f in frames:
        t_host = rec.host_start + f.t
        model = plant.temp_at(t_host - 1.0)  # a period behind, for the write to land
        if model is not None:
            deviations.append(f.chamber_c - model)
    if deviations:
        summary["supervisor"]["chamber_minus_plant_c"] = asdict(Spread.of(deviations))
        check(
            max(abs(d) for d in deviations) <= CHAMBER_TOLERANCE_C,
            f"the supervisor's chamber reading strays up to "
            f"{max(abs(d) for d in deviations):.1f} degC from the simulated one",
        )

    # --- nothing to annunciate, and nothing latched ---------------------------
    check(
        not rec["ALARM"].edges(),
        "the buzzer sounded during a firing that neither failed nor finished",
    )
    faults = [s.fault for s in plant.log if s.fault]
    check(not faults, f"the DUT latched a fault during the firing: {faults[:1]}")

    summary["failures"] = failures
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    assert not failures, "ST-03 failed:\n  " + "\n  ".join(failures)
