
import os
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge
GATE_LEVEL = os.environ.get("GATES") == "yes"
from constants_and_functions import *

@cocotb.test()
async def test_hsync(dut):
    """Every HSync pulse: 800 clocks after the last one, 96 clocks long."""
    await reset(dut)
    # 4 lines of output gives at least 3 whole pulses
    samples = await read_uo_out(dut, 4 * LINE)
    assert None not in samples, "uo_out had unknown (X) values after reset"
    hs = [bool(v & HSYNC) for v in samples]

    # Falling edges (high then low) start each pulse, rising edges (low then high) end it
    falls = [i for i in range(1, len(hs)) if hs[i - 1] and not hs[i]]
    rises = [i for i in range(1, len(hs)) if not hs[i - 1] and hs[i]]
    assert len(falls) >= 3, f"expected at least 3 HSync pulses, saw {len(falls)}"

    # Every gap between pulses is one line
    for n in range(1, len(falls)):
        gap = falls[n] - falls[n - 1]
        assert gap == LINE, f"pulse {n}: {gap} clocks after the last one, expected {LINE}"

    # Every pulse that ends inside the capture is 96 clocks long
    for n, start in enumerate(falls):
        ends = [r for r in rises if r > start]
        if ends:
            width = ends[0] - start
            assert width == H_SYNC_WIDTH, f"pulse {n}: {width} clocks long, expected {H_SYNC_WIDTH}"

    # VSync only pulses near the end of the frame, so it stays high here
    assert all(v & VSYNC for v in samples), "VSync went low in the first lines"
 
@cocotb.test(skip=GATE_LEVEL)
async def test_vsync(dut):
    """Every VSync pulse: 525 lines after the last one, 2 lines long."""
    await reset(dut)
    # 3 frames of output gives 3 pulses: the first comes about 491 lines after
    # reset (which starts at line 524), then one every 525 lines
    samples = await read_uo_out(dut, 3 * FRAME)
    
    assert None not in samples, "uo_out had unknown (X) values after reset"
    vs = [bool(v & VSYNC) for v in samples]

    # Falling edges (high then low) start each pulse, rising edges (low then high) end it
    falls = [i for i in range(1, len(vs)) if vs[i - 1] and not vs[i]]
    rises = [i for i in range(1, len(vs)) if not vs[i - 1] and vs[i]]
    assert len(falls) >= 3, f"expected at least 3 VSync pulses, saw {len(falls)}"

    # Every gap between pulses is one frame (525 lines)
    for n in range(1, len(falls)):
        gap = falls[n] - falls[n - 1]
        assert gap == FRAME, f"pulse {n}: {gap} clocks after the last one, expected {FRAME}"

    # Every pulse that ends inside the capture is 2 lines long
    for n, start in enumerate(falls):
        ends = [r for r in rises if r > start]
        if ends:
            width = ends[0] - start
            assert width == V_SYNC_WIDTH * LINE, f"pulse {n}: {width} clocks long, expected {V_SYNC_WIDTH*LINE}"

@cocotb.test(skip=GATE_LEVEL)
async def test_sync_positions (dut):
    """HSync starts at column 656 and VSync at line 490, measured from the picture."""
    await reset(dut)
    samples = await read_uo_out(dut, FRAME + 2 * LINE)
    assert None not in samples, "uo_out had unknown (X) values after reset"
    start = find_frame_start(samples)
    hs = [bool(v & HSYNC) for v in samples]
    vs = [bool(v & VSYNC) for v in samples]

    # HSync starts at column 656 of every line, so the first falling edge is 656 clocks after the start
    first_hs = next((i for i in range(start, start + LINE) if not hs[i]), None)
    assert first_hs is not None, "no HSync pulse in the first line"
    assert first_hs - start == 656, f"HSync starts at column {first_hs - start}, expected 656"
    # VSync starts at line 490, so the first falling edge is 490 lines after the start
    first_vs = next(i for i in range(start, start + FRAME) if not vs[i])
    row, col = divmod(first_vs - start, LINE)
    assert (row, col) == (490, 0), f"VSync starts at row {row}, column {col}, expected row 490, column 0"
   


@cocotb.test(skip=GATE_LEVEL)
async def test_off_screen(dut):
    """Outside the 640 x 480 picture the colour bits are 0: the last 160 clocks of
    every line (columns 640-799) and every column of lines 480-524."""
    await reset(dut)
    samples = await read_uo_out(dut, FRAME + 2 * LINE)
    assert None not in samples, "uo_out had unknown (X) values after reset"
    start = find_frame_start(samples)
    colours = [v & COLOUR for v in samples]

    # Something is drawn: otherwise a chip that outputs black everywhere would pass
    assert any(colours[start + LINE:start + 2 * LINE]), "row 1 is all black"

    for row in range(525):
        # Lines 480-524 are off screen for every column; the others from column 640
        first_col = 0 if row >= 480 else 640
        for col in range(first_col, LINE):
            i = start + row * LINE + col
            if i >= len(samples):
                break
            assert colours[i] == 0, f"row {row}, column {col}: colour {colours[i]:#04x}, expected 0"


@cocotb.test()
async def test_reset(dut):
    """While reset is held, the syncs are high (inactive) and the colour bits are 0."""
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 2)                # the reset is synchronous: give it 2 clocks

    samples = await read_uo_out(dut, 20)         # still in reset
    assert None not in samples, "uo_out unknown (X) while in reset"
    for n, v in enumerate(samples):
        assert v & HSYNC, f"clock {n} of reset: HSync low, expected high"
        assert v & VSYNC, f"clock {n} of reset: VSync low, expected high"
        assert v & COLOUR == 0, f"clock {n} of reset: colour {v & COLOUR:#04x}, expected 0"