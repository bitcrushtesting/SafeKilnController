<!--
SPDX-FileCopyrightText: 2026 Bitcrush Testing
SPDX-License-Identifier: GPL-3.0-or-later
-->

# The system-test bench

The safekiln board, rev A, on the pinned fixture in [`fixture/`](fixture/), with
a fixtureaction board (NUCLEO-G0B1RE) behind it. The channel map below is
fixtureaction's `examples/safekiln/config.json`, which was derived from the
schematic; **none of it has been connected to a board yet.**

## Safety of the bench itself

- **Low voltage only.** 12 V from a bench supply through the `supply` relay, a
  12 V dummy coil at J8 in place of the contactor, a resistor at J6 in place of
  the SSR's load. No mains anywhere on the bench, and no kiln.
- fixtureaction's safe state opens `supply`, `lid`, `tc1_wire` and `tc2_wire`:
  if the test script dies, its lease expires and the DUT is unpowered.
- The fixture's safe state is **not** a safety function, and neither is
  anything else here. The bench is safe because nothing on it can hurt anyone,
  not because software keeps it so.

## Channels

`TP` numbers are the DUT's. The fixture's own plate and its header J1 number
differently: wire by net name. Every sense line has a series resistor (1 kΩ
unless stated) so that neither side can power the other.

| Channel | Type | Fixture pin | DUT | Net and purpose |
|---|---|---|---|---|
| `heat_en` | input | PC0 | TP19 | `HEAT_EN`: the square wave the charge pump needs |
| `ssr` | input | PC1 | TP17 | SSR drive: the time-proportioning windows |
| `alarm` | input | PC2 | TP23 | Buzzer drive: the annunciation rhythms |
| `coil_permit` | input | PC3 | TP34 | The supervisor's permit, high permits heat |
| `coil_feedback` | input | PC5 | TP37 | The supervisor's readback of the coil drive (10 kΩ in series; see the note below) |
| `tc1_fault`, `tc2_fault` | input | PC8, PC9 | TP13, TP30 | The MAX31856 `~FAULT` lines, low is a fault |
| `rail_3v3` | adc | PA0 | TP2 | Through 10k/10k, gain 2 |
| `rail_12v` | adc | PA1 | TP1 | Through 39k/10k, gain 4.9 |
| `heat_en_dc` | adc | PB0 | TP21 | The charge pump's output, the coil transistor's gate |
| `ct` | analog | PA4 | TP31 | `CURR_SENSE`, with the CT unplugged from J10 |
| `tc1`, `tc2` | thermocouple | MCP4725 at 96, 97 | TP27/28, TP29/38 | The two chamber couples, each through its own isolated module |
| `supply` | relay | PB10 | J1 | 12 V to the board |
| `lid` | relay | PB11 | J9 | The lid contact: closed is shut |
| `tc1_wire`, `tc2_wire` | relay | PB12, PB13 | in series with each couple | Open is a broken couple |
| `sup_clear` | digital, open drain | PC10 | TP39 | Low presses the supervisor's CLEAR |
| `enc_btn` | digital, open drain | PC11 | TP26 | Low presses the knob |
| `esp_en` | digital, open drain | PC12 | TP32 | Low holds the ESP32 in reset |
| `esp_io0` | digital, open drain | PD0 | TP33 | Low at reset enters the ESP32's bootloader |
| `sup_reset` | digital, open drain | PD1 | TP36 | Low holds the supervisor in reset |
| `enc` | freq, quadrature | PA6, PA7 | TP24, TP25 | The knob's A and B |

`LID_SENSE`, `VBIAS` and the coil's 12 V side have no probe.

The DUT is also observed over WiFi through its read-only API, which needs the
board joined to the bench's network once, at the display (`SWR-NET-12`). That is
a one-off step per board, done before ST-01.

## The thermocouple modules

The MAX31856 biases TC− to about 0.7 V, so each simulated couple must float:
one isolated module per couple, an isolated DC/DC, an ISO1540 I²C isolator, an
MCP4725 referenced to a REF5030, and a divider of gain 0.01965 (about 0.35 °C a
step). The circuit, the part notes and the commissioning steps are in
fixtureaction's `docs/safekiln.md` and are not repeated here. Two consequences
for the tests:

- A new MCP4725 powers up at mid-scale, **about 680 °C**. `tc1_wire` and
  `tc2_wire` are open in the safe state for this reason, and are closed only
  once the modules have been written. The modules are powered from the
  fixture, so that can happen before the DUT is powered, and should: the
  supervisor then never sees an open couple at its start-up.
- `cold_junction_c` must be what the MAX31856 reports, not room temperature, or
  every threshold test is off by the difference. The supervisor sends it in
  every frame (`cj_dc`), and the controller does not publish it; the logic
  analyser decodes the frames and the tests read it from there
  (`kilnbench.bench.cold_junction_from_frames`).

## Changes the bench needs before every test can run

The fixtureaction configuration as it stands runs about half of the
specification. The rest is blocked on these, and each `ST-` item marked
`Blocked` names which one.

### B1. The profile's thermocouple limit is below the supervisor's trip

`profile.json` caps `tc1` and `tc2` at **1300 °C**. The supervisor's hard limit is
**1350 °C** (`SUP_OVERTEMP` in `firmware/supervisor/core/include/sup/trip.h`), and
ST-05 has to present 1340 and 1360. The profile needs `"max": 1400` for both.
The circuit reaches about 1420 °C at a 25 °C cold junction, so this is a
one-line change, but it is the change that makes the most important test in
the specification possible.

### B2. A current gate, so that current follows the SSR

Current monitoring is on by default (`current.enabled`), and configuration cannot
be changed over the network (`SWR-WEB-26`). So in every firing the DUT expects
conduction current inside each commanded-on window and none inside each
commanded-off one, measured over two mains cycles starting 20 ms after the edge
(`current.settle_ms`). Without that it latches `NO HEAT` within 30 s (`SWR-SAF-26`), or
uncommanded current within two windows (`SWR-SAF-25`).

A host loop that watches `ssr` and switches `ct` cannot meet 20 ms through USB
reliably. The current has to follow the SSR in hardware, as it does in a kiln:

```
 fixture AOUT1 (ct)  ── 50 Hz sine, ±0.35 V about 1.65 V (30 A at 120 A/V) ──┐
                                                                            [SW] ── 1k ── TP31 CURR_SENSE
 fixture AOUT2       ── 50 Hz sine, a few mV about 1.65 V (noise floor) ────┘

 SW selects the large sine when
     (ssr AND coil_on AND NOT cur_open)  OR  (cur_short AND coil_on)  OR  cur_weld
```

- `coil_on` is the dummy coil's current, sensed by an optocoupler in series with
  it at J8: "the contactor is closed".
- `cur_short`, `cur_weld`, `cur_open` are three new fixture digital outputs.
  `cur_short` is a shorted SSR: current whenever the contactor is closed.
  `cur_weld` is a welded contactor: current regardless. `cur_open` is an open
  element: no current even when commanded.
- The idle input is not zero. The DUT treats a `CURR_SENSE` with no AC at all,
  below one ADC count RMS, as an absent CT (`SWR-CUR-11`), and a real CT always
  shows some noise. The idle sine has to sit above that floor and below the
  0.5 A fail-on threshold, which is a window of a few millivolts: set it at
  commissioning by reading `GET /api/current`.
- AOUT2 is PA5, which also drives the Nucleo's LED LD4; that is harmless.

The gate is a handful of logic and an analogue switch. It is not designed yet,
and its pins are not in `config.json`.

### B3. The encoder needs counted detents (worked around)

Starting a firing takes exactly one detent on the confirmation screen, because
each detent toggles YES and NO there, and `freq.quadrature` runs until stopped.
`kilnbench.panel` gets one detent from a two-step sequence: quadrature at 5 Hz,
stopped at 275 ms, between the fourth edge (250 ms) and the fifth (300 ms). The
logic analyser records `ENC_A` and `ENC_B`, and ST-03 checks four edges per
detent, so a miscount is seen rather than assumed away. A miscount also lands on
NO, which starts nothing, so the tests retry. A `steps` parameter on
`freq.quadrature` would still be the cleaner answer.

### B4. A plant loop on the host

A firing whose thermocouples never move latches **stuck sensor** (`SWR-SAF-06`)
once duty is above 50 % for its period. Every test that runs a firing longer
than that needs the couples to follow the heat: a host loop that reads the SSR
duty over the last second (`edge.read` on `ssr` gives `duty`) and sets `tc1` and
`tc2` from a first-order model.

The test concept (§5.2) wants that model to be `kiln_sim`, the plant the host
integration tests already run, so that a bench scenario and an L2 scenario can
be the same scenario. That needs `kiln_sim` callable from Python. Until it is, a
plain first-order model is enough for the tests here, none of which is about
control quality.

## Gaps this bench does not close

| Gap | Consequence | What would close it |
|---|---|---|
| CT unplugged, `CURR_SENSE` driven as a voltage | The CT, burden and anti-alias filter are untested; `SWR-TST-28` not met | A low-voltage AC source through a resistive load and the real CT, with a bypass relay (test concept §5.4) |
| Dummy coil, no contactor | Contact opening and drop-out time are not measured | A real contactor with its contacts monitored |
| One `lid` relay | The series contact and the sense line cannot be opened separately (`SYS-HW-21`) | Two relays, one in each path |
| Only an open couple | Short, short to supply, reversed leads are not presented (`SWR-SAF-04`, `SWR-SAF-05`) | The fault relays of test concept §5.3 |
| SSR2 not probed | The second channel (`SYS-HW-12`) is untested | One more input |

## The coil readback looks inverted

`coil_feedback` is the drain of the coil transistors through 33k/10k with the
coil to 12 V: about 2.8 V when the coil is **off** and the lid shut, low when it
is energised. The supervisor takes high as energised
(`SUP_PERMIT_SENSE_ACTIVE_HIGH` is 1) and latches "permit stuck" after 2 s of a
high with the permit withdrawn. If that reading of the schematic is right, a
healthy board trips about 2 s after power-up with the lid shut and no firing.
ST-15 is the test for exactly that, and it should be the first thing run on a new
board, because if it fails, almost every other test fails with it for the
wrong reason.

## Commissioning

Once per bench, before the first DUT:

1. fixtureaction's own bring-up (`docs/bring-up.md` there): native USB, analog
   outputs with a meter, I²C to both MCP4725, edge capture.
2. The thermocouple modules, without the DUT: GND_ISO isolated from the
   fixture's ground; TC+ to TC− with a microvoltmeter at 25 and 1200 °C, and
   `gain` and `offset_mv` corrected.
3. B1 applied, and the profile reloaded.
4. With a DUT: TC− about 0.7 V above the DUT's ground (near 0 V means something
   grounds the module); `cold_junction_c` set from the supervisor's frames.
5. B2: the idle level read back as a present CT with no current, the large sine
   as about 30 A.
6. The logic analyser wired as in [`saleae/README.md`](saleae/README.md), and
   `uv run pytest` passing offline.
7. ST-01, then ST-15, before anything else.
