`timescale 1ns / 1ps

// =====================================================================
// Instruction ROM, word addressed, combinational read.
//
// Loaded from a hex file by $readmemh in an initial block, which infers
// a real ROM. The previous version wrote 1024 individual bytes inside a
// synchronous reset, which costs ~8192 flip-flops and is not a ROM at
// all. Unmapped addresses read as NOP (addi x0, x0, 0).
// =====================================================================
module instruction_memory #(
    parameter         MEM_WORDS = 256,
    parameter         INIT_FILE = ""
)(
    input  wire [31:0] addr,
    output wire [31:0] instruction_code
);

    localparam [31:0] NOP = 32'h00000013;

    reg [31:0] rom [0:MEM_WORDS-1];
    integer i;

    initial begin
        for (i = 0; i < MEM_WORDS; i = i + 1)
            rom[i] = NOP;
        if (INIT_FILE != "")
            $readmemh(INIT_FILE, rom);
    end

    wire [29:0] word_index = addr[31:2];

    assign instruction_code = (word_index < MEM_WORDS) ? rom[word_index] : NOP;

endmodule
