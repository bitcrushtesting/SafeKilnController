# SPDX-FileCopyrightText: 2026 Bitcrush Testing
# SPDX-License-Identifier: GPL-3.0-or-later
"""The analysis the bench tests rely on, tested without a bench.

A wrong decoder turns a healthy board into a failed test, or worse, a broken one
into a passing one, so each piece is checked here against something it cannot
agree with by accident: the firmware's own CRC check value, a frame encoded by
the supervisor's C++ encoder, and synthetic traces with known content.
"""

from __future__ import annotations

import random

import pytest

from kilnbench import config, plant
from kilnbench.logic import read_digital_csv
from kilnbench.panel import DETENT_HZ, DETENT_STOP_MS, Panel
from kilnbench.signals import (
    DigitalTrace,
    UartByte,
    crc16_ccitt_false,
    decode_sup_stream,
    decode_uart,
    off_multiple,
    parse_sup_frame,
    sequence_gaps,
)

# Encoded by sup_encode() in firmware/supervisor/protocol/src/sup_proto.cpp:
# version 1, seq 200, chamber 812.3 degC, cold junction -1.5 degC, fault OPEN,
# flags PERMIT | TC_VALID | SELFTEST_OK, no trip.
GOLDEN = bytes.fromhex("A501C8BB1FF1FF01000D003B86")


def uart_trace(
    data: bytes,
    baud: int,
    t0: float = 0.001,
    gap: float = 0.0,
    sample_rate: float = 10e6,
    jitter: float = 0.0,
) -> DigitalTrace:
    """What a logic analyser records for `data` sent 8N1, quantised to its rate."""
    bit = 1.0 / baud
    level = 1
    times: list[float] = []
    t = t0
    rng = random.Random(1)

    def put(lv: int, at: float):
        nonlocal level
        if lv != level:
            q = round((at + rng.uniform(-jitter, jitter)) * sample_rate) / sample_rate
            times.append(q)
            level = lv

    for b in data:
        put(0, t)
        for i in range(8):
            put((b >> i) & 1, t + (1 + i) * bit)
        put(1, t + 9 * bit)
        t += 10 * bit + gap
    return DigitalTrace("tx", 1, times, t + 0.001)


# --- the supervisor's wire format ---------------------------------------------


def test_crc_matches_the_firmwares_check_value():
    # test_proto.cpp asserts the same: sup_crc16("123456789") == 0x29B1.
    assert crc16_ccitt_false(b"123456789") == 0x29B1


def test_a_frame_from_the_real_encoder_decodes_field_by_field():
    f = parse_sup_frame(GOLDEN)
    assert f is not None
    assert (f.version, f.seq) == (1, 200)
    assert f.chamber_c == pytest.approx(812.3)
    assert f.cj_c == pytest.approx(-1.5)
    assert f.fault_bits == 1
    assert f.permit and not f.tripped
    assert f.reason == "none"


def test_a_corrupted_frame_is_refused():
    bad = bytearray(GOLDEN)
    bad[4] ^= 0x01
    assert parse_sup_frame(bytes(bad)) is None


def test_the_stream_resynchronises_past_noise_and_a_bad_frame():
    bad = bytearray(GOLDEN)
    bad[7] ^= 0x80
    raw = b"\x00\xa5\x13" + GOLDEN + bytes(bad) + GOLDEN
    stream = decode_sup_stream([UartByte(i * 1e-3, b, False) for i, b in enumerate(raw)])
    assert len(stream.frames) == 2
    assert stream.discarded_bytes == 3 + 13


def test_sequence_gaps_count_wraps_as_continuous():
    def frame(seq):
        f = parse_sup_frame(_with_seq(seq))
        assert f is not None
        return f

    assert sequence_gaps([frame(254), frame(255), frame(0), frame(1)]) == 0
    assert sequence_gaps([frame(1), frame(3), frame(4)]) == 1


def _with_seq(seq: int) -> bytes:
    raw = bytearray(GOLDEN)
    raw[2] = seq
    raw[11:13] = crc16_ccitt_false(bytes(raw[:11])).to_bytes(2, "little")
    return bytes(raw)


# --- UART ----------------------------------------------------------------------


def test_uart_decodes_frames_at_115200_from_a_10_msps_capture():
    data = GOLDEN * 3
    tr = uart_trace(data, 115200, jitter=0.4e-6)
    got = decode_uart(tr, 115200)
    assert bytes(b.value for b in got) == data
    assert not any(b.framing_error for b in got)


def test_uart_survives_gaps_between_frames():
    frames = b"".join(_with_seq(s) for s in range(5))
    tr = uart_trace(frames, 115200, gap=0.0123)
    stream = decode_sup_stream(decode_uart(tr, 115200))
    assert [f.seq for f in stream.frames] == [0, 1, 2, 3, 4]
    assert stream.discarded_bytes == 0


def test_a_wrong_baud_rate_does_not_produce_frames():
    tr = uart_trace(GOLDEN * 4, 115200)
    stream = decode_sup_stream(decode_uart(tr, 57600))
    assert stream.frames == []


# --- traces -------------------------------------------------------------------


def test_edges_and_pulses_of_a_square_wave():
    # 5 Hz, starting low: edges every 100 ms.
    tr = DigitalTrace("heat_en", 0, [0.1 * i for i in range(1, 11)], 1.05)
    assert len(tr.edges("rising")) == 5
    assert tr.edges("falling")[0] == pytest.approx(0.2)
    assert tr.level_at(0.15) == 1 and tr.level_at(0.25) == 0
    highs = tr.pulses(1)
    assert len(highs) == 5
    assert all(b - a == pytest.approx(0.1) for a, b in highs)


def test_ssr_gaps_are_whole_windows():
    assert off_multiple(2.01, 2.0) == pytest.approx(0.005)
    assert off_multiple(6.05, 2.0) == pytest.approx(0.025)
    assert off_multiple(3.0, 2.0) == pytest.approx(0.5)


def test_digital_csv_from_logic2(tmp_path):
    cfg = config.load()
    chans = [cfg.channel("HEAT_EN"), cfg.channel("SSR")]
    p = tmp_path / "digital.csv"
    p.write_text(
        "Time [s],Channel 0,Channel 1\n"
        "0.000000000,0,0\n"
        "0.100000000,1,0\n"
        "0.150000000,1,1\n"
        "0.200000000,0,1\n"
    )
    tr = read_digital_csv(p, chans, 1.0)
    assert tr["HEAT_EN"].initial == 0
    assert tr["HEAT_EN"].times == [0.1, 0.2]
    assert tr["SSR"].times == [0.15]


# --- configuration -----------------------------------------------------------


def test_channels_json_is_consistent():
    cfg = config.load()
    assert [c.index for c in cfg.fitting(8)] == list(range(8))
    # What ST-03 verifies a firing on fits an eight-channel device.
    for name in (
        "HEAT_EN",
        "SSR",
        "COIL_PERMIT",
        "SUPERVISOR_TX",
        "ALARM",
        "ENC_A",
        "ENC_B",
        "ENC_BTN",
    ):
        assert cfg.channel(name).index < 8
    assert cfg.channel("SUPERVISOR_TX").uart_baud == 115200
    # Every probe is on one of J1's 34 signal pins, and no two share one.
    pins = [c.j1 for c in cfg.channels]
    assert len(set(pins)) == len(pins)
    assert all(1 <= p <= 34 for p in pins)


# --- the knob and the plant --------------------------------------------------


class FakeFixture:
    def __init__(self):
        self.calls = []

    def call(self, method, **params):
        self.calls.append((method, params))
        return {}


def test_one_detent_is_one_quadrature_cycle(monkeypatch):
    monkeypatch.setattr("kilnbench.panel.time.sleep", lambda _s: None)
    f = FakeFixture()
    Panel(f).turn(1)
    ((method, params),) = f.calls
    assert method == "sequence.run"
    start, stop = params["steps"]
    # Four edges at 100, 150, 200 and 250 ms; the fifth would be at 300.
    period_ms = 1000 / DETENT_HZ
    assert period_ms * 5 / 4 < DETENT_STOP_MS < period_ms * 6 / 4
    assert start["params"]["hz"] == DETENT_HZ and stop["method"] == "freq.stop"


def test_start_and_abort_walk_the_menu(monkeypatch):
    monkeypatch.setattr("kilnbench.panel.time.sleep", lambda _s: None)
    f = FakeFixture()
    p = Panel(f)
    p.start_program(0)
    assert (p.log.presses, p.log.detents) == (4, 1)
    p.abort()
    assert (p.log.presses, p.log.detents) == (7, 4)
    assert all(params["level"] == "low" for m, params in f.calls if m == "digital.pulse")


def test_the_plant_holds_where_the_defaults_say():
    p = plant.PlantParams()
    duty = (p.start_c - p.ambient_c) / p.full_power_rise_c
    assert 0.1 < duty < 0.3  # SSR switching every window, not rounded off or on
    assert plant.step(p.start_c, duty, 1.0, p) == pytest.approx(p.start_c)
    assert plant.step(p.start_c, 0.0, 1.0, p) < p.start_c
