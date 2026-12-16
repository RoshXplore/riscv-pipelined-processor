# Figure source: the load-use interlock.
        addi x1, x0, 32
        addi x2, x0, 42
        sw   x2, 0(x1)          # mem[32] = 42
        lw   x3, 0(x1)          # x3 = 42, ready only at the end of MEM
        addi x4, x3, 1          # needs x3 one cycle too early -> 1-cycle stall
        add  x5, x4, x4
        addi x6, x0, 1
        sw   x6, 256(x0)
