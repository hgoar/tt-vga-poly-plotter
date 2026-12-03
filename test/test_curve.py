import os
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge
GATE_LEVEL = os.environ.get("GATES") == "yes"
from constants_and_functions import *

SELECT_A, SELECT_B, SELECT_C = 0b00, 0b01, 0b10


async def load_curve(dut, A, B, C, zoom=0):
    """Load all three coefficients (leaving ReadOnly first, so pins can be driven)."""
    await FallingEdge(dut.clk)
    for select, value in ((SELECT_A, A), (SELECT_B, B), (SELECT_C, C)):
        await load_coefficient(dut, select, fixed_point_5_3(value), zoom)


async def check_frame(dut, A, B, C, zoom=0):
    """Load a curve, record the next whole picture, and check every pixel against the model.
    Returns (samples, start, heights) for any extra checks."""
    scale = 16 if zoom else SCALE
    await load_curve(dut, A, B, C, zoom)
    samples, start = await capture_frame(dut)
    save_frame_png(f"output/A{A}_B{B}_C{C}_zoom{zoom}.png", samples, start)
    heights = curve_heights(A, B, C, scale)
    wrong = frame_mismatches(samples, start, heights, scale)
    assert not wrong, (f"A={A} B={B} C={C} zoom={zoom}: {len(wrong)} wrong pixels, "
                       f"first (column, row, got, expected): {wrong[:3]}")
    return samples, start, heights

@cocotb.test()
async def test_model_vs_exact(dut):
    """The model (whole numbers, rounding down) is always within 1 pixel below the
    exact curve, wherever the curve is on screen: every extreme combination and
    2,000 random ones, at both zoom levels."""
    rng = random.Random(16)
    values = [n / 8 for n in range(-128, 128)]
    ends = [-16, -0.125, 0, 0.125, 15.875]
    cases = [(A, B, C) for A in ends for B in ends for C in ends]
    cases += [(rng.choice(values), rng.choice(values), rng.choice(values)) for _ in range(2000)]
    worst = 0
    for scale in (SCALE, 16):
        for A, B, C in cases:
            heights = curve_heights(A, B, C, scale)
            for col in range(641):
                exact = exact_height(A, B, C, col, scale)
                if -240 <= exact <= 240:                       # on screen: no clamping
                    error = exact - heights[col]
                    assert 0 <= error < 1, (f"A={A} B={B} C={C} scale={scale} column {col}: "
                                            f"model {heights[col]}, exact {exact:.3f}")
                    worst = max(worst, error)
    dut._log.info(f"{2 * len(cases)} curves: model always within {worst:.3f} px below the exact curve")



@cocotb.test(skip=GATE_LEVEL)
async def test_curve_frame(dut):
    """The default curve straight after reset: every curve pixel on every row."""
    await reset(dut)
    samples = await read_uo_out(dut, FRAME + 2 * LINE)
    assert None not in samples, "uo_out had unknown (X) values after reset"
    start = find_frame_start(samples)
    save_frame_png("output/default_curve.png", samples, start)
    heights = curve_heights(3, -5, 2)
    for row in range(480):
        got = columns_with(samples, start, row, GREEN)
        want = expected_green(heights, row)
        assert got == want, f"row {row}: green at {got[:8]}..., expected {want[:8]}..."


@cocotb.test(skip=GATE_LEVEL)
async def test_loaded_curve_frames(dut):
    """Whole frames after loading coefficients, including the extremes: every pixel."""
    await reset(dut)
    for A, B, C in ((15.875, -16, -16), (-16, 15.875, 15.875), (-0.5, 1, -3)):
        await check_frame(dut, A, B, C)


@cocotb.test(skip=GATE_LEVEL)
async def test_straight_lines(dut):
    """A = 0 draws a straight line; A = B = 0 draws a horizontal line on the right row."""
    await reset(dut)
    await check_frame(dut, 0, 0.5, -1)                         # sloped line y = x/2 - 1
    samples, start, _ = await check_frame(dut, 0, 0, 1)        # flat line y = 1
    row = 240 - SCALE                                          # 32 pixels above the x-axis
    assert columns_with(samples, start, row, GREEN) == list(range(640)), f"row {row} not green all the way across"


@cocotb.test(skip=GATE_LEVEL)
async def test_curve_off_screen(dut):
    """A curve entirely above or below the screen draws nothing (no wrap-around)."""
    await reset(dut)
    for A, B, C in ((0, 0, 15.875), (0, 0, -16)):              # y = 508 px and y = -512 px
        samples, start, _ = await check_frame(dut, A, B, C)
        green = [(col, row) for row in range(480) for col in columns_with(samples, start, row, GREEN)]
        assert not green, f"y = {C}: {len(green)} green pixels, expected none (first {green[:3]})"


@cocotb.test(skip=GATE_LEVEL)
async def test_curve_leaves_edge(dut):
    """A curve leaving the top or bottom of the screen runs right to the edge."""
    await reset(dut)
    for A, edge_row in ((1, 0), (-1, 479)):                    # y = x^2 and y = -x^2
        samples, start, heights = await check_frame(dut, A, 0, 0)
        got = columns_with(samples, start, edge_row, GREEN)
        assert got and got == expected_green(heights, edge_row), (
            f"A = {A}: row {edge_row} green at {got}, expected {expected_green(heights, edge_row)}")


@cocotb.test(skip=GATE_LEVEL)
async def test_steep_curve_joined(dut):
    """The steepest curve has no gaps: in the chip's own output, each column's green
    pixels form one unbroken run, and it touches the next column's run."""
    await reset(dut)
    samples, start, _ = await check_frame(dut, 15.875, 0, 0)
    runs = {}
    for col in range(640):
        rows = [row for row in range(480) if colour_at(samples, start, col, row) == GREEN]
        if rows:
            assert rows == list(range(rows[0], rows[-1] + 1)), f"column {col}: gap in the curve"
            runs[col] = (rows[0], rows[-1])
    assert runs, "no curve on screen"
    for col in runs:
        if col + 1 in runs:
            top, bottom = runs[col]
            next_top, next_bottom = runs[col + 1]
            assert next_top <= bottom + 1 and top <= next_bottom + 1, (
                f"columns {col} and {col + 1} don't touch: rows {runs[col]} and {runs[col + 1]}")


@cocotb.test(skip=GATE_LEVEL)
async def test_random_curves(dut):
    """5 random coefficient sets (fixed seed, so repeatable): every pixel."""
    await reset(dut)
    rng = random.Random(23)
    values = [n / 8 for n in range(-128, 128)]
    for _ in range(5):
        await check_frame(dut, rng.choice(values), rng.choice(values), rng.choice(values))



@cocotb.test(skip=GATE_LEVEL)
async def test_setup_values(dut):
    """After the front-porch setup, y_calc and y_difference hold Y0 and col_1
    (in 1/256 pixel), for both zoom levels, every extreme and 30 random settings."""
    chip = dut.user_project
    await reset(dut)
    rng = random.Random(3)
    values = [n / 8 for n in range(-128, 128)]
    extremes = [(3, -5, 2), (15.875, -16, -16), (-16, 15.875, 15.875),
                (-16, -16, -16), (15.875, 15.875, 15.875)]
    cases = [(A, B, C, z) for z in (0, 1) for (A, B, C) in extremes]
    cases += [(rng.choice(values), rng.choice(values), rng.choice(values),
               rng.randint(0, 1)) for _ in range(30)]

    for A, B, C, zoom in cases:
        await load_curve(dut, A, B, C, zoom)

        # Expected: 256 x the height at column 0 (p = -320), and the first step
        a, b, c = fixed_point_5_3(A), fixed_point_5_3(B), fixed_point_5_3(C)
        K, M = (2, 512) if zoom else (1, 1024)
        p = -320
        want = (K * a * p * p + 32 * b * p + M * c, K * a * (2 * p + 1) + 32 * b)

        # Wait for column 700 twice, so a whole setup has run since the last load
        for _ in range(2):
            while True:
                await RisingEdge(dut.clk)
                await ReadOnly()
                if int(chip.hvsync_gen.hpos.value) == 700:
                    break
        got = (chip.y_calc.value.to_signed(), chip.y_difference.value.to_signed())
        assert got == want, f"A={A} B={B} C={C} zoom={zoom}: (Y0, col_1) = {got}, expected {want}"
