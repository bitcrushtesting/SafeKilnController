<!--
SPDX-FileCopyrightText: 2026 Bitcrush Testing
SPDX-License-Identifier: GPL-3.0-or-later
-->

# Bill of materials: everything except the PCBA

For the table-top housing in [`safekiln.sc`](safekiln.sc): a 230 V base, a
screwed barrier plate, and a SELV hood with the controller board hanging from
its roof. Outside size 152.8 × 109.4 × 104.0 mm, plus the heatsink (55 mm) on
the right and the cable glands (19 mm) at the back.

The assembled controller board (PCBA) and the parts soldered to it (terminal
blocks J1, J3, J6 to J10, encoder SW3, socket J5, buzzer BZ1, USB-C J2) are
**not** in this list; see `hardware/production/bom.csv`.

Quantities come from the model's features. Rows marked **CHECK** carry a
dimension or rating that is assumed, and the model has a parameter of the same
name to correct once the part is in hand.

## 1. Printed parts

| Item | Qty | Part | Material | Prints | Notes |
|---|---|---|---|---|---|
| P1 | 1 | Base, `print/base.3mf` | **ASA-FR, PC-FR or PC/ABS V-0** | back down, brim | Carries 230 V: needs glow-wire (EN 60695-2-11) or UL 94 V-0 material. 134 cm³ solid |
| P2 | 1 | Barrier, `print/barrier.3mf` | **ASA-FR, PC-FR or PC/ABS V-0** | flat | The wall between 230 V and SELV. 52 cm³ solid |
| P3 | 1 | Hood, `print/hood.3mf` | ASA or PETG | roof down | SELV only. 76 cm³ solid |
| P4 | 1 | Knob, `print/knob.3mf` | any (PLA is fine) | bore up | `knob_bore` 6.15 mm for the EC11E D-shaft: print it first and tune |

## 2. Mains devices (base)

| Item | Ref | Qty | Part | Rating | Notes |
|---|---|---|---|---|---|
| M1 | -G1 | 1 | RECOM **RACM15E-12SK/PMAD** | 12 V 1.25 A, 100–240 V AC | 4 × M3 fixing, 19 × 75 mm centres. Check RECOM's datasheet for a required external input fuse now that -F1 is gone |
| M2 | -K1 | 1 | Hongfa **HF92F-012D-2C21F** (termination type 2: QC tabs, slotted flange) | 2 Form C, 30 A 250 V AC, 12 V coil 1.7 W | Breaks L and N. Check the termination digit on the relay in hand |
| M3 | -V1 | 1 | COMUS **WG A5 6D 40 Z** | zero-cross, 40 A, 24–280 V AC, 3–32 V DC in | About 18 W at 16 A |
| M4 | -E1 | 1 | Heatsink, black anodised aluminium, **100 × 66 mm, 50 mm fins**, 12 fins of 1.5 mm, 5 mm base | ≤ 1.8 K/W at 18 W (`hs_r_max`); this size calculates to about 1.6 K/W | Fins vertical. Drill for -V1 and tap 4 × M4 for the wall screws (±29.25 mm along the wall, ±15 mm across, from -V1's centre) and 1 × M4 for the PE bond |
| M5 | | 1 | Thermal pad (or paste) for -V1's base plate | ≤ 0.2 K/W | **CHECK** size against -V1's base plate |
| M6 | | 1 | SSR terminal cover for WG A5 | | COMUS accessory, or an equivalent IP20 cover |
| M7 | -X1 | 1 | WAGO **221-413** lever connector, 3-way | 4 mm², 32 A | PE: supply, kiln, and the bond to -E1. Sits in the printed cradle |
| M8 | | 1 | Cable tie, 2.5–3.6 mm wide, ≥ 100 mm | | Through the cradle's slot, over -X1 |

## 3. SELV side (hood)

| Item | Ref | Qty | Part | Notes |
|---|---|---|---|---|
| S1 | | 1 | 2.42″ OLED module, **SSD1309, I²C, 4-pin header**, 70.1 × 48.1 mm PCB | Lies landscape on J5. **CHECK** header pin column 2.54 mm in from the edge (`disp_hdr_in`), and nothing on the module's back above the terminal blocks (`disp_back_l`) |
| S2 | | 1 | Lift for S1: a 1 mm spacer under its header, or a long-pin header | The module PCB has to sit 12 mm above the board (`disp_stand`) to clear J9/J3/J7; socket and standard header give 11 mm |
| S3 | | 1 | Grommet for a 12 mm hole in a 3 mm panel | The 12 V wires through the barrier |

## 4. Cable glands

| Item | Qty | Part | Clamping range | Notes |
|---|---|---|---|---|
| G1 | 2 | Cable gland **M20 × 1.5**, polyamide, IP68, with **locknut** | must take the supply and kiln cables | **CHECK**: a 3G2.5 H07RN-F is about 11–14 mm, more than a standard 6–12 mm M20 insert. Buy a large-range insert or check the cables. Model: AF 24, 10 mm thread (`gland_*`) |
| G2 | 3 | Cable gland **M12 × 1.5**, polyamide, IP68, with **locknut** | about 3–6.5 mm | Two thermocouples and the lid switch. Model: AF 15, 8 mm thread (`gland_top_*`) |

## 5. Fasteners

Every machine screw is an **Allen (hex socket) screw**, A2 stainless or 8.8
zinc-plated, so the whole box goes together with three hex keys: **2 mm,
2.5 mm and 3 mm**.

### Heat-set inserts

Pressed in with a soldering iron at the plastic's printing temperature,
before any device goes in. The holes in the model are sized for them.

| Item | Qty | Insert | Hole in the model | Where |
|---|---|---|---|---|
| F1 | 10 | Heat-set insert **M3**, brass, about 4.6 mm outside, **5.5 mm long or less** (e.g. ruthex RX-M3x5.7 or a 5 mm M3 insert) | Ø 4.2 × 5.5 mm deep (`insert_d`, `insert_h`) | 4 in the base's corner columns (hood screws), 2 in the base's middle columns (barrier screws), 4 in -G1's bosses |
| F2 | 2 | Heat-set insert **M4**, brass, about 6 mm outside, **6 mm long or less** | Ø 5.6 × 6 mm deep (`insert4_d`, `insert4_h`) | -K1's two bosses. **CHECK**: the common 8.1 mm M4 insert is too long: the hole already reaches 1 mm into the base's 2.4 mm floor, so a longer insert would come out underneath |

### Allen screws and washers

| Item | Qty | Screw | Key | Into | Where |
|---|---|---|---|---|---|
| F3 | 4 | **M3 × 35**, ISO 4762 cylinder head | 2.5 mm | F1 | Hood through the barrier into the base's corner columns. Head sits in the hood's 6.5 × 3.5 mm counterbore |
| F4 | 2 | **M3 × 8**, ISO 10642 countersunk | 2 mm | F1 | Barrier into the base's middle columns, flush in the 90° countersink |
| F5 | 4 | **M3 × 8**, ISO 4762, + M3 washer ISO 7089 | 2.5 mm | F1 | -G1 to its bosses. **CHECK** against -G1's flange thickness |
| F6 | 2 | **M4 × 10**, ISO 4762, + M4 washer ISO 7089 | 3 mm | F2 | -K1's flange slots (4.5 mm wide, so the washer is needed) |
| F7 | 4 | **M4 × 8**, ISO 4762, + M4 washer ISO 7089 | 3 mm | -E1, tapped M4 | From inside, through the base wall into the heatsink. 8 mm keeps the thread inside -E1's 5 mm base |
| F8 | 2 | **M4 × 12**, ISO 4762, + M4 washer ISO 7089 | 3 mm | -E1, tapped M4 | -V1's mounting holes onto -E1. **CHECK** the length against -V1's flange: at least 5 mm of thread in -E1, without reaching the fins' side |
| F9 | 1 | **M4 × 8**, ISO 4762, + toothed lock washer DIN 6798 A + M4 ring lug for 2.5 mm² | 3 mm | -E1, tapped M4 | PE bond onto -E1. The toothed washer cuts through the anodising |

Totals to order:

| Size | Qty |
|---|---|
| M3 × 35 ISO 4762 | 4 |
| M3 × 8 ISO 4762 | 4 |
| M3 × 8 ISO 10642 | 2 |
| M4 × 8 ISO 4762 | 5 |
| M4 × 10 ISO 4762 | 2 |
| M4 × 12 ISO 4762 | 2 |
| Washer M3 ISO 7089 | 4 |
| Washer M4 ISO 7089 | 8 |
| Toothed lock washer M4 DIN 6798 A | 1 |
| Heat-set insert M3 | 10 |
| Heat-set insert M4 | 2 |

Buy a few spares of each: an insert pressed in crooked is drilled out, not
reused.

### Screws for plastic (no insert)

| Item | Qty | Screw | Where |
|---|---|---|---|
| F10 | 3 | Self-tapping screw for plastics, **3 mm × 8** (e.g. PT/Delta-PT 30 × 8) | Board to the roof standoffs at H1, H3, H4 (Ø 2.5 pilot). H2 has no standoff: the display sits over it |
| F11 | 4 | Self-tapping screw for plastics, **2.5 mm × 5** | S1 to its four roof bosses (Ø 2.1 pilot). **CHECK** the module's hole size |

## 6. Wiring

| Item | Qty | Part | Use |
|---|---|---|---|
| W1 | ~0.5 m each | H07V-K **2.5 mm²**, brown, blue, green-yellow | Mains inside the base |
| W2 | ~0.5 m | H07V-K **1.5 mm²** or 2.5 mm², brown and blue | -G1's feed. Without -F1 this branch is protected only by the 16 A breaker upstream, so not 0.75 mm². **CHECK** -G1's terminals take it |
| W3 | ~1.5 m | H05V-K **0.5 mm²**, red and black (or two colours) | 12 V: -G1 → J1, J6 → -V1 input, J8 → -K1 coil. 300/500 V insulation because it runs past the mains devices |
| W4 | 2 | Twin ferrule, **2 × 2.5 mm²** (or to match W2) | L and N splits: supply + the lead to -K1 in one ferrule, into -G1's L and N terminals. **CHECK** those terminals take a twin ferrule and are rated for the kiln's 16 A, or use piggyback receptacles on -K1 instead |
| W5 | ~12 | Ferrule, insulated, 2.5 mm² (and 1.5 mm² for W2) | Every mains conductor end into a screw terminal |
| W6 | ~8 | Ferrule, insulated, 0.5 mm² | 12 V ends |
| W7 | ~10 | Cable ties, small | Tie every mains wire down, and the 12 V loom away from the mains terminals |

### Flat receptacles (Flachsteckhülsen) for -K1

-K1 (HF92F, termination type 2) has only quick-connect tabs, so every
conductor onto the relay gets a crimped flat receptacle. Use **fully
insulated** ones (a sleeve over the whole receptacle, not only the crimp):
the tabs are live at 230 V and sit 10 mm under the barrier (`relay_recept`).
The normally-closed contacts stay unused and get no receptacle.

| Item | Qty | Part | Wire | Goes on | From / to |
|---|---|---|---|---|---|
| R1 | 4 | Flat receptacle **6.3 × 0.8 mm**, fully insulated, **blue** (1.5–2.5 mm²) | 2.5 mm² | pole 1 COM, pole 1 NO, pole 2 COM, pole 2 NO | COM 1 ← supply L (twin ferrule at -G1 L); NO 1 → -V1 1; COM 2 ← supply N (twin ferrule at -G1 N); NO 2 → kiln N |
| R2 | 2 | Flat receptacle **6.3 × 0.8 mm**, fully insulated, **red** (0.5–1.5 mm²) | 0.5 mm² | coil A1, A2 | J8.1 `LID_SWITCH` and J8.2 `COIL_DRV`. **CHECK** the coil tab width on the relay in hand: if it is 4.8 mm, use 4.8 × 0.5 receptacles |
| R3 | 4 | Spares: 2 blue, 2 red | | | One bad crimp should not stop the build |

Crimp them with a ratchet crimper for insulated terminals (red/blue/yellow
dies), and pull-test each one. A 2.5 mm² wire in a blue receptacle is at the
top of its range: check the receptacle's own rating is at least 16 A
continuous (blue 6.3 mm parts are typically rated 15–24 A, so read the
datasheet of the ones you buy).

## 7. Outside the housing

Field parts the controller needs, wired through the glands. Listed so that
nothing is missing on the bench, not because the housing holds them.

| Item | Qty | Part | Notes |
|---|---|---|---|
| X1 | 2 | Thermocouple **type K**, for kiln service (ceramic sheath, to 1300 °C) | Chamber couples on J3 and J7. The supervisor assumes type K and nothing else |
| X2 | 1 | Lid switch, **normally closed**, rated for the 12 V coil current (about 0.15 A) | On J9; it is in series with -K1's coil |
| X3 | 1 | Current transformer, **split-core, voltage output with integral burden** | On L downstream of -K1 and -V1, to J10. Size it to `HWR-09` (60 A → about 0.5 V rms). J10's silkscreen says "30 A/1 V", which saturates; that discrepancy is open |
| X4 | 1 | Supply cable 3G2.5 H07RN-F with plug, and the kiln's cable | Through the two M20 glands |
| X5 | 1 | 16 A circuit breaker upstream | Now the only overcurrent protection for -G1's branch as well as the kiln |
