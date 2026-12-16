# A 5-stage pipelined RISC-V processor

This is an RV32I core written from scratch in Verilog — five stages, full
operand forwarding, a load-use interlock, and a gshare branch predictor with a
branch target buffer. No vendor IP, no generated RTL, no borrowed core. Every
block in it is here in `src/`.

I built the first version to learn how a pipeline actually works, which turned
out to mean learning how many ways it can quietly not work. It has since been
rebuilt: the bugs are documented at the bottom of this page rather than hidden,
because the broken version is the more interesting half of the story.

```bash
./tools/run_tests.sh
```

That assembles the test programs, builds the core with Icarus Verilog, and runs
the whole regression — 23 self-checking tests and a benchmark, each with the
predictor on and off. It takes a few seconds and prints `ALL REGRESSIONS PASSED`
or tells you exactly which sub-test failed.

| | |
|---|---|
| **ISA** | RV32I base integer, less FENCE / ECALL / EBREAK / CSR |
| **Pipeline** | IF · ID · EX · MEM · WB, four register banks |
| **Data hazards** | forwarded from EX/MEM and MEM/WB, plus a write-first register file |
| **Load-use** | 1-cycle interlock, the minimum possible |
| **Control hazards** | gshare + 256-entry BTB, 2-cycle misprediction penalty |
| **Verification** | 23 directed sub-tests, mutation-tested 8/8 |
| **Measured** | CPI 1.05 and 92.4 % prediction accuracy on the loop benchmark |

---

## If you have not thought about pipelines in a while

A processor has to do five things to run one instruction: fetch it, decode it,
do the arithmetic, touch memory, and write the answer into a register. You could
build hardware that does all five and then starts the next instruction. It would
work, and four fifths of your silicon would be idle at any instant.

The trick is to let five instructions be in flight at once, each in a different
stage — like a laundromat where you start the next load as soon as the first one
moves to the dryer.

![Why five stages beat one](docs/fig/pipeline_grid.svg)

Notice what did **not** improve: any individual instruction still takes five
stages end to end. What improved is how often one *finishes*. That distinction —
latency versus throughput — is the whole reason pipelines exist.

The thing that makes it physically work is a bank of flip-flops between each
pair of stages, called a pipeline register. It latches everything the next stage
will need and holds it steady for a cycle. Without it the stages would smear
into each other and the clock could never go faster than one whole instruction.

![How the core is organised](docs/fig/pipeline_stages.svg)

Three loops run backwards against the flow, and essentially all the difficulty
in a pipelined design lives in them:

- **forwarding** — an instruction needs a value the one ahead of it has computed
  but not yet written back, so hand it over directly
- **stall** — a value genuinely does not exist yet, so freeze everything in front
  and wait exactly one cycle
- **redirect** — the fetch unit guessed the wrong path, so reload the PC and throw
  away what was fetched behind it

---

## The datapath

![Datapath](docs/fig/datapath.svg)

A few choices in here are deliberate, and each one is a bug I had to fix once:

**The ALU takes two operands and an opcode, nothing else.** It has no immediate
port and no idea that instruction formats exist. Choosing between a register and
an immediate is a multiplexer in front of it (`src/data_path.v`); choosing *which*
immediate already happened back in ID. The first version passed all five possible
immediates down the pipe and let the ALU sort it out, which is exactly how stores
ended up using the I-format immediate instead of the S-format one.

**Branches are resolved by a dedicated comparator**, not by subtracting in the
ALU and looking at the flags. It costs a comparator and buys unsigned `BLTU` and
`BGEU` that are actually unsigned.

**Everything the EX stage uses comes out of `ID/EX`.** That sounds too obvious to
state. It is not: the original mixed a control bit read live from ID with data
read from EX, so the two belonged to different instructions, and branches were
decided by one instruction using another's registers.

**Both forwarding paths carry the writeback value, not the raw ALU result.** For
most instructions those are the same. For `JAL` and `JALR` they are not — the
register file gets `pc+4` while the ALU computed the jump target — so forwarding
the ALU output hands the next instruction a plausible-looking wrong number.

---

## Hazards, with the simulator's own output

Everything below is a real waveform. The testbench prints a per-cycle trace,
`tools/make_figures.py` runs the programs in `tests/demo/` and renders what comes
out, and nothing in these figures is drawn by hand. You can regenerate them in
one command.

### Data hazards: forwarding

Four dependent instructions in a row. Naively each should wait for the last to
write back; in fact none of them stall.

![Operand forwarding](docs/fig/wave_forwarding.svg)

An instruction fetched in cycle N is in EX in cycle N+2, so the `forwardA` and
`forwardB` rows run two cycles behind the `pc` row. In **c4** you can see both
distances at once: `add x3,x1,x2` takes `x2` from EX/MEM (the instruction
immediately ahead) and `x1` from MEM/WB (two ahead).

**c5** is the interesting one. `sub x4,x3,x1` needs `x1`, and `forwardB` says
`--`. Nothing was forwarded, and the answer is still right, because `x1` was
written in c4 — the same cycle this instruction read it in ID — and the register
file is write-first: when a read and a write hit the same register in one cycle,
the read returns the value being written. That one property removes a whole
class of hazard without a single forwarding path.

### The one hazard forwarding cannot fix

A load's data comes out of memory at the end of MEM. An instruction right behind
it wants that value in EX, one cycle *earlier*. No amount of wiring fixes this;
you have to lose a cycle.

![Load-use interlock](docs/fig/wave_load_use.svg)

Watch the `pc` row hold at `0x0014` across c5 and c6. That is the fetch being
frozen, not an instruction running twice. Meanwhile a bubble is pushed into
`ID/EX` so the EX stage does nothing harmful, and by c7 the value has reached
MEM/WB and ordinary forwarding takes over.

The interlock only fires when the instruction in ID *genuinely reads* the
register — the decoder reports `uses_rs1` and `uses_rs2` for that. It matters:
in `LUI`, `AUIPC` and `JAL` the bits sitting where `rs1` normally lives are part
of an immediate, and a detector that slices them out unconditionally invents
stalls that nothing asked for.

### Control hazards

A branch is not resolved until EX. By then two more instructions have been
fetched. If the guess was wrong they are discarded and the PC is reloaded — a
2-cycle penalty, paid only on a miss.

So the obvious question is how often you can avoid missing.

---

## Branch prediction

![Branch predictor](docs/fig/predictor.svg)

Two separate questions get answered in IF, in parallel, before anyone knows the
instruction is even a branch:

- **Will it be taken?** 256 two-bit saturating counters, indexed by
  `pc[9:2] XOR gbhr`. That XOR is what makes it *gshare* rather than a plain
  per-branch table: the same branch gets a different counter depending on what
  the last eight branches did, so a branch whose behaviour correlates with
  recent history gets its own entry per pattern.
- **Where does it go?** A 256-entry branch target buffer holding the address it
  jumped to last time. No tag is needed while the instruction ROM is 256 words,
  because `pc[9:2]` is then unique across the whole program — grow the ROM past
  1 KB and a tag becomes mandatory.

`JAL` and `JALR` are flagged in `btb_uncond` and predicted taken on any BTB hit,
so they never train a counter and never pollute the shared history table with
entries that are always taken.

One subtlety worth the ink: **the index computed at predict time rides the
pipeline down to EX and comes back on `update_branch_index`.** Recomputing it at
update time would use a `gbhr` that has shifted in the meantime, and you would
faithfully train the wrong counter forever.

A misprediction is detected on **both** the direction and the target. The target
check is what catches a stale BTB entry for an indirect jump — the same `jalr`
reached from two different call sites.

### Watching it learn

![The predictor locking on](docs/fig/wave_branch.svg)

This is a 12-iteration loop, and it shows gshare's one real cost. For the first
nine iterations every pass mispredicts: `gbhr` shifts in a `1` on each taken
branch, so the index `pc[9:2] XOR gbhr` *moves* every time and keeps landing on
a counter that has never been trained. Each iteration costs 4 cycles — two for
the loop body, two thrown away refetching.

Then `gbhr` saturates at `0xFF`, the index stops moving, and from c39 the same
counter is consulted every time. The PC settles into a clean `0x0004`/`0x0008`
alternation: 2 cycles per iteration, no bubbles. The last miss at c44 is the
loop exit, which no predictor of this kind avoids.

A short loop therefore scores badly — 16.7 % on this one. A realistic workload
with repeating patterns is where it pays:

![What the predictor is worth](docs/fig/perf.svg)

Same program, same answer, run both ways. Turning the predictor off replaces it
with "always not-taken", which is what the original design did.

---

## Verification

The part I would now say matters most, and the part I originally skipped.

`tests/test_all.s` is a program that checks itself. It runs 23 directed
sub-tests and reports through a magic memory word: `1` means everything passed,
`2 + N` names the sub-test that failed. The testbench halts on that write and
prints the verdict, so a failure is never a wall of waveform to squint at.

It covers forwarding at distances 1, 2 and 3; the load-use interlock; every
branch condition signed and unsigned; sub-word loads and stores; shift
semantics including `SRAI` and shift amounts above 15; `LUI`; `AUIPC`; `JAL`
and `JALR` linking; and `x0` staying zero no matter what you write to it.

Passing tests prove nothing on their own, though — a test suite that passes
against broken hardware is worse than no suite at all. So the suite was
**mutation tested**: each original defect was re-introduced one at a time to
check that something actually caught it.

The first run caught **7 of 8**. The miss was removing the misprediction
*target* check — nothing in the suite ever reached one `JALR` twice with two
different destinations, so a predictor that remembered the wrong target was
never contradicted. Sub-test 23 now does exactly that, and the score is **8 of 8**.

```bash
./tools/run_tests.sh          # the full regression
./tools/run_tests.sh --vcd    # also dump riscv_pipeline.vcd

# write your own
python3 tools/asm.py tests/my_test.s tests/program.hex --pad=256
iverilog -g2005 -Isrc -o build/sim.vvp src/*.v tb/tb_top_riscv.v
vvp build/sim.vvp
```

`tools/asm.py` is a small RV32I assembler written for this repo — labels,
pseudo-instructions, `.word` — so tests are readable assembly instead of hex
literals. Its encodings are checked against known-good values.

---

## Layout

```
src/
  riscv_defs.vh         shared ALU / immediate / opcode encodings
  top_riscv.v           PC, pipeline registers, hazard + forwarding, writeback
  data_path.v           EX stage: forwarding muxes, ALU feed, branch resolve
  alu.v                 two operands and an opcode, nothing else
  control_unit.v        combinational decoder
  register_file.v       32 x 32, write-first internal bypass
  instruction_memory.v  ROM loaded by $readmemh
  branch_predictor.v    gshare direction predictor + BTB

tb/tb_top_riscv.v       self-checking testbench with a per-cycle trace mode

tests/
  test_all.s            23 directed sub-tests
  bench_loop.s          nested-loop branch-prediction benchmark
  demo/                 the short programs behind the waveform figures

tools/
  asm.py                minimal RV32I assembler
  run_tests.sh          build and run the regression
  make_figures.py       re-render the measured waveforms from a live run
  make_diagrams.py      re-render the explanatory diagrams

docs/
  design.md             design notes
  fig/                  every figure on this page
  legacy/               the original ModelSim and Quartus captures
```

Every figure in this README is reproducible:

```bash
python3 tools/make_figures.py && python3 tools/make_diagrams.py
```

---

## The first version, and what was wrong with it

The original was simulated in ModelSim and synthesised in Quartus. It looked
fine. It was not fine, and these captures are from that version.

![Original ModelSim run](docs/legacy/modelsim_overview.png)

Follow `current_pc` along that trace: `0, 4, 8, 12, 16, 20` — and then `4, 28,
4, 32, 8, 36, 12, 40, 16`. After the branch at `20` the program counter stops
being a sequence and becomes three interleaved ones. The cause was that the next
PC was computed from a pipeline register three stages back instead of from the
PC itself, so the fetch address depended on an instruction that had already
moved on.

![Original load-use capture](docs/legacy/modelsim_load_use.png)

Here the interlock does assert — `load_use_hazard` goes high, which is correct —
but look at `next_pc` collapsing to `4`. Inserting a bubble zeroed the pipeline
register the PC was being derived from, and `0 + 4` is `4`. The stall logic was
right and it still threw the program back to the top, which is a fair summary of
what this design taught me.

Not everything was broken, and it is worth saying which part held up:

![Original forwarding capture](docs/legacy/modelsim_forwarding.png)

`forwardB` goes `10` and then `01` on consecutive instructions — EX/MEM and then
MEM/WB — and the forwarded values are correct. The forwarding unit was the one
piece of the original that survived the rewrite more or less intact.

![Quartus RTL netlist](docs/legacy/rtl_netlist.png)

The Quartus netlist from that era, kept because it is still the honest answer to
"is this synthesisable, or just simulatable?" — the hazard and forwarding logic
are real gates, not behavioural shortcuts.

**The eight defects, all confirmed in simulation before being fixed:**

| # | Defect | Effect |
|---|---|---|
| 1 | Next PC taken from `id_ex_pc`, not the PC | Fetch address lagged by three stages; a bubble reset it to `0x4` |
| 2 | Branch decision read in ID, branch data read in EX | The condition belonged to a different instruction than the operands |
| 3 | `branch_taken` used ID-stage `jal_control` | `JAL` and `JALR` flushed themselves and never linked |
| 4 | Stores addressed with the I-format immediate | Every `SW` went to the wrong address; the S-immediate was wired up and unused |
| 5 | `AUIPC` computed `pc + imm_i` | Wrong by whatever the I-field happened to hold |
| 6 | Forwarding passed the raw ALU result | `LUI`, `JAL`, `JALR` forwarded a value the register file would never receive |
| 7 | No write-first register file | A dependency three instructions apart silently read a stale register |
| 8 | ISA gaps | `SRAI` aliased to `SRLI`; shift amounts truncated to 4 bits; `LH`/`LBU`/`LHU` fell through to address 0; `BLTU`/`BGEU` compared signed |

Two files were also deleted outright — `data_memory.v` and
`instruction_fetch_unit.v` were never instantiated by anything. The second one
is the joke of the project: it contained a perfectly correct PC incrementer, sat
unused in the repo the entire time, and bug #1 is its absence.

---

## Known limitations

- No `FENCE`, `ECALL`, `EBREAK` or CSR instructions.
- No caches — instruction ROM and data memory are flat and single-cycle.
- No misaligned-access trap; a misaligned load or store accesses the containing
  word instead of faulting.
- No return address stack, so `ret` is predicted from the BTB and mispredicts
  when a function is called from more than one site.
- `illegal` is reported on the debug port but does not trap.
- Reset style is mixed on purpose: the pipeline registers reset asynchronously,
  the register file synchronously. Thirty-two asynchronously reset words is real
  area for very little benefit.

## Where it could go next

- A return address stack for `jalr ra` — the single biggest remaining predictor win
- Instruction and data caches
- CSRs and a trap mechanism
- RV32M multiply and divide

---

Built with [Icarus Verilog](https://steveicarus.github.io/iverilog/) and Python.
The original version used ModelSim and Quartus Prime.
