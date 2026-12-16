#!/usr/bin/env python3
"""Small SVG primitives for the diagrams in docs/fig."""

SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

INK    = "#20264a"
MUTED  = "#79819a"
BG     = "#ffffff"

BOX_F, BOX_S = "#eef1fb", "#4a5bbf"      # datapath blocks
ACC_F, ACC_S = "#fff4d6", "#d99a00"      # the branch predictor
REG_F, REG_S = "#e4e8f4", "#79819a"      # pipeline register banks
MEM_F, MEM_S = "#e8f5ee", "#1a7f4b"      # memories
MUX_F, MUX_S = "#f3f0ff", "#6d5ac7"      # multiplexers

WIRE   = "#5b6478"      # data
CTRL   = "#c2410c"      # control
FWD    = "#0f766e"      # forwarding
STALL  = "#7c3aed"      # stall
REDIR  = "#b91c1c"      # redirect / flush


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def head(w, h, title=None, subtitle=None):
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
         f'viewBox="0 0 {w} {h}" font-family="{SANS}">',
         f'<rect width="{w}" height="{h}" fill="{BG}"/>',
         '<defs>']
    for name, col in (("a", WIRE), ("c", CTRL), ("f", FWD),
                      ("s", STALL), ("r", REDIR)):
        s.append(f'<marker id="m{name}" viewBox="0 0 10 10" refX="9" refY="5" '
                 f'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
                 f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{col}"/></marker>')
    s.append('</defs>')
    if title:
        s.append(f'<text x="22" y="34" font-size="19" font-weight="700" '
                 f'fill="{INK}">{esc(title)}</text>')
    if subtitle:
        s.append(f'<text x="22" y="56" font-size="13" fill="{MUTED}">{esc(subtitle)}</text>')
    return s


def box(x, y, w, h, lines, fill=BOX_F, stroke=BOX_S, r=7, size=13,
        weight="600", mono=False, sub_size=11, sub_fill=MUTED):
    """A labelled block. `lines` is a title plus optional smaller lines."""
    if isinstance(lines, str):
        lines = [lines]
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" '
           f'fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>']
    fam = MONO if mono else SANS
    n = len(lines)
    total = size + sub_size * (n - 1) + 4 * (n - 1)
    ty = y + h / 2 - total / 2 + size - 2
    for i, ln in enumerate(lines):
        if i == 0:
            out.append(f'<text x="{x + w / 2}" y="{ty}" text-anchor="middle" '
                       f'font-family="{fam}" font-size="{size}" font-weight="{weight}" '
                       f'fill="{INK}">{esc(ln)}</text>')
            ty += sub_size + 4
        else:
            out.append(f'<text x="{x + w / 2}" y="{ty}" text-anchor="middle" '
                       f'font-family="{MONO}" font-size="{sub_size}" '
                       f'fill="{sub_fill}">{esc(ln)}</text>')
            ty += sub_size + 4
    return out


def vreg(x, y, h, label):
    """A pipeline register bank: a tall slab with vertical text."""
    w = 26
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" '
           f'fill="{REG_F}" stroke="{REG_S}" stroke-width="1.6"/>']
    cx, cy = x + w / 2, y + h / 2
    out.append(f'<text x="{cx}" y="{cy}" text-anchor="middle" '
               f'transform="rotate(-90 {cx} {cy})" font-family="{MONO}" '
               f'font-size="12" font-weight="700" fill="{INK}">{esc(label)}</text>')
    return out


def mux(x, y, h=52, w=20, label=None):
    """A trapezoid multiplexer."""
    out = [f'<path d="M {x},{y} L {x + w},{y + 9} L {x + w},{y + h - 9} L {x},{y + h} Z" '
           f'fill="{MUX_F}" stroke="{MUX_S}" stroke-width="1.5"/>']
    if label:
        out.append(f'<text x="{x + w / 2}" y="{y + h / 2 + 4}" text-anchor="middle" '
                   f'font-size="10" font-weight="700" fill="{MUX_S}">{esc(label)}</text>')
    return out


def path(d, col=WIRE, mark="a", width=1.7, dash=None):
    da = f' stroke-dasharray="{dash}"' if dash else ""
    mk = f' marker-end="url(#m{mark})"' if mark else ""
    return [f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{width}"{da}{mk} '
            f'stroke-linejoin="round" stroke-linecap="round"/>']


def arrow(x1, y1, x2, y2, col=WIRE, mark="a", width=1.7, dash=None):
    return path(f"M {x1},{y1} L {x2},{y2}", col, mark, width, dash)


def text(x, y, s, size=11, fill=INK, anchor="start", mono=False, weight="400"):
    fam = MONO if mono else SANS
    return [f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="{fam}" '
            f'font-size="{size}" font-weight="{weight}" fill="{fill}">{esc(s)}</text>']


def tag(x, y, s, col, size=10.5):
    """A small coloured caption sitting on a wire."""
    w = len(s) * size * 0.58 + 10
    return [f'<rect x="{x - w / 2}" y="{y - size + 1}" width="{w}" height="{size + 6}" '
            f'rx="3" fill="{BG}" opacity="0.92"/>',
            f'<text x="{x}" y="{y + 3}" text-anchor="middle" font-family="{MONO}" '
            f'font-size="{size}" font-weight="600" fill="{col}">{esc(s)}</text>']


def legend(x, y, items, size=11.5, gap=19):
    out = []
    for i, (col, lab) in enumerate(items):
        yy = y + i * gap
        out.append(f'<line x1="{x}" y1="{yy}" x2="{x + 26}" y2="{yy}" stroke="{col}" '
                   f'stroke-width="2.4" marker-end="url(#m{_mk(col)})"/>')
        out += text(x + 34, yy + 4, lab, size, MUTED)
    return out


def _mk(col):
    return {WIRE: "a", CTRL: "c", FWD: "f", STALL: "s", REDIR: "r"}.get(col, "a")


def save(parts, path_out):
    parts.append("</svg>")
    with open(path_out, "w") as f:
        f.write("\n".join(parts))
    return path_out
