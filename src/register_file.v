`timescale 1ns / 1ps

// =====================================================================
// 32 x 32 register file, combinational read, clocked write.
//
// WRITE-FIRST (internal bypass): if the write port is writing the same
// register a read port is reading in this cycle, the read returns the
// NEW value. Without this, an instruction in ID reading a register that
// an instruction in WB is writing in the same cycle would latch the old
// value, and no forwarding path can rescue it - the classic
// "distance 3" data hazard.
// =====================================================================
module register_file(
    input         clk,
    input         rst,
    input  [4:0]  read_reg_num1,
    input  [4:0]  read_reg_num2,
    input  [4:0]  write_reg_num,
    input  [31:0] write_data,
    input         reg_write,
    output [31:0] read_data1,
    output [31:0] read_data2
);

    reg [31:0] registers [31:0];
    integer i;

    wire write_en = reg_write && (write_reg_num != 5'd0);

    assign read_data1 = (read_reg_num1 == 5'd0)                         ? 32'd0      :
                        (write_en && (write_reg_num == read_reg_num1))  ? write_data :
                                                                          registers[read_reg_num1];

    assign read_data2 = (read_reg_num2 == 5'd0)                         ? 32'd0      :
                        (write_en && (write_reg_num == read_reg_num2))  ? write_data :
                                                                          registers[read_reg_num2];

    always @(posedge clk) begin
        if (rst) begin
            for (i = 0; i < 32; i = i + 1)
                registers[i] <= 32'd0;
        end else if (write_en) begin
            registers[write_reg_num] <= write_data;
        end
    end

endmodule
