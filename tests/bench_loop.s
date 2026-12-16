# =====================================================================
# Branch-prediction benchmark: nested loops, 630 conditional branches.
# The inner branch is taken 19 times out of 20, which is exactly the
# pattern a gshare predictor should learn almost perfectly.
# Result is checked, so a fast wrong answer still reports FAIL.
# =====================================================================
        li    t0, 1
        li    s0, 0                 # accumulator
        li    s1, 0                 # i
        li    s2, 30                # outer count
outer:
        li    s3, 0                 # j
        li    s4, 20                # inner count
inner:
        add   s0, s0, s3
        addi  s3, s3, 1
        blt   s3, s4, inner
        addi  s1, s1, 1
        blt   s1, s2, outer

        lui   a3, 0x1
        addi  a3, a3, 0x644         # 30 * (0+..+19) = 5700 = 0x1644
        bne   s0, a3, fail

        li    t1, 1
        addi  t2, x0, 0x100
        sw    t1, 0(t2)
halt_pass:
        j     halt_pass
fail:
        addi  t1, t0, 2
        addi  t2, x0, 0x100
        sw    t1, 0(t2)
halt_fail:
        j     halt_fail
