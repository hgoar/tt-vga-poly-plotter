![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# VGA Quadratic Plotter (`tt_um_hgoar_vga_plotter`)

The repository archive can be accessed at https://github.com/hgoar/tt-vga-poly-plotter

A Tiny Tapeout (SKY130) design that plots **y = Ax² + Bx + C** on a 640 × 480 VGA display, over white axes, tick marks and a grey grid. The coefficients are loaded through the input pins, and a zoom pin switches between 32 and 16 pixels per unit.

![Default curve, y = 3x² − 5x + 2](docs/zoom_switch_0.png)

Full description, pinout and test instructions: **[docs/info.md](docs/info.md)**

## How it works

- **No frame buffer:** every pixel's colour is worked out as it is drawn, from its position.
- **No multipliers:** a difference engine draws the curve with two adders, one column per clock.
- **Starting values in the horizontal front porch:** the curve's height and first step at the left edge are built with shift-and-add steps (Horner's method) in columns 641–650 of every line, reusing the same two adders.
- **Joined curve:** each column is joined to the next, so steep parts have no gaps; heights off the screen are clamped.
- **Inputs:** coefficients are Q5.3 fixed point (−16 to +15.875). Load and zoom pass through 2-flip-flop synchronisers, and a load stores once per press.

## Pins

| Pins | Use |
|---|---|
| `ui[1:0]` | Coefficient select: `00` = A, `01` = B, `10` = C (`11` does nothing) |
| `ui[2]` | Load (stores on a low-to-high edge) |
| `ui[3]` | Zoom: 0 = 32 px/unit, 1 = 16 px/unit |
| `uio[7:0]` | Coefficient value, Q5.3 (input only) |
| `uo[7:0]` | Tiny VGA Pmod: `{HSync, B0, G0, R0, VSync, B1, G1, R1}` |

## Verification

- **31 cocotb tests** in `test/` (`test_hvsync`, `test_pins`, `test_coefficients`, `test_axes`, `test_curve`, `test_zoom`, `test_running`). They check every pixel of whole frames against a software model, at both zoom levels, across the full coefficient range and on random curves. 9 of them also run on the gate-level netlist.
- **Self-checking Verilog testbenches:** `tb_coefficients.v` (23 checks) and `tb_hvsync.v` (14 checks).

```sh
cd test
make -B              # RTL tests
make -B GATES=yes    # gate-level tests (needs the netlist from the GDS flow)
make tb_verilog      # Verilog testbenches
```

See [test/README.md](test/README.md) for details.

## Physical results (final build)

| | |
|---|---|
| Clock | 25 MHz (40 ns) |
| Worst setup / hold slack | 8.43 ns / 0.11 ns, met at all 9 corners |
| Standard cells | 1,427 (102 flip-flops), 79.9% utilisation |
| Power | 0.86 mW |
| Slew / cap / DRC / LVS / antenna | 0 / 0 / 0 / clean / 0 |

The default flow left 150 slew violations at the slow corner. Setting `MAX_FANOUT_CONSTRAINT` to 6 and `DESIGN_REPAIR_MAX_SLEW_PCT` to 40 in `src/config.json` removed them all. The one remaining flag is the clock-tree root's fanout (a `clkbuf_16` driving 16 loads), which is harmless.

## Repository layout

| Folder | Contents |
|---|---|
| `src/` | `project.v` (top level), `hvsync_generator.v`, `coefficients.v`, `config.json` |
| `test/` | cocotb tests, helpers (`constants_and_functions.py`) and Verilog testbenches |
| `docs/` | Datasheet text (`info.md`) and images |

## About Tiny Tapeout

[Tiny Tapeout](https://tinytapeout.com) is an educational project that makes it easier and cheaper to get digital designs manufactured on a real chip.
