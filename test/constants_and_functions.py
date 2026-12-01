# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0
#

import os
from pickle import FRAME
import struct
import zlib
 
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge, FallingEdge
GATE_LEVEL = os.environ.get("GATES") == "yes"

# ---------------------------------------------------------------------------
# Pins, colours and screen layout
# ---------------------------------------------------------------------------
# uo_out = {hsync, B0, G0, R0, vsync, B1, G1, R1}
HSYNC  = 0x80          # active low
VSYNC  = 0x08          # active low
COLOUR = 0x77          # the six colour bits
WHITE  = 0x77          # RGB 11 11 11: axes and ticks
GREY   = 0x70          # RGB 01 01 01: grid
GREEN  = 0x22          # RGB 00 11 00: the curve
 
LINE         = 800            # clocks per line
FRAME        = LINE * 525     # clocks per frame
H_SYNC_WIDTH = 96             # clocks of HSync per line
V_SYNC_WIDTH = 2              # lines of VSync per frame
SCALE        = 32             # pixels per unit
GRID         = 64             # grid line every 2 units
TICK         = 32             # tick mark every unit

# ---------------------------------------------------------------------------
# Functions
# ---------------------------------------------------------------------------

async def reset(dut):
    """Start the 25 MHz clock and hold the chip in reset for 10 cycles, sets every input to 0"""
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1

async def read_uo_out(dut, clocks):
    """Read the uo_out bus for a number of clocks, returning a list of values (None where it is unknown)."""
    samples = []
    for _ in range(clocks):
        await RisingEdge(dut.clk)
        await ReadOnly()
        value = dut.uo_out.value
        samples.append(int(value) if value.is_resolvable else None)
    return samples

def find_frame_start(samples):
    """Index in samples of row 0, column 0 of the picture.

    Use straight after reset, with the default coefficients: the white y-axis's
    left pixel is column 319 on row 1, so row 1 starts 319 samples before it.
    """
    row1 = [None if v is None else v & COLOUR for v in samples[LINE:2 * LINE]]
    white = [i for i, c in enumerate(row1) if c == WHITE]
    assert len(white) == 2, f"couldn't find the y-axis on row 1: white at {white}"
    return white[0] - 319