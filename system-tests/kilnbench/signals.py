# SPDX-FileCopyrightText: 2026 Bitcrush Testing
# SPDX-License-Identifier: GPL-3.0-or-later
"""Digital traces, and what the tests read out of them.

Pure: no hardware, no Saleae, no clock. A trace is an initial level and a list
of transition times, which is what a logic analyser records, and everything
here is tested on synthetic traces in tests/test_signals.py before it is
trusted with a real one.
"""

from __future__ import annotations

import bisect
import statistics
from dataclasses import dataclass, field


@dataclass
class DigitalTrace:
    """One channel: its level at t=0 and the time of every change, in seconds."""

    name: str
    initial: int
    times: list[float] = field(default_factory=list)
    end: float = 0.0  # how long the capture ran

    def level_at(self, t: float) -> int:
        n = bisect.bisect_right(self.times, t)
        return self.initial if n % 2 == 0 else 1 - self.initial

    def edges(self, kind: str = "any", t0: float = 0.0, t1: float | None = None) -> list[float]:
        """Edge times in [t0, t1). kind is 'rising', 'falling' or 'any'."""
        t1 = self.end if t1 is None else t1
        lo = bisect.bisect_left(self.times, t0)
        hi = bisect.bisect_left(self.times, t1)
        out = []
        for i in range(lo, hi):
            rising = (self.initial == 0) == (i % 2 == 0)
            if kind == "any" or (kind == "rising") == rising:
                out.append(self.times[i])
        return out

    def pulses(
        self, level: int, t0: float = 0.0, t1: float | None = None
    ) -> list[tuple[float, float]]:
        """Complete intervals at `level` that start and end inside [t0, t1)."""
        t1 = self.end if t1 is None else t1
        start_kind = "rising" if level == 1 else "falling"
        out = []
        for s in self.edges(start_kind, t0, t1):
            i = bisect.bisect_right(self.times, s)
            if i < len(self.times) and self.times[i] < t1:
                out.append((s, self.times[i]))
        return out


def intervals(times: list[float]) -> list[float]:
    return [b - a for a, b in zip(times, times[1:], strict=False)]


@dataclass
class Spread:
    count: int
    mean: float
    stdev: float
    minimum: float
    maximum: float
    median: float

    @classmethod
    def of(cls, values: list[float]) -> Spread:
        if not values:
            return cls(0, float("nan"), float("nan"), float("nan"), float("nan"), float("nan"))
        return cls(
            len(values),
            statistics.fmean(values),
            statistics.pstdev(values),
            min(values),
            max(values),
            statistics.median(values),
        )


def off_multiple(interval: float, period: float) -> float:
    """How far `interval` is from a whole number of periods, as a fraction of one.

    SSR rising edges are a window apart, or several when a window is fully off;
    either way each gap should be a whole number of windows.
    """
    n = max(1, round(interval / period))
    return abs(interval - n * period) / period


# --- UART --------------------------------------------------------------------


@dataclass
class UartByte:
    t: float  # the start bit's falling edge
    value: int
    framing_error: bool


def decode_uart(
    trace: DigitalTrace, baud: int, t0: float = 0.0, t1: float | None = None
) -> list[UartByte]:
    """8N1, LSB first, idle high, sampled at the middle of each bit.

    The start of each byte is the first falling edge after the previous byte's
    stop bit, so a glitch costs one byte rather than the rest of the capture.
    """
    bit = 1.0 / baud
    t1 = trace.end if t1 is None else t1
    out: list[UartByte] = []
    resume = t0
    for start in trace.edges("falling", t0, t1):
        if start < resume:
            continue
        if start + 10 * bit > t1:
            break
        if trace.level_at(start + 0.5 * bit) != 0:
            continue  # a glitch, not a start bit
        value = 0
        for i in range(8):
            if trace.level_at(start + (1.5 + i) * bit):
                value |= 1 << i
        stop_ok = trace.level_at(start + 9.5 * bit) == 1
        out.append(UartByte(start, value, not stop_ok))
        resume = start + 9.5 * bit
    return out


# --- the supervisor's frames (firmware/supervisor/protocol/include/sup_proto.h) --

SUP_SOF = 0xA5
SUP_VERSION = 1
SUP_FRAME_BYTES = 13

SUP_FLAG_PERMIT = 1 << 0
SUP_FLAG_TRIPPED = 1 << 1
SUP_FLAG_TC_VALID = 1 << 2
SUP_FLAG_SELFTEST_OK = 1 << 3
SUP_FLAG_TC2_VALID = 1 << 4

SUP_TRIP_REASONS = [
    "none",
    "overtemp",
    "tc_fault",
    "sensor_stale",
    "self_test",
    "tc_disagree",
    "permit_stuck",
]


def crc16_ccitt_false(data: bytes) -> int:
    """The supervisor's CRC: poly 0x1021, init 0xFFFF, no reflection, no xorout."""
    c = 0xFFFF
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) if c & 0x8000 else (c << 1)
            c &= 0xFFFF
    return c


@dataclass
class SupFrame:
    t: float
    version: int
    seq: int
    chamber_c: float
    cj_c: float
    fault_bits: int
    flags: int
    trip_reason: int

    @property
    def permit(self) -> bool:
        return bool(self.flags & SUP_FLAG_PERMIT)

    @property
    def tripped(self) -> bool:
        return bool(self.flags & SUP_FLAG_TRIPPED)

    @property
    def reason(self) -> str:
        r = self.trip_reason
        return SUP_TRIP_REASONS[r] if r < len(SUP_TRIP_REASONS) else f"unknown({r})"


def parse_sup_frame(raw: bytes, t: float = 0.0) -> SupFrame | None:
    """One 13-byte frame, or None if it is not one. Trusts the CRC, not the SOF."""
    if len(raw) != SUP_FRAME_BYTES or raw[0] != SUP_SOF:
        return None
    if crc16_ccitt_false(raw[:11]) != int.from_bytes(raw[11:13], "little"):
        return None

    def s16(lo: int) -> int:
        return int.from_bytes(raw[lo : lo + 2], "little", signed=True)

    return SupFrame(
        t=t,
        version=raw[1],
        seq=raw[2],
        chamber_c=s16(3) / 10.0,
        cj_c=s16(5) / 10.0,
        fault_bits=int.from_bytes(raw[7:9], "little"),
        flags=raw[9],
        trip_reason=raw[10],
    )


@dataclass
class FrameStream:
    frames: list[SupFrame]
    discarded_bytes: int  # bytes no frame accounted for: noise, or a frame that failed its CRC
    framing_errors: int


def decode_sup_stream(data: list[UartByte]) -> FrameStream:
    """Slide a window until the CRC checks, as the ESP32's decoder does."""
    frames: list[SupFrame] = []
    discarded = 0
    i = 0
    while i + SUP_FRAME_BYTES <= len(data):
        chunk = bytes(b.value for b in data[i : i + SUP_FRAME_BYTES])
        f = parse_sup_frame(chunk, data[i].t)
        if f is not None:
            frames.append(f)
            i += SUP_FRAME_BYTES
        else:
            discarded += 1
            i += 1
    discarded += len(data) - i
    return FrameStream(frames, discarded, sum(1 for b in data if b.framing_error))


def sequence_gaps(frames: list[SupFrame]) -> int:
    """Frames missing between consecutive ones, from the wrapping sequence number."""
    gaps = 0
    for a, b in zip(frames, frames[1:], strict=False):
        step = (b.seq - a.seq) & 0xFF
        if step != 1:
            gaps += 1
    return gaps
