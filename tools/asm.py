#!/usr/bin/env python3
"""Minimal RV32I assembler -> Verilog $readmemh word file.

Usage:  python3 tools/asm.py input.s output.hex
Emits one 32-bit instruction word per line, lowest address first.
Supports the RV32I subset implemented by this core, plus labels,
pseudo-instructions (nop, li, mv, j, ret) and the `.word` directive.
"""
import re
import sys

REGS = {f"x{i}": i for i in range(32)}
REGS.update({
    "zero": 0, "ra": 1, "sp": 2, "gp": 3, "tp": 4, "t0": 5, "t1": 6, "t2": 7,
    "s0": 8, "fp": 8, "s1": 9, "a0": 10, "a1": 11, "a2": 12, "a3": 13,
    "a4": 14, "a5": 15, "a6": 16, "a7": 17, "s2": 18, "s3": 19, "s4": 20,
    "s5": 21, "s6": 22, "s7": 23, "s8": 24, "s9": 25, "s10": 26, "s11": 27,
    "t3": 28, "t4": 29, "t5": 30, "t6": 31,
})

R_OPS = {  # name -> (funct7, funct3)
    "add": (0x00, 0b000), "sub": (0x20, 0b000), "sll": (0x00, 0b001),
    "slt": (0x00, 0b010), "sltu": (0x00, 0b011), "xor": (0x00, 0b100),
    "srl": (0x00, 0b101), "sra": (0x20, 0b101), "or": (0x00, 0b110),
    "and": (0x00, 0b111),
}
I_OPS = {"addi": 0b000, "slti": 0b010, "sltiu": 0b011,
         "xori": 0b100, "ori": 0b110, "andi": 0b111}
SH_OPS = {"slli": (0x00, 0b001), "srli": (0x00, 0b101), "srai": (0x20, 0b101)}
L_OPS = {"lb": 0b000, "lh": 0b001, "lw": 0b010, "lbu": 0b100, "lhu": 0b101}
S_OPS = {"sb": 0b000, "sh": 0b001, "sw": 0b010}
B_OPS = {"beq": 0b000, "bne": 0b001, "blt": 0b100,
         "bge": 0b101, "bltu": 0b110, "bgeu": 0b111}


class AsmError(Exception):
    pass


def reg(tok, line):
    t = tok.strip().lower()
    if t not in REGS:
        raise AsmError(f"line {line}: not a register: {tok!r}")
    return REGS[t]


def imm(tok, labels, pc, line, rel=False):
    t = tok.strip()
    if t in labels:
        return labels[t] - pc if rel else labels[t]
    try:
        return int(t, 0)
    except ValueError:
        raise AsmError(f"line {line}: bad immediate or unknown label: {t!r}")


def fits(v, bits, line, what):
    lo, hi = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    if not (lo <= v <= hi):
        raise AsmError(f"line {line}: {what} {v} does not fit in {bits} signed bits")


def u(v, bits):
    return v & ((1 << bits) - 1)


def parse_mem(tok, line):
    m = re.match(r"^\s*(-?\w+)\s*\(\s*(\w+)\s*\)\s*$", tok)
    if not m:
        raise AsmError(f"line {line}: expected offset(reg), got {tok!r}")
    return m.group(1), m.group(2)


def expand(mnem, args):
    """Expand pseudo-instructions into real ones."""
    if mnem == "nop":
        return [("addi", ["x0", "x0", "0"])]
    if mnem == "mv":
        return [("addi", [args[0], args[1], "0"])]
    if mnem == "j":
        return [("jal", ["x0", args[0]])]
    if mnem == "ret":
        return [("jalr", ["x0", "x1", "0"])]
    if mnem == "li":
        return [("addi", [args[0], "x0", args[1]])]
    if mnem == "beqz":
        return [("beq", [args[0], "x0", args[1]])]
    if mnem == "bnez":
        return [("bne", [args[0], "x0", args[1]])]
    return [(mnem, args)]


def tokenize(src):
    """-> list of (kind, payload, lineno); kind in {label, insn, word}"""
    out = []
    for n, raw in enumerate(src.splitlines(), 1):
        line = raw.split("#")[0].split("//")[0].strip()
        while line:
            m = re.match(r"^([A-Za-z_.][\w.]*)\s*:", line)
            if m:
                out.append(("label", m.group(1), n))
                line = line[m.end():].strip()
                continue
            if line.startswith(".word"):
                for v in line[5:].split(","):
                    out.append(("word", v.strip(), n))
                line = ""
                continue
            parts = line.split(None, 1)
            mnem = parts[0].lower()
            args = [a.strip() for a in parts[1].split(",")] if len(parts) > 1 else []
            for e in expand(mnem, args):
                out.append(("insn", e, n))
            line = ""
    return out


def assemble(src):
    items = tokenize(src)
    labels, pc = {}, 0
    for kind, payload, n in items:
        if kind == "label":
            labels[payload] = pc
        else:
            pc += 4

    words, pc = [], 0
    for kind, payload, n in items:
        if kind == "label":
            continue
        if kind == "word":
            words.append(u(int(payload, 0), 32))
            pc += 4
            continue
        mnem, args = payload
        w = encode(mnem, args, labels, pc, n)
        words.append(w)
        pc += 4
    return words


def encode(mnem, a, labels, pc, n):
    if mnem in R_OPS:
        f7, f3 = R_OPS[mnem]
        rd, rs1, rs2 = reg(a[0], n), reg(a[1], n), reg(a[2], n)
        return (f7 << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | 0b0110011
    if mnem in I_OPS:
        f3 = I_OPS[mnem]
        rd, rs1 = reg(a[0], n), reg(a[1], n)
        v = imm(a[2], labels, pc, n)
        fits(v, 12, n, "immediate")
        return (u(v, 12) << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | 0b0010011
    if mnem in SH_OPS:
        f7, f3 = SH_OPS[mnem]
        rd, rs1 = reg(a[0], n), reg(a[1], n)
        sh = imm(a[2], labels, pc, n)
        if not 0 <= sh <= 31:
            raise AsmError(f"line {n}: shift amount {sh} out of range 0..31")
        return (f7 << 25) | (sh << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | 0b0010011
    if mnem in L_OPS:
        f3 = L_OPS[mnem]
        rd = reg(a[0], n)
        off, base = parse_mem(a[1], n)
        v = imm(off, labels, pc, n)
        fits(v, 12, n, "load offset")
        return (u(v, 12) << 20) | (reg(base, n) << 15) | (f3 << 12) | (rd << 7) | 0b0000011
    if mnem in S_OPS:
        f3 = S_OPS[mnem]
        rs2 = reg(a[0], n)
        off, base = parse_mem(a[1], n)
        v = imm(off, labels, pc, n)
        fits(v, 12, n, "store offset")
        vv = u(v, 12)
        return (((vv >> 5) & 0x7F) << 25) | (rs2 << 20) | (reg(base, n) << 15) \
            | (f3 << 12) | ((vv & 0x1F) << 7) | 0b0100011
    if mnem in B_OPS:
        f3 = B_OPS[mnem]
        rs1, rs2 = reg(a[0], n), reg(a[1], n)
        v = imm(a[2], labels, pc, n, rel=True)
        if v & 1:
            raise AsmError(f"line {n}: branch offset {v} must be even")
        fits(v, 13, n, "branch offset")
        vv = u(v, 13)
        hi = (((vv >> 12) & 1) << 6) | ((vv >> 5) & 0x3F)
        lo = (((vv >> 1) & 0xF) << 1) | ((vv >> 11) & 1)
        return (hi << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (lo << 7) | 0b1100011
    if mnem == "lui" or mnem == "auipc":
        rd = reg(a[0], n)
        v = imm(a[1], labels, pc, n)
        if not 0 <= v <= 0xFFFFF:
            raise AsmError(f"line {n}: {mnem} immediate {v} out of range 0..0xFFFFF")
        op = 0b0110111 if mnem == "lui" else 0b0010111
        return (v << 12) | (rd << 7) | op
    if mnem == "jal":
        rd = reg(a[0], n)
        v = imm(a[1], labels, pc, n, rel=True)
        if v & 1:
            raise AsmError(f"line {n}: jal offset {v} must be even")
        fits(v, 21, n, "jal offset")
        vv = u(v, 21)
        enc = (((vv >> 20) & 1) << 19) | (((vv >> 1) & 0x3FF) << 9) \
            | (((vv >> 11) & 1) << 8) | ((vv >> 12) & 0xFF)
        return (enc << 12) | (rd << 7) | 0b1101111
    if mnem == "jalr":
        rd, rs1 = reg(a[0], n), reg(a[1], n)
        v = imm(a[2], labels, pc, n) if len(a) > 2 else 0
        fits(v, 12, n, "jalr offset")
        return (u(v, 12) << 20) | (rs1 << 15) | (0b000 << 12) | (rd << 7) | 0b1100111
    raise AsmError(f"line {n}: unsupported mnemonic {mnem!r}")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    pad = 0
    for a in sys.argv[1:]:
        if a.startswith("--pad="):
            pad = int(a.split("=", 1)[1])
    if len(args) != 2:
        print(__doc__)
        return 1
    src = open(args[0]).read()
    try:
        words = assemble(src)
    except AsmError as e:
        print(f"assembly error: {e}", file=sys.stderr)
        return 1
    n = len(words)
    if pad and n < pad:
        words = words + [0x00000013] * (pad - n)   # pad with NOP
    with open(args[1], "w") as f:
        for w in words:
            f.write(f"{w:08x}\n")
    print(f"{args[0]} -> {args[1]}: {n} instructions"
          + (f" (padded to {len(words)} words)" if pad else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
