`timescale 1ns / 1ps

module tb_top_riscv;

    // ================= CLOCK & RESET =================
    reg clk;
    reg reset;

    // ================= MEMORY INTERFACE =================
    wire [31:0] mem_address;
    wire [31:0] mem_write_data;
    wire        mem_write_enable;
    wire        mem_read_enable;
    reg  [31:0] mem_read_data_in;

    // ================= DEBUG SIGNALS =================
    wire [31:0] current_pc;
    wire [31:0] instruction;
    wire [4:0]  rs1, rs2, rd;
    wire [31:0] alu_result;
    wire [31:0] write_back_data;
    wire [31:0] store_data;
    wire [31:0] next_pc;
    wire        beq, bneq, bge, blt;

    // ================= FORWARDING AND HAZARD DETECTION =================
    wire [1:0] forwardA, forwardB;
    wire load_use_hazard;

    // ==================================================
    // DUT (Device Under Test)
    // ==================================================
    top_riscv dut (
        .clk(clk),
        .reset(reset),

        .mem_address(mem_address),
        .mem_write_data(mem_write_data),
        .mem_write_enable(mem_write_enable),
        .mem_read_enable(mem_read_enable),
        .mem_read_data_in(mem_read_data_in),

        .current_pc(current_pc),
        .instruction(instruction),
        .rs1(rs1),
        .rs2(rs2),
        .rd(rd),
        .alu_result(alu_result),
        .write_back_data(write_back_data),
        .store_data(store_data),
        .next_pc(next_pc),
        .beq(beq),
        .bneq(bneq),
        .bge(bge),
        .blt(blt),

        // Forwarding signals (for internal forwarding unit)
        .forwardA_debug(forwardA),
        .forwardB_debug(forwardB),
        
        // Load-use hazard detection signal
        .load_use_hazard_debug(load_use_hazard)
    );

    // ==================================================
    // CLOCK (10ns period)
    // ==================================================
    initial begin
        clk = 0;
        forever #5 clk = ~clk;
    end

    // ==================================================
    // DATA MEMORY MODEL (32 words, synchronous write)
    // ==================================================
    reg [31:0] data_mem [0:31];
    integer i;

    initial begin
        for (i = 0; i < 32; i = i + 1)
            data_mem[i] = 32'd0;
    end

    // READ (combinational)
    always @(*) begin
        if (mem_read_enable)
            mem_read_data_in = data_mem[mem_address[6:2]];
        else
            mem_read_data_in = 32'd0;
    end

    // WRITE (only when data is valid)
    always @(posedge clk) begin
        if (mem_write_enable && ^mem_write_data !== 1'bX) begin
            data_mem[mem_address[6:2]] <= mem_write_data;
            $display("[MEM] WRITE  addr=%0d data=%0d",
                     mem_address[6:2], mem_write_data);
        end
    end

    // ==================================================
    // RESET
    // ==================================================
    initial begin
        reset = 1;
        #20;
        reset = 0;
    end

    // ==================================================
    // PIPELINE MONITOR (ONE LINE PER CYCLE)
    // ==================================================
    always @(posedge clk) begin
        if (!reset) begin
            // Display the important signals for forwarding and load-use hazards
            $display(
                "[CPU] PC=%h | INST=%h | rs1=%0d rs2=%0d rd=%0d | ALU=%h | WB=%h | ForwardA=%b | ForwardB=%b | LoadUseHazard=%b",
                current_pc,
                instruction,
                rs1, rs2, rd,
                alu_result,
                write_back_data,
                forwardA,
                forwardB,
                load_use_hazard
            );
        end
    end

    // ==================================================
    // SIM CONTROL
    // ==================================================
    initial begin
        $dumpfile("riscv_pipeline.vcd");
        $dumpvars(0, tb_top_riscv);

        #300;
        $display("=== SIMULATION FINISHED ===");
        $finish;
    end

endmodule
