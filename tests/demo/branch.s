# Figure source: the predictor learning a loop.
# 12 iterations: the first few miss while the BTB and the history
# register fill, then the pattern repeats and prediction locks on.
        addi x1, x0, 12
loop:   addi x1, x1, -1
        bnez x1, loop
        addi x6, x0, 1
        sw   x6, 256(x0)        # tohost = 1, halt
