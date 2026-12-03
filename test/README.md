# Tests for tt_um_hgoar_vga_plotter

The design is tested with [cocotb](https://docs.cocotb.org/en/stable/) (31 tests in 7 files) and two self-checking Verilog testbenches. Most cocotb tests record whole frames of `uo_out` and check **every pixel** against a software model of the design.

## Files

| File | Tests | What it checks |
|---|---|---|
| `tb.v` | – | Wrapper that instantiates the design for cocotb (adds the power pins for gate level) |
| `constants_and_functions.py` | – | Shared helpers: reset, loading coefficients through the pins, reading `uo_out`, the pixel model (`curve_heights`, `expected_colour`), frame capture and PNG saving |
| `test_hvsync.py` | 5 | HSync/VSync period, width and position (column 656, row 490); black outside the picture; outputs during reset |
| `test_pins.py` | 3 | Tiny VGA Pmod pin order; `uio` is input only; unused `ui` pins change nothing |
| `test_coefficients.py` | 4 | Loading each register, select `11`, a held load stores once, the full Q5.3 range, loading through the pins alone |
| `test_axes.py` | 4 | Every non-curve pixel of a frame; 2-pixel axes; tick marks; drawing priority (curve > axes > grid) |
| `test_curve.py` | 9 | Model vs exact maths; every pixel of whole frames (extremes, straight lines, off-screen, steep, random curves); front-porch setup values Y0 and col_1 |
| `test_zoom.py` | 4 | Zoomed-out grid and ticks; whole zoomed frames; switching zoom while running; zoom synchroniser delay |
| `test_running.py` | 2 | Loading new coefficients mid-frame; reset mid-frame |
| `tb_coefficients.v` | 23 checks | Coefficient loading on its own, including awkward inputs (1-clock press, quick second press, bouncy button, glitches, a press at every point in the clock period) |
| `tb_hvsync.v` | 14 checks | Sync generator on its own: syncs during reset, counters, sync windows, periods and widths, visible pixel count |

## How to run

RTL simulation (all cocotb tests):

```sh
make -B
```

Gate-level simulation. The GDS workflow copies the netlist in automatically; to run it locally, copy `../runs/wokwi/results/final/verilog/gl/tt_um_hgoar_vga_plotter.v` to `gate_level_netlist.v`, then:

```sh
make -B GATES=yes
```

Tests that read internal signals, or that need several whole frames, are skipped at gate level (`skip=GATE_LEVEL`). The 9 that remain check the pins, syncs, axes, ticks, loading through the pins and the zoomed grid on the final netlist.

Verilog testbenches (each prints PASS or FAIL per check and the number of errors):

```sh
make tb_verilog
```

The full RTL run takes several minutes, because many tests simulate whole frames (420,000 clocks each).

## Output

- `output/*.png`: every frame a test checks is saved as a 640 × 480 image, exactly as the chip drew it. In GitHub Actions these are uploaded as an artifact.
- `tb.fst`: waveform of the cocotb run. `tb_coefficients.fst` and `tb_hvsync.fst` come from the Verilog testbenches.
- `results.xml`: test results.

## Viewing waveforms

```sh
gtkwave tb.fst tb.gtkw
```

or

```sh
surfer tb.fst
```
