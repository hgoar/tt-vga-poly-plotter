
import os
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge
GATE_LEVEL = os.environ.get("GATES") == "yes"
from constants_and_functions import *
from test_curve import load_curve                  # load A, B, C through the pins


def edges(samples, bit, falling=True):
    """Indexes where a sync bit falls (high to low) or rises."""
    s = [bool(v & bit) for v in samples]
    if falling:
        return [i for i in range(1, len(s)) if s[i - 1] and not s[i]]
    return [i for i in range(1, len(s)) if not s[i - 1] and s[i]]


@cocotb.test(skip=GATE_LEVEL)
async def test_change_mid_frame(dut):
    """Loading new coefficients halfway down the screen never upsets the sync timing,
    and the next whole frame shows the new curve correctly."""
    await reset(dut)

    # Record 3 frames in the background while the coefficients are changed
    recording = cocotb.start_soon(read_uo_out(dut, 3 * FRAME))
    await ClockCycles(dut.clk, FRAME + FRAME // 2)              # about halfway down a frame
    load_from = FRAME + FRAME // 2
    await load_curve(dut, -0.5, 1, -3)
    load_done = load_from + 60                                   # 3 loads of 13 clocks (~40), plus margin
    samples = await recording
    assert None not in samples, "uo_out had unknown (X) values"

    # Sync timing: every HSync 800 clocks apart, every VSync a frame apart, all the way through
    hfalls = edges(samples, HSYNC)
    vfalls = edges(samples, VSYNC)
    for n in range(1, len(hfalls)):
        assert hfalls[n] - hfalls[n - 1] == LINE, f"HSync gap {hfalls[n] - hfalls[n - 1]} near clock {hfalls[n]}"
    for n in range(1, len(vfalls)):
        assert vfalls[n] - vfalls[n - 1] == FRAME, f"VSync gap {vfalls[n] - vfalls[n - 1]}"

    # The first whole frame after the load shows the new curve: every pixel
    rise = next(i for i in edges(samples, VSYNC, falling=False) if i > load_done)
    start = rise + 33 * LINE
    assert start + 480 * LINE <= len(samples), "recording too short for the frame after the load"
    wrong = frame_mismatches(samples, start, curve_heights(-0.5, 1, -3))
    assert not wrong, f"frame after the change: {len(wrong)} wrong pixels, first {wrong[:3]}"


@cocotb.test(skip=GATE_LEVEL)
async def test_reset_mid_frame(dut):
    """Reset partway through a frame: while held, the syncs are high and the colour
    black; afterwards the coefficients are back to 3, -5, 2 and the next frame is right."""
    await reset(dut)
    await load_curve(dut, 15.875, -16, -16)                     # something other than the default
    await ClockCycles(dut.clk, FRAME // 3)                      # partway down the screen

    # Reset without restarting the clock (reset() would start a second one)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 2)                               # the reset is synchronous
    held = await read_uo_out(dut, 20)
    for n, v in enumerate(held):
        assert v == 0x88, f"clock {n} of reset: uo_out {v:08b}, expected 10001000 (syncs high, black)"
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1

    samples, start = await capture_frame(dut)
    wrong = frame_mismatches(samples, start, curve_heights(3, -5, 2))
    assert not wrong, f"frame after reset: {len(wrong)} wrong pixels, first {wrong[:3]}"