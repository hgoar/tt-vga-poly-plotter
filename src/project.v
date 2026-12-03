/*
 * VGA polynomial plotter
 *
 * Draws the curve y = A*x^2 + B*x + C on a 640 x 480 VGA screen, over a grey
 * grid with white axes through the centre and tick marks along the axes.
 *
 * Scale (at zoom = 0): 32 pixels per unit, so the screen shows x from -10 to +10 and
 * y from -7.5 to +7.5. 
 * (at zoom = 1 or zoomed out) (ui[3] = 1): 16 pixels per unit, x from -20 to +20 and 
 * y from -15 to +15. 
 * Grid lines are every 2 units and tick marks every 1 unit at either scale 
 * (64 and 32 pixels, or 32 and 16 when zoomed out).
 *
 * The coefficients are in Q5.3 fixed point (8 bits: the real value x 8), so
 * they can range from -16 to +15.875 in steps of 0.125. The default curve is 
 * y = 3x^2 - 5x + 2    
 * so A = 3 in Q5.3 = 24, B = -5 in Q5.3 = -40, C = 2 in Q5.3 = 16
 *
 * The curve is calculated by a difference engine: 
 * one column per clock, using two adders instead of multipliers. 
 * The starting values for each line are calculated in the hsync front porch 
 * using the same two adders.
 * Each column is joined to the next by lighting every pixel between their heights, 
 * so the curve has no gaps.
 *
 *   1. SETTINGS   Colours, axis position and the coefficients.
 *   2. WIRING     The pins and the sync generator.
 *   3. INPUTS     User input coefficients 
 *   4. THE CURVE  Difference engine and joined curve.
 *   5. DRAWING    The colour of every pixel, from where it is.
 *
 * Copyright (c) 2024 Hermione Goar
 * SPDX-License-Identifier: Apache-2.0
 */
 
`default_nettype none
 
module tt_um_hgoar_vga_plotter (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
 
 
    // ========================================================================
    // 1. SETTINGS
    // ========================================================================
 
    // Colours, 6'bRRGGBB
    localparam [5:0] BACKGROUND = 6'b000000;   // black
    localparam [5:0] GRID       = 6'b010101;   // dark grey
    localparam [5:0] AXIS       = 6'b111111;   // white
    localparam [5:0] CURVE      = 6'b001100;   // green (used once the curve is in)
 
    // Where the axes cross: the middle of the 640 x 480 screen
    localparam [9:0] ORIGIN_X = 10'd320;
    localparam [9:0] ORIGIN_Y = 10'd240;
 
    // ========================================================================
    // 2. WIRING
    // ========================================================================
 
    wire       hsync, vsync, video_active;
    wire [9:0] pix_x;   // 0 to 639 across is on screen, 640 - 655 front porch 
    wire [9:0] pix_y;   // 0 to 479 down is on screen 
 
 
    hvsync_generator hvsync_gen (
        .clk(clk),
        .reset(~rst_n),
        .hsync(hsync),
        .vsync(vsync),
        .display_on(video_active),
        .hpos(pix_x),
        .vpos(pix_y)
    );
 
    // ========================================================================
    // 3. INPUTS
    // ========================================================================
 
    wire signed [7:0] coeff_a; 
    wire signed [7:0] coeff_b;
    wire signed [7:0] coeff_c;  
 
    coefficients coeff_inst (
        .clk(clk), 
        .rst_n(rst_n),
        .value(uio_in),
        .select(ui_in[1:0]), 
        .load(ui_in[2]),
        .coeff_a(coeff_a),
        .coeff_b(coeff_b),
        .coeff_c(coeff_c)
    ); 
 
    // Zoom pin ui[3]: 0 = 32 pixels per unit, 1 = 16 pixels per unit (zoomed out).
    // It comes from outside the chip, so it has to be synchronised with two flip-flops.

    reg zoom_sync_0, zoom_out;
    always @(posedge clk) begin
        zoom_sync_0 <= ui_in[3];
        zoom_out    <= zoom_sync_0;
    end
 
    // ========================================================================
    // 4. THE CURVE
    // ========================================================================

    // y_calc holds the curve's height and y_difference the step to the next
    // column, both in 1/256 pixel. With p = column - 320 and a, b, c the stored
    // coefficients (value x 8) the curve is given by: 
    //   when zoom 0: y = a*p^2 + 32*b*p + 1024*c
    //   when zoom 1: y = 2*a*p^2 + 32*b*p + 512*c
    //
    // At the left edge (p = -320) the starting values are
    //   Y0    = 512 * (200*a' - 20*b + c'')
    //   col_1 = -639*a' + 32*b
    // where a' = a << zoom and c'' = c << (1 - zoom), and the step changes by
    // col_2 = 2*a' every column.
    //
    // Y0 and col_1 are calculated in the hsync front porch
    // and calculated using adders instead of the multiplier 
    //
    // Using a difference engine the curve can be calculated in terms of y, col_1 and col_2 
    // e.g. 
    // y = 3x^2 - 5x + 2
    //  x     y     col_1   col_2
    //  1     0       4       6
    //  2     4      10       6
    //  3    14      16       6
    //  4    30      22       6
 
    // Restart at the start of the front porch, then ten setup steps

    wire       setup_reset = (pix_x == 10'd640);
    wire       setup_step  = (pix_x >= 10'd641) & (pix_x <= 10'd650);
    wire [3:0] k           = 4'd10 - pix_x[3:0];   // 641 -> 9 ... 650 -> 0

    // Coefficients scaled for the zoom level (a' and c'' above)
 
    wire signed [9:0] a_z = {{2{coeff_a[7]}}, coeff_a} <<< zoom_out;                
    wire signed [9:0] b_z = {{2{coeff_b[7]}}, coeff_b};
    wire signed [9:0] c_z = {{2{coeff_c[7]}}, coeff_c} <<< ~zoom_out;  

    // Digit tables: what to add at step k
    //   Y0/512 = a'(2^7 + 2^6 + 2^3) - b(2^4 + 2^2) + c''
    //   col_1  = -a'(2^9 + 2^7) + b(2^5) + a'             
 
    reg signed [9:0] digit_y0, digit_c1;
    always @(*) begin
        case (k)
            4'd7, 4'd6, 4'd3: digit_y0 = a_z;
            4'd4, 4'd2:       digit_y0 = -b_z;
            4'd0:             digit_y0 = c_z;
            default:          digit_y0 = 10'sd0;
        endcase
        case (k)
            4'd9, 4'd7:       digit_c1 = -a_z;
            4'd5:             digit_c1 = b_z;
            4'd0:             digit_c1 = a_z;
            default:          digit_c1 = 10'sd0;
        endcase
    end

    // 2*a', the constant second difference
    wire signed [18:0] col_2 = {{9{a_z[9]}}, a_z} <<< 1;   
 
    reg signed [25:0] y_calc;
    reg signed [18:0] y_difference;
 
    // One shared adder per register
    // During a a setup step (double and add a digit, with the Y0 digit times 512) 
    // During normal drawing (add the difference)

    wire signed [25:0] add_a  = setup_step ? (y_calc <<< 1) : y_calc;
    wire signed [25:0] add_b  = setup_step ? {{7{digit_y0[9]}}, digit_y0, 9'd0} : {{7{y_difference[18]}}, y_difference};
    wire signed [25:0] y_next = add_a + add_b;
 
    wire signed [18:0] dif_a  = setup_step ? (y_difference <<< 1) : y_difference;
    wire signed [18:0] dif_b  = setup_step ? {{9{digit_c1[9]}}, digit_c1} : col_2;
    wire signed [18:0] dif_n  = dif_a + dif_b;
 
    // The difference engine 
 
    always @(posedge clk) begin
        if (~rst_n | setup_reset) begin
            y_calc       <= 26'sd0;
            y_difference <= 19'sd0;
        end else if (setup_step | (pix_x < 10'd640)) begin
            y_calc       <= y_next;
            y_difference <= dif_n;
        end
        // hold Y0 and col_1 ready for column 0
    end
 
    // Back to pixels: y_calc is in 1/256 pixel, so divide by 256 

    wire signed [25:0] y_calc_px = y_calc >>> 8;
    wire signed [25:0] y_next_px = y_next >>> 8;
 
    // Clamp to 9 bits (-256 to +255): a height off the screen is pinned just
    // past the edge, so a curve leaving the screen runs right up to the edge
    // and never wraps around
    wire y_fits    = (y_calc_px[25:8] == {18{y_calc_px[25]}});
    wire next_fits = (y_next_px[25:8] == {18{y_next_px[25]}});
 
    wire signed [8:0] y_calc_vis = y_fits    ? y_calc_px[8:0] : (y_calc_px[25] ? -9'sd256 : 9'sd255);
    wire signed [8:0] y_next_vis = next_fits ? y_next_px[8:0] : (y_next_px[25] ? -9'sd256 : 9'sd255);
 
    // y = 240 - pix_y (center pix_y at y = 0) 
    // This pixel's height above the x-axis (-239 to +240): fits in 9 bits signed

    wire signed [8:0] y_value = 9'sd240 - $signed(pix_y[8:0]);
 
 
    // Join this columns y to the next colums y by lighting every pixel in between 
    // y_low = the lowest y value between this columns y and the next columns y 

    wire signed [8:0] y_low = (y_calc_vis < y_next_vis)? y_calc_vis : y_next_vis;

    // y_high = the highest y value between this columns y and the next columns y

    wire signed [8:0] y_high = (y_calc_vis > y_next_vis)? y_calc_vis : y_next_vis;
    
    // light all pixels between this y value and the next 

    wire in_curve = (y_value >= y_low) & (y_value <= y_high); 
 
    // ========================================================================
    // 5. DRAWING
    //    One question for each thing on screen: is this pixel on it?
    // ========================================================================
 
    // Axes: 2 pixels thick, crossing at the origin
    wire on_y_axis = (pix_x == 10'd319)|(pix_x == 10'd320);
    wire on_x_axis = (pix_y == 10'd239)|(pix_y == 10'd240);
 
 
 
    // Grid lines every 2 units: 64 pixels, or 32 when zoomed out.
    // grid_y = pix_y + 16 lines the grid up with the x-axis: row 240 gives
    // 240 + 16 = 256, a multiple of 64 (and of 32 and 16). 
    // because 256 is a multiple of 16, 32 and 64; column 320 is too.

    wire [9:0] grid_y  = pix_y + 10'd16;
    wire on_grid = zoom_out ? ((pix_x[4:0] == 5'd0) | (grid_y[4:0] == 5'd0)) : ((pix_x[5:0] == 6'd0) | (grid_y[5:0] == 6'd0));
 
    // Tick marks every unit: 32 pixels, or 16 when zoomed out

    wire near_x_axis = (pix_y >= ORIGIN_Y - 10'd5) & (pix_y < ORIGIN_Y + 10'd4);
    wire near_y_axis = (pix_x >= ORIGIN_X - 10'd5) & (pix_x < ORIGIN_X + 10'd4);
    wire tick_x      = zoom_out ? (pix_x[3:0]  == 4'd0) : (pix_x[4:0]  == 5'd0);
    wire tick_y      = zoom_out ? (grid_y[3:0] == 4'd0) : (grid_y[4:0] == 5'd0);
    wire on_tick     = (near_x_axis & tick_x) | (near_y_axis & tick_y);
 
    // The first line that matches wins, so higher lines are drawn on top
    reg [5:0] colour;
    always @(*) begin
        if (~video_active)               colour = 6'b000000;
        else if (in_curve)               colour = CURVE;
        else if (on_x_axis | on_y_axis)  colour = AXIS;
        else if (on_tick)                colour = AXIS;
        else if (on_grid)                colour = GRID;
        else                             colour = BACKGROUND;
    end
 
    // ---- to the pins, in the order the Tiny VGA Pmod expects
    
    wire [1:0] R = colour[5:4];
    wire [1:0] G = colour[3:2];
    wire [1:0] B = colour[1:0];

    // Output register: every pin changes on the same clock edge, with no glitches
 
    reg [7:0] uo_reg;
    always @(posedge clk) begin
        if (~rst_n) uo_reg <= 8'h88;     // syncs high (inactive), colour black
        else        uo_reg <= {hsync, B[0], G[0], R[0], vsync, B[1], G[1], R[1]};
    end

    assign uo_out  = uo_reg;
    assign uio_out = 8'h00;  // uio is input only (coefficient value)
    assign uio_oe  = 8'h00;
 
    wire _unused_ok = &{ena, ui_in[7:4], grid_y[9:6], 1'b0};
 
endmodule