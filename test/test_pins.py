
import os
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge
GATE_LEVEL = os.environ.get("GATES") == "yes"
from constants_and_functions import *

# ui[7:4] are not used by the design. ui[3] is zoom, ui[2] load, ui[1:0] select.
UNUSED_PINS = 0b11110000


@cocotb.test()
async def test_pin_mapping(dut):
    """Each colour comes out on the pins the Tiny VGA Pmod expects:
    uo_out = {HSync, B0, G0, R0, VSync, B1, G1, R1}."""
    await reset(dut)
    samples = await read_uo_out(dut, 3 * LINE)
    assert None not in samples, "uo_out had unknown (X) values after reset"
    start = find_frame_start(samples)

    # Row 1 of the default picture: a pixel of each colour
    heights = curve_heights(3, -5, 2)
    row = 1
    pixels = {
        "white (y-axis)":   319,
        "grey (grid line)": 0,
        "black":            next(x for x in range(640) if expected_colour(x, row, heights) == 0),
    }
    # Green: the first curve pixel on row 0 or 1
    green_row, green_x = next((r, x) for r in range(2) for x in range(640)
                              if expected_colour(x, r, heights) == GREEN)

    # In the picture both syncs are high, so every byte is 1???1??? plus the colour
    want = {
        "white (y-axis)":   0b11111111,     # HSync B0 G0 R0 VSync B1 G1 R1 all 1
        "grey (grid line)": 0b11111000,     # colour 01 01 01: only the low bits B0 G0 R0
        "black":            0b10001000,     # just the two syncs
    }
    for name, x in pixels.items():
        got = samples[start + row * LINE + x]
        assert got == want[name], f"{name} at column {x}: pins {got:08b}, expected {want[name]:08b}"

    got = samples[start + green_row * LINE + green_x]
    assert got == 0b10101010, f"green (curve) at row {green_row}, column {green_x}: pins {got:08b}, expected 10101010"

    # During the HSync pulse the syncs differ, so this tells HSync and VSync apart:
    # HSync (bit 7) low, VSync (bit 3) high, colour black. The pulse starts at column 656.
    got = samples[start + row * LINE + 656]
    assert got == 0b00001000, f"during HSync: pins {got:08b}, expected 00001000"


@cocotb.test()
async def test_bidir_off(dut):
    """The bidirectional pins are only inputs: uio_oe and uio_out stay 0 after
    reset and after coefficients have been loaded through them."""
    await reset(dut)

    async def check(clocks, when):
        for n in range(clocks):
            await RisingEdge(dut.clk)
            await ReadOnly()
            oe, out = dut.uio_oe.value, dut.uio_out.value
            assert oe.is_resolvable and int(oe) == 0, f"{when}, clock {n}: uio_oe = {oe}, expected 0"
            assert out.is_resolvable and int(out) == 0, f"{when}, clock {n}: uio_out = {out}, expected 0"

    await check(2 * LINE, "after reset")
    await FallingEdge(dut.clk)                                 # leave ReadOnly before driving pins
    await load_coefficient(dut, 0b00, fixed_point_5_3(-16))     # 10000000
    await load_coefficient(dut, 0b01, fixed_point_5_3(15.875))  # 01111111: every uio bit driven both 0 and 1
    await check(2 * LINE, "after loading")


@cocotb.test(skip=GATE_LEVEL)
async def test_unused_inputs(dut):
    """Setting the unused ui pins to 1 changes nothing: the frame is identical."""
    await reset(dut)
    normal = await read_uo_out(dut, FRAME + 2 * LINE)
    start_normal = find_frame_start(normal)

    # Reset again, this time with the unused pins held at 1 (the clock keeps running)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 0
    dut.ui_in.value = UNUSED_PINS
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    other = await read_uo_out(dut, FRAME + 2 * LINE)
    start_other = find_frame_start(other)

    for i in range(FRAME):
        a, b = normal[start_normal + i], other[start_other + i]
        row, col = divmod(i, LINE)
        assert a == b, f"row {row}, column {col}: {b:08b} with unused pins at 1, {a:08b} normally"