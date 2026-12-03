# SPDX-FileCopyrightText: © 2026 Hermione Goar
# SPDX-License-Identifier: Apache-2.0
 
import os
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
 
ZOOM_PIN     = 3              # zoom switch is on ui[3]
 
LINE         = 800            # clocks per line
FRAME        = LINE * 525     # clocks per frame
H_SYNC_WIDTH = 96             # clocks of HSync per line
V_SYNC_WIDTH = 2              # lines of VSync per frame
SCALE        = 32             # pixels per unit at zoom 0 (16 when zoomed out)
GRID         = 64             # grid line every 2 units at zoom 0 (32 when zoomed out)
TICK         = 32             # tick mark every unit at zoom 0 (16 when zoomed out)
 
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

 
def set_pins(dut, select, load, zoom=0):
    """Write ui_in: select on ui[1:0], load on ui[2], zoom on ui[ZOOM_PIN]."""
    dut.ui_in.value = (zoom << ZOOM_PIN) | (load << 2) | select

 
async def load_coefficient(dut, select, value, zoom=0):
    """Load an 8-bit value into a register the way a microcontroller would:
    put it on uio, choose the register, press load, then release it."""
    dut.uio_in.value = value & 0xFF            # all 8 bits at once
    set_pins(dut, select, 0, zoom)             # choose the register, load not pressed
    await ClockCycles(dut.clk, 3)              # value and select settle first
    set_pins(dut, select, 1, zoom)             # press load
    await ClockCycles(dut.clk, 5)              # longer than the synchroniser needs
    set_pins(dut, select, 0, zoom)             # release
    await ClockCycles(dut.clk, 5)              # let the store finish
 
 
def fixed_point_5_3(x):
    """A real coefficient as the chip stores it: x * 8, a whole number from -128 to 127."""
    n = round(x * 8)
    assert n == x * 8, f"{x} is not a multiple of 0.125, so it can't be stored exactly"
    assert -128 <= n <= 127, f"{x} is out of range (-16 to +15.875)"
    return n
 
 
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

 
def colour_at(samples, start, col, row):
    """Colour bits of the pixel at column col, row row, or None if unknown or not recorded."""
    i = start + row * LINE + col
    if i < 0 or i >= len(samples) or samples[i] is None:
        return None
    return samples[i] & COLOUR

 
def columns_with(samples, start, row, colour):
    """Every visible column (0-639) on `row` that is exactly `colour`."""
    return [x for x in range(640) if colour_at(samples, start, x, row) == colour]

 
def curve_heights(A, B, C, scale=SCALE):
    """Height of the curve in pixels above the x-axis, for columns 0..640, as the chip works it out.

    With a, b, c the stored values (fixed_point_5_3) and p = column - 320, the chip keeps
    256 x the height in pixels, a whole number:
        at 32 px per unit (zoom 0):  256 * y = a*p^2   + 32*b*p + 1024*c
        at 16 px per unit (zoom 1):  256 * y = 2*a*p^2 + 32*b*p + 512*c
    (both are 32*a*p^2/scale + 32*b*p + 32*scale*c), then divides by 256
    rounding down and clamps to 9 bits (-256 to 255).
    Column 640 is included because each column is joined to the next one.
    """

    a, b, c = fixed_point_5_3(A), fixed_point_5_3(B), fixed_point_5_3(C)
    heights = []
    for x in range(641):
        p = x - 320
        y256 = (32 * a * p * p) // scale + 32 * b * p + 32 * scale * c
        y = y256 >> 8                          # divide by 256, rounding down
        heights.append(max(-256, min(255, y)))
    return heights
 
 
def exact_height(A, B, C, col, scale=SCALE):
    """The true height in pixels at column col, in floating point (no rounding, no clamping)."""
    X = (col - 320) / scale                      # col in units
    return scale * (A * X * X + B * X + C)
 
 
def expected_green(heights, row):
    """Columns that should be green on a screen row: lit from this column's height
    to the next column's, so steep parts have no gaps."""
    level = 240 - row
    return [x for x in range(640)
            if min(heights[x], heights[x + 1]) <= level <= max(heights[x], heights[x + 1])]
 
 
def expected_colour(col, row, heights, scale=SCALE):
    """The colour bits a visible pixel should have, in the chip's priority order:
    curve, then axes, then tick marks, then grid, then black."""
    wx = col - 320                               # pixels right of the y-axis
    wy = 240 - row                             # pixels above the x-axis
    if min(heights[col], heights[col + 1]) <= wy <= max(heights[col], heights[col + 1]):
        return GREEN
    if wx in (-1, 0) or wy in (0, 1):          # axes: 2 pixels thick
        return WHITE
    near_x_axis = -3 <= wy <= 5
    near_y_axis = -5 <= wx <= 3
    if (near_x_axis and wx % scale == 0) or (near_y_axis and wy % scale == 0):
        return WHITE                           # tick marks every unit
    if wx % (2 * scale) == 0 or wy % (2 * scale) == 0:
        return GREY                            # grid every 2 units
    return 0

async def capture_frame(dut):
    """Record the next whole picture, starting from the end of the next VSync pulse.
    Returns (samples, start), with start = the index of row 0, column 0.
    VSync ends at row 492, column 0, and the picture starts 33 lines later
    (the back porch), at row 0 of the next frame."""

    samples = await read_uo_out(dut, FRAME + LINE)
    vs = [None if v is None else bool(v & VSYNC) for v in samples]
    rise = next(i for i in range(1, len(vs)) if vs[i - 1] is False and vs[i] is True)
    start = rise + 33 * LINE
    need = start + 480 * LINE - len(samples)
    if need > 0:
        samples += await read_uo_out(dut, need)
    return samples, start


def frame_mismatches(samples, start, heights, scale=SCALE):
    """Every visible pixel whose colour is not what expected_colour says:
    a list of (column, row, got, want)."""
    wrong = []
    for row in range(480):
        for col in range(640):
            want = expected_colour(col, row, heights, scale)
            got = colour_at(samples, start, col, row)
            if got != want:
                wrong.append((col, row, got, want))
    return wrong


def save_frame_png(path, samples, start):
    """Save the visible picture (640 x 480) as a PNG, exactly as the chip drew it."""
    def level(two_bits):                    # 2-bit colour (0-3) to 0-255
        return two_bits * 85
    rows = []
    for row in range(480):
        line = bytearray([0])               # PNG filter byte for each row
        for col in range(640):
            i = start + row * LINE + col
            v = samples[i] if 0 <= i < len(samples) and samples[i] is not None else 0
            r = ((v >> 0) & 1) << 1 | ((v >> 4) & 1)     # R1 R0
            g = ((v >> 1) & 1) << 1 | ((v >> 5) & 1)     # G1 G0
            b = ((v >> 2) & 1) << 1 | ((v >> 6) & 1)     # B1 B0
            line += bytes([level(r), level(g), level(b)])
        rows.append(bytes(line))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", 640, 480, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(b"".join(rows))))
        f.write(chunk(b"IEND", b""))




