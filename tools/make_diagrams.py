#!/usr/bin/env python3
"""Regenerate the hand-drawn explanatory diagrams in docs/fig.

    python3 tools/make_diagrams.py

These are drawings of how the core is organised, not captured data -
the measured figures come from tools/make_figures.py.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from svgkit import *            # noqa: F401,F403
import svgkit as K

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, "docs", "fig")


# =====================================================================
# 1. The five stages, the four register banks, and the three loops
# =====================================================================
def pipeline_stages():
    W, H = 1040, 470
    s = K.head(W, H, "How the core is organised",
               "Five stages, four pipeline register banks, and the three loops that keep them honest")

    SY, SH, SW = 176, 104, 140
    xs = {}
    x = 60
    order = ["IF", "IF/ID", "ID", "ID/EX", "EX", "EX/MEM", "MEM", "MEM/WB", "WB"]
    for name in order:
        if "/" in name:
            xs[name] = (x, 26)
            x += 26 + 14
        else:
            xs[name] = (x, SW)
            x += SW + 14

    desc = {
        "IF":  ["IF", "program counter", "instruction ROM", "predictor lookup"],
        "ID":  ["ID", "decode", "register read", "immediate"],
        "EX":  ["EX", "forwarding muxes", "ALU", "branch resolve"],
        "MEM": ["MEM", "data memory", "sub-word extract"],
        "WB":  ["WB", "register write"],
    }
    for name in ["IF", "ID", "EX", "MEM", "WB"]:
        bx, bw = xs[name]
        s += K.box(bx, SY, bw, SH, desc[name], size=15, sub_size=10.5)
    for name in ["IF/ID", "ID/EX", "EX/MEM", "MEM/WB"]:
        bx, _ = xs[name]
        s += K.vreg(bx, SY - 10, SH + 20, name)

    # straight-through datapath
    for a, b in [("IF", "IF/ID"), ("IF/ID", "ID"), ("ID", "ID/EX"), ("ID/EX", "EX"),
                 ("EX", "EX/MEM"), ("EX/MEM", "MEM"), ("MEM", "MEM/WB"), ("MEM/WB", "WB")]:
        ax, aw = xs[a]
        bx, _ = xs[b]
        s += K.arrow(ax + aw, SY + SH / 2, bx - 3, SY + SH / 2)

    cx = lambda n: xs[n][0] + xs[n][1] / 2       # noqa: E731

    # ---- redirect loop, above ----
    top = 112
    s += K.path(f"M {cx('EX')},{SY - 12} L {cx('EX')},{top} L {cx('IF')},{top} "
                f"L {cx('IF')},{SY - 4}", K.REDIR, "r", 2.0)
    s += K.tag((cx('EX') + cx('IF')) / 2, top - 7,
               "redirect: wrong path, reload pc and flush 2", K.REDIR)

    # ---- stall loop, below ----
    low = SY + SH + 46
    s += K.path(f"M {cx('EX')},{SY + SH + 12} L {cx('EX')},{low} L {cx('IF')},{low} "
                f"L {cx('IF')},{SY + SH + 4}", K.STALL, "s", 2.0)
    s += K.tag(cx('ID') - 10, low + 13,
               "stall: load in EX, dependent instruction in ID", K.STALL)

    # ---- forwarding loops, further below ----
    f1 = SY + SH + 100
    f2 = SY + SH + 132
    s += K.path(f"M {cx('EX/MEM')},{SY + SH + 12} L {cx('EX/MEM')},{f1} "
                f"L {cx('EX') + 18},{f1} L {cx('EX') + 18},{SY + SH + 4}", K.FWD, "f", 2.0)
    s += K.path(f"M {cx('MEM/WB')},{SY + SH + 12} L {cx('MEM/WB')},{f2} "
                f"L {cx('EX') - 18},{f2} L {cx('EX') - 18},{SY + SH + 4}", K.FWD, "f", 2.0)
    s += K.tag(cx('EX') + 150, f1 - 8, "forward EX/MEM -> EX", K.FWD)
    s += K.tag(cx('EX') + 150, f2 + 15, "forward MEM/WB -> EX", K.FWD)

    s += K.text(60, H - 26,
                "A fifth path is invisible here: the register file returns the value being written when a read "
                "and a write hit the same register in one cycle,",
                11.5, K.MUTED)
    s += K.text(60, H - 10,
                "which is what covers a dependency three instructions apart.", 11.5, K.MUTED)
    return K.save(s, os.path.join(FIG, "pipeline_stages.svg"))


# =====================================================================
# 2. Cycle grid: why a pipeline is faster
# =====================================================================
def pipeline_grid():
    W, H = 900, 476
    s = K.head(W, H, "Why five stages beat one",
               "The same five instructions, drawn against time")

    STAGES = ["IF", "ID", "EX", "MEM", "WB"]
    COL = {"IF": "#dbe4ff", "ID": "#d7f0e4", "EX": "#ffe8c7",
           "MEM": "#fbdcdc", "WB": "#ece0fb"}
    CW, RH = 48, 30
    x0, y0 = 150, 104

    s += K.text(22, 88, "Pipelined - one instruction finishes every cycle", 13,
                K.INK, weight="700")
    for i in range(5):
        y = y0 + i * (RH + 6)
        s += K.text(x0 - 12, y + RH / 2 + 4, f"instr {i + 1}", 11.5, K.MUTED,
                    anchor="end", mono=True)
        for j, st in enumerate(STAGES):
            x = x0 + (i + j) * CW
            s += [f'<rect x="{x}" y="{y}" width="{CW - 3}" height="{RH}" rx="4" '
                  f'fill="{COL[st]}" stroke="#aab2c6" stroke-width="1"/>']
            s += K.text(x + (CW - 3) / 2, y + RH / 2 + 4, st, 11, K.INK,
                        anchor="middle", mono=True, weight="600")
    gy = y0 + 5 * (RH + 6) + 4
    for c in range(10):
        s += K.text(x0 + c * CW + (CW - 3) / 2, gy + 13, str(c + 1), 10.5,
                    K.MUTED, anchor="middle", mono=True)
    s += K.text(x0 - 12, gy + 13, "cycle", 10.5, K.MUTED, anchor="end")

    s += K.path(f"M {x0},{gy + 26} L {x0 + 9 * CW + CW - 3},{gy + 26}",
                K.MUTED, None, 1.2)
    s += K.tag(x0 + (9 * CW) / 2, gy + 44, "9 cycles for 5 instructions", K.INK)

    # single-cycle comparison
    yb = gy + 78
    s += K.text(22, yb, "Not pipelined - each instruction waits for the last to finish",
                13, K.INK, weight="700")
    yb += 16
    s += K.text(x0 - 12, yb + RH / 2 + 4, "instr 1", 11.5, K.MUTED, anchor="end", mono=True)
    for j, st in enumerate(STAGES):
        x = x0 + j * CW
        s += [f'<rect x="{x}" y="{yb}" width="{CW - 3}" height="{RH}" rx="4" '
              f'fill="{COL[st]}" stroke="#aab2c6" stroke-width="1"/>']
        s += K.text(x + (CW - 3) / 2, yb + RH / 2 + 4, st, 11, K.INK,
                    anchor="middle", mono=True, weight="600")
    s += K.text(x0 + 5 * CW + 14, yb + RH / 2 + 4,
                "instr 2 cannot start until cycle 6  ->  25 cycles for the same 5 instructions",
                11.5, K.MUTED)

    s += K.text(22, H - 20,
                "Latency per instruction is unchanged - still five stages deep. What changes is throughput, "
                "and that is the whole point.", 11.5, K.MUTED)
    return K.save(s, os.path.join(FIG, "pipeline_grid.svg"))


def datapath():
    W, H = 1440, 800
    s = K.head(W, H, "Datapath",
               "Every block here exists in src/. Control is orange, forwarding teal, "
               "the stall purple, the misprediction redirect red.")

    TOP, BOT = 152, 620
    bands = [("IF", 64, 240), ("ID", 354, 240), ("EX", 664, 310),
             ("MEM", 1024, 210), ("WB", 1284, 110)]
    regs = [("IF/ID", 316), ("ID/EX", 606), ("EX/MEM", 986), ("MEM/WB", 1246)]
    for name, x, w in bands:
        s += [f'<rect x="{x}" y="{TOP}" width="{w}" height="{BOT-TOP}" rx="10" '
              f'fill="#fafbfe" stroke="#dfe3ee" stroke-width="1"/>']
        s += K.text(x + w/2, TOP - 12, name, 14, "#6c748c", anchor="middle", weight="700")
    for name, x in regs:
        s += K.vreg(x, TOP + 4, BOT - TOP - 8, name)
    SL_T, SL_B = TOP + 4, BOT - 4

    # ---------------- IF ----------------
    s += K.box(74, 168, 220, 54, ["branch predictor", "gshare PHT 256x2b  +  BTB 256"],
               K.ACC_F, K.ACC_S, size=12.5, sub_size=9.5)
    s += K.box(82, 278, 72, 44, "PC")
    s += K.box(180, 278, 56, 44, "+4")
    s += K.mux(262, 268, 64, 20); s += K.text(294, 346, "next pc", 9.5, K.MUX_S, anchor="middle")
    s += K.box(74, 392, 220, 54, ["instruction memory", "256 x 32, $readmemh"],
               K.MEM_F, K.MEM_S, size=12.5, sub_size=9.5)
    s += K.arrow(154, 300, 180, 300)
    s += K.path("M 118, 322 L 118,356 L 184,356 L 184,392", K.WIRE, "a")
    s += K.path("M 118, 278 L 118,246 L 150,246 L 150,222", K.WIRE, "a")
    s += K.arrow(236, 300, 262, 300)
    s += K.path("M 250,222 L 250,282 L 262,282", K.WIRE, "a")
    s += K.path("M 272,332 L 272,352 L 70,352 L 70,300 L 82,300", K.WIRE, "a")
    s += K.arrow(294, 419, 316, 419)

    # ---------------- ID ----------------
    s += K.box(362, 168, 224, 54, ["control unit", "opcode / funct -> control bits"],
               size=12.5, sub_size=9.5)
    s += K.box(362, 268, 224, 76, ["register file", "32 x 32, write-first bypass"],
               size=12.5, sub_size=9.5)
    s += K.box(362, 392, 224, 54, ["immediate select", "I S B U J  ->  exactly one"],
               size=12.5, sub_size=9.5)
    for y, c in ((195, K.WIRE), (290, K.WIRE), (419, K.WIRE)):
        s += K.arrow(342, y, 362, y, c)
    s += K.arrow(586, 195, 606, 195, K.CTRL, "c")
    s += K.arrow(586, 300, 606, 300)
    s += K.arrow(586, 419, 606, 419)

    # ---------------- EX ----------------
    s += K.mux(676, 258, 58, 20); s += K.text(704, 272, "fwdA", 9, K.MUX_S)
    s += K.mux(676, 338, 58, 20); s += K.text(704, 352, "fwdB", 9, K.MUX_S)
    s += K.mux(752, 258, 58, 20); s += K.text(761, 253, "pc?", 9, K.MUX_S, anchor="middle")
    s += K.mux(752, 338, 58, 20); s += K.text(761, 333, "imm?", 9, K.MUX_S, anchor="middle")
    s += [f'<path d="M 834,254 L 894,284 L 894,370 L 834,400 L 834,352 L 854,327 '
          f'L 834,302 Z" fill="{K.BOX_F}" stroke="{K.BOX_S}" stroke-width="1.6"/>']
    s += K.text(864, 332, "ALU", 14, K.INK, anchor="middle", weight="700")
    s += K.box(740, 430, 190, 48, ["branch unit", "compare + target + mispredict"],
               size=12.5, sub_size=9.5)
    s += K.box(740, 494, 190, 48, ["store align", "byte lane shift + strobe"],
               size=12.5, sub_size=9.5)
    s += K.box(672, 556, 258, 48, ["forwarding unit", "ID/EX sources vs EX/MEM, MEM/WB"],
               "#edf7f4", K.FWD, size=12.5, sub_size=9)
    s += K.arrow(734, 287, 752, 287); s += K.arrow(734, 367, 752, 367)
    s += K.arrow(810, 287, 834, 287); s += K.arrow(810, 367, 834, 367)
    s += K.path("M 894,327 L 956,327 L 956,300 L 986,300", K.WIRE, "a")
    s += K.path("M 930,466 L 968,466 L 968,340 L 986,340", K.WIRE, "a")
    s += K.path("M 930,518 L 972,518 L 972,380 L 986,380", K.WIRE, "a")
    # forwarding unit drives the two select lines
    s += K.path("M 672,566 L 668,566 L 668,322 L 690,322 L 690,318", K.CTRL, "c", 1.7, "5 3")
    s += K.path("M 700,556 L 700,400", K.CTRL, "c", 1.7, "5 3")
    # ...and watches the two later stages
    s += K.path("M 999,620 L 999,634 L 952,634 L 952,604", K.FWD, "f", 1.6, "4 3")
    s += K.path("M 1259,620 L 1259,646 L 900,646 L 900,604", K.FWD, "f", 1.6, "4 3")

    # ---------------- MEM ----------------
    s += K.box(1032, 270, 196, 62, ["data memory", "byte / half / word strobes"],
               K.MEM_F, K.MEM_S, size=12.5, sub_size=9.5)
    s += K.box(1032, 376, 196, 54, ["load extend", "LB LH sign, LBU LHU zero"],
               size=12.5, sub_size=9.5)
    s += K.arrow(1012, 300, 1032, 300)
    s += K.path("M 1130,332 L 1130,376", K.WIRE, "a")
    s += K.path("M 1228,403 L 1238,403 L 1238,340 L 1246,340", K.WIRE, "a")
    s += K.arrow(1228, 290, 1246, 290)

    # ---------------- WB ----------------
    s += K.mux(1306, 282, 76, 22); s += K.text(1317, 277, "mem?", 9, K.MUX_S, anchor="middle")
    s += K.arrow(1272, 292, 1306, 292); s += K.arrow(1272, 342, 1306, 342)

    # ---------------- returning buses ----------------
    s += K.path("M 999,620 L 999,672 L 640,672 L 640,272 L 676,272", K.FWD, "f", 1.9)
    s += K.path("M 640,352 L 676,352", K.FWD, "f", 1.9)
    s += K.tag(830, 666, "EX/MEM result", K.FWD)
    s += K.path("M 1259,620 L 1259,700 L 652,700 L 652,302 L 676,302", K.FWD, "f", 1.9)
    s += K.path("M 652,382 L 676,382", K.FWD, "f", 1.9)
    s += K.tag(960, 694, "MEM/WB result", K.FWD)
    s += K.arrow(606, 287, 676, 287); s += K.arrow(606, 367, 676, 367)
    s += K.path("M 1328,358 L 1328,728 L 348,728 L 348,324 L 362,324", K.WIRE, "a")
    s += K.tag(840, 722, "writeback value -> register file write port", K.WIRE)

    # ---------------- redirect ----------------
    s += K.path("M 930,442 L 940,442 L 940,116 L 272,116 L 272,268", K.REDIR, "r", 2.0)
    s += K.tag(548, 110, "redirect pc, flush IF/ID and ID/EX", K.REDIR)

    # ---------------- hazard unit ----------------
    s += K.box(362, 494, 224, 48, ["hazard unit", "load in EX, consumer in ID"],
               "#f6f1ff", K.STALL, size=12.5, sub_size=9.5)
    s += K.path("M 362,518 L 329,518", K.STALL, "s", 1.9, "5 3")
    s += K.path("M 586,518 L 619,518", K.STALL, "s", 1.9, "5 3")
    s += K.tag(329, 540, "freeze", K.STALL)
    s += K.tag(619, 540, "bubble", K.STALL)

    s += K.text(74, H - 26,
                "The ALU has no immediate port and no idea what an instruction format is: it takes two "
                "operands and an operation code. Picking the operands is the job of the two",
                11.5, K.MUTED)
    s += K.text(74, H - 10,
                "mux pairs in front of it, and picking the immediate already happened back in ID. "
                "Branches are resolved by a dedicated comparator, never by the ALU.",
                11.5, K.MUTED)
    return K.save(s, os.path.join(FIG, "datapath.svg"))



# =====================================================================
# 4. The predictor: gshare direction + BTB target, and the counter FSM
# =====================================================================
def predictor():
    W, H = 1180, 720
    s = K.head(W, H, "Branch predictor",
               "src/branch_predictor.v - a gshare direction predictor and a branch target buffer, "
               "both read in IF and both trained from EX")

    UPD = "#9a6b00"

    s += K.text(22, 96, "Predicting, in IF", 13.5, K.INK, weight="700")
    s += K.box(56, 150, 148, 44, "pc_fetch[9:2]", mono=True, size=12.5)
    s += K.box(56, 262, 148, 44, "gbhr[7:0]", K.ACC_F, K.ACC_S, mono=True, size=12.5)

    s += [f'<circle cx="268" cy="228" r="18" fill="{K.BOX_F}" stroke="{K.BOX_S}" stroke-width="1.6"/>']
    s += K.text(268, 234, "XOR", 9.5, K.INK, anchor="middle", weight="700")

    s += K.path("M 204,172 L 330,172", K.WIRE, "a")
    s += [f'<circle cx="232" cy="172" r="3.2" fill="{K.WIRE}"/>']
    s += K.path("M 232,172 L 232,220 L 250,220", K.WIRE, "a")
    s += K.path("M 204,284 L 232,284 L 232,236 L 250,236", K.WIRE, "a")
    s += K.path("M 286,228 L 330,228", K.WIRE, "a")

    s += K.box(330, 120, 230, 104, ["BTB   256 entries",
                                    "btb[i]        target",
                                    "btb_valid[i]  seen before",
                                    "btb_uncond[i] jal / jalr"],
               size=13, sub_size=10.5)
    s += K.box(330, 250, 230, 104, ["PHT   256 counters",
                                    "2-bit saturating",
                                    "indexed by pc XOR gbhr",
                                    "bit 1 is the prediction"],
               K.ACC_F, K.ACC_S, size=13, sub_size=10.5)

    s += K.path("M 560,148 L 1000,148", K.WIRE, "a")
    s += K.tag(770, 142, "predicted target", K.WIRE)
    s += K.path("M 560,200 L 700,200", K.WIRE, "a")
    s += K.path("M 560,302 L 640,302 L 640,248 L 700,248", K.WIRE, "a")

    s += K.box(700, 176, 236, 96, ["prediction_taken",
                                   "valid AND", "(uncond OR counter[1])"],
               size=13, sub_size=11)
    s += K.path("M 936,224 L 1000,224", K.WIRE, "a")

    s += K.path("M 268,246 L 268,372 L 970,372 L 970,300 L 1000,300", K.WIRE, "a")
    s += K.tag(610, 366, "the index itself rides the pipeline to EX", K.WIRE)

    s += K.box(1000, 128, 152, 40, "predicted_pc", mono=True, size=12)
    s += K.box(1000, 204, 152, 40, "prediction_taken", mono=True, size=11.5)
    s += K.box(1000, 280, 152, 40, "prediction_index", mono=True, size=11.5)

    s += K.text(22, 424, "Training, from EX", 13.5, K.INK, weight="700")
    s += K.box(300, 436, 560, 44,
               ["update from EX:  taken  +  target  +  the saved index  +  is_cond"],
               "#fff8e8", UPD, size=12.5)
    s += K.path("M 300,458 L 268,458 L 268,414 L 220,414 L 220,160 L 330,160",
                UPD, "c", 1.7, "5 3")
    s += K.path("M 220,290 L 330,290", UPD, "c", 1.7, "5 3")
    s += [f'<circle cx="220" cy="290" r="3.2" fill="{UPD}"/>']
    s += K.path("M 220,330 L 180,330 L 180,306", UPD, "c", 1.7, "5 3")
    s += [f'<circle cx="220" cy="330" r="3.2" fill="{UPD}"/>']
    s += K.text(880, 452, "the saved index is what trains the counter -", 11.5, K.MUTED)
    s += K.text(880, 468, "recomputing it here would use a gbhr", 11.5, K.MUTED)
    s += K.text(880, 484, "that has already moved on.", 11.5, K.MUTED)

    # ---------------- the counter itself ----------------
    s += K.text(22, 524, "What each counter does", 13.5, K.INK, weight="700")
    cy, r = 616, 40
    states = [(170, "00", "strong", "not taken"), (410, "01", "weak", "not taken"),
              (650, "10", "weak", "taken"), (890, "11", "strong", "taken")]
    for cx, bits, a, b in states:
        taken = b == "taken"
        s += [f'<circle cx="{cx}" cy="{cy}" r="{r}" '
              f'fill="{"#e3f3ea" if taken else "#fdeeee"}" '
              f'stroke="{"#1a7f4b" if taken else "#c4454a"}" stroke-width="1.8"/>']
        s += K.text(cx, cy - 8, bits, 16, K.INK, anchor="middle", mono=True, weight="700")
        s += K.text(cx, cy + 8, a, 9.5, K.MUTED, anchor="middle")
        s += K.text(cx, cy + 20, b, 9.5, K.MUTED, anchor="middle")
    for i in range(3):
        x1, x2 = states[i][0] + r, states[i + 1][0] - r
        mid = (x1 + x2) / 2
        s += K.path(f"M {x1},{cy - 14} Q {mid},{cy - 46} {x2},{cy - 14}", "#1a7f4b", None, 1.8)
        s += [f'<path d="M {x2},{cy - 14} l -9,-6 l 1,9 z" fill="#1a7f4b"/>']
        s += K.path(f"M {x2},{cy + 14} Q {mid},{cy + 46} {x1},{cy + 14}", "#c4454a", None, 1.8)
        s += [f'<path d="M {x1},{cy + 14} l 9,6 l -1,-9 z" fill="#c4454a"/>']
    s += K.text(410, cy - 54, "branch was taken  ->  count up", 11.5, "#1a7f4b", anchor="middle")
    s += K.text(650, cy + 70, "branch was not taken  ->  count down", 11.5, "#c4454a", anchor="middle")
    # saturation: the end states hold instead of running off the scale
    s += K.path(f"M 142,{cy - 28} C 112,{cy - 76} 212,{cy - 76} 192,{cy - 31}",
                "#c4454a", None, 1.7)
    s += [f'<path d="M 192,{cy - 31} l -2,-10 l 9,5 z" fill="#c4454a"/>']
    s += K.text(170, cy - 70, "stays", 9.5, "#c4454a", anchor="middle")
    s += K.path(f"M 862,{cy - 31} C 842,{cy - 76} 942,{cy - 76} 912,{cy - 28}",
                "#1a7f4b", None, 1.7)
    s += [f'<path d="M 912,{cy - 28} l 7,-8 l 1,10 z" fill="#1a7f4b"/>']
    s += K.text(890, cy - 70, "stays", 9.5, "#1a7f4b", anchor="middle")

    s += K.text(960, cy - 14, "Two bits, not one, so a single", 11.5, K.MUTED)
    s += K.text(960, cy + 2, "surprise does not flip a branch", 11.5, K.MUTED)
    s += K.text(960, cy + 18, "that is usually right. A loop", 11.5, K.MUTED)
    s += K.text(960, cy + 34, "edge costs one miss, not two.", 11.5, K.MUTED)
    return K.save(s, os.path.join(FIG, "predictor.svg"))


# =====================================================================
# 5. Measured effect of the predictor - two scales, so two charts
# =====================================================================
def perf():
    S1, S2 = "#257de0", "#f47230"          # validated categorical slots 1 and 2
    W, H = 920, 310
    s = K.head(W, H, "What the predictor is worth",
               "tests/bench_loop.s - nested loops, 632 control instructions, identical program both ways")

    def panel(x0, title, unit, rows, vmax, fmt):
        out = K.text(x0, 112, title, 13, K.INK, weight="700")
        out += K.text(x0, 130, unit, 11, K.MUTED)
        lab_w, bar_w, bh = 128, 196, 26
        for i, (name, val, col) in enumerate(rows):
            y = 152 + i * (bh + 18)
            out.extend(K.text(x0 + lab_w - 10, y + bh / 2 + 4, name, 11.5, K.INK,
                              anchor="end"))
            bx, bw = x0 + lab_w, max(3.0, bar_w * val / vmax)
            rr = min(4.0, bw / 2)
            out.append(f'<path d="M {bx},{y} L {bx + bw - rr},{y} '
                       f'Q {bx + bw},{y} {bx + bw},{y + rr} L {bx + bw},{y + bh - rr} '
                       f'Q {bx + bw},{y + bh} {bx + bw - rr},{y + bh} L {bx},{y + bh} Z" '
                       f'fill="{col}"/>')
            out.extend(K.text(bx + bw + 9, y + bh / 2 + 4, fmt(val), 12.5, K.INK,
                              mono=True, weight="700"))
        base = 152 + len(rows) * (bh + 18) - 18
        out.append(f'<line x1="{x0 + lab_w}" y1="148" x2="{x0 + lab_w}" y2="{base}" '
                   f'stroke="#c7cbd6" stroke-width="1.4"/>')
        return out

    s += panel(28, "Cycles to finish", "lower is better",
               [("gshare + BTB", 2028, S1), ("always not-taken", 3132, S2)],
               3132, lambda v: f"{v:,}")
    s += panel(488, "Branch predictions correct", "higher is better",
               [("gshare + BTB", 92.4, S1), ("always not-taken", 5.1, S2)],
               100.0, lambda v: f"{v:.1f} %")

    s += K.text(28, 272, "Same work, same answer, 1.54x faster.  CPI falls from 1.62 to 1.05.",
                12.5, K.INK, weight="600")
    s += K.text(28, 292,
                "Reproduce with ./tools/run_tests.sh - it runs the benchmark both ways and prints these numbers.",
                11.5, K.MUTED)
    return K.save(s, os.path.join(FIG, "perf.svg"))


if __name__ == "__main__":
    os.makedirs(FIG, exist_ok=True)
    for fn in (pipeline_stages, pipeline_grid, datapath, predictor, perf):
        print(" ", os.path.relpath(fn(), ROOT))
