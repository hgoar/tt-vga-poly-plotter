
import os
import cocotb
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge
GATE_LEVEL = os.environ.get("GATES") == "yes"
from constants_and_functions import *
from test_curve import load_curve, check_frame     # the frame helpers from test_curve.py

ZOOMED_SCALE = 16          # pixels per unit when zoomed out


async def set_zoom(dut, zoom):
    """Switch the zoom pin (ui[3]), leaving load released and select at 00."""
    await FallingEdge(dut.clk)
    set_pins(dut, 0b00, 0, zoom)


@cocotb.test()
async def test_zoom_grid(dut):
    """Zoomed out, the ticks are every 16 pixels and the grid every 32 (still every
    unit and every 2 units), and they still line up with the axes. Short enough for
    gate level: half a frame."""
    await reset(dut)
    set_pins(dut, 0b00, 0, 1)                           # zoom out straight away
    samples = await read_uo_out(dut, 242 * LINE)        # down to row 241
    assert None not in samples, "uo_out had unknown (X) values"
    start = find_frame_start(samples)                   # the axes don't move with zoom
    heights = curve_heights(3, -5, 2, ZOOMED_SCALE)

    # Row 1 (grid columns) and row 236 (inside the x-axis tick band): every pixel
    for row in (1, 236):
        for col in range(640):
            want = expected_colour(col, row, heights, ZOOMED_SCALE)
            got = colour_at(samples, start, col, row)
            assert got == want, f"zoomed out, row {row}, column {col}: {got:#04x}, expected {want:#04x}"

    # Named checks, so a failure says what is wrong
    green = set(expected_green(heights, 1))
    grid = [x for x in range(0, 640, 2 * ZOOMED_SCALE) if x != 320 and x not in green]
    assert columns_with(samples, start, 1, GREY) == grid, "zoomed out: vertical grid lines not every 32 pixels"
    assert columns_with(samples, start, 100, WHITE) == [319, 320], "zoomed out: y-axis moved"


@cocotb.test(skip=GATE_LEVEL)
async def test_zoom_frames(dut):
    """Zoomed out, every pixel of whole frames: the default curve and the extremes."""
    await reset(dut)
    for A, B, C in ((3, -5, 2), (15.875, -16, -16), (-16, 15.875, 15.875)):
        await check_frame(dut, A, B, C, zoom=1)


@cocotb.test(skip=GATE_LEVEL)
async def test_zoom_switch(dut):
    """Switching zoom while running: out, back in, out again; each next frame is right."""
    await reset(dut)
    for step, zoom in enumerate((1, 0, 1)):
        await set_zoom(dut, zoom)
        scale = ZOOMED_SCALE if zoom else SCALE
        samples, start = await capture_frame(dut)
        save_frame_png(f"output/zoom_switch_{step}_zoom{zoom}.png", samples, start)
        wrong = frame_mismatches(samples, start, curve_heights(3, -5, 2, scale), scale)
        assert not wrong, f"after switching zoom to {zoom}: {len(wrong)} wrong pixels, first {wrong[:3]}"


@cocotb.test(skip=GATE_LEVEL)
async def test_zoom_sync(dut):
    """The zoom pin goes through two synchroniser flip-flops: the chip sees a
    change exactly 2 rising edges later."""
    chip = dut.user_project
    await reset(dut)
    for zoom in (1, 0):
        await set_zoom(dut, zoom)                       # changes between rising edges
        await RisingEdge(dut.clk)
        await ReadOnly()
        assert int(chip.zoom_out.value) == 1 - zoom, "zoom changed after only 1 clock"
        await RisingEdge(dut.clk)
        await ReadOnly()
        assert int(chip.zoom_out.value) == zoom, "zoom not changed after 2 clocks"