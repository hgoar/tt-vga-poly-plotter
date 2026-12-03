import os
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge
GATE_LEVEL = os.environ.get("GATES") == "yes"
from constants_and_functions import *

# Reset values, as stored (real value x 8)
A_RESET, B_RESET, C_RESET = fixed_point_5_3(3), fixed_point_5_3(-5), fixed_point_5_3(2)

SELECT_A, SELECT_B, SELECT_C, SELECT_NONE = 0b00, 0b01, 0b10, 0b11


def stored(dut):
    """The three coefficient registers inside the chip, as signed numbers.
    These names only exist in the RTL, so tests that use this skip gate level."""
    regs = dut.user_project.coeff_inst
    return (regs.a_coeff_reg.value.to_signed(),
            regs.b_coeff_reg.value.to_signed(),
            regs.c_coeff_reg.value.to_signed())


@cocotb.test(skip=GATE_LEVEL)
async def test_coefficient_loading(dut):
    """Each select stores its value and leaves the other two alone; select 11
    stores nothing; holding load down stores only once."""
    await reset(dut)
    await ClockCycles(dut.clk, 2)
    assert stored(dut) == (A_RESET, B_RESET, C_RESET), f"after reset: {stored(dut)}, expected 3, -5, 2"

    # Each register in turn
    await load_coefficient(dut, SELECT_A, fixed_point_5_3(2.5))
    assert stored(dut) == (20, B_RESET, C_RESET), f"after loading A = 2.5: {stored(dut)}"
    await load_coefficient(dut, SELECT_B, fixed_point_5_3(-2))
    assert stored(dut) == (20, -16, C_RESET), f"after loading B = -2: {stored(dut)}"
    await load_coefficient(dut, SELECT_C, fixed_point_5_3(1))
    assert stored(dut) == (20, -16, 8), f"after loading C = 1: {stored(dut)}"

    # Select 11 is not a register
    await load_coefficient(dut, SELECT_NONE, fixed_point_5_3(15.875))
    assert stored(dut) == (20, -16, 8), f"select 11 changed a register: {stored(dut)}"

    # Hold load down and change the value: the value is stored once (3 clocks
    # after the press), and changing it while load is still held stores nothing
    dut.uio_in.value = fixed_point_5_3(4) & 0xFF
    set_pins(dut, SELECT_A, 0)
    await ClockCycles(dut.clk, 3)
    set_pins(dut, SELECT_A, 1)                        # press and hold
    await ClockCycles(dut.clk, 10)
    dut.uio_in.value = fixed_point_5_3(-4) & 0xFF     # change it while still held
    await ClockCycles(dut.clk, 20)
    assert stored(dut)[0] == 32, f"held load: A = {stored(dut)[0]}, expected 32 (A = 4, stored once)"
    set_pins(dut, SELECT_A, 0)                        # release
    await ClockCycles(dut.clk, 5)

@cocotb.test(skip=GATE_LEVEL)
async def test_coefficient_extremes(dut):
    """The edges of the Q5.3 range load correctly into every register, and the
    other two registers are left alone."""
    await reset(dut)
    extremes = [-16, 15.875, -0.125, 0, 0.125]
    want = [A_RESET, B_RESET, C_RESET]                  # what each register should hold
    for select in (SELECT_A, SELECT_B, SELECT_C):
        for value in extremes:
            await load_coefficient(dut, select, fixed_point_5_3(value))
            want[select] = fixed_point_5_3(value)
            assert stored(dut) == tuple(want), (
                f"register {'ABC'[select]} = {value}: stored {stored(dut)}, expected {tuple(want)}")
            
@cocotb.test(skip=GATE_LEVEL)
async def test_coefficients_waveform(dut):
    """The same sequence as tb_coefficients.v, for a waveform in tb.fst:
    reset, then A = 2.5, B = -2, C = 1."""
    await reset(dut)
    await ClockCycles(dut.clk, 10)
    for select, value, want in ((SELECT_A, 2.5, (20, B_RESET, C_RESET)),
                                (SELECT_B, -2,  (20, -16, C_RESET)),
                                (SELECT_C, 1,   (20, -16, 8))):
        await load_coefficient(dut, select, fixed_point_5_3(value))
        assert stored(dut) == want, f"after loading {value}: {stored(dut)}, expected {want}"


@cocotb.test()
async def test_load_through_pins(dut):
    """Loading works through the pins alone, with no internal signals, so this also
    runs on the gate-level netlist: A = 0, B = 0, C = 1 draws the flat line y = 1,
    which is 32 pixels above the x-axis: row 208, green all the way across."""
    await reset(dut)
    # Load straight away: the three loads take about 40 clocks, which is still
    # inside the blanking before row 0 (reset starts at column 640 of line 524),
    # so row 1 falls inside samples[LINE:2*LINE], where find_frame_start looks
    await load_coefficient(dut, SELECT_A, fixed_point_5_3(0))
    await load_coefficient(dut, SELECT_B, fixed_point_5_3(0))
    await load_coefficient(dut, SELECT_C, fixed_point_5_3(1))
    samples = await read_uo_out(dut, 211 * LINE)
    start = find_frame_start(samples)

    row = 240 - SCALE                                 # 32 pixels above the x-axis
    green = columns_with(samples, start, row, GREEN)
    assert green == list(range(640)), (
        f"row {row}: {len(green)} green pixels, expected all 640 "
        f"(first missing: {next((x for x in range(640) if x not in green), None)})")

    # The rows either side must not be green: it is a 1-pixel line
    for r in (row - 1, row + 1):
        assert columns_with(samples, start, r, GREEN) == [], f"row {r} has green pixels"