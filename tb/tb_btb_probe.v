`timescale 1ns / 1ps

// =====================================================================
// Probe testbench for the branch target buffer.
//
// Prints one line per RESOLVED control instruction, showing the state
// that was used to predict it. Reading the predictor at fetch time is
// misleading: the instruction being fetched and the one resolving in EX
// are two cycles apart, so a fetch-side trace cannot be read as a list
// of outcomes. This resolves that by sampling in EX.
//
// Used by tools/make_figures.py to build docs/fig/btb_learning.svg.
// =====================================================================
module tb_btb_probe;

    parameter         HEXFILE    = "tests/demo/branch.hex";
    parameter integer WATCH_IDX  = 2;        // BTB entry to report on
    parameter integer MAX_CYCLES = 200;

    reg clk = 1'b0, reset = 1'b1;
    always #5 clk = ~clk;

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

    top_riscv #(.MEM_WORDS(256), .INIT_FILE(HEXFILE), .ENABLE_BPRED(1)) dut (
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
        .perf_branches(perf_branches), .perf_mispred(perf_mispred));

    reg [31:0] dmem [0:255];
    integer i;
    initial for (i = 0; i < 256; i = i + 1) dmem[i] = 32'd0;
    always @(*) mem_read_data_in = mem_read_enable ? dmem[mem_address[9:2]] : 32'd0;
    always @(posedge clk) if (mem_write_enable) dmem[mem_address[9:2]] <= mem_write_data;

    wire resolving = dut.ex_is_ctrl & dut.id_ex_valid;
    reg  [31:0] done = 32'd0;
    integer c, n;

    initial begin
        n = 0;
        repeat (4) @(posedge clk);
        @(negedge clk);
        reset = 1'b0;
        $display("# idx=%0d file=%0s", WATCH_IDX, HEXFILE);
        for (c = 0; c < MAX_CYCLES && done == 32'd0; c = c + 1) begin
            @(negedge clk);
            if (mem_write_enable && mem_address == 32'h100) done = 32'd1;
            if (resolving) begin
                n = n + 1;
                $display("ROW %0d %0d %0d %0b %08h %0d %0d %02b %0d %0d %0d",
                         n, c, dut.id_ex_pc,
                         dut.bpred.btb_valid[WATCH_IDX],
                         dut.bpred.btb[WATCH_IDX],
                         dut.bpred.btb_uncond[WATCH_IDX],
                         dut.id_ex_pred_index,
                         dut.bpred.saturating_counters[dut.id_ex_pred_index],
                         dut.id_ex_pred_taken, dut.branch_taken, mispredict);
            end
        end
        $display("# total %0d", n);
        $finish;
    end
endmodule
