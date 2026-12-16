# Design notes

## Pipeline

Five stages, four pipeline register banks.

```
IF ──IF/ID── ID ──ID/EX── EX ──EX/MEM── MEM ──MEM/WB── WB
```

The PC is incremented in IF. The EX stage contributes only a redirect
target plus a taken flag, selected by a mux in IF. No pipeline register
sits inside the PC feedback loop — one there divides the fetch rate by
the number of registers in the loop.

Every signal used in EX comes from `ID/EX`. Mixing a control bit read
from ID with data read from EX makes the two belong to different
instructions.

## ALU and immediates

The ALU takes `src1`, `src2` and an operation code, and nothing else.
It has no immediate port and no knowledge of instruction types; the
choice between a register value and an immediate is a mux in
`data_path.v`.

ID selects one immediate from the five formats and `ID/EX` carries that
one. Carrying all five downstream is what allows the wrong one to be
added.

## Writeback value

`ex_result` is the value that will reach the register file:

```
ex_result = (is_jal | is_jalr) ? pc_plus4 : alu_result
```

Both forwarding paths carry this, not `alu_result`. LUI and AUIPC need
no special case because the ALU already produces their final value —
LUI through `ALU_PASS2`, AUIPC by adding the PC to `imm_u`.

Only loads still need a writeback mux, and the load-use interlock keeps
a load from ever being forwarded from EX/MEM.

## Memory

The data memory interface carries a 4-bit write strobe. `data_path.v`
shifts store data into the correct byte lane and generates the strobe;
the MEM stage extracts and sign- or zero-extends on the way back.

## Branch prediction

Resolution is in EX, so a misprediction costs 2 cycles. The predictor
is checked on both direction and target; the target comparison is what
catches an indirect jump whose BTB entry is stale.

Prediction state that must survive the trip from IF to EX: the
predicted direction, the predicted target, and the gshare index. All
three ride the pipeline registers.

## Figures

Everything in the README is generated, and both generators are idempotent:

```bash
python3 tools/make_figures.py    # waveforms, from a live Icarus run
python3 tools/make_diagrams.py   # the explanatory drawings
```

`tools/make_figures.py` assembles the programs in `tests/demo/`, runs each one
with the testbench's `TRACE=1` per-cycle output, and renders the chosen window
with `tools/wavedraw.py`. No value in those figures is typed by hand, so a
figure that disagrees with the RTL cannot survive a regeneration.

`tools/make_diagrams.py` draws the datapath, the predictor, the cycle grid and
the performance chart with the primitives in `tools/svgkit.py`. Those are
drawings rather than captures, so they are the ones to check by eye after a
structural change.
