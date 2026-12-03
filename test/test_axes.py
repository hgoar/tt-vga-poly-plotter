import os
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge
GATE_LEVEL = os.environ.get("GATES") == "yes"
from constants_and_functions import *

@cocotb.test(skip=GATE_LEVEL)
async def test_axes_and_grid(dut):
    """Every pixel that is not the curve is right: white axes (2 pixels thick) and
    tick marks, grey grid lines every 2 units, black everywhere else."""
    await reset(dut)
    samples = await read_uo_out(dut, FRAME + 2 * LINE)
    assert None not in samples, "uo_out had unknown (X) values after reset"
    start = find_frame_start(samples)
    heights = curve_heights(3, -5, 2)

    for row in range(480):
        for col in range(640):
            want = expected_colour(col, row, heights)
            if want == GREEN:
                continue                              # the curve has its own tests
            got = colour_at(samples, start, col, row)
            assert got == want, f"row {row}, column {col}: colour {got:#04x}, expected {want:#04x}"

    # A few named checks, so a failure points at the cause
    assert columns_with(samples, start, 1, WHITE) == [319, 320], "y-axis not at columns 319-320"
    assert columns_with(samples, start, 1, GREY) == [x for x in range(0, 640, GRID) if x != 320], "vertical grid lines not every 64 (column 320 is the y-axis, so it is white)"


@cocotb.test()
async def test_ticks(dut):
    """Tick marks every unit (TICK pixels) along both axes, in a band around each axis: rows 235-243 for the x-axis, columns 315-323 for the y-axis."""
    await reset(dut)
    samples = await read_uo_out(dut, 241 * LINE)        # down to row 240, the x-axis
    assert None not in samples, "uo_out had unknown (X) values after reset"
    start = find_frame_start(samples)
    curve = curve_heights(3, -5, 2)

    # Along the x-axis: row 236 is inside the tick band (rows 235-243).
    # Every TICK-th column is white, unless the curve passes through it.
    row = 236
    green = set(expected_green(curve, row))
    want = sorted(set([x for x in range(0, 640, TICK) if x not in green] + [319, 320]))
    got = columns_with(samples, start, row, WHITE)
    assert got == want, f"x-axis ticks at {got}, expected {want}"

    # Along the y-axis: row 16 is a tick row (240 - 16 = 224, a multiple of TICK).
    # The tick spans columns 315 to 323 around the axis.
    row = 16
    green = set(expected_green(curve, row))
    want = [x for x in range(315, 324) if x not in green]
    got = columns_with(samples, start, row, WHITE)
    assert got == want, f"y-axis tick on row {row} at {got}, expected {want}"


@cocotb.test()
async def test_axis_thickness(dut):
    """Both axes are exactly 2 pixels thick: the y-axis is columns 319-320 and
    the x-axis is rows 239-240."""
    await reset(dut)
    samples = await read_uo_out(dut, 242 * LINE)        # down to row 241, just below the x-axis
    assert None not in samples, "uo_out had unknown (X) values after reset"
    start = find_frame_start(samples)

    # Row 100 crosses the y-axis away from any tick mark, so only the axis is white there
    row = 100
    got = columns_with(samples, start, row, WHITE)
    assert got == [319, 320], f"row {row}: white at columns {got}, expected [319, 320]"

    # Column 100 crosses the x-axis away from any tick mark and grid line,
    # so only the axis is white there
    col = 100
    got = [r for r in range(242) if colour_at(samples, start, col, r) == WHITE]
    assert got == [239, 240], f"column {col}: white at rows {got}, expected [239, 240]"


@cocotb.test(skip=GATE_LEVEL)
async def test_priority(dut):
    """Where things overlap, the right one wins: the curve is drawn over the axes,
    ticks and grid lines, and an axis is drawn over a grid line."""
    await reset(dut)
    samples = await read_uo_out(dut, FRAME + 2 * LINE)
    assert None not in samples, "uo_out had unknown (X) values after reset"
    start = find_frame_start(samples)
    curve = curve_heights(3, -5, 2)
    no_curve = [10_000] * 641          # heights no row can reach: the picture without the curve

    # 1. The curve wins: every curve pixel that lands on an axis, tick or grid line is green
    crossings = {WHITE: 0, GREY: 0}
    for row in range(480):
        for col in expected_green(curve, row):
            underneath = expected_colour(col, row, no_curve)
            if underneath in crossings:
                crossings[underneath] += 1
                got = colour_at(samples, start, col, row)
                assert got == GREEN, (
                    f"row {row}, column {col}: curve over {'axis/tick' if underneath == WHITE else 'grid'} "
                    f"is {got:#04x}, expected green")
    # Make sure the test actually found some crossings to check
    assert crossings[WHITE] > 0 and crossings[GREY] > 0, f"too few crossings to test: {crossings}"

    # 2. An axis wins over a grid line: where they cross, the pixel is white
    for col, row, what in ((0, 240, "x-axis over a vertical grid line"),
                           (320, 48, "y-axis over a horizontal grid line")):
        got = colour_at(samples, start, col, row)
        assert got == WHITE, f"{what} at row {row}, column {col}: {got:#04x}, expected white"