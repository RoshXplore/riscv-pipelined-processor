`timescale 1ns / 1ps
`include "riscv_defs.vh"

// =====================================================================
// ALU - pure operation unit.
//
// It takes two operands and an operation code. It has no idea whether
// src2 came from a register or from an immediate; that choice is made
// by the mux in data_path.v. Keeping the ALU ignorant of instruction
// types is what removes the whole class of "wrong immediate reached
// the adder" bugs.
// =====================================================================
module alu(
    input      [31:0] src1,
    input      [31:0] src2,
    input      [3:0]  alu_op,
    output reg [31:0] result
);

always @(*) begin
    case (alu_op)
        `ALU_ADD  : result = src1 + src2;
        `ALU_SUB  : result = src1 - src2;
        `ALU_SLL  : result = src1 << src2[4:0];
        `ALU_SLT  : result = ($signed(src1) <  $signed(src2)) ? 32'd1 : 32'd0;
        `ALU_SLTU : result = (src1 < src2)                    ? 32'd1 : 32'd0;
        `ALU_XOR  : result = src1 ^ src2;
        `ALU_SRL  : result = src1 >> src2[4:0];
        `ALU_SRA  : result = $signed(src1) >>> src2[4:0];
        `ALU_OR   : result = src1 | src2;
        `ALU_AND  : result = src1 & src2;
        `ALU_PASS2: result = src2;
        default   : result = 32'd0;
    endcase
end

endmodule
