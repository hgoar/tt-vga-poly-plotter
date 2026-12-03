// Testbench for coefficients.v
//
// Loads coefficients the way a user would, including the awkward ways, and checks
// the registers after every step. Prints PASS or FAIL for each check (the loops
// print only failures, then one PASS line), and the number of errors at the end.

`default_nettype none
`timescale 1ns / 1ps

module tb_coefficients;

    reg  clk;
    reg  rst_n;
    reg  [7:0] value;     
    reg  [1:0] select;    
    reg  load; 

    integer errors;
    integer i, j, t, waited, errors_before;
    reg [7:0] exp_a, exp_b, exp_c;      // what the registers should hold, in the loops
    wire signed [7:0] coeff_a;
    wire signed [7:0] coeff_b;
    wire signed [7:0] coeff_c;

    coefficients dut (
        .clk(clk), 
        .rst_n(rst_n),
        .value(value),
        .select(select), 
        .load(load),
        .coeff_a(coeff_a),
        .coeff_b(coeff_b),
        .coeff_c(coeff_c)
    ); 

    task init;
        begin
            clk    = 1'b0;
            rst_n  = 1'b0;
            value  = 8'b0;      // the coefficient value (Q5.3)
            select = 2'b0;      // 00 = A, 01 = B, 10 = C
            load   = 1'b0;
            errors = 0;
        end
    endtask

    always #20 clk = ~clk;

    // Simulates what the user does
    // Chooses which coefficient is changing, and sets the input value then presses and releases load 

    task send_coefficient (input [1:0] sel, input [7:0] val); 
        begin
            @(negedge clk); select = sel; value = val;
            @(negedge clk); load = 1'b1;
            repeat (5) @(negedge clk);
            load = 1'b0;
            repeat (3) @(negedge clk);
        end
    endtask

    // Compare the three registers with what they should hold

    task check (input [7:0] a, input [7:0] b, input [7:0] c, input [8*40-1:0] what);
        begin
            if (coeff_a === a && coeff_b === b && coeff_c === c)
                $display("PASS  %0s", what);
            else begin
                $display("FAIL  %0s: A=%b B=%b C=%b, expected A=%b B=%b C=%b",
                         what, coeff_a, coeff_b, coeff_c, a, b, c);
                errors = errors + 1;
            end
        end
    endtask



    initial begin
        init; 
        $dumpfile("tb_coefficients.fst");
        $dumpvars(0, tb_coefficients);

        // Reset: A = 3, B = -5, C = 2 

        repeat (10) @(negedge clk);
        rst_n = 1'b1;
        repeat (2) @(negedge clk);
        check(8'b00011000, 8'b11011000, 8'b00010000, "reset: A = 3, B = -5, C = 2");


        // A = 2.5 : 00010.100

        send_coefficient(2'b00, 8'b00010100);
        check(8'b00010100, 8'b11011000, 8'b00010000, "load A = 2.5");


        // B = -2 : 11110.000

        send_coefficient(2'b01, 8'b11110000);
        check(8'b00010100, 8'b11110000, 8'b00010000, "load B = -2");


        // C = 1 : 00001.000

        send_coefficient(2'b10, 8'b00001000);
        check(8'b00010100, 8'b11110000, 8'b00001000, "load C = 1");


        // select = 11 is not a register: nothing changes

        send_coefficient(2'b11, 8'b01111111);
        check(8'b00010100, 8'b11110000, 8'b00001000, "select = 11 stores nothing");


        // Timing: the store happens on the 3rd rising edge after load goes high
        // (2 synchroniser flip-flops, then the edge detector)

        @(negedge clk); select = 2'b00; value = 8'b00001000;          // A = 1
        @(negedge clk); load = 1'b1;
        repeat (2) @(negedge clk);
        check(8'b00010100, 8'b11110000, 8'b00001000, "not stored after 2 clocks");
        @(negedge clk);
        check(8'b00001000, 8'b11110000, 8'b00001000, "stored after 3 clocks");


        // Load still held: changing the value or select stores nothing

        value = 8'b00011000;                                          // try A = 3
        repeat (10) @(negedge clk);
        check(8'b00001000, 8'b11110000, 8'b00001000, "value changed while held");
        select = 2'b01;                                               // try B
        repeat (10) @(negedge clk);
        check(8'b00001000, 8'b11110000, 8'b00001000, "select changed while held");
        load = 1'b0;
        repeat (3) @(negedge clk);


        // Changing the value without pressing load stores nothing

        value = 8'b01010101;
        repeat (10) @(negedge clk);
        check(8'b00001000, 8'b11110000, 8'b00001000, "value changed, no load");


        // A 1-clock press is still caught

        @(negedge clk); select = 2'b10; value = 8'b11111000;          // C = -1
        @(negedge clk); load = 1'b1;
        @(negedge clk); load = 1'b0;
        repeat (4) @(negedge clk);
        check(8'b00001000, 8'b11110000, 8'b11111000, "1-clock press is caught");


        // Every value (all 256) into A, then B, then C; the other two must not change

        exp_a = coeff_a; exp_b = coeff_b; exp_c = coeff_c;
        errors_before = errors;
        $dumpoff;
        for (j = 0; j < 3; j = j + 1)
            for (i = 0; i < 256; i = i + 1) begin
                send_coefficient(j[1:0], i[7:0]);
                if (j == 0) exp_a = i[7:0];
                if (j == 1) exp_b = i[7:0];
                if (j == 2) exp_c = i[7:0];
                if (coeff_a !== exp_a || coeff_b !== exp_b || coeff_c !== exp_c) begin
                    $display("FAIL  register %0d = %b: A=%b B=%b C=%b, expected A=%b B=%b C=%b",
                             j, i[7:0], coeff_a, coeff_b, coeff_c, exp_a, exp_b, exp_c);
                    errors = errors + 1;
                end
            end
        // select = 11, every value: nothing changes
        for (i = 0; i < 256; i = i + 1) begin
            send_coefficient(2'b11, i[7:0]);
            if (coeff_a !== exp_a || coeff_b !== exp_b || coeff_c !== exp_c) begin
                $display("FAIL  select = 11 with %b changed a register", i[7:0]);
                errors = errors + 1;
            end
        end
        $dumpon;
        if (errors == errors_before) $display("PASS  all 256 values into A, B and C (others unchanged); select = 11 never stores");
        // Extremes (A is still 11111111 = -0.125, the last value from the loop)
        send_coefficient(2'b01, 8'b10000000);                         // B = -16
        send_coefficient(2'b10, 8'b01111111);                         // C = 15.875
        check(8'b11111111, 8'b10000000, 8'b01111111, "extremes: B = -16, C = 15.875");


        // Reset part-way through: back to the defaults

        @(negedge clk); rst_n = 1'b0;
        repeat (5) @(negedge clk); rst_n = 1'b1;
        repeat (2) @(negedge clk);
        check(8'b00011000, 8'b11011000, 8'b00010000, "reset restores the defaults");


        // From here the registers start at the defaults: A = 3, B = -5, C = 2

        // The value is read when the store happens (3 clocks after the press), not at the press

        @(negedge clk); select = 2'b00; value = 8'b00100000;          // A = 4 ...
        @(negedge clk); load = 1'b1;
        @(negedge clk); value = 8'b00101000;                          // ... changed to 5 before the store
        repeat (4) @(negedge clk); load = 1'b0;
        repeat (3) @(negedge clk);
        check(8'b00101000, 8'b11011000, 8'b00010000, "value read at the store, not the press");


        // A very long press stores once, even if the value changes later

        @(negedge clk); select = 2'b01; value = 8'b00001000;          // B = 1
        @(negedge clk); load = 1'b1;
        repeat (10) @(negedge clk); value = 8'b00110000;              // try B = 6 while held
        repeat (2000) @(negedge clk); load = 1'b0;
        repeat (3) @(negedge clk);
        check(8'b00101000, 8'b00001000, 8'b00010000, "very long press stores once");


        // A glitch that misses every rising edge is ignored

        @(negedge clk); select = 2'b10; value = 8'b01111111;          // C = 15.875 ...
        @(posedge clk); #5 load = 1'b1;                               // ... 10 ns pulse, no rising edge in it
        #10 load = 1'b0;
        repeat (5) @(negedge clk);
        check(8'b00101000, 8'b00001000, 8'b00010000, "glitch between edges is ignored");


        // A quick second press stores again: the first press stores 0.5, then a
        // second press straight after stores 1.5

        @(negedge clk); select = 2'b10; value = 8'b00000100;          // C = 0.5
        @(negedge clk); load = 1'b1;
        @(negedge clk); load = 1'b0;                                  // released after 1 clock
        @(negedge clk);                                               // first press stored here
        check(8'b00101000, 8'b00001000, 8'b00000100, "first press stores C = 0.5");
        value = 8'b00001100; load = 1'b1;                             // pressed again, C = 1.5
        @(negedge clk); load = 1'b0;
        repeat (5) @(negedge clk);
        check(8'b00101000, 8'b00001000, 8'b00001100, "quick second press stores again");


        // A bouncy button (on/off 4 times, then held) ends on the right value

        @(negedge clk); select = 2'b00; value = 8'b10000000;          // A = -16
        for (i = 0; i < 4; i = i + 1) begin
            @(negedge clk); load = 1'b1;
            @(negedge clk); load = 1'b0;
        end
        @(negedge clk); load = 1'b1;
        repeat (10) @(negedge clk); load = 1'b0;
        repeat (3) @(negedge clk);
        check(8'b10000000, 8'b00001000, 8'b00001100, "bouncy button ends on the right value");


        // Changing value and select without pressing load does nothing

        for (i = 0; i < 4; i = i + 1) begin
            @(negedge clk); select = i[1:0]; value = 8'b01010101;
            repeat (5) @(negedge clk);
        end
        check(8'b10000000, 8'b00001000, 8'b00001100, "value and select changes, no load");


        // A press made during reset is ignored

        @(negedge clk); rst_n = 1'b0; select = 2'b00; value = 8'b00111000;
        repeat (2) @(negedge clk); load = 1'b1;
        repeat (5) @(negedge clk); load = 1'b0;
        repeat (5) @(negedge clk); rst_n = 1'b1;
        repeat (5) @(negedge clk);
        check(8'b00011000, 8'b11011000, 8'b00010000, "press during reset is ignored");


        // A press at any point in the clock period: stored within 2 to 3 clocks, once.
        // (2 only when the press lands right on a rising edge and the synchroniser
        // catches it one clock early.) Value and select are set 1 ns before load.

        errors_before = errors;
        $dumpoff;
        for (t = 1; t < 40; t = t + 1) begin
            @(posedge clk); #(t);
            select = 2'b00; value = t[7:0];
            #1 load = 1'b1;
            waited = 0;
            while (coeff_a !== t[7:0] && waited < 10) begin
                @(posedge clk); #1; waited = waited + 1;
            end
            if (waited < 2 || waited > 3) begin
                $display("FAIL  press at %0d ns after an edge: stored after %0d clocks", t + 1, waited);
                errors = errors + 1;
            end
            value = 8'b0;                                             // still held: must not store again
            repeat (10) @(posedge clk); #1;
            if (coeff_a !== t[7:0]) begin
                $display("FAIL  press at %0d ns: stored again while held", t + 1);
                errors = errors + 1;
            end
            load = 1'b0;
            repeat (5) @(negedge clk);
        end
        $dumpon;
        if (errors == errors_before) $display("PASS  press at every point in the clock period");

        repeat (10) @(negedge clk);
        $display("%0d errors", errors);
        if (errors == 0) $display("PASS");
        else             $display("FAIL");

        $finish;
    end

endmodule 