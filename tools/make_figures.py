#!/usr/bin/env python3
"""Regenerate every waveform figure in docs/fig from a live simulation.

    python3 tools/make_figures.py

Assembles the programs in tests/demo, runs each one through Icarus
Verilog with the testbench's per-cycle trace enabled, and renders the
interesting window as an SVG timing diagram. No value in any figure is
typed by hand.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wavedraw as W

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, "docs", "fig")
BUILD = os.path.join(ROOT, "build")
RTL = ["alu.v", "control_unit.v", "data_path.v", "instruction_memory.v",
       "register_file.v", "branch_predictor.v", "top_riscv.v"]

FWD_NAME = {"00": "--", "01": "MEM/WB", "10": "EX/MEM"}


def sh(cmd):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"command failed: {' '.join(cmd)}\n{r.stdout}\n{r.stderr}")
    return r.stdout


def simulate(name):
    """Assemble tests/demo/<name>.s, run it, return (trace rows, summary)."""
    src, hexf = f"tests/demo/{name}.s", f"tests/demo/{name}.hex"
    sh(["python3", "tools/asm.py", src, hexf, "--pad=256"])
    vvp = f"build/demo_{name}.vvp"
    sh(["iverilog", "-g2005", "-Isrc",
        "-Ptb_top_riscv.TRACE=1", f'-Ptb_top_riscv.HEXFILE="{hexf}"',
        "-o", vvp] + [f"src/{f}" for f in RTL] + ["tb/tb_top_riscv.v"])
    out = sh(["vvp", vvp])
    return W.parse(out), out


def window(rows, lo, hi):
    return [r for r in rows if lo <= r["cyc"] <= hi]


def write(name, svg):
    path = os.path.join(FIG, name)
    with open(path, "w") as f:
        f.write(svg)
    print(f"  {os.path.relpath(path, ROOT)}  ({len(svg)} bytes)")


def main():
    os.makedirs(FIG, exist_ok=True)
    os.makedirs(BUILD, exist_ok=True)

    pc = ("pc (IF)", "bus", lambda r: f"0x{r['pc']:04x}", None)
    ins = ("instr (IF)", "bus", lambda r: W.disasm(r["instr"]), None)
    fa = ("forwardA (EX)", "bus", lambda r: FWD_NAME[r["fa"]],
          lambda r: r["fa"] != "00")
    fb = ("forwardB (EX)", "bus", lambda r: FWD_NAME[r["fb"]],
          lambda r: r["fb"] != "00")
    wb = ("writeback", "bus",
          lambda r: f"x{r['rd']}={r['wb']:x}" if r["en"] else "--",
          lambda r: r["en"])

    print("forwarding figure")
    rows, _ = simulate("fwd")
    write("wave_forwarding.svg", W.render(
        window(rows, 0, 8), [pc, ins, fa, fb, wb],
        "Operand forwarding - measured",
        "tests/demo/fwd.s  |  four dependent instructions, zero stalls",
        notes=[
            "c3  addi x2,x1,5 is in EX and takes x1 from EX/MEM - the value is one stage ahead of it.",
            "c4  add x3,x1,x2 needs both: x2 from EX/MEM (distance 1), x1 from MEM/WB (distance 2).",
            "c5  sub x4,x3,x1 shows forwardB = -- even though it needs x1. x1 was written in c4, the same",
            "    cycle this instruction read it in ID, so the write-first register file already returned it.",
        ]))

    print("load-use figure")
    rows, _ = simulate("loaduse")
    st = ("stall", "bit", "stall", None)
    write("wave_load_use.svg", W.render(
        window(rows, 2, 10), [pc, ins, st, fa, wb],
        "Load-use interlock - measured",
        "tests/demo/loaduse.s  |  the one hazard forwarding cannot fix",
        bands=[(5, 6, "stall")],
        notes=[
            "An instruction fetched in cycle N is in EX in cycle N+2, so read the lower rows two cycles right.",
            "c5  lw x3,0(x1) is in EX computing its address, and addi x4,x3,1 is right behind it in ID asking",
            "    for x3. The load's data will not exist until the end of MEM, so stall goes high: pc freezes",
            "    and a bubble is pushed into ID/EX. c6 repeating pc=0x0014 is that frozen fetch, not a re-run.",
            "c7  addi x4,x3,1 is in EX and takes x3 from MEM/WB. Exactly one cycle lost, which is the minimum.",
        ]))

    print("branch-prediction figure")
    rows, _ = simulate("branch")
    mp = ("mispredict (EX)", "bit", "mis", None)
    write("wave_branch.svg", W.render(
        window(rows, 36, 45), [pc, ins, mp, wb],
        "The gshare predictor locking on - measured",
        "tests/demo/branch.s  |  a 12-iteration loop, shown from iteration 9",
        bands=[(39, 44, "locked on")],
        notes=[
            "Before the shaded band an iteration costs 4 cycles: 2 for the loop body, plus 2 thrown away",
            "refetching 0x000c and 0x0010 after each misprediction. The gshare index is pc[9:2] XOR gbhr, and",
            "gbhr shifts in a 1 on every taken branch, so for the first 8 iterations the index keeps moving",
            "and lands on a cold counter each time. Once gbhr saturates at 0xFF the index stops moving, the",
            "counter it now points at is already trained, and from c39 the pc just alternates 0x0004 / 0x0008:",
            "2 cycles an iteration, no bubbles. c44 is the loop exit - predicted taken, actually not taken.",
        ]))

    print("done")


if __name__ == "__main__":
    main()
