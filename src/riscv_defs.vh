// =====================================================================
// Shared encodings for the pipelined RV32I core.
// Included by alu.v, control_unit.v and data_path.v so the ALU opcode
// and immediate-select numbering can never drift apart between them.
// =====================================================================
`ifndef RISCV_DEFS_VH
`define RISCV_DEFS_VH

// ---- ALU operations -------------------------------------------------
// These name operations, not instructions. ADDI and ADD both use
// ALU_ADD; what differs is where src2 comes from, which is the
// alu_src_b control bit, not the ALU opcode.
`define ALU_ADD   4'd0
`define ALU_SUB   4'd1
`define ALU_SLL   4'd2
`define ALU_SLT   4'd3
`define ALU_SLTU  4'd4
`define ALU_XOR   4'd5
`define ALU_SRL   4'd6
`define ALU_SRA   4'd7
`define ALU_OR    4'd8
`define ALU_AND   4'd9
`define ALU_PASS2 4'd10   // result = src2, used by LUI

// ---- Immediate format select ---------------------------------------
`define IMM_I 3'd0
`define IMM_S 3'd1
`define IMM_B 3'd2
`define IMM_U 3'd3
`define IMM_J 3'd4

// ---- Memory access width (from funct3[1:0]) -------------------------
`define MEM_B 2'b00
`define MEM_H 2'b01
`define MEM_W 2'b10

// ---- Opcodes --------------------------------------------------------
`define OP_RTYPE  7'b0110011
`define OP_ITYPE  7'b0010011
`define OP_LOAD   7'b0000011
`define OP_STORE  7'b0100011
`define OP_BRANCH 7'b1100011
`define OP_LUI    7'b0110111
`define OP_AUIPC  7'b0010111
`define OP_JAL    7'b1101111
`define OP_JALR   7'b1100111

`endif
