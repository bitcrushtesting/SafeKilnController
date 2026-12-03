# SPDX-FileCopyrightText: 2026 Bitcrush Testing
# SPDX-License-Identifier: GPL-3.0-or-later
"""saleae/channels.json, as objects."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CHANNELS = Path(__file__).resolve().parent.parent / "saleae" / "channels.json"


@dataclass(frozen=True)
class Channel:
    index: int
    name: str
    j1: int
    dut_tp: str
    analog: bool
    uart_baud: int | None


@dataclass(frozen=True)
class LogicConfig:
    device_id: str | None
    digital_sample_rate: int
    analog_sample_rate: int
    digital_threshold_volts: float | None
    buffer_size_megabytes: int | None
    channels: tuple[Channel, ...]

    def channel(self, name: str) -> Channel:
        for c in self.channels:
            if c.name == name:
                return c
        raise KeyError(f"no channel {name} in channels.json")

    def fitting(self, count: int) -> tuple[Channel, ...]:
        """The channels a device with `count` inputs can record."""
        return tuple(c for c in self.channels if c.index < count)


def load(path: Path = DEFAULT_CHANNELS) -> LogicConfig:
    raw = json.loads(Path(path).read_text())
    dev = raw["device"]
    chans = tuple(
        Channel(
            index=c["index"],
            name=c["name"],
            j1=c["j1"],
            dut_tp=c["dut_tp"],
            analog=bool(c.get("analog", False)),
            uart_baud=c.get("uart_baud"),
        )
        for c in raw["channels"]
    )
    indices = [c.index for c in chans]
    names = [c.name for c in chans]
    if len(set(indices)) != len(indices) or len(set(names)) != len(names):
        raise ValueError(f"{path}: a channel index or name is used twice")
    return LogicConfig(
        device_id=dev.get("device_id"),
        digital_sample_rate=int(dev["digital_sample_rate"]),
        analog_sample_rate=int(dev["analog_sample_rate"]),
        digital_threshold_volts=dev.get("digital_threshold_volts"),
        buffer_size_megabytes=dev.get("buffer_size_megabytes"),
        channels=chans,
    )
