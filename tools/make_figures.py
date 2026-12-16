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
import svgkit as K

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



def btb_learning():
    """Render docs/fig/btb_learning.svg from a live run of tb_btb_probe."""
    sh(["python3", "tools/asm.py", "tests/demo/branch.s",
        "tests/demo/branch.hex", "--pad=256"])
    vvp = "build/btb_probe.vvp"
    sh(["iverilog", "-g2005", "-Isrc", "-o", vvp]
       + [f"src/{f}" for f in RTL] + ["tb/tb_btb_probe.v"])
    out = sh(["vvp", vvp])

    rows = []
    for line in out.splitlines():
        p = line.split()
        if len(p) == 12 and p[0] == "ROW":
            rows.append(dict(n=int(p[1]), cyc=int(p[2]), hit=p[4] == "1", tgt=p[5],
                             idx=int(p[7]), cnt=p[8],
                             pred=p[9] == "1", act=p[10] == "1", miss=p[11] == "1"))
    if not rows:
        sys.exit("btb probe produced no rows")

    GOOD_F, GOOD_S, GOOD_T = "#e3f3ea", "#1a7f4b", "#12603a"
    BAD_F,  BAD_S,  BAD_T  = "#fdeeee", "#c4454a", "#9e2f33"
    cols = [("#", 38), ("cycle", 54), ("BTB hit", 64), ("btb[2]", 96),
            ("PHT idx", 66), ("counter", 66), ("predicted", 86),
            ("actual", 84), ("verdict", 72)]
    tx, ty, rh = 40, 110, 26
    tw = sum(w for _, w in cols)
    W_, H_ = 1050, ty + rh * (len(rows) + 1) + 166

    s = K.head(W_, H_, "What the BTB learns, and how fast",
               "Every resolved branch in tests/demo/branch.s, with the predictor state that "
               "was used to predict it. Measured, not drawn.")

    cx = tx
    for name, w in cols:
        s += [f'<rect x="{cx}" y="{ty}" width="{w}" height="{rh}" fill="#eef1f6" '
              f'stroke="#c9cfdb" stroke-width="1"/>']
        s += K.text(cx + w / 2, ty + 17, name, 10, K.INK, anchor="middle", weight="700")
        cx += w

    for r, d in enumerate(rows):
        y = ty + rh * (r + 1)
        btb_ok = d["hit"]
        dir_ok = not d["miss"]
        cells = [
            (str(d["n"]),                      None),
            (str(d["cyc"]),                    None),
            ("yes" if d["hit"] else "no",      btb_ok),
            (d["tgt"] if d["hit"] else "--",   btb_ok),
            (str(d["idx"]),                    dir_ok),
            (d["cnt"],                         dir_ok),
            ("taken" if d["pred"] else "not taken", dir_ok),
            ("taken" if d["act"] else "not taken", None),
            ("MISS" if d["miss"] else "correct",    dir_ok),
        ]
        cx = tx
        for (name, w), (v, ok) in zip(cols, cells):
            f = "#ffffff" if ok is None else (GOOD_F if ok else BAD_F)
            t = K.INK if ok is None else (GOOD_T if ok else BAD_T)
            s += [f'<rect x="{cx}" y="{y}" width="{w}" height="{rh}" fill="{f}" '
                  f'stroke="#dfe3ee" stroke-width="1"/>']
            s += K.text(cx + w / 2, y + 17, v, 10.5, t, anchor="middle", mono=True,
                        weight="700" if name == "verdict" else "400")
            cx += w

    # brace over the stretch where the BTB is right and the direction is not
    def brace(r0, r1, label, col):
        y0 = ty + rh * (r0 + 1)
        y1 = ty + rh * (r1 + 2)
        x = tx + tw + 14
        out = K.path(f"M {x},{y0} L {x + 9},{y0} L {x + 9},{y1} L {x},{y1}", col, None, 1.6)
        for i, ln in enumerate(label):
            out += K.text(x + 18, (y0 + y1) / 2 - 6 + i * 15, ln, 11,
                          col if i == 0 else K.MUTED, weight="700" if i == 0 else "400")
        return out

    s += brace(1, 8, ["BTB already correct, direction still cold",
                      "The target has been right since branch 2.",
                      "Every miss here is the gshare index moving",
                      "onto a counter that has never been trained."], BAD_S)
    s += brace(9, 10, ["both right", "gbhr saturated, index frozen at 253"], GOOD_S)
    s += brace(11, 11, ["loop exit", "unavoidable"], K.MUTED)

    # summary
    nb = sum(1 for d in rows if d["hit"])
    nd = sum(1 for d in rows if not d["miss"])
    total = len(rows)
    sy = ty + rh * (len(rows) + 1) + 58
    s += K.text(tx, sy - 14, "Over the whole loop", 13, K.INK, weight="700")
    for i, (lab, v, col) in enumerate([
            ("BTB held the right target", nb, GOOD_S),
            ("direction predicted correctly", nd, BAD_S)]):
        y = sy + i * 30
        s += K.text(tx + 232, y + 12, lab, 11.5, K.INK, anchor="end")
        bw = 300.0 * v / total
        s += [f'<rect x="{tx + 244}" y="{y}" width="{300}" height="17" rx="3" fill="#f0f2f6"/>',
              f'<rect x="{tx + 244}" y="{y}" width="{bw:.1f}" height="17" rx="3" fill="{col}"/>']
        s += K.text(tx + 556, y + 13, f"{v} of {total}", 11.5, K.INK, mono=True, weight="700")
    s += K.text(tx, sy + 78,
                "The buffer needs one execution to learn where a branch goes. Deciding whether to "
                "go there is a different problem, and a slower one.",
                11.5, K.MUTED)
    return K.save(s, os.path.join(FIG, "btb_learning.svg"))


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

    print("btb learning figure")
    write("btb_learning.svg", open(btb_learning()).read())

    print("done")


if __name__ == "__main__":
    main()
