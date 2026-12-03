<!--
SPDX-FileCopyrightText: 2026 Bitcrush Testing
SPDX-License-Identifier: GPL-3.0-or-later
-->

# The logic analyser

A Saleae logic analyser watches the DUT's outputs beside fixtureaction. The two
do different jobs. fixtureaction **drives** the bench and measures single
latencies in real time. The Saleae **records** everything for the whole test, at
10 MS/s, so that the test can check each SSR window, each `HEAT_EN` edge and each
supervisor frame afterwards, and so that a failed run leaves a capture somebody
can open in Logic 2.

It also closes one gap in [`../bench.md`](../bench.md): the supervisor's UART is
now decoded on the bench, and every frame is checked for CRC, sequence and
content.

The configuration is [`channels.json`](channels.json). The tests read it, so
moving a probe means changing that file and nothing else.

## Device

Any Logic 8, Logic Pro 8, Logic 16 or Logic Pro 16 works. The first eight
channels are the ones a firing is verified on; an eight-channel device records
those and the tests skip the checks that need more. Channels 8 to 15 add the
coil readback, the charge pump's analogue decay, both `~FAULT` lines and the
resets, for the tests of [`../10_system_tests.sdoc`](../10_system_tests.sdoc)
that need them.

- **Threshold:** 3.3 V logic. On a Logic Pro this is set from `channels.json`
  (`digital_threshold_volts`); a Logic 8 or 16 has a fixed threshold that suits
  3.3 V.
- **Sample rate:** 10 MS/s digital: 87 samples per bit at 115200 baud, and
  0.1 µs on every edge. Logic 2 rejects a rate the device does not offer, with
  an error naming the device; change `digital_sample_rate` if it does.
- **Analog** (channels 9 and 15) is enabled only by tests that ask for it,
  because 1.5 MS/s analogue for a whole firing is gigabytes.

## Wiring

Every probe lands on the fixture's header **J1**, a 78-way 2×39 0.1 in
header. J1 numbering is the fixture's own, and the fixture's `TP` numbers are
different again (the fixture's TP17 is the DUT's TP19): wire by J1 pin, and check
by net name.

| Saleae | Net | J1 pin | DUT test point | Level |
|---|---|---|---|---|
| 0 | `HEAT_EN` | 15 | TP19 | 3.3 V |
| 1 | `SSR` | 13 | TP17 | 3.3 V |
| 2 | `COIL_PERMIT` | 29 | TP34 | 3.3 V, high permits |
| 3 | `SUPERVISOR_TX` | 30 | TP35 | 3.3 V UART, idle high |
| 4 | `ALARM` | 18 | TP23 | 3.3 V, high sounds |
| 5 | `ENC_A` | 19 | TP24 | 3.3 V |
| 6 | `ENC_B` | 20 | TP25 | 3.3 V |
| 7 | `ENC_BTN` | 21 | TP26 | 3.3 V, low is pressed |
| 8 | `COIL_FEEDBACK` | 32 | TP37 | about 2.8 V with the coil off |
| 9 | `HEAT_EN_DC` | 17 | TP21 | analogue, 0 to 3 V |
| 10 | `TC1_FAULT` | 9 | TP13 | 3.3 V, low is a fault |
| 11 | `TC2_FAULT` | 25 | TP30 | 3.3 V, low is a fault |
| 12 | `ESP32_EN` | 27 | TP32 | 3.3 V, low is reset |
| 13 | `SUPERVISOR_RESET` | 31 | TP36 | 3.3 V, low is reset |
| 14 | `SUP_CLEAR` | 34 | TP39 | 3.3 V, low is pressed |
| 15 | `CURR_SENSE` | 26 | TP31 | analogue, about 1.65 V |
| GND | `GND` | 71 to 78 | TP3, TP4 | |

Notes:

- **One ground per group of four probes**, to J1 pins 71 to 78. The Saleae's
  grounds are common, but a single long ground lead rings on the UART's edges.
- **Probe J1 directly.** fixtureaction's sense lines reach the same nets through
  its own 1 kΩ resistors; the Saleae's 1 MΩ input beside them changes nothing.
- **Nothing on J1 exceeds 3.3 V** except `+12V` on pin 1, which no channel is
  wired to. The Saleae's inputs would survive it, but there is no reason to probe it.
- The fixture's netlist is the source of this table:
  `kicad-cli sch export netlist system-tests/fixture/safekiln-fixture.kicad_sch`.

## Software

Logic 2 with its automation server enabled (Preferences, *Enable scripting
socket server*, port 10430), or started from the command line with
`--automation`. The tests connect to it with `logic2-automation`; Logic 2 can
stay open, and the capture appears in it as it is taken.

Each test saves its capture, `<test>.sal`, into its results directory, with an
Async Serial analyser on channel 3 already added, so the frames can be read in
Logic 2 without setting anything up.
