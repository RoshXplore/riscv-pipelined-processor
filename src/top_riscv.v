`timescale 1ns / 1ps
`include "riscv_defs.vh"

// =====================================================================
// 5-stage pipelined RV32I core with a gshare branch predictor.
//
//   IF  - PC, instruction ROM, predictor lookup, next-PC select
//   ID  - field slicing, immediate generation, register read, decode
//   EX  - forwarding, ALU, branch comparator, misprediction detection
//   MEM - data memory access and sub-word extraction
//   WB  - register file write
//
// Redirect policy: the PC follows the predictor. When EX discovers the
// prediction was wrong it asserts `redirect`, which reloads the PC and
// flushes the two instructions fetched behind the branch.
// =====================================================================
module top_riscv #(
    parameter         MEM_WORDS    = 256,
    parameter         INIT_FILE    = "",
    parameter [31:0]  RESET_PC     = 32'h0000_0000,
    parameter         ENABLE_BPRED = 1
)(
    input             clk,
    input             reset,

    // ================= DATA MEMORY INTERFACE =================
    output [31:0]     mem_address,
    output [31:0]     mem_write_data,
    output [3:0]      mem_write_strb,
    output            mem_write_enable,
    output            mem_read_enable,
    input  [31:0]     mem_read_data_in,

    // ================= DEBUG / OBSERVABILITY =================
    output [31:0]     current_pc,
    output [31:0]     instruction,
    output [31:0]     write_back_data,
    output [4:0]      write_back_rd,
    output            write_back_en,
    output [1:0]      forwardA_debug,
    output [1:0]      forwardB_debug,
    output            load_use_hazard_debug,
    output            mispredict_debug,
    output            illegal_debug,

    // ================= PERFORMANCE COUNTERS =================
    output reg [31:0] perf_cycles,
    output reg [31:0] perf_instret,
    output reg [31:0] perf_branches,
    output reg [31:0] perf_mispred
);

    localparam [31:0] NOP = 32'h00000013;   // addi x0, x0, 0

    // =================================================================
    // Pipeline control
    // =================================================================
    wire        stall;        // load-use hazard: freeze IF and ID
    wire        redirect;     // EX says the fetch path went the wrong way
    wire [31:0] redirect_pc;

    // =================================================================
    // IF STAGE
    // =================================================================
    reg  [31:0] pc;
    wire [31:0] pc_plus4 = pc + 32'd4;

    assign current_pc = pc;

    wire [31:0] pred_target_if;
    wire        pred_taken_raw;
    wire [7:0]  pred_index_if;
    wire        pred_taken_if = (ENABLE_BPRED != 0) && pred_taken_raw;

    wire [31:0] next_pc_seq = pred_taken_if ? pred_target_if : pc_plus4;

    always @(posedge clk or posedge reset) begin
        if (reset)          pc <= RESET_PC;
        else if (redirect)  pc <= redirect_pc;   // misprediction wins
        else if (stall)     pc <= pc;            // load-use freeze
        else                pc <= next_pc_seq;
    end

    instruction_memory #(
        .MEM_WORDS (MEM_WORDS),
        .INIT_FILE (INIT_FILE)
    ) imem (
        .addr             (pc),
        .instruction_code (instruction)
    );

    // =================================================================
    // IF / ID PIPELINE REGISTER
    // =================================================================
    reg [31:0] if_id_instr;
    reg [31:0] if_id_pc;
    reg [31:0] if_id_pc_plus4;
    reg        if_id_valid;
    reg        if_id_pred_taken;
    reg [31:0] if_id_pred_target;
    reg [7:0]  if_id_pred_index;

    always @(posedge clk or posedge reset) begin
        if (reset || redirect) begin
            if_id_instr       <= NOP;
            if_id_pc          <= 32'd0;
            if_id_pc_plus4    <= 32'd0;
            if_id_valid       <= 1'b0;
            if_id_pred_taken  <= 1'b0;
            if_id_pred_target <= 32'd0;
            if_id_pred_index  <= 8'd0;
        end
        else if (stall) begin
            if_id_instr       <= if_id_instr;
            if_id_pc          <= if_id_pc;
            if_id_pc_plus4    <= if_id_pc_plus4;
            if_id_valid       <= if_id_valid;
            if_id_pred_taken  <= if_id_pred_taken;
            if_id_pred_target <= if_id_pred_target;
            if_id_pred_index  <= if_id_pred_index;
        end
        else begin
            if_id_instr       <= instruction;
            if_id_pc          <= pc;
            if_id_pc_plus4    <= pc_plus4;
            if_id_valid       <= 1'b1;
            if_id_pred_taken  <= pred_taken_if;
            if_id_pred_target <= pred_target_if;
            if_id_pred_index  <= pred_index_if;
        end
    end

    // =================================================================
    // ID STAGE
    // =================================================================
    wire [6:0] opcode = if_id_instr[6:0];
    wire [4:0] rd     = if_id_instr[11:7];
    wire [2:0] funct3 = if_id_instr[14:12];
    wire [4:0] rs1    = if_id_instr[19:15];
    wire [4:0] rs2    = if_id_instr[24:20];
    wire [6:0] funct7 = if_id_instr[31:25];

    // ---- immediate generation, all five formats in parallel ----
    wire [31:0] imm_i = {{20{if_id_instr[31]}}, if_id_instr[31:20]};
    wire [31:0] imm_s = {{20{if_id_instr[31]}}, if_id_instr[31:25], if_id_instr[11:7]};
    wire [31:0] imm_b = {{19{if_id_instr[31]}}, if_id_instr[31], if_id_instr[7],
                         if_id_instr[30:25], if_id_instr[11:8], 1'b0};
    wire [31:0] imm_u = {if_id_instr[31:12], 12'b0};
    wire [31:0] imm_j = {{11{if_id_instr[31]}}, if_id_instr[31],
                         if_id_instr[19:12], if_id_instr[20],
                         if_id_instr[30:21], 1'b0};

    wire [3:0] alu_op;
    wire       alu_src_a, alu_src_b;
    wire [2:0] imm_sel;
    wire       reg_write, mem_read, mem_write, mem_to_reg;
    wire       is_branch, is_jal, is_jalr;
    wire       uses_rs1, uses_rs2;
    wire       illegal;

    control_unit cu (
        .opcode     (opcode),
        .funct3     (funct3),
        .funct7     (funct7),
        .alu_op     (alu_op),
        .alu_src_a  (alu_src_a),
        .alu_src_b  (alu_src_b),
        .imm_sel    (imm_sel),
        .reg_write  (reg_write),
        .mem_read   (mem_read),
        .mem_write  (mem_write),
        .mem_to_reg (mem_to_reg),
        .is_branch  (is_branch),
        .is_jal     (is_jal),
        .is_jalr    (is_jalr),
        .uses_rs1   (uses_rs1),
        .uses_rs2   (uses_rs2),
        .illegal    (illegal)
    );

    assign illegal_debug = illegal & if_id_valid;

    // One immediate leaves ID, already selected. Carrying all five into
    // EX is what let the old design add the wrong one.
    reg [31:0] imm_sel_out;
    always @(*) begin
        case (imm_sel)
            `IMM_I : imm_sel_out = imm_i;
            `IMM_S : imm_sel_out = imm_s;
            `IMM_B : imm_sel_out = imm_b;
            `IMM_U : imm_sel_out = imm_u;
            `IMM_J : imm_sel_out = imm_j;
            default: imm_sel_out = imm_i;
        endcase
    end

    wire [31:0] reg_data1, reg_data2;
    wire [31:0] wb_write_data;

    register_file rf (
        .clk           (clk),
        .rst           (reset),
        .read_reg_num1 (rs1),
        .read_reg_num2 (rs2),
        .write_reg_num (mem_wb_rd),
        .write_data    (wb_write_data),
        .reg_write     (mem_wb_reg_write),
        .read_data1    (reg_data1),
        .read_data2    (reg_data2)
    );

    // =================================================================
    // ID / EX PIPELINE REGISTER
    // =================================================================
    reg [31:0] id_ex_pc, id_ex_pc_plus4;
    reg [31:0] id_ex_rs1_val, id_ex_rs2_val, id_ex_imm;
    reg [4:0]  id_ex_rs1, id_ex_rs2, id_ex_rd;
    reg [2:0]  id_ex_funct3;
    reg [3:0]  id_ex_alu_op;
    reg        id_ex_alu_src_a, id_ex_alu_src_b;
    reg        id_ex_reg_write, id_ex_mem_read, id_ex_mem_write, id_ex_mem_to_reg;
    reg        id_ex_is_branch, id_ex_is_jal, id_ex_is_jalr;
    reg        id_ex_uses_rs1, id_ex_uses_rs2;
    reg        id_ex_valid;
    reg        id_ex_pred_taken;
    reg [31:0] id_ex_pred_target;
    reg [7:0]  id_ex_pred_index;

    // A bubble is this register with every control bit cleared: it
    // writes no register, touches no memory and resolves no branch.
    always @(posedge clk or posedge reset) begin
        if (reset || redirect || stall) begin
            id_ex_pc          <= 32'd0;
            id_ex_pc_plus4    <= 32'd0;
            id_ex_rs1_val     <= 32'd0;
            id_ex_rs2_val     <= 32'd0;
            id_ex_imm         <= 32'd0;
            id_ex_rs1         <= 5'd0;
            id_ex_rs2         <= 5'd0;
            id_ex_rd          <= 5'd0;
            id_ex_funct3      <= 3'd0;
            id_ex_alu_op      <= `ALU_ADD;
            id_ex_alu_src_a   <= 1'b0;
            id_ex_alu_src_b   <= 1'b0;
            id_ex_reg_write   <= 1'b0;
            id_ex_mem_read    <= 1'b0;
            id_ex_mem_write   <= 1'b0;
            id_ex_mem_to_reg  <= 1'b0;
            id_ex_is_branch   <= 1'b0;
            id_ex_is_jal      <= 1'b0;
            id_ex_is_jalr     <= 1'b0;
            id_ex_uses_rs1    <= 1'b0;
            id_ex_uses_rs2    <= 1'b0;
            id_ex_valid       <= 1'b0;
            id_ex_pred_taken  <= 1'b0;
            id_ex_pred_target <= 32'd0;
            id_ex_pred_index  <= 8'd0;
        end
        else begin
            id_ex_pc          <= if_id_pc;
            id_ex_pc_plus4    <= if_id_pc_plus4;
            id_ex_rs1_val     <= reg_data1;
            id_ex_rs2_val     <= reg_data2;
            id_ex_imm         <= imm_sel_out;
            id_ex_rs1         <= rs1;
            id_ex_rs2         <= rs2;
            id_ex_rd          <= rd;
            id_ex_funct3      <= funct3;
            id_ex_alu_op      <= alu_op;
            id_ex_alu_src_a   <= alu_src_a;
            id_ex_alu_src_b   <= alu_src_b;
            id_ex_reg_write   <= reg_write  & if_id_valid;
            id_ex_mem_read    <= mem_read   & if_id_valid;
            id_ex_mem_write   <= mem_write  & if_id_valid;
            id_ex_mem_to_reg  <= mem_to_reg;
            id_ex_is_branch   <= is_branch  & if_id_valid;
            id_ex_is_jal      <= is_jal     & if_id_valid;
            id_ex_is_jalr     <= is_jalr    & if_id_valid;
            id_ex_uses_rs1    <= uses_rs1;
            id_ex_uses_rs2    <= uses_rs2;
            id_ex_valid       <= if_id_valid;
            id_ex_pred_taken  <= if_id_pred_taken;
            id_ex_pred_target <= if_id_pred_target;
            id_ex_pred_index  <= if_id_pred_index;
        end
    end

    // =================================================================
    // LOAD-USE HAZARD DETECTION
    //
    // Only fires when the instruction in ID genuinely reads the
    // register the load in EX is going to write. uses_rs1 / uses_rs2
    // matter: for LUI, AUIPC and JAL those instruction bits are
    // immediate data, not register numbers.
    // =================================================================
    assign stall = id_ex_mem_read && (id_ex_rd != 5'd0) &&
                   ((uses_rs1 && (id_ex_rd == rs1)) ||
                    (uses_rs2 && (id_ex_rd == rs2)));

    assign load_use_hazard_debug = stall;

    // =================================================================
    // FORWARDING UNIT
    //
    // Both paths carry the value that will actually be written back,
    // not the raw ALU output.
    // =================================================================
    reg [1:0] forwardA, forwardB;

    always @(*) begin
        if (id_ex_uses_rs1 && ex_mem_reg_write && (ex_mem_rd != 5'd0) &&
            (ex_mem_rd == id_ex_rs1))
            forwardA = 2'b10;
        else if (id_ex_uses_rs1 && mem_wb_reg_write && (mem_wb_rd != 5'd0) &&
                 (mem_wb_rd == id_ex_rs1))
            forwardA = 2'b01;
        else
            forwardA = 2'b00;
    end

    always @(*) begin
        if (id_ex_uses_rs2 && ex_mem_reg_write && (ex_mem_rd != 5'd0) &&
            (ex_mem_rd == id_ex_rs2))
            forwardB = 2'b10;
        else if (id_ex_uses_rs2 && mem_wb_reg_write && (mem_wb_rd != 5'd0) &&
                 (mem_wb_rd == id_ex_rs2))
            forwardB = 2'b01;
        else
            forwardB = 2'b00;
    end

    assign forwardA_debug = forwardA;
    assign forwardB_debug = forwardB;

    // =================================================================
    // EX STAGE
    // =================================================================
    wire [31:0] ex_alu_result, ex_result, branch_target, ex_store_data;
    wire [3:0]  ex_store_strb;
    wire        branch_taken, branch_cond;

    data_path dp (
        .ex_pc          (id_ex_pc),
        .ex_pc_plus4    (id_ex_pc_plus4),
        .ex_rs1_val     (id_ex_rs1_val),
        .ex_rs2_val     (id_ex_rs2_val),
        .ex_imm         (id_ex_imm),
        .ex_funct3      (id_ex_funct3),
        .ex_alu_op      (id_ex_alu_op),
        .ex_alu_src_a   (id_ex_alu_src_a),
        .ex_alu_src_b   (id_ex_alu_src_b),
        .ex_is_branch   (id_ex_is_branch),
        .ex_is_jal      (id_ex_is_jal),
        .ex_is_jalr     (id_ex_is_jalr),
        .ex_mem_write   (id_ex_mem_write),
        .forwardA       (forwardA),
        .forwardB       (forwardB),
        .ex_mem_result  (ex_mem_result),
        .wb_write_data  (wb_write_data),
        .ex_alu_result  (ex_alu_result),
        .ex_result      (ex_result),
        .branch_taken   (branch_taken),
        .branch_target  (branch_target),
        .store_data     (ex_store_data),
        .store_strb     (ex_store_strb),
        .branch_cond    (branch_cond)
    );

    // ---- misprediction check ----
    wire ex_is_ctrl = id_ex_is_branch | id_ex_is_jal | id_ex_is_jalr;

    // Where the fetch unit should have gone.
    wire [31:0] ex_actual_next = branch_taken ? branch_target : id_ex_pc_plus4;

    // Wrong if the direction differs, or the direction was right but the
    // BTB handed back a stale target. The second term also catches a
    // non-control instruction that got a false BTB hit.
    wire mispredict = id_ex_valid &
                      ( (branch_taken != id_ex_pred_taken) ||
                        (branch_taken && (branch_target != id_ex_pred_target)) );

    assign redirect         = mispredict;
    assign redirect_pc      = ex_actual_next;
    assign mispredict_debug = mispredict;

    branch_predictor bpred (
        .clk                  (clk),
        .reset                (reset),
        .pc_fetch             (pc),
        .predicted_pc         (pred_target_if),
        .prediction_taken     (pred_taken_raw),
        .prediction_index     (pred_index_if),
        .update_valid         (ex_is_ctrl & id_ex_valid),
        .update_is_cond       (id_ex_is_branch),
        .update_branch_pc     (id_ex_pc),
        .update_branch_taken  (branch_taken),
        .update_branch_target (branch_target),
        .update_branch_index  (id_ex_pred_index)
    );

    // =================================================================
    // EX / MEM PIPELINE REGISTER
    // =================================================================
    reg [31:0] ex_mem_result;
    reg [31:0] ex_mem_addr;
    reg [31:0] ex_mem_store_data;
    reg [3:0]  ex_mem_store_strb;
    reg [4:0]  ex_mem_rd;
    reg [2:0]  ex_mem_funct3;
    reg        ex_mem_reg_write, ex_mem_mem_read, ex_mem_mem_write, ex_mem_mem_to_reg;
    reg        ex_mem_valid;

    always @(posedge clk or posedge reset) begin
        if (reset) begin
            ex_mem_result     <= 32'd0;
            ex_mem_addr       <= 32'd0;
            ex_mem_store_data <= 32'd0;
            ex_mem_store_strb <= 4'd0;
            ex_mem_rd         <= 5'd0;
            ex_mem_funct3     <= 3'd0;
            ex_mem_reg_write  <= 1'b0;
            ex_mem_mem_read   <= 1'b0;
            ex_mem_mem_write  <= 1'b0;
            ex_mem_mem_to_reg <= 1'b0;
            ex_mem_valid      <= 1'b0;
        end else begin
            // No flush here: the branch resolves in EX, so by the time
            // the redirect fires this instruction is already correct.
            ex_mem_result     <= ex_result;
            ex_mem_addr       <= ex_alu_result;
            ex_mem_store_data <= ex_store_data;
            ex_mem_store_strb <= ex_store_strb;
            ex_mem_rd         <= id_ex_rd;
            ex_mem_funct3     <= id_ex_funct3;
            ex_mem_reg_write  <= id_ex_reg_write;
            ex_mem_mem_read   <= id_ex_mem_read;
            ex_mem_mem_write  <= id_ex_mem_write;
            ex_mem_mem_to_reg <= id_ex_mem_to_reg;
            ex_mem_valid      <= id_ex_valid;
        end
    end

    assign mem_address      = ex_mem_addr;
    assign mem_write_data   = ex_mem_store_data;
    assign mem_write_strb   = ex_mem_store_strb;
    assign mem_write_enable = ex_mem_mem_write;
    assign mem_read_enable  = ex_mem_mem_read;

    // =================================================================
    // MEM STAGE : sub-word extraction
    // =================================================================
    function [31:0] load_extend;
        input [31:0] word;
        input [1:0]  addr_lo;
        input [2:0]  f3;
        reg   [7:0]  b;
        reg   [15:0] h;
        begin
            b = word[8*addr_lo +: 8];
            h = addr_lo[1] ? word[31:16] : word[15:0];
            case (f3)
                3'b000 : load_extend = {{24{b[7]}},  b};   // LB
                3'b001 : load_extend = {{16{h[15]}}, h};   // LH
                3'b100 : load_extend = {24'b0,       b};   // LBU
                3'b101 : load_extend = {16'b0,       h};   // LHU
                default: load_extend = word;               // LW
            endcase
        end
    endfunction

    wire [31:0] mem_load_value =
        load_extend(mem_read_data_in, ex_mem_addr[1:0], ex_mem_funct3);

    // =================================================================
    // MEM / WB PIPELINE REGISTER
    // =================================================================
    reg [31:0] mem_wb_result;
    reg [31:0] mem_wb_mem_data;
    reg [4:0]  mem_wb_rd;
    reg        mem_wb_reg_write, mem_wb_mem_to_reg;
    reg        mem_wb_valid;

    always @(posedge clk or posedge reset) begin
        if (reset) begin
            mem_wb_result     <= 32'd0;
            mem_wb_mem_data   <= 32'd0;
            mem_wb_rd         <= 5'd0;
            mem_wb_reg_write  <= 1'b0;
            mem_wb_mem_to_reg <= 1'b0;
            mem_wb_valid      <= 1'b0;
        end else begin
            mem_wb_result     <= ex_mem_result;
            mem_wb_mem_data   <= mem_load_value;
            mem_wb_rd         <= ex_mem_rd;
            mem_wb_reg_write  <= ex_mem_reg_write;
            mem_wb_mem_to_reg <= ex_mem_mem_to_reg;
            mem_wb_valid      <= ex_mem_valid;
        end
    end

    // =================================================================
    // WB STAGE
    // =================================================================
    assign wb_write_data = mem_wb_mem_to_reg ? mem_wb_mem_data : mem_wb_result;

    assign write_back_data = wb_write_data;
    assign write_back_rd   = mem_wb_rd;
    assign write_back_en   = mem_wb_reg_write;

    // =================================================================
    // PERFORMANCE COUNTERS
    // =================================================================
    always @(posedge clk or posedge reset) begin
        if (reset) begin
            perf_cycles   <= 32'd0;
            perf_instret  <= 32'd0;
            perf_branches <= 32'd0;
            perf_mispred  <= 32'd0;
        end else begin
            perf_cycles <= perf_cycles + 32'd1;
            if (mem_wb_valid)                 perf_instret  <= perf_instret  + 32'd1;
            if (ex_is_ctrl & id_ex_valid)     perf_branches <= perf_branches + 32'd1;
            if (mispredict)                   perf_mispred  <= perf_mispred  + 32'd1;
        end
    end

endmodule
