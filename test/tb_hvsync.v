// Testbench for hvsync_generator.v
//
// Runs the sync generator until the third VSync pulse (about 2.9 frames), so two
// whole frames are measured between pulses. Checks the counters and outputs on
// every clock, and measures the pulses between edges. Prints PASS or FAIL for
// each check and the number of errors at the end.

`default_nettype none
`timescale 1ns / 1ps

module tb_hvsync;

    // VGA 640 x 480 timing, from the standard
    localparam H_TOTAL = 800, H_VISIBLE = 640, H_SYNC_START = 656, H_SYNC = 96;
    localparam V_TOTAL = 525, V_VISIBLE = 480, V_SYNC_START = 490, V_SYNC = 2;
    localparam FRAME   = H_TOTAL * V_TOTAL;     // 420,000 clocks

    reg  clk;
    reg  reset;

    integer errors = 0;
    integer clocks, hpulses, vpulses, frames;
    integer last_hfall, last_vfall, hlow, vlow, visible;
    reg     running;                            // 1 once the counters have run a clock
    reg     prev_hsync, prev_vsync;
    reg  [9:0] prev_hpos, prev_vpos;            // the counters one clock earlier

    // How many times each check failed (0 = PASS)
    integer e_reset, e_hrange, e_vrange, e_hcount, e_vcount;
    integer e_hsync, e_vsync, e_display;
    integer e_hperiod, e_hwidth, e_vperiod, e_vwidth, e_pixels;

    wire       hsync;
    wire       vsync;
    wire       display_on;
    wire [9:0] hpos;
    wire [9:0] vpos;

    hvsync_generator dut (
        .clk(clk),
        .reset(reset),
        .hsync(hsync),
        .vsync(vsync),
        .display_on(display_on),
        .hpos(hpos),
        .vpos(vpos)
    );

    always #20 clk = ~clk;                      // 40 ns: 25 MHz

    task init;
        begin
            clk     = 1'b0;
            reset   = 1'b1;                     // active high: start in reset
            errors  = 0;
            clocks  = 0; hpulses = 0; vpulses = 0; frames = 0;
            last_hfall = -1; last_vfall = -1;
            hlow = 0; vlow = 0; visible = 0;
            running = 1'b0;
            prev_hsync = 1'b1; prev_vsync = 1'b1;
            prev_hpos = 10'd0; prev_vpos = 10'd0;
            e_reset = 0; e_hrange = 0; e_vrange = 0; e_hcount = 0; e_vcount = 0;
            e_hsync = 0; e_vsync = 0; e_display = 0;
            e_hperiod = 0; e_hwidth = 0; e_vperiod = 0; e_vwidth = 0; e_pixels = 0;
        end
    endtask

    // Print PASS or FAIL for one check, from how many times it failed
    task report (input integer fails, input [8*48-1:0] what);
        begin
            if (fails == 0)
                $display("PASS  %0s", what);
            else begin
                $display("FAIL  %0s: failed %0d times", what, fails);
                errors = errors + 1;
            end
        end
    endtask

    // ---- Checks on every clock. Signals are read on the falling edge, when the
    //      values from the last rising edge have settled.
    always @(negedge clk) begin
        if (reset) begin
            // Skip time 0: clk going from X to 0 counts as a falling edge, but the
            // synchronous reset has not had a rising edge to act on yet
            if ($time > 0 && (hsync !== 1'b1 || vsync !== 1'b1)) e_reset = e_reset + 1;
        end else begin
            clocks = clocks + 1;

            // The counters stay in range and count correctly
            if (hpos > H_TOTAL - 1) e_hrange = e_hrange + 1;
            if (vpos > V_TOTAL - 1) e_vrange = e_vrange + 1;
            if (running) begin
                if (hpos !== ((prev_hpos == H_TOTAL - 1) ? 10'd0 : prev_hpos + 10'd1))
                    e_hcount = e_hcount + 1;
                if (prev_hpos == H_TOTAL - 1) begin
                    if (vpos !== ((prev_vpos == V_TOTAL - 1) ? 10'd0 : prev_vpos + 10'd1))
                        e_vcount = e_vcount + 1;
                end else if (vpos !== prev_vpos)
                    e_vcount = e_vcount + 1;

            end

            // The syncs line up exactly with the counters: they are registered, but
            // worked out one step early, so they change together with hpos and vpos
            if (hsync !== ~(hpos >= H_SYNC_START && hpos < H_SYNC_START + H_SYNC))
                e_hsync = e_hsync + 1;
            if (vsync !== ~(vpos >= V_SYNC_START && vpos < V_SYNC_START + V_SYNC))
                e_vsync = e_vsync + 1;

            // display_on covers exactly the visible picture
            if (display_on !== (hpos < H_VISIBLE && vpos < V_VISIBLE))
                e_display = e_display + 1;

            // HSync: period and width, measured between edges
            if (prev_hsync && !hsync) begin
                if (last_hfall >= 0 && clocks - last_hfall != H_TOTAL) e_hperiod = e_hperiod + 1;
                last_hfall = clocks;
                hlow = 0;
                hpulses = hpulses + 1;
            end
            if (!hsync) hlow = hlow + 1;
            if (!prev_hsync && hsync && last_hfall >= 0 && hlow != H_SYNC) e_hwidth = e_hwidth + 1;

            // VSync: period and width; visible pixels per frame
            if (display_on) visible = visible + 1;
            if (prev_vsync && !vsync) begin
                if (last_vfall >= 0) begin
                    if (clocks - last_vfall != FRAME)       e_vperiod = e_vperiod + 1;
                    if (visible != H_VISIBLE * V_VISIBLE)   e_pixels  = e_pixels + 1;
                    frames = frames + 1;
                end
                last_vfall = clocks;
                visible = 0;
                vlow = 0;
                vpulses = vpulses + 1;
            end
            if (!vsync) vlow = vlow + 1;
            if (!prev_vsync && vsync && last_vfall >= 0 && vlow != V_SYNC * H_TOTAL) e_vwidth = e_vwidth + 1;

            prev_hsync = hsync;
            prev_vsync = vsync;
            prev_hpos  = hpos;
            prev_vpos  = vpos;
            running    = 1'b1;
        end
    end

    initial begin
        init;
        $dumpfile("tb_hvsync.fst");
        $dumpvars(0, tb_hvsync);

        // Reset for 10 clocks
        repeat (10) @(negedge clk);
        reset = 1'b0;

        // Waveform: the first 3 lines, then 2 lines either side of the first VSync
        repeat (3 * H_TOTAL) @(negedge clk);
        $dumpoff;
        wait (vpos == V_SYNC_START - 2);
        $dumpon;
        repeat (6 * H_TOTAL) @(negedge clk);
        $dumpoff;

        // Run past the third VSync, so two whole frames are measured
        wait (vpulses == 3);
        repeat (2 * H_TOTAL) @(negedge clk);

        // Results
        report(e_reset,   "syncs high during reset");
        report(e_hrange,  "hpos never above 799");
        report(e_vrange,  "vpos never above 524");
        report(e_hcount,  "hpos counts by 1 and wraps at 799");
        report(e_vcount,  "vpos moves on only at line end, wraps at 524");
        report(e_hsync,   "HSync low for exactly hpos 656-751");
        report(e_vsync,   "VSync low for exactly vpos 490-491");
        report(e_display, "display_on exactly for 640 x 480");
        report(e_hperiod, "HSync every 800 clocks");
        report(e_hwidth,  "HSync 96 clocks long");
        report(e_vperiod, "VSync every 525 lines (420,000 clocks)");
        report(e_vwidth,  "VSync 2 lines (1,600 clocks) long");
        report(e_pixels,  "307,200 visible pixels per frame");
        report((hpulses >= 1000 && frames >= 2) ? 0 : 1,
                          "ran long enough: 2 whole frames measured");

        $display("%0d clocks, %0d HSync pulses, %0d VSync pulses, %0d whole frames",
                 clocks, hpulses, vpulses, frames);
        $display("%0d errors", errors);
        if (errors == 0) $display("PASS");
        else             $display("FAIL");

        $finish;
    end

endmodule