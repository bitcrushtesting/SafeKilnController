<!--
SPDX-FileCopyrightText: 2026 Bitcrush Testing
SPDX-License-Identifier: GPL-3.0-or-later
-->

# System tests

Level 10 of the V-model in [`docs/v-model-process.md`](../docs/v-model-process.md):
the assembled board, both firmwares, on a bench, verified against the system
requirements in [`docs/02_system_req.sdoc`](../docs/02_system_req.sdoc). In the
four levels of [`docs/test-concept.md`](../docs/test-concept.md) this is **L4,
hardware in the loop**, the level that proves the things simulation cannot: that
the supervisor's series element opens the coil, that a hung ESP32 lets the
contactor go, that a real MAX31856 sees a broken couple.

| File | What |
|---|---|
| [`10_system_tests.sdoc`](10_system_tests.sdoc) | The specification: one `ST-` item per test, each related to the `SYS-` requirement it verifies and, where the number lives lower down, to the `HWR-` or `SWR-` item that holds it |
| [`bench.md`](bench.md) | The bench: what is wired where, what has to be added before some tests can run, and how to commission it |
| [`fixture/`](fixture/) | The pinned-stack fixture that contacts the board's test points |

**Nothing here has been run.** The specification is written ahead of the bench,
as rule 4 of the process asks, and every test says whether the bench as it
stands can run it.

## The instrument: fixtureaction

The bench is driven by [fixtureaction](https://github.com/bitcrushtesting/fixtureaction),
a separate project included here as a git submodule at
[`fixtureaction/`](fixtureaction/), so that the bench a result was recorded on is
pinned to a commit like everything else. After cloning:

```sh
git submodule update --init system-tests/fixtureaction
```

It is an STM32G0B1 (a NUCLEO-G0B1RE) that stimulates the DUT's inputs and measures its
outputs, speaking JSON-RPC over USB, with a Python client, a CLI and an MCP
server. Its safekiln files are the bench's wiring and limits:

- `fixtureaction/examples/safekiln/config.json`: which fixture pin goes to which
  test point, and the thermocouple modules' circuit constants.
- `fixtureaction/examples/safekiln/profile.json`: the limits an agent or a
  script may not exceed. Locked once loaded, until the fixture is reset.
- `fixtureaction/docs/safekiln.md`: the thermocouple modules and the measurements
  this specification grew from.

What it gives the tests, and why each matters here:

| fixtureaction | Used for |
|---|---|
| `thermocouple.set`, `thermocouple.ramp` on two isolated MCP4725 modules | The chamber, as the supervisor's two MAX31856 see it |
| `relay.set` on `tc1_wire`, `tc2_wire` | A broken couple, as a real open circuit the front end has to detect |
| `relay.set` on `supply`, `lid` | Power cycles, and the lid interlock |
| `digital.set` on `esp_en`, `sup_reset` | Holding either microcontroller in reset: the independence tests |
| `digital.pulse` on `sup_clear`, `enc_btn`, and `freq.quadrature` on `enc` | The panel: the supervisor's clear button and the knob, which is the only way to start a firing ([`SWR-WEB-26`](../docs/03_software_req.sdoc)) |
| `edge.start`, `edge.read` on `heat_en`, `ssr`, `alarm`, `coil_permit` | Microsecond edges: SSR windows, the `HEAT_EN` square wave, buzzer rhythms |
| `measure.latency` with `quiet_ms` | "Heat off within 500 ms", measured from the stimulus to the last edge of a signal that stops toggling |
| `adc.read`, `adc.capture` on `heat_en_dc`, rails | The charge pump's decay, which is a slope rather than an edge |
| `analog.wave` on `ct` | Heater current, as a 50 Hz sine at `CURR_SENSE` |

The DUT is observed a second way, through its own read-only web interface:
`GET /api/status` for state, fault and warnings, `GET /api/current` for what it
measures, `GET /api/events` for the stream. The web interface can change nothing
(`SWR-WEB-26`), so reading it cannot disturb a test. Where a test asserts on a
**pin**, the pin is the evidence; where it asserts on a **fault code**, the API is.
The two are kept apart on purpose: the supervisor's permit line is measured,
never inferred from what the controller reports about it (test concept §5.6).

## Running

Low voltage only: 12 V, a dummy coil, a resistor. **No mains, no kiln** (see
[`bench.md`](bench.md)).

```sh
cd system-tests/fixtureaction
uv run fixtureaction-mcp --port /dev/cu.usbmodem1303 \
  --config examples/safekiln/config.json --profile examples/safekiln/profile.json
```

That gives an agent the bench as tools. A script uses the client instead:

```python
from fixtureaction import FixtureClient

with FixtureClient("/dev/cu.usbmodem1303") as f:
    f.hold_lease()  # the bench goes safe if this script dies
    f.call("relay.set", channel="supply", closed=True)
    ...
    r = f.measure_latency(
        {"method": "relay.set", "params": {"channel": "lid", "closed": False}},
        {"channel": "heat_en", "quiet_ms": 350},
        timeout_ms=2000,
    )
```

### The automated tests

`tests/` holds pytest tests, one file per `ST-` item (`test_st03_firing.py`), on a
small library, `kilnbench/`: the knob, the simulated kiln, the DUT's API, the
Saleae, and the analysis of what it recorded. A Saleae logic analyser records
every test; its wiring and configuration are in [`saleae/`](saleae/README.md).

```sh
cd system-tests
uv run pytest                     # offline: the decoders and analysis, no hardware

uv run --group bench --with-editable ./fixtureaction pytest -m bench \
    --fixture-port /dev/cu.usbmodem1303 --dut-url http://safekiln.local
```

The offline tests check the analysis against things it cannot agree with by
accident: the supervisor CRC's check value from the firmware's own tests, a
frame encoded by the supervisor's C++ encoder, and synthetic captures. A bench
test with no `--fixture-port` is skipped, not failed.

Logic 2 must be running with its automation server on (port 10430, or
`--saleae-port`). Each bench test writes `results/<timestamp>/<ST-id>/`: the
capture as `.sal`, its raw export, and `summary.json` with every measured number
and every failed check. The captures are large and are not committed; the
summaries are the record.

| Test | Automated in | Needs |
|---|---|---|
| ST-03 | `tests/test_st03_firing.py` | B2 (the current gate) |

## Recording a result

A run is evidence only if it can be found again and says what it ran against.
Each run records:

- the `ST-` UID and the git revision of this document,
- the DUT: board serial, both firmware versions (`GET /api/info`, and the
  supervisor's from its frames),
- the bench: fixtureaction firmware version, the `config.json` and
  `profile.json` revisions, the thermocouple modules' last calibration,
- every measured number, not only the verdict. `SWR-TST-18` asks for numbers
  rather than assertions, and a latency of 480 ms against a 500 ms limit is a
  pass that somebody needs to see.

Results go in `system-tests/results/<date>-<board>/`, one file per test. A
system release (gate in §9 of the process) is a tag whose results directory has
every `ST-` passed or assessed.

## Coverage of the system requirements

The process's exit criterion is that every `SYS-` has a passing `ST-`. Most of
the hardware items are verified by inspection (`I`) and have no test here; that
is their verification method, not a gap.

| `SYS-` | Verification | Tests |
|---|---|---|
| `SYS-SAF-01` fail-safe on any single failure | A, T | ST-04, ST-05, ST-07, ST-11, ST-12, ST-13, ST-18 |
| `SYS-SAF-02` heat only by continuous assertion | A, T | ST-02, ST-04 |
| `SYS-SAF-25` independent over-temperature and couple-fault trip | A, T | ST-05, ST-07, ST-08 |
| `SYS-SAF-26` the supervisor's latch | A, T | ST-06 |
| `SYS-SAF-27` reports at 4 Hz, stale is a fault | A, T | ST-03 (rate, from the decoded frames), ST-09 |
| `SYS-HW-05` encoder and button | I | ST-03, ST-19 (also tested) |
| `SYS-HW-07` refresh-to-hold heat enable | I, T | ST-04 |
| `SYS-HW-08` pull-downs, no glitching pins | I, T | ST-02 |
| `SYS-HW-09` on-board buzzer | I | ST-17 (also tested) |
| `SYS-HW-11`, `-16`, `-17` current transformer | I | ST-11 to ST-14 (signal level only, see `bench.md`) |
| `SYS-HW-14` 12 V supply | I | ST-01 (also tested) |
| `SYS-HW-21` lid interlock | I, T | ST-10 |
| `SYS-HW-26` separate supervisor | I, T | ST-05, ST-15 |
| `SYS-HW-27` one-way link | I, T | ST-05, ST-09 |
| `SYS-HW-28` local clear only | I, T | ST-06 |
| `SYS-HW-24` | superseded | none |
| all other `SYS-HW-`, `SYS-SAF-03`, `SYS-SAF-24` | I | none: inspection |

`SWR-NFR-01` to `SWR-NFR-04`, which `SWR-TST-18` says must be measured on target,
are covered by ST-16 and by the latencies in ST-04, ST-07 and ST-10.

## What this bench cannot do

Stated here so that a pass is not read as more than it is. Each is described in
[`bench.md`](bench.md), with what would close it.

- **No real current through a real transformer.** The CT is unplugged and
  `CURR_SENSE` is driven as a voltage, so the CT, its burden and its
  anti-alias network are not tested, and `SWR-TST-28` is not met.
- **No real contactor.** The coil is a dummy; "the contactor opened" means the
  coil current stopped, not that contacts parted.
- **The lid is one relay.** The sense input and the series contact open
  together, so a broken series contact behind a healthy sense line cannot be
  presented (test concept §5.5).
- **No short, short-to-supply or reversed couple.** Only an open circuit, by
  relay. Reversal is emulated by its symptom, a reading that falls under heat.
- **The display is not observed.** Screens are tested on the host (`test_hmi`);
  here only what the knob causes is checked.
