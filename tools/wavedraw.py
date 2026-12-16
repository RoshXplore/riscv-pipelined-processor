#!/usr/bin/env python3
"""Render a simulation trace as a clean SVG timing diagram.

Input is the per-cycle trace the testbench prints with TRACE=1:

    c4 pc=00000010 instr=10602023  fwd=1000 stall=0 mispred=1  wb[x1]=0000000c en=1

Nothing here is hand-drawn: every value in the output figure comes
straight out of the simulator.
"""
import re

# ---------------------------------------------------------------- style
BG      = "#ffffff"
GRID    = "#e8eaf0"
RULE    = "#c7cbd6"
LABEL   = "#39404f"
MUTED   = "#8b93a3"
CLK     = "#5b6478"
BUS_F   = "#eef1fb"
BUS_S   = "#4a5bbf"
BUS_T   = "#20264a"
HI_F    = "#fff3cd"
HI_S    = "#e0a800"
ON      = "#1a7f4b"
ON_F    = "#e3f5eb"
OFF     = "#9aa2b1"
BAND    = "#fdf6e3"
FONT    = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
SANS    = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

CW      = 78     # cycle width
LW      = 152    # label column width
RH      = 30     # row height
PAD     = 14


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


# ------------------------------------------------------------ disassembly
R_F = {(0x00, 0): "add", (0x20, 0): "sub", (0x00, 1): "sll", (0x00, 2): "slt",
       (0x00, 3): "sltu", (0x00, 4): "xor", (0x00, 5): "srl", (0x20, 5): "sra",
       (0x00, 6): "or", (0x00, 7): "and"}
I_F = {0: "addi", 2: "slti", 3: "sltiu", 4: "xori", 6: "ori", 7: "andi"}
L_F = {0: "lb", 1: "lh", 2: "lw", 4: "lbu", 5: "lhu"}
S_F = {0: "sb", 1: "sh", 2: "sw"}
B_F = {0: "beq", 1: "bne", 4: "blt", 5: "bge", 6: "bltu", 7: "bgeu"}


def sext(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


def disasm(word):
    """Disassemble the RV32I subset this core implements."""
    if word == 0x00000013:
        return "nop"
    op = word & 0x7f
    rd = (word >> 7) & 0x1f
    f3 = (word >> 12) & 7
    rs1 = (word >> 15) & 0x1f
    rs2 = (word >> 20) & 0x1f
    f7 = (word >> 25) & 0x7f
    if op == 0x33:
        return f"{R_F.get((f7, f3), '?')} x{rd},x{rs1},x{rs2}"
    if op == 0x13:
        if f3 in (1, 5):
            m = "slli" if f3 == 1 else ("srai" if f7 == 0x20 else "srli")
            return f"{m} x{rd},x{rs1},{rs2}"
        return f"{I_F.get(f3, '?')} x{rd},x{rs1},{sext(word >> 20, 12)}"
    if op == 0x03:
        return f"{L_F.get(f3, '?')} x{rd},{sext(word >> 20, 12)}(x{rs1})"
    if op == 0x23:
        i = ((word >> 25) << 5) | rd
        return f"{S_F.get(f3, '?')} x{rs2},{sext(i, 12)}(x{rs1})"
    if op == 0x63:
        i = (((word >> 31) & 1) << 12) | (((word >> 7) & 1) << 11) | \
            (((word >> 25) & 0x3f) << 5) | (((word >> 8) & 0xf) << 1)
        return f"{B_F.get(f3, '?')} x{rs1},x{rs2},{sext(i, 13)}"
    if op == 0x37:
        return f"lui x{rd},0x{word >> 12:x}"
    if op == 0x17:
        return f"auipc x{rd},0x{word >> 12:x}"
    if op == 0x6f:
        return f"jal x{rd}"
    if op == 0x67:
        return f"jalr x{rd},x{rs1}"
    return f".word 0x{word:08x}"


TRACE_RE = re.compile(
    r"c(?P<cyc>\d+) pc=(?P<pc>[0-9a-f]+) instr=(?P<instr>[0-9a-f]+)\s+"
    r"fwd=(?P<fa>[01]{2})(?P<fb>[01]{2}) stall=(?P<stall>[01]) "
    r"mispred=(?P<mis>[01])\s+wb\[x(?P<rd>\d+)\]=(?P<wb>[0-9a-f]+) en=(?P<en>[01])")


def parse(text):
    out = []
    for line in text.splitlines():
        m = TRACE_RE.match(line.strip())
        if m:
            d = m.groupdict()
            out.append({
                "cyc": int(d["cyc"]), "pc": int(d["pc"], 16),
                "instr": int(d["instr"], 16), "fa": d["fa"], "fb": d["fb"],
                "stall": d["stall"] == "1", "mis": d["mis"] == "1",
                "rd": int(d["rd"]), "wb": int(d["wb"], 16), "en": d["en"] == "1",
            })
    return out


# ----------------------------------------------------------------- drawing
def _clk(x0, y, n):
    """A real square clock, one period per cycle."""
    h, lo = y + 6, y + RH - 10
    pts = [(x0, lo)]
    for i in range(n):
        a = x0 + i * CW
        pts += [(a, h), (a + CW / 2, h), (a + CW / 2, lo), (a + CW, lo)]
    d = "M " + " L ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    return f'<path d="{d}" fill="none" stroke="{CLK}" stroke-width="1.4"/>'


def _bus(x0, y, rows, key, fmt, highlight=None):
    """Bus row: one hexagon per run of equal values."""
    out, i, n = [], 0, len(rows)
    while i < n:
        j = i
        while j + 1 < n and fmt(rows[j + 1]) == fmt(rows[i]):
            j += 1
        a, b = x0 + i * CW, x0 + (j + 1) * CW
        t, bo, k = y + 5, y + RH - 7, 5
        hl = highlight and highlight(rows[i])
        f, s = (HI_F, HI_S) if hl else (BUS_F, BUS_S)
        d = (f"M {a:.1f},{(t + bo) / 2:.1f} L {a + k:.1f},{t:.1f} "
             f"L {b - k:.1f},{t:.1f} L {b:.1f},{(t + bo) / 2:.1f} "
             f"L {b - k:.1f},{bo:.1f} L {a + k:.1f},{bo:.1f} Z")
        out.append(f'<path d="{d}" fill="{f}" stroke="{s}" stroke-width="1.1"/>')
        label = esc(fmt(rows[i]))
        avail = b - a - 10
        size = 11.5 if len(label) * 7.2 <= avail else max(8.5, avail / (len(label) * 0.62))
        out.append(f'<text x="{(a + b) / 2:.1f}" y="{(t + bo) / 2 + 4:.1f}" '
                   f'text-anchor="middle" font-family="{FONT}" font-size="{size:.1f}" '
                   f'fill="{BUS_T}">{label}</text>')
        i = j + 1
    return "".join(out)


def _bit(x0, y, rows, key):
    """Single-bit row drawn as a proper digital waveform."""
    hi, lo = y + 7, y + RH - 9
    pts, prev = [], None
    for i, r in enumerate(rows):
        v = bool(r[key])
        lvl = hi if v else lo
        x = x0 + i * CW
        if prev is not None and prev != lvl:
            pts.append((x, prev))
        pts.append((x, lvl))
        pts.append((x + CW, lvl))
        prev = lvl
    d = "M " + " L ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    out = [f'<path d="{d}" fill="none" stroke="{ON}" stroke-width="1.8"/>']
    for i, r in enumerate(rows):          # shade the asserted cycles
        if r[key]:
            out.insert(0, f'<rect x="{x0 + i * CW:.1f}" y="{hi:.1f}" width="{CW}" '
                          f'height="{lo - hi:.1f}" fill="{ON_F}"/>')
    return "".join(out)


def render(rows, signals, title, subtitle="", notes=(), bands=()):
    """rows: trace dicts. signals: list of (label, kind, fmt_or_key, highlight)."""
    n = len(rows)
    x0 = LW
    head = 46 if subtitle else 32
    ruler = 22
    body = RH * (len(signals) + 1)                     # +1 for the clock row
    note_h = 20 * len(notes) + (12 if notes else 0)
    W = LW + n * CW + PAD * 2
    H = head + ruler + body + note_h + PAD * 2

    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
         f'viewBox="0 0 {W} {H}" font-family="{SANS}">',
         f'<rect width="{W}" height="{H}" fill="{BG}"/>']

    s.append(f'<text x="{PAD}" y="{PAD + 16}" font-size="15" font-weight="600" '
             f'fill="{LABEL}">{esc(title)}</text>')
    if subtitle:
        s.append(f'<text x="{PAD}" y="{PAD + 34}" font-size="12" fill="{MUTED}">'
                 f'{esc(subtitle)}</text>')

    gx, gy = PAD + x0, PAD + head
    # shaded regions of interest, drawn under everything
    for b0, b1, _lab in bands:
        i0 = next((i for i, r in enumerate(rows) if r["cyc"] == b0), None)
        i1 = next((i for i, r in enumerate(rows) if r["cyc"] == b1), None)
        if i0 is None or i1 is None:
            continue
        s.append(f'<rect x="{gx + i0 * CW}" y="{gy}" width="{(i1 - i0 + 1) * CW}" '
                 f'height="{ruler + body}" fill="{BAND}"/>')

    # cycle ruler
    for i, r in enumerate(rows):
        s.append(f'<text x="{gx + i * CW + CW / 2}" y="{gy + 15}" text-anchor="middle" '
                 f'font-family="{FONT}" font-size="10.5" fill="{MUTED}">{r["cyc"]}</text>')
    s.append(f'<text x="{PAD + x0 - 10}" y="{gy + 15}" text-anchor="end" '
             f'font-size="10.5" fill="{MUTED}">cycle</text>')
    for i in range(n + 1):
        s.append(f'<line x1="{gx + i * CW}" y1="{gy + ruler}" x2="{gx + i * CW}" '
                 f'y2="{gy + ruler + body}" stroke="{GRID}" stroke-width="1"/>')

    y = gy + ruler
    s.append(f'<text x="{PAD + x0 - 10}" y="{y + RH / 2 + 4}" text-anchor="end" '
             f'font-family="{FONT}" font-size="11.5" fill="{LABEL}">clk</text>')
    s.append(_clk(gx, y, n))
    y += RH

    for label, kind, spec, hl in signals:
        s.append(f'<line x1="{PAD + x0}" y1="{y}" x2="{gx + n * CW}" y2="{y}" '
                 f'stroke="{GRID}" stroke-width="1"/>')
        s.append(f'<text x="{PAD + x0 - 10}" y="{y + RH / 2 + 4}" text-anchor="end" '
                 f'font-family="{FONT}" font-size="11.5" fill="{LABEL}">{esc(label)}</text>')
        s.append(_bus(gx, y, rows, spec, spec, hl) if kind == "bus"
                 else _bit(gx, y, rows, spec))
        y += RH

    s.append(f'<line x1="{PAD + x0}" y1="{y}" x2="{gx + n * CW}" y2="{y}" '
             f'stroke="{RULE}" stroke-width="1"/>')

    ny = y + 24
    for txt in notes:
        s.append(f'<text x="{PAD}" y="{ny}" font-size="11.5" fill="{MUTED}">{esc(txt)}</text>')
        ny += 20

    s.append("</svg>")
    return "\n".join(s)
