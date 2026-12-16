`timescale 1ns / 1ps
`include "riscv_defs.vh"

// =====================================================================
// Instruction decoder - pure combinational.
//
// Emits an operation for the ALU, where each operand comes from, which
// immediate format to assemble, and the control bits that ride the
// pipeline registers down to MEM and WB.
//
// uses_rs1 / uses_rs2 say whether the instruction really reads those
// register fields. LUI, AUIPC and JAL carry immediate bits in the same
// positions, so a hazard unit that compares them blindly invents
// dependencies that do not exist.
// =====================================================================
module control_unit(
    input  [6:0]     opcode,
    input  [2:0]     funct3,
    input  [6:0]     funct7,

    output reg [3:0] alu_op,
    output reg       alu_src_a,     // 0 = rs1, 1 = pc
    output reg       alu_src_b,     // 0 = rs2, 1 = immediate
    output reg [2:0] imm_sel,

    output reg       reg_write,
    output reg       mem_read,
    output reg       mem_write,
    output reg       mem_to_reg,

    output reg       is_branch,
    output reg       is_jal,
    output reg       is_jalr,

    output reg       uses_rs1,
    output reg       uses_rs2,

    output reg       illegal
);

always @(*) begin
    // Safe defaults: an unrecognised instruction becomes a NOP that
    // writes nothing and touches no memory.
    alu_op     = `ALU_ADD;
    alu_src_a  = 1'b0;
    alu_src_b  = 1'b0;
    imm_sel    = `IMM_I;
    reg_write  = 1'b0;
    mem_read   = 1'b0;
    mem_write  = 1'b0;
    mem_to_reg = 1'b0;
    is_branch  = 1'b0;
    is_jal     = 1'b0;
    is_jalr    = 1'b0;
    uses_rs1   = 1'b0;
    uses_rs2   = 1'b0;
    illegal    = 1'b0;

    case (opcode)

    // ---------------- register-register ----------------
    `OP_RTYPE: begin
        reg_write = 1'b1;
        uses_rs1  = 1'b1;
        uses_rs2  = 1'b1;
        alu_src_b = 1'b0;
        case (funct3)
            3'b000: alu_op = funct7[5] ? `ALU_SUB : `ALU_ADD;
            3'b001: alu_op = `ALU_SLL;
            3'b010: alu_op = `ALU_SLT;
            3'b011: alu_op = `ALU_SLTU;
            3'b100: alu_op = `ALU_XOR;
            3'b101: alu_op = funct7[5] ? `ALU_SRA : `ALU_SRL;
            3'b110: alu_op = `ALU_OR;
            3'b111: alu_op = `ALU_AND;
        endcase
    end

    // ---------------- register-immediate ----------------
    `OP_ITYPE: begin
        reg_write = 1'b1;
        uses_rs1  = 1'b1;
        alu_src_b = 1'b1;
        imm_sel   = `IMM_I;
        case (funct3)
            3'b000: alu_op = `ALU_ADD;                            // ADDI
            3'b001: alu_op = `ALU_SLL;                            // SLLI
            3'b010: alu_op = `ALU_SLT;                            // SLTI
            3'b011: alu_op = `ALU_SLTU;                           // SLTIU
            3'b100: alu_op = `ALU_XOR;                            // XORI
            3'b101: alu_op = funct7[5] ? `ALU_SRA : `ALU_SRL;     // SRAI / SRLI
            3'b110: alu_op = `ALU_OR;                             // ORI
            3'b111: alu_op = `ALU_AND;                            // ANDI
        endcase
    end

    // ---------------- loads ----------------
    `OP_LOAD: begin
        reg_write  = 1'b1;
        mem_read   = 1'b1;
        mem_to_reg = 1'b1;
        uses_rs1   = 1'b1;
        alu_src_b  = 1'b1;
        imm_sel    = `IMM_I;
        alu_op     = `ALU_ADD;
        // funct3 110 and 111 are not loads
        illegal    = (funct3 == 3'b011) || (funct3 == 3'b110) || (funct3 == 3'b111);
    end

    // ---------------- stores ----------------
    `OP_STORE: begin
        mem_write = 1'b1;
        uses_rs1  = 1'b1;
        uses_rs2  = 1'b1;
        alu_src_b = 1'b1;
        imm_sel   = `IMM_S;          // S-type, NOT I-type
        alu_op    = `ALU_ADD;
        illegal   = (funct3 > 3'b010);
    end

    // ---------------- conditional branches ----------------
    `OP_BRANCH: begin
        is_branch = 1'b1;
        uses_rs1  = 1'b1;
        uses_rs2  = 1'b1;
        imm_sel   = `IMM_B;
        illegal   = (funct3 == 3'b010) || (funct3 == 3'b011);
    end

    // ---------------- LUI ----------------
    `OP_LUI: begin
        reg_write = 1'b1;
        alu_src_b = 1'b1;
        imm_sel   = `IMM_U;
        alu_op    = `ALU_PASS2;      // result = imm_u, straight through
    end

    // ---------------- AUIPC ----------------
    `OP_AUIPC: begin
        reg_write = 1'b1;
        alu_src_a = 1'b1;            // pc
        alu_src_b = 1'b1;            // imm_u
        imm_sel   = `IMM_U;
        alu_op    = `ALU_ADD;
    end

    // ---------------- JAL ----------------
    `OP_JAL: begin
        reg_write = 1'b1;
        is_jal    = 1'b1;
        imm_sel   = `IMM_J;
    end

    // ---------------- JALR ----------------
    `OP_JALR: begin
        reg_write = 1'b1;
        is_jalr   = 1'b1;
        uses_rs1  = 1'b1;
        imm_sel   = `IMM_I;
        illegal   = (funct3 != 3'b000);
    end

    default: begin
        illegal = 1'b1;
    end

    endcase
end

endmodule
