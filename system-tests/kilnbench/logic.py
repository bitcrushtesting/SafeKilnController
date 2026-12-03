# SPDX-FileCopyrightText: 2026 Bitcrush Testing
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recording with a Saleae through Logic 2's automation server.

`saleae.automation` is imported only when a capture is taken, so the offline
tests run without it installed.
"""

from __future__ import annotations

import csv
import re
import time
from dataclasses import dataclass
from pathlib import Path

from .config import Channel, LogicConfig
from .signals import DigitalTrace

# Inputs per device, so an eight-channel device is given only channels 0-7.
_CHANNELS_PER_DEVICE = {
    "LOGIC": 8,
    "LOGIC_4": 4,
    "LOGIC_8": 8,
    "LOGIC_16": 16,
    "LOGIC_PRO_8": 8,
    "LOGIC_PRO_16": 16,
}
# Only the Pro devices have a settable threshold.
_PRO = {"LOGIC_PRO_8", "LOGIC_PRO_16"}


@dataclass
class Recording:
    traces: dict[str, DigitalTrace]
    duration: float
    host_start: float  # time.monotonic() when the capture started, for coarse alignment
    directory: Path

    def has(self, name: str) -> bool:
        return name in self.traces

    def __getitem__(self, name: str) -> DigitalTrace:
        return self.traces[name]


def read_digital_csv(
    path: Path, channels: list[Channel], duration: float
) -> dict[str, DigitalTrace]:
    """Logic 2's raw export: a row per change, the time and every channel's level.

    Columns are matched by the channel number in their header ("Channel 3");
    if Logic 2 has labelled them otherwise, by order.
    """
    by_index = {c.index: c for c in channels}
    with Path(path).open(newline="") as f:
        rows = csv.reader(f)
        header = next(rows)
        cols: list[Channel] = []
        for i, h in enumerate(header[1:]):
            m = re.search(r"(\d+)\s*$", h)
            idx = int(m.group(1)) if m else sorted(by_index)[i]
            cols.append(by_index[idx])
        traces: dict[str, DigitalTrace] = {}
        last: dict[str, int] = {}
        for row in rows:
            if not row:
                continue
            t = float(row[0])
            for ch, v in zip(cols, row[1:], strict=False):
                level = int(v)
                if ch.name not in traces:
                    traces[ch.name] = DigitalTrace(ch.name, level, [], duration)
                    last[ch.name] = level
                elif level != last[ch.name]:
                    traces[ch.name].times.append(t)
                    last[ch.name] = level
    return traces


class LogicAnalyser:
    def __init__(self, cfg: LogicConfig, address: str = "127.0.0.1", port: int = 10430):
        from saleae import automation  # noqa: PLC0415 -- optional dependency

        self._a = automation
        self.cfg = cfg
        self.manager = automation.Manager.connect(address=address, port=port)
        devices = [d for d in self.manager.get_devices() if not d.is_simulation]
        if cfg.device_id:
            devices = [d for d in devices if d.device_id == cfg.device_id]
        if not devices:
            self.manager.close()
            raise RuntimeError(
                "Logic 2 sees no Saleae device" + (f" {cfg.device_id}" if cfg.device_id else "")
            )
        self.device = devices[0]
        self.device_type = self.device.device_type.name
        self.channels = cfg.fitting(_CHANNELS_PER_DEVICE.get(self.device_type, 8))

    def close(self) -> None:
        self.manager.close()

    def has(self, name: str) -> bool:
        return any(c.name == name for c in self.channels)

    def start(self, *, analog: bool = False) -> RunningCapture:
        a = self._a
        digital = [c.index for c in self.channels]
        analog_ch = [c.index for c in self.channels if c.analog] if analog else []
        dev_cfg = a.LogicDeviceConfiguration(
            enabled_digital_channels=digital,
            enabled_analog_channels=analog_ch,
            digital_sample_rate=self.cfg.digital_sample_rate,
            analog_sample_rate=self.cfg.analog_sample_rate if analog_ch else None,
            digital_threshold_volts=(
                self.cfg.digital_threshold_volts if self.device_type in _PRO else None
            ),
        )
        cap_cfg = a.CaptureConfiguration(
            buffer_size_megabytes=self.cfg.buffer_size_megabytes,
            capture_mode=a.ManualCaptureMode(),
        )
        capture = self.manager.start_capture(
            device_id=self.device.device_id,
            device_configuration=dev_cfg,
            capture_configuration=cap_cfg,
        )
        return RunningCapture(self, capture, time.monotonic())

    def snapshot(self, seconds: float, directory: Path, name: str) -> Recording:
        """A short capture, for reading the supervisor's cold junction and the like."""
        run = self.start()
        time.sleep(seconds)
        return run.finish(directory, name)


class RunningCapture:
    def __init__(self, logic: LogicAnalyser, capture, host_start: float):
        self.logic = logic
        self.capture = capture
        self.host_start = host_start

    def finish(self, directory: Path, name: str) -> Recording:
        """Stop, save the .sal with a UART analyser on the link, export, and read back."""
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        cap = self.capture
        try:
            cap.stop()
            duration = time.monotonic() - self.host_start
            for ch in self.logic.channels:
                if ch.uart_baud:
                    cap.add_analyzer(
                        "Async Serial",
                        label=ch.name,
                        settings={"Input Channel": ch.index, "Bit Rate (Bits/s)": ch.uart_baud},
                    )
            cap.save_capture(filepath=str(directory / f"{name}.sal"))
            raw = directory / f"{name}-raw"
            raw.mkdir(exist_ok=True)
            cap.export_raw_data_csv(
                directory=str(raw), digital_channels=[c.index for c in self.logic.channels]
            )
        finally:
            cap.close()
        traces = read_digital_csv(raw / "digital.csv", list(self.logic.channels), duration)
        return Recording(traces, duration, self.host_start, directory)
