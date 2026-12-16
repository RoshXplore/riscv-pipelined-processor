`timescale 1ns / 1ps

// =====================================================================
// Gshare branch predictor with a branch target buffer.
//
// Direction : 256 x 2-bit saturating counters, indexed by
//             pc[9:2] XOR gbhr, so the same branch gets different
//             counters under different recent-history patterns.
// Target    : 256-entry BTB indexed by pc[9:2].
//
// The index used at predict time is handed back out on
// prediction_index and must be carried down the pipeline and returned
// on update_branch_index. Recomputing it at update time would use a
// gbhr that has moved on, and would train the wrong counter.
//
// No BTB tag is needed here: the instruction ROM is 256 words, and
// pc[9:2] indexes exactly 256 words, so the index is unique within the
// program. Grow the ROM past 1 KB and a tag becomes mandatory.
//
// update_is_cond distinguishes conditional branches from JAL/JALR.
// Unconditional jumps are recorded in btb_uncond and predicted taken on
// any hit, so they never need to train a counter - which keeps the
// shared pattern history table free of entries that are always taken.
// =====================================================================
module branch_predictor(
    input             clk,
    input             reset,

    // ---- predict side (IF stage) ----
    input      [31:0] pc_fetch,
    output reg [31:0] predicted_pc,
    output reg        prediction_taken,
    output     [7:0]  prediction_index,

    // ---- update side (EX stage, when a control instruction resolves) ----
    input             update_valid,
    input             update_is_cond,
    input      [31:0] update_branch_pc,
    input             update_branch_taken,
    input      [31:0] update_branch_target,
    input      [7:0]  update_branch_index
);

// --------------------------------------------------
// Global Branch History Register
// --------------------------------------------------
reg [7:0] gbhr;

// --------------------------------------------------
// Branch Target Buffer
// --------------------------------------------------
reg [31:0]  btb [0:255];
reg [255:0] btb_valid;
reg [255:0] btb_uncond;

// --------------------------------------------------
// Pattern History Table
// --------------------------------------------------
reg [1:0] saturating_counters [0:255];

// --------------------------------------------------
// Internal Signals
// --------------------------------------------------
wire [7:0] direction_prediction_index;
wire       direction_prediction_taken;
wire       hit;
wire       uncond_hit;

wire [7:0] update_btb_index = update_branch_pc[9:2];

integer i;

// --------------------------------------------------
// Reset + Predictor Update
//
// One always block drives every piece of state here. Splitting the
// reset and the update across two blocks would put two drivers on
// btb_valid, which no synthesiser will accept.
// --------------------------------------------------
always @(posedge clk or posedge reset) begin

    if (reset) begin

        gbhr       <= 8'b0;
        btb_valid  <= 256'b0;
        btb_uncond <= 256'b0;

        for (i = 0; i < 256; i = i + 1)
            saturating_counters[i] <= 2'b01;   // weakly not-taken

    end
    else if (update_valid) begin

        // ------------------------------------------
        // Global history: shift in the real outcome
        // ------------------------------------------
        gbhr <= {gbhr[6:0], update_branch_taken};

        // ------------------------------------------
        // BTB: remember where this branch goes
        // ------------------------------------------
        btb[update_btb_index]        <= update_branch_target;
        btb_valid[update_btb_index]  <= 1'b1;
        btb_uncond[update_btb_index] <= ~update_is_cond;

        // ------------------------------------------
        // Saturating counter, conditional branches only
        // ------------------------------------------
        if (update_is_cond) begin
            if (update_branch_taken) begin
                if (saturating_counters[update_branch_index] != 2'b11)
                    saturating_counters[update_branch_index]
                        <= saturating_counters[update_branch_index] + 1'b1;
            end
            else begin
                if (saturating_counters[update_branch_index] != 2'b00)
                    saturating_counters[update_branch_index]
                        <= saturating_counters[update_branch_index] - 1'b1;
            end
        end

    end

end

// --------------------------------------------------
// Prediction Logic
// --------------------------------------------------
assign direction_prediction_index = pc_fetch[9:2] ^ gbhr;

assign direction_prediction_taken = saturating_counters[direction_prediction_index][1];

assign hit        = btb_valid[pc_fetch[9:2]];
assign uncond_hit = btb_uncond[pc_fetch[9:2]];

assign prediction_index = direction_prediction_index;

// --------------------------------------------------
// Outputs
// --------------------------------------------------
always @(*) begin

    // An unconditional jump in the BTB is always taken. A conditional
    // branch is taken only if its counter's high bit says so.
    prediction_taken = hit & (uncond_hit | direction_prediction_taken);

    if (prediction_taken)
        predicted_pc = btb[pc_fetch[9:2]];
    else
        predicted_pc = 32'b0;

end

endmodule
