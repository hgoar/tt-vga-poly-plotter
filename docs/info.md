<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works
This project plots a quadratic curve (y = ax² + bx + c) on a 640 x 480 VGA display. The chip draws the curve, a set of axes, tick marks and a grid. The user inputs the three coefficients via the input pins either using switches or a microcontroller, and a zoom pin switches between two scales. 

**VGA timing.** A VGA timing generator counts which pixel the screen is drawing (x from 0 to 799 and y from 0 to 524, including the front porch, sync pulses and back porch) and produces the HSync and VSync pulses the VGA display needs. Outside the visible 640 × 480 area the colour outputs are held at black. The sync outputs are lined up with the colour outputs, so every pin changes on the same clock edge.

**No frame buffer.** Every pixel's colour is worked out at the moment it is drawn, from its x and y position. The axes are drawn by comparing the pixel's position with fixed values: 
The vertical axis is columns 319–320 and the horizontal axis is rows 239–240, so they cross in the middle of the screen and are 2 pixels thick. 
At normal zoom one unit is 32 pixels: tick marks are drawn every 32 pixels along each axis and grey grid lines every 64 pixels and x = -10 <= x <= + 10, y = -7.5 <= y <= +7.5.
![Axes at default zoom](A0_B0_C-16_zoom0.png)

At 2× zoom out (16 pixels per unit) they are every 16 and 32 pixels and x = -20 <= x <= +20, y = -15 <= y <= +15. 
Because these spacings are powers of two, checking for a tick or grid line only needs the low bits of x or y to be zero, which takes a few gates instead of a full comparator.


**Drawing the curve without multipliers.** Instead of calculating ax² + bx + c for every pixel, the design uses a difference engine. Moving one pixel to the right, the curve's height changes by an amount that itself changes by a constant (2A, scaled) each step. So each pixel needs only two additions: one to update the step, one to update the height. The pixel is drawn green if the curve passes through it. The pixels between one column's height and the next are filled in, so the line stays joined. Heights above or below the screen are clamped, so curves that leave the screen are handled correctly.
![Default curve at default zoom](zoom_switch_0.png)
![Default curve zoomed out](zoom_switch_1.png)

**Starting values in the horizontal front porch.** The difference engine needs the curve's height and first step at the left edge of the screen. These are calculated during the horizontal front porch at the end of each line (columns 641–650), when nothing is being drawn. They are built up with shift-and-add steps, reusing the engine's two adders, so no multiplier or extra adders are needed.

**Colours.** Each pixel's colour comes from a priority list: the curve (green) on top, then the axes and ticks (white), then the grid (grey), then the background (black).

**Inputs.** The coefficients are signed fixed-point numbers with 3 fractional bits (Q5.3): the 8-bit value is the coefficient × 8, so the range is −16 to +15.875 in steps of 0.125. Zoom and load are passed through two-flip-flop synchronisers. A coefficient is stored when the load pin goes from low to high. After reset the coefficients are A = 3, B = −5, C = 2.


## How to test

1. Connect a Tiny VGA Pmod to the output pins and a VGA monitor to the Pmod.
2. Set the clock to 25 MHz.
3. Hold reset (rst_n low), then release it.
4. The default curve, y = 3x² − 5x + 2, should appear in green,  over white axes with tick marks crossing in the centre of the screen, on a grey grid and black background.
5. To load a new coefficient: 
    - Set uio[7:0] to (coeff x 8), as an 8-bit two's complement number. For example, 1 → `00001000`, −0.5 → `11111100`, 2.25 → `00010010`
    - Set ui [1:0] to chose which coefficient this value corresponds to: '00' = A, '01' = B, '10' = C, 11 = nothing
    - Take ui[2] from low to high (press the load button). The new curve will appear from the next frame 
6. Set ui[3] high to zoom out (16 pixels per unit instead of 32). The grid and ticks change spacing to match.


## External hardware

- Tiny VGA Pmod (on the output pins uo[7:0])
- VGA monitor
- Switches or a microcontroller to set ui[3:0] and uio[7:0]
![Hardware set-up: DIP switches on the inputs, Tiny VGA Pmod on the outputs](image-1.png)