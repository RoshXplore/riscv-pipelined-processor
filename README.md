# 5-stage pipelined RISC-V processor

An RV32I core in Verilog. Five stages, full operand forwarding, a load-use
interlock, and a gshare branch predictor with a branch target buffer. Written
from scratch; no vendor IP and no generated RTL.

```bash
./tools/run_tests.sh
```

That assembles the test programs, builds the core with Icarus Verilog, and runs
23 self-checking tests plus a benchmark, each with the predictor enabled and
disabled. It takes a few seconds and either prints `ALL REGRESSIONS PASSED` or
names the sub-test that failed.

| | |
|---|---|
| **ISA** | RV32I base integer, less FENCE / ECALL / EBREAK / CSR |
| **Pipeline** | IF, ID, EX, MEM, WB with four register banks |
| **Data hazards** | forwarded from EX/MEM and MEM/WB, plus a write-first register file |
| **Load-use** | 1-cycle interlock |
| **Control hazards** | gshare + 256-entry BTB, 2-cycle misprediction penalty |
| **Verification** | 23 directed sub-tests, mutation-tested 8/8 |
| **Measured** | CPI 1.05 at 92.4 % prediction accuracy on the loop benchmark |

---

## Pipeline

![Pipeline organisation](docs/fig/pipeline_stages.svg)

Four banks of flip-flops sit between the five stages. Each one latches whatever
the next stage needs and holds it steady for a cycle, which is what lets five
instructions be in flight without smearing into each other.

Three signals run backwards against the flow, and they are where all the
difficulty is:

- **forwarding** sends a result to an instruction that needs it before it has
  been written back
- **stall** freezes the front of the pipeline for a cycle when a value does not
  exist yet
- **redirect** reloads the PC and discards what was fetched behind a branch that
  went the other way

A fourth path does not appear in the diagram: the register file returns the
value being written when a read and a write hit the same register in one cycle.
That covers dependencies three instructions apart without any forwarding logic.

---

## Datapath

![Datapath](docs/fig/datapath.svg)

Four decisions in here are load-bearing.

**The ALU takes two operands and an opcode, nothing else.** It has no immediate
port and no knowledge of instruction formats. Register-versus-immediate is a
multiplexer in front of it (`src/data_path.v`), and *which* immediate was
settled back in ID. Carrying all five formats into EX is how stores end up
addressed with the I-format field.

**Branches resolve in a dedicated comparator**, not by subtracting in the ALU
and reading flags. It costs a comparator and buys `BLTU` and `BGEU` that are
actually unsigned.

**Every signal EX uses comes out of `ID/EX`.** Reading a control bit live from
ID while reading operands from EX gives you two different instructions' worth of
state in the same cycle, and the result looks plausible often enough to survive
casual testing.

**Both forwarding paths carry the writeback value rather than the raw ALU
result.** For most instructions those are the same value. For `JAL` and `JALR`
they are not: the register file receives `pc+4` while the ALU produced the jump
target.

---

## Hazards

The waveforms below are rendered from the testbench's per-cycle trace by
`tools/make_figures.py`, running the programs in `tests/demo/`. Nothing in them
is drawn by hand.

### Forwarding

Four dependent instructions back to back. None of them stall.

![Operand forwarding](docs/fig/wave_forwarding.svg)

An instruction fetched in cycle N reaches EX in cycle N+2, so the `forwardA` and
`forwardB` rows lag the `pc` row by two cycles. Cycle 4 shows both distances at
once: `add x3,x1,x2` takes `x2` from EX/MEM and `x1` from MEM/WB.

Cycle 5 is the one to look at. `sub x4,x3,x1` needs `x1` and `forwardB` reads
`--`, yet the result is correct. `x1` was written in cycle 4, the same cycle
this instruction read it in ID, and the write-first register file returned the
incoming value.

### Load-use

A load's data arrives at the end of MEM. An instruction directly behind it wants
that value in EX, one cycle earlier. No amount of wiring fixes that, so the
pipeline loses a cycle.

![Load-use interlock](docs/fig/wave_load_use.svg)

The `pc` row holds at `0x0014` across cycles 5 and 6. That is the fetch frozen,
not an instruction running twice. A bubble goes into `ID/EX` at the same time,
and by cycle 7 the value has reached MEM/WB where normal forwarding picks it up.

The interlock fires only when the instruction in ID actually reads the register,
which the decoder reports as `uses_rs1` and `uses_rs2`. In `LUI`, `AUIPC` and
`JAL` the bits where `rs1` normally sits belong to an immediate, and a detector
that slices them out unconditionally invents stalls.

### Control

Branches resolve in EX, by which point two more instructions have been fetched.
A wrong guess costs those two cycles. The question is how often you can avoid
guessing wrong.

---

## Branch prediction

![Branch predictor](docs/fig/predictor.svg)

Two questions get answered in IF, in parallel, before anyone knows the fetched
word is even a branch.

**Will it be taken?** 256 two-bit saturating counters indexed by
`pc[9:2] XOR gbhr`. The XOR is what makes this gshare rather than a per-branch
table: one branch gets a different counter depending on what the last eight
branches did, so behaviour that correlates with recent history gets its own
entry per pattern.

**Where does it go?** A 256-entry BTB holding the address it jumped to last
time. No tag is needed while the instruction ROM is 256 words, since `pc[9:2]`
is unique across the whole program. Past 1 KB a tag becomes mandatory. There
are notes on the buffer in [docs/branch-target-buffer.md](docs/branch-target-buffer.md):
indexing, the read and write paths, why the two write indices differ, and the
failure modes.

`JAL` and `JALR` are flagged in `btb_uncond` and predicted taken on any BTB hit.
They never train a counter, which keeps entries that are always taken out of the
shared history table.

One detail that is easy to get wrong: the index computed at predict time rides
the pipeline down to EX and comes back on `update_branch_index`. Recomputing it
at update time would use a `gbhr` that has shifted since, and train the wrong
counter every time.

Mispredictions are detected on both direction and target. The target check is
what catches a stale BTB entry for an indirect jump, such as the same `jalr`
reached from two call sites.

### Warm-up

![The predictor locking on](docs/fig/wave_branch.svg)

A 12-iteration loop, which shows gshare's one real cost. The first nine
iterations all mispredict: `gbhr` shifts in a `1` on each taken branch, so the
index keeps moving and lands on an untrained counter every time. Each iteration
costs 4 cycles, two for the loop body and two refetching.

Then `gbhr` saturates at `0xFF`, the index stops moving, and the same trained
counter is consulted from cycle 39 onwards. The PC settles into a clean
`0x0004`/`0x0008` alternation at 2 cycles per iteration. The final miss at cycle
44 is the loop exit, which a predictor of this kind cannot avoid.

Splitting that run by structure shows where the time actually goes:

![What the BTB learns](docs/fig/btb_learning.svg)

The BTB is cold exactly once. It records the target on the first resolution and
is right for every execution afterwards. The nine misses that follow all have a
valid entry pointing at the correct address; they are the direction predictor
alone. Answering *where* takes one execution, answering *whether* takes nine.

A short loop therefore scores badly, 16.7 % here. Repeating patterns are where
it pays:

![Predictor on versus off](docs/fig/perf.svg)

Same program, same result, run both ways. Disabling the predictor falls back to
always-not-taken.

---

## Verification

`tests/test_all.s` is a program that checks itself. It runs 23 directed
sub-tests and reports through a magic memory word: `1` for a clean pass,
`2 + N` to name the sub-test that failed. The testbench halts on that write, so
a failure comes back as a number rather than a waveform to squint at.

Coverage includes forwarding at distances 1, 2 and 3; the load-use interlock;
every branch condition signed and unsigned; sub-word loads and stores; shift
semantics including `SRAI` and shift amounts above 15; `LUI`; `AUIPC`; `JAL` and
`JALR` linking; and `x0` staying zero.

A suite that passes against broken hardware is worse than no suite, so this one
was mutation tested: eight known defects were re-introduced one at a time to
check that something caught each. The first run caught seven. The miss was
dropping the misprediction *target* check, because nothing in the suite reached
one `JALR` twice with two different destinations, so a stale BTB target was
never contradicted. Sub-test 23 now does that, and the score is 8 of 8.

```bash
./tools/run_tests.sh          # full regression
./tools/run_tests.sh --vcd    # also dump riscv_pipeline.vcd

# writing a new test
python3 tools/asm.py tests/my_test.s tests/program.hex --pad=256
iverilog -g2005 -Isrc -o build/sim.vvp src/*.v tb/tb_top_riscv.v
vvp build/sim.vvp
```

`tools/asm.py` is a small RV32I assembler written for this repo, with labels,
pseudo-instructions and `.word`, so tests are readable assembly rather than hex
literals. Its encodings are checked against known-good values.

---

## Layout

```
src/
  riscv_defs.vh         shared ALU / immediate / opcode encodings
  top_riscv.v           PC, pipeline registers, hazard and forwarding, writeback
  data_path.v           EX stage: forwarding muxes, ALU feed, branch resolve
  alu.v                 two operands and an opcode
  control_unit.v        combinational decoder
  register_file.v       32 x 32, write-first internal bypass
  instruction_memory.v  ROM loaded by $readmemh
  branch_predictor.v    gshare direction predictor + BTB

tb/
  tb_top_riscv.v        self-checking testbench with a per-cycle trace mode
  tb_btb_probe.v        reports predictor state per resolved branch

tests/
  test_all.s            23 directed sub-tests
  bench_loop.s          nested-loop branch-prediction benchmark
  demo/                 short programs behind the waveform figures

tools/
  asm.py                minimal RV32I assembler
  run_tests.sh          build and run the regression
  make_figures.py       re-render the measured waveforms from a live run
  make_diagrams.py      re-render the drawn diagrams

docs/
  design.md             design notes
  branch-target-buffer.md   the BTB in detail
  fig/                  every figure on this page
```

Both figure generators are idempotent:

```bash
python3 tools/make_figures.py && python3 tools/make_diagrams.py
```

---

## Limitations

- No `FENCE`, `ECALL`, `EBREAK` or CSR instructions.
- No caches. Instruction ROM and data memory are flat and single-cycle.
- No misaligned-access trap; a misaligned load or store hits the containing word
  instead of faulting.
- No return address stack, so `ret` comes from the BTB and mispredicts when a
  function is called from more than one site.
- `illegal` is reported on the debug port but does not trap.
- Reset style is mixed deliberately: pipeline registers reset asynchronously,
  the register file synchronously. Thirty-two asynchronously reset words is real
  area for very little benefit.

## Next

- A return address stack for `jalr ra`, the largest remaining predictor win
- Instruction and data caches
- CSRs and a trap mechanism
- RV32M multiply and divide

---

Built with [Icarus Verilog](https://steveicarus.github.io/iverilog/) and Python.
