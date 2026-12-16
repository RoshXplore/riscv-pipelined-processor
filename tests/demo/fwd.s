# Figure source: operand forwarding.
# Each instruction needs a result the one before it has not written back yet.
        addi x1, x0, 10         # x1 = 10
        addi x2, x1, 5          # needs x1, distance 1 -> forward EX/MEM
        add  x3, x1, x2         # needs x2 (dist 1) and x1 (dist 2 -> MEM/WB)
        sub  x4, x3, x1         # needs x3 (dist 1) and x1 (dist 3 -> regfile)
        addi x6, x0, 1
        sw   x6, 256(x0)        # tohost = 1, halt
