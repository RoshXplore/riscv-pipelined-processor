# The branch target buffer

Notes on `src/branch_predictor.v`, specifically the BTB half of it. The gshare
counters are the part people usually explain; the BTB is the part that actually
has to answer first.

## The problem

Fetch happens in IF. At the start of that cycle the only thing the core knows is
the program counter. It has not read the instruction yet, so it cannot know
whether the word it is about to fetch is a branch, and if it is a branch it
certainly cannot know where the branch goes: the offset is in bits it has not
looked at, and for `JALR` the target depends on a register that will not be read
until ID.

Meanwhile the PC has to be updated at the end of that same cycle. Something has
to produce a next address immediately.

The BTB is the answer: a table keyed on the PC alone, holding where control
ended up the last time this address was fetched. It does not understand
instructions. It remembers addresses.

This splits the prediction problem in two, and the two halves behave very
differently:

| | answers | mechanism |
|---|---|---|
| BTB | *where would this go* | one target per entry, overwritten on every execution |
| PHT | *will it actually go there* | 2-bit saturating counters, trained over time |

## Structure

![BTB structure and lookup](fig/btb_anatomy.svg)

Three arrays, all indexed by the same eight bits:

```verilog
reg [31:0]  btb        [0:255];   // target
reg [255:0] btb_valid;            // have we ever resolved a branch here
reg [255:0] btb_uncond;           // was it a jal/jalr
```

The index is `pc[9:2]`. Bits `[1:0]` are always zero because instructions are
word-aligned, so they carry no information and are dropped. The next eight bits
give 256 distinct word addresses.

### No tag

A conventional BTB stores the upper PC bits alongside each entry and compares
them on lookup, because many addresses map to one index. This one has no tag,
and gets away with it for a specific reason: the instruction ROM is 256 words,
and `pc[9:2]` distinguishes exactly 256 words. The mapping from program address
to index is one-to-one across the entire program, so a hit cannot be anything
other than this PC.

That is a property of the memory size, not of the design, and it is the first
thing that breaks when the ROM grows. At 1 KB and beyond, `0x0008` and `0x0408`
collide, and a `valid` bit alone will happily hand one branch the other's
target. `MEM_WORDS` is a parameter, so this is worth knowing before raising it.

### The read

All combinational, in the same cycle as the ROM access:

```verilog
assign hit        = btb_valid[pc_fetch[9:2]];
assign uncond_hit = btb_uncond[pc_fetch[9:2]];

prediction_taken = hit & (uncond_hit | direction_prediction_taken);
predicted_pc     = prediction_taken ? btb[pc_fetch[9:2]] : 32'b0;
```

Note the shape of that expression. `hit` is a veto: with no BTB entry there is
no target to jump to, so the prediction is not-taken regardless of what the
counter says. Only once an entry exists does the direction bit get a vote, and
`uncond_hit` lets `JAL` and `JALR` skip the vote entirely.

`btb[]` itself is never reset. It does not need to be, because `btb_valid` gates
every use of it. Simulation shows `xxxxxxxx` sitting in untouched entries, which
is correct and harmless.

## The write

![BTB read and write timing](fig/btb_update.svg)

Updates come from EX, two cycles after the lookup they are correcting:

```verilog
else if (update_valid) begin
    btb[update_btb_index]        <= update_branch_target;
    btb_valid[update_btb_index]  <= 1'b1;
    btb_uncond[update_btb_index] <= ~update_is_cond;
    ...
end
```

Three things about this are worth stating explicitly.

**It writes on every control instruction, taken or not.** `update_valid` is
`ex_is_ctrl & id_ex_valid`, with no dependence on the outcome. A conditional
branch that falls through still records its target, because `branch_target` is
computed unconditionally in `data_path.v`. The BTB therefore learns *where* a
branch would go even on executions where it does not go there, which is what
leaves the direction decision entirely to the counter.

**The BTB write index is recomputed, the PHT write index is not.**

```verilog
wire [7:0] update_btb_index = update_branch_pc[9:2];   // recomputed in EX
...
saturating_counters[update_branch_index] <= ...        // carried from IF
```

`pc[9:2]` of a given instruction is a constant, so working it out again in EX
costs nothing and carries nothing. The gshare index is `pc[9:2] ^ gbhr`, and
`gbhr` has shifted since the lookup, so recomputing *that* in EX would update a
counter belonging to a different history pattern. It is the kind of bug that
degrades accuracy quietly and never produces a wrong answer, which is why the
index rides the pipeline in `if_id_pred_index` and `id_ex_pred_index`.

**One target per entry.** There is no second slot, no way to represent "this
jump goes to two places". That is fine for `JAL`, whose target is encoded in the
instruction and never changes. It is not fine for `JALR`.

## What it learns, and how fast

![What the BTB learns](fig/btb_learning.svg)

Every resolved branch in `tests/demo/branch.s`, sampled in EX by
`tb/tb_btb_probe.v`. One row per execution, showing the state that was used to
predict it.

The BTB is cold exactly once. Branch 1 finds `btb_valid[2]` clear, so the
prediction is not-taken and the resolution writes `btb[2] = 0x00000004`. From
branch 2 onward the entry is correct, and it stays correct for the rest of the
run. One execution, and the "where" question is permanently answered.

The direction question takes nine. Branches 2 through 9 all have a valid BTB
entry pointing at the right address and still mispredict, because the gshare
index `2 ^ gbhr` moves on every iteration as `gbhr` shifts in another taken bit,
landing each time on a counter that has never been trained and still reads `01`.
Only when `gbhr` saturates at `0xFF` does the index freeze, at 253, and the
counter there has just been incremented to `10`.

Across the loop the BTB held the right target 11 times out of 12 while the
direction predictor was right twice. The two structures fail for completely
different reasons and on completely different timescales, which is the main
argument for not thinking of them as one unit.

## Unconditional entries

`btb_uncond` is set from `~update_is_cond`, so `JAL` and `JALR` mark themselves
on first execution. From then on a hit predicts taken whatever the counter says.

This is observable. Running a `jal` inside a loop and probing its entry:

```
cyc  pc        hit uncond btb       phtidx cnt  pred
  1  00000008   0    0    xxxxxxxx    2     01   0     cold, mispredicts
  6  00000018   1    1    00000010    7     01   -     entry now marked
  8  00000008   1    1    00000010    1     01   1     counter says 01, predicted taken
 13  00000008   1    1    00000010   13     01   1     and again
```

The counter at the index being consulted still reads `01`, weakly not-taken, and
the prediction is taken anyway. The jump never trains a counter, which keeps
always-taken entries out of a table that is shared by every branch in the
program through the XOR.

## Failure modes

**Indirect jumps.** A `JALR` whose target comes from a register can go somewhere
different on each execution, and the entry only holds the last one. The classic
case is a function called from two sites: its `ret` alternates between two
return addresses and the BTB is wrong roughly every other time, overwriting
itself as it goes. A return address stack is the standard fix and is the largest
single improvement still available here.

Because of this, EX compares the target as well as the direction:

```verilog
wire mispredict = id_ex_valid &
                  ( (branch_taken != id_ex_pred_taken) ||
                    (branch_taken && (branch_target != id_ex_pred_target)) );
```

Without the second term a stale BTB target would be followed silently, and the
core would execute from the wrong address with nothing flagging it. This was
verified by mutation: removing that term is one of the eight defects the test
suite is checked against, and sub-test 23 exists specifically to catch it by
reaching one `JALR` twice with two different destinations.

**Aliasing.** Covered above. Safe at 256 words, unsafe above it, no tag to save
you.

**Cold start.** Unavoidable without a tag-free way to guess a target, which does
not exist. One miss per branch site, paid once.

## Reproducing

```bash
python3 tools/make_figures.py     # btb_learning.svg, from a live run
python3 tools/make_diagrams.py    # btb_anatomy.svg, btb_update.svg

# the raw probe, for a different program or entry
iverilog -g2005 -Isrc -o build/probe.vvp src/*.v tb/tb_btb_probe.v
vvp build/probe.vvp
```

`tb/tb_btb_probe.v` takes `HEXFILE` and `WATCH_IDX` as parameters, so pointing
it at another program and another entry is a matter of `-P`.
