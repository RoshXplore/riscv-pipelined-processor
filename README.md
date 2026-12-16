# 5-Stage Pipelined RISC-V Processor (RV32I)

A 5-stage pipelined RV32I core in Verilog, with full data forwarding,
load-use interlocking, and a **gshare branch predictor with a branch
target buffer**.

Verified by a self-checking testbench: 23 directed sub-tests plus a
branch-prediction benchmark, all run from a single command.

```bash
./tools/run_tests.sh
```

---

## Status

| | |
|---|---|
| ISA | RV32I base integer, less FENCE / ECALL / EBREAK / CSR |
| Pipeline | IF, ID, EX, MEM, WB |
| Forwarding | EX/MEM and MEM/WB to EX, plus a write-first register file |
| Interlock | 1-cycle stall on load-use only |
| Branch handling | gshare predictor, 256-entry BTB, 2-cycle misprediction penalty |
| Verification | 23 self-checking sub-tests, mutation-tested |
| CPI | 1.05 on the nested-loop benchmark |

---

## Repository layout

```
src/
  riscv_defs.vh         shared ALU / immediate / opcode encodings
  top_riscv.v           PC, pipeline registers, forwarding, hazard, WB
  data_path.v           EX stage: forwarding muxes, ALU, branch compare
  alu.v                 pure operation unit
  control_unit.v        combinational instruction decoder
  register_file.v       32 x 32, write-first internal bypass
  instruction_memory.v  ROM loaded by $readmemh
  branch_predictor.v    gshare direction predictor + BTB

tb/
  tb_top_riscv.v        self-checking testbench

tests/
  test_all.s            23 directed sub-tests
  bench_loop.s          nested-loop branch-prediction benchmark

tools/
  asm.py                minimal RV32I assembler
  run_tests.sh          build and run the regression
```

---

## Pipeline

| Stage | Work |
|-------|------|
| IF | PC, instruction ROM read, predictor lookup, next-PC select |
| ID | Field slicing, immediate generation, register read, decode |
| EX | Forwarding, ALU, branch comparator, misprediction detection |
| MEM | Data memory access, sub-word extraction |
| WB | Register file write |

Pipeline register counts: IF/ID 7, ID/EX 25, EX/MEM 11, MEM/WB 6.

### Hazard handling

**Data hazards.** Forwarding covers distance 1 from `EX/MEM` and
distance 2 from `MEM/WB`. Distance 3 is covered inside the register
file, which returns the value being written when a read and the write
target the same register in one cycle.

Both forwarding paths carry the *writeback* value, not the raw ALU
output. For JAL and JALR those differ: the register file receives
`pc+4` while the ALU produced something else entirely.

**Load-use.** A load's data does not exist until the end of MEM, one
cycle after a dependent instruction would need it in EX. The interlock
freezes the PC and IF/ID and pushes a bubble into ID/EX, after which
MEM/WB forwarding supplies the value. It only fires when the
instruction in ID genuinely reads the register, which `uses_rs1` and
`uses_rs2` from the decoder report — for LUI, AUIPC and JAL those
instruction bits are immediate data, not register numbers.

**Control.** See below.

---

## Branch prediction

```
         pc[9:2] ─────────────┬──────────────► BTB[256] ──► predicted target
                              │                  │
                              │                  └──► valid, unconditional
         gbhr[7:0] ──► XOR ───┴──► PHT[256] ──► 2-bit counter ──► direction
```

* **Direction** — 256 two-bit saturating counters indexed by
  `pc[9:2] ^ gbhr`, so one branch gets different counters under
  different recent-history patterns.
* **Target** — 256-entry BTB indexed by `pc[9:2]`. No tag is needed
  while the instruction ROM is 256 words, because that index is then
  unique. Grow the ROM past 1 KB and a tag becomes mandatory.
* **Unconditional entries** — JAL and JALR are recorded in
  `btb_uncond` and predicted taken on any hit, so they never train a
  counter. That keeps the shared pattern history table free of entries
  that are always taken.
* **Index handoff** — the index used at predict time rides the pipeline
  and returns on `update_branch_index`. Recomputing it at update time
  would use a `gbhr` that has already moved on and train the wrong
  counter.

A misprediction is detected in EX and redirects the PC, flushing the two
instructions fetched behind the branch. Both the direction *and* the
target are compared, so a BTB entry holding a stale target for an
indirect jump is caught.

### Measured

Nested loops, 632 control instructions, same program both ways:

| | Cycles | CPI | Prediction accuracy |
|---|---|---|---|
| gshare + BTB | 2028 | 1.05 | 92.4 % |
| Always not-taken | 3132 | 1.62 | 5.1 % |

**1.54x faster** on identical work.

---

## Verification

`tests/test_all.s` runs 23 directed sub-tests and reports through a
magic memory word: `1` means everything passed, `2 + N` names the
sub-test that failed. Coverage includes forwarding at distances 1, 2
and 3, load-use interlocking, every branch condition signed and
unsigned, sub-word loads and stores, shift semantics, LUI, AUIPC, JAL
and JALR linking, and one JALR reached twice with different targets.

The suite was **mutation tested**: each original defect was
re-introduced one at a time, and all 8 were caught by a named
sub-test.

```bash
./tools/run_tests.sh          # full regression
./tools/run_tests.sh --vcd    # also dump riscv_pipeline.vcd
```

Writing a new test:

```bash
python3 tools/asm.py tests/my_test.s tests/program.hex --pad=256
iverilog -g2005 -Isrc -o build/sim.vvp src/*.v tb/tb_top_riscv.v
vvp build/sim.vvp
```

---

## Known limitations

* No FENCE, ECALL, EBREAK or CSR instructions.
* No caches; instruction ROM and data memory are flat and single-cycle.
* No misaligned-access support; a misaligned load or store accesses the
  containing word rather than trapping.
* The predictor has no return address stack, so `ret` is predicted from
  the BTB and mispredicts when a function is called from more than one
  site.
* `illegal` is reported on the debug port but does not trap.

## Possible extensions

* Return address stack for `jalr ra`
* Instruction and data caches
* CSR support and a trap mechanism
* RV32M multiply and divide
