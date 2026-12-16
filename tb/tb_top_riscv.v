`timescale 1ns / 1ps

// =====================================================================
// Self-checking testbench.
//
// The program under test reports through a magic data-memory word:
//   tohost (byte address 0x100) == 1          -> every sub-test passed
//   tohost == 2 + N                           -> sub-test N failed
//
// Writing tohost ends the run. Anything else that stops the simulation
// (timeout, illegal instruction) is reported as a failure, so a program
// that wanders off never looks like a pass.
// =====================================================================
module tb_top_riscv;

    parameter         HEXFILE   = "tests/program.hex";
    parameter integer BPRED     = 1;
    parameter integer MAX_CYCLES = 20000;
    parameter integer TRACE     = 0;

    localparam [31:0] TOHOST_ADDR = 32'h0000_0100;

    reg clk = 1'b0;
    reg reset = 1'b1;

    always #5 clk = ~clk;

    // ---------------- DUT interface ----------------
    wire [31:0] mem_address, mem_write_data;
    wire [3:0]  mem_write_strb;
    wire        mem_write_enable, mem_read_enable;
    reg  [31:0] mem_read_data_in;

    wire [31:0] current_pc, instruction, write_back_data;
    wire [4:0]  write_back_rd;
    wire        write_back_en;
    wire [1:0]  forwardA, forwardB;
    wire        load_use_hazard, mispredict, illegal;
    wire [31:0] perf_cycles, perf_instret, perf_branches, perf_mispred;

    top_riscv #(
        .MEM_WORDS    (256),
        .INIT_FILE    (HEXFILE),
        .ENABLE_BPRED (BPRED)
    ) dut (
        .clk(clk), .reset(reset),
        .mem_address(mem_address), .mem_write_data(mem_write_data),
        .mem_write_strb(mem_write_strb), .mem_write_enable(mem_write_enable),
        .mem_read_enable(mem_read_enable), .mem_read_data_in(mem_read_data_in),
        .current_pc(current_pc), .instruction(instruction),
        .write_back_data(write_back_data), .write_back_rd(write_back_rd),
        .write_back_en(write_back_en),
        .forwardA_debug(forwardA), .forwardB_debug(forwardB),
        .load_use_hazard_debug(load_use_hazard),
        .mispredict_debug(mispredict), .illegal_debug(illegal),
        .perf_cycles(perf_cycles), .perf_instret(perf_instret),
        .perf_branches(perf_branches), .perf_mispred(perf_mispred)
    );

    // ---------------- data memory, 256 words, byte enables ----------------
    reg [31:0] dmem [0:255];
    wire [7:0] dindex = mem_address[9:2];
    integer i;

    initial for (i = 0; i < 256; i = i + 1) dmem[i] = 32'd0;

    always @(*) mem_read_data_in = mem_read_enable ? dmem[dindex] : 32'd0;

    always @(posedge clk) begin
        if (mem_write_enable) begin
            if (mem_write_strb[0]) dmem[dindex][7:0]   <= mem_write_data[7:0];
            if (mem_write_strb[1]) dmem[dindex][15:8]  <= mem_write_data[15:8];
            if (mem_write_strb[2]) dmem[dindex][23:16] <= mem_write_data[23:16];
            if (mem_write_strb[3]) dmem[dindex][31:24] <= mem_write_data[31:24];
        end
    end

    // ---------------- halt detection ----------------
    reg        done    = 1'b0;
    reg [31:0] tohost  = 32'd0;
    reg        saw_illegal = 1'b0;

    always @(posedge clk) begin
        if (!reset) begin
            if (mem_write_enable && (mem_address == TOHOST_ADDR) && !done) begin
                tohost <= mem_write_data;
                done   <= 1'b1;
            end
            if (illegal) saw_illegal <= 1'b1;
        end
    end

    // ---------------- optional per-cycle trace ----------------
    always @(posedge clk) begin
        if (TRACE != 0 && !reset)
            $display("c%0d pc=%h instr=%h  fwd=%b%b stall=%b mispred=%b  wb[x%0d]=%h en=%b",
                     perf_cycles, current_pc, instruction, forwardA, forwardB,
                     load_use_hazard, mispredict,
                     write_back_rd, write_back_data, write_back_en);
    end

    // ---------------- run ----------------
    integer cyc;
    initial begin
        if ($test$plusargs("vcd")) begin
            $dumpfile("riscv_pipeline.vcd");
            $dumpvars(0, tb_top_riscv);
        end

        reset = 1'b1;
        repeat (4) @(posedge clk);
        @(negedge clk);
        reset = 1'b0;

        cyc = 0;
        while (!done && cyc < MAX_CYCLES) begin
            @(posedge clk);
            cyc = cyc + 1;
        end

        @(posedge clk);
        report;
    end

    task report;
        real acc;
        begin
            $display("");
            $display("=============================================================");
            $display(" program       : %0s", HEXFILE);
            if (BPRED != 0) $display(" predictor     : gshare + BTB");
            else            $display(" predictor     : disabled (always not-taken)");
            $display("-------------------------------------------------------------");
            if (!done) begin
                $display(" RESULT        : *** FAIL *** no tohost write after %0d cycles", cyc);
            end
            else if (saw_illegal) begin
                $display(" RESULT        : *** FAIL *** illegal instruction executed");
            end
            else if (tohost == 32'd1) begin
                $display(" RESULT        : PASS - all sub-tests passed");
            end
            else begin
                $display(" RESULT        : *** FAIL *** sub-test %0d failed (tohost=%0d)",
                         tohost - 2, tohost);
            end
            $display("-------------------------------------------------------------");
            $display(" cycles        : %0d", perf_cycles);
            $display(" instructions  : %0d", perf_instret);
            $display(" control instr : %0d", perf_branches);
            $display(" mispredicts   : %0d", perf_mispred);
            if (perf_instret != 0)
                $display(" CPI           : %f", $itor(perf_cycles) / $itor(perf_instret));
            if (perf_branches != 0) begin
                acc = 100.0 * (1.0 - ($itor(perf_mispred) / $itor(perf_branches)));
                $display(" prediction    : %f %% correct", acc);
            end
            $display("=============================================================");
            $display("");
            if (done && !saw_illegal && tohost == 32'd1)
                $finish;
            else begin
                $display("TEST FAILED");
                $finish;
            end
        end
    endtask

endmodule
