# SPDX-FileCopyrightText: 2026 Bitcrush Testing
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bench fixtures. A test marked `bench` is skipped unless the bench is named on
the command line, so `pytest` with no options runs only the offline tests."""

from __future__ import annotations

import datetime
import os
from pathlib import Path

import pytest

from kilnbench import config as logic_config
from kilnbench.dut import Dut

HERE = Path(__file__).resolve().parent.parent


def pytest_addoption(parser):
    g = parser.getgroup("safekiln bench")
    g.addoption(
        "--fixture-port",
        default=os.environ.get("FIXTUREACTION_PORT"),
        help="fixtureaction's serial port (or FIXTUREACTION_PORT)",
    )
    g.addoption(
        "--dut-url",
        default=os.environ.get("SAFEKILN_URL", "http://safekiln.local"),
        help="the DUT's web interface (or SAFEKILN_URL)",
    )
    g.addoption(
        "--saleae-address",
        default=os.environ.get("SALEAE_ADDRESS", "127.0.0.1"),
        help="Logic 2's automation server",
    )
    g.addoption("--saleae-port", type=int, default=int(os.environ.get("SALEAE_PORT", "10430")))
    g.addoption(
        "--channels",
        default=str(logic_config.DEFAULT_CHANNELS),
        help="the Saleae channel configuration",
    )
    g.addoption(
        "--results-dir", default=str(HERE / "results"), help="where captures and summaries go"
    )
    g.addoption(
        "--firing-seconds",
        type=float,
        default=120.0,
        help="how long ST-03 lets the firing run before aborting it",
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("--fixture-port"):
        return
    skip = pytest.mark.skip(reason="bench test: give --fixture-port (and a DUT and a Saleae)")
    for item in items:
        if "bench" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def fixture(request):
    """fixtureaction, holding a lease: if this process dies the bench goes safe."""
    from fixtureaction import FixtureClient  # noqa: PLC0415 -- bench only

    with FixtureClient(request.config.getoption("--fixture-port")) as f:
        f.call("system.safe")
        f.hold_lease()
        try:
            yield f
        finally:
            f.call("system.safe")


@pytest.fixture(scope="session")
def dut(request) -> Dut:
    return Dut(request.config.getoption("--dut-url"))


@pytest.fixture(scope="session")
def logic(request):
    from kilnbench.logic import LogicAnalyser  # noqa: PLC0415 -- needs logic2-automation

    cfg = logic_config.load(Path(request.config.getoption("--channels")))
    la = LogicAnalyser(
        cfg,
        address=request.config.getoption("--saleae-address"),
        port=request.config.getoption("--saleae-port"),
    )
    try:
        yield la
    finally:
        la.close()


@pytest.fixture(scope="session")
def run_dir(request) -> Path:
    stamp = datetime.datetime.now().strftime("%Y-%m-%dT%H%M%S")
    d = Path(request.config.getoption("--results-dir")) / stamp
    d.mkdir(parents=True, exist_ok=True)
    return d
