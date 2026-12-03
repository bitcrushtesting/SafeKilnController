# SPDX-FileCopyrightText: 2026 Bitcrush Testing
# SPDX-License-Identifier: GPL-3.0-or-later
"""The DUT's own read-only web interface (SWR-WEB-26): every route is a GET, so
reading it cannot disturb a test."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

# kiln_state_t, firmware/controller/components/kiln_ports/include/kiln/types.h
STATE_IDLE = 0
STATE_RUNNING = 1
STATE_PAUSED = 2
STATE_COMPLETE = 5
STATE_FAULT = 6


class Dut:
    def __init__(self, base_url: str, timeout_s: float = 2.0):
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s

    def get(self, path: str) -> Any:
        with urllib.request.urlopen(self.base_url + path, timeout=self.timeout_s) as r:
            return json.loads(r.read())

    def status(self) -> dict[str, Any]:
        return self.get("/api/status")

    def info(self) -> dict[str, Any]:
        return self.get("/api/info")

    def config(self) -> dict[str, Any]:
        """Configuration as {key: value}."""
        return {it["key"]: it.get("value") for it in self.get("/api/config")["items"]}

    def reachable(self) -> bool:
        try:
            self.status()
            return True
        except (urllib.error.URLError, OSError, ValueError):
            return False

    def wait_for(self, predicate, timeout_s: float, poll_s: float = 0.25) -> dict[str, Any]:
        """Poll the status until `predicate(status)` holds; the last status either way."""
        deadline = time.monotonic() + timeout_s
        last: dict[str, Any] = {}
        while time.monotonic() < deadline:
            try:
                last = self.status()
                if predicate(last):
                    return last
            except (urllib.error.URLError, OSError, ValueError):
                pass
            time.sleep(poll_s)
        raise TimeoutError(
            f"DUT did not reach the expected state within {timeout_s} s; last: {last}"
        )
