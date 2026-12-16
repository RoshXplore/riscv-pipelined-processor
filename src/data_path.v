`timescale 1ns / 1ps
`include "riscv_defs.vh"

// =====================================================================
// EX stage.
//
// Everything here belongs to the one instruction sitting in ID/EX.
// No signal in this module comes from the ID stage - that mismatch was
// the root of the old branch and jump bugs.
//
// Two results leave this stage:
//   ex_alu_result - the raw ALU output, used as the memory address
//   ex_result     - the value that will actually be written back
//
// ex_result is what the forwarding network must carry, because for
// JAL and JALR the register file receives pc+4, not the ALU output.
// Forwarding the raw ALU result would hand a consumer a number that is
// never written anywhere.
// =====================================================================
module data_path(
    // ---- from ID/EX ----
    input  [31:0] ex_pc,
    input  [31:0] ex_pc_plus4,
    input  [31:0] ex_rs1_val,
    input  [31:0] ex_rs2_val,
    input  [31:0] ex_imm,
    input  [2:0]  ex_funct3,
    input  [3:0]  ex_alu_op,
    input         ex_alu_src_a,
    input         ex_alu_src_b,
    input         ex_is_branch,
    input         ex_is_jal,
    input         ex_is_jalr,
    input         ex_mem_write,

    // ---- forwarding ----
    input  [1:0]  forwardA,
    input  [1:0]  forwardB,
    input  [31:0] ex_mem_result,
    input  [31:0] wb_write_data,

    // ---- to EX/MEM and to the fetch redirect ----
    output [31:0] ex_alu_result,
    output [31:0] ex_result,
    output        branch_taken,
    output [31:0] branch_target,
    output [31:0] store_data,
    output [3:0]  store_strb,
    output        branch_cond
);

    // -----------------------------------------------------------------
    // Operand forwarding
    //   00 = register file value latched in ID/EX
    //   10 = result of the instruction in EX/MEM
    //   01 = result of the instruction in MEM/WB
    // -----------------------------------------------------------------
    reg [31:0] fwd_rs1, fwd_rs2;

    always @(*) begin
        case (forwardA)
            2'b10  : fwd_rs1 = ex_mem_result;
            2'b01  : fwd_rs1 = wb_write_data;
            default: fwd_rs1 = ex_rs1_val;
        endcase
    end

    always @(*) begin
        case (forwardB)
            2'b10  : fwd_rs2 = ex_mem_result;
            2'b01  : fwd_rs2 = wb_write_data;
            default: fwd_rs2 = ex_rs2_val;
        endcase
    end

    // -----------------------------------------------------------------
    // ALU operand selection
    // -----------------------------------------------------------------
    wire [31:0] alu_a = ex_alu_src_a ? ex_pc  : fwd_rs1;   // pc for AUIPC
    wire [31:0] alu_b = ex_alu_src_b ? ex_imm : fwd_rs2;

    alu alu_unit (
        .src1    (alu_a),
        .src2    (alu_b),
        .alu_op  (ex_alu_op),
        .result  (ex_alu_result)
    );

    // -----------------------------------------------------------------
    // Branch comparator
    //
    // A dedicated comparator, not the ALU. It sees the forwarded
    // register values, so a branch on a just-computed value works
    // without a stall.
    // -----------------------------------------------------------------
    reg cond;

    always @(*) begin
        case (ex_funct3)
            3'b000 : cond = (fwd_rs1 == fwd_rs2);                     // BEQ
            3'b001 : cond = (fwd_rs1 != fwd_rs2);                     // BNE
            3'b100 : cond = ($signed(fwd_rs1) <  $signed(fwd_rs2));   // BLT
            3'b101 : cond = ($signed(fwd_rs1) >= $signed(fwd_rs2));   // BGE
            3'b110 : cond = (fwd_rs1 <  fwd_rs2);                     // BLTU
            3'b111 : cond = (fwd_rs1 >= fwd_rs2);                     // BGEU
            default: cond = 1'b0;
        endcase
    end

    assign branch_cond  = cond;
    assign branch_taken = (ex_is_branch & cond) | ex_is_jal | ex_is_jalr;

    // JALR computes its target from rs1; everything else from the PC.
    // Bit 0 of a JALR target is cleared, as the ISA requires.
    assign branch_target = ex_is_jalr ? ((fwd_rs1 + ex_imm) & 32'hFFFFFFFE)
                                      : (ex_pc + ex_imm);

    // -----------------------------------------------------------------
    // Writeback value for this instruction
    // -----------------------------------------------------------------
    assign ex_result = (ex_is_jal | ex_is_jalr) ? ex_pc_plus4 : ex_alu_result;

    // -----------------------------------------------------------------
    // Store alignment
    //
    // The data memory is 32 bits wide, so a byte or halfword store has
    // to be shifted into the right lane and masked with byte enables.
    // -----------------------------------------------------------------
    reg [31:0] sdata;
    reg [3:0]  sstrb;

    always @(*) begin
        case (ex_funct3[1:0])
            `MEM_B: begin
                sdata = fwd_rs2 << (8 * ex_alu_result[1:0]);
                sstrb = 4'b0001 << ex_alu_result[1:0];
            end
            `MEM_H: begin
                sdata = ex_alu_result[1] ? (fwd_rs2 << 16) : fwd_rs2;
                sstrb = ex_alu_result[1] ? 4'b1100 : 4'b0011;
            end
            default: begin
                sdata = fwd_rs2;
                sstrb = 4'b1111;
            end
        endcase
    end

    assign store_data = sdata;
    assign store_strb = ex_mem_write ? sstrb : 4'b0000;

endmodule
