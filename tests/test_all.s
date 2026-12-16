# =====================================================================
# Self-checking RV32I test program.
#
# Each sub-test loads its number into t0, computes a result, and
# branches to `fail` on mismatch. Reaching the end stores 1 to tohost.
# A failure stores 2 + test-number instead, so the testbench can name
# the sub-test that broke.
#
#   tohost = data memory address 0x100
# =====================================================================

        # ---- 1: ALU basics with distance-1 forwarding ----
        li    t0, 1
        addi  a0, x0, 10
        addi  a1, x0, 32
        add   a2, a0, a1            # forwards a1 from EX/MEM
        li    a3, 42
        bne   a2, a3, fail

        # ---- 2: SUB, distance-2 forwarding ----
        li    t0, 2
        sub   a2, a1, a0
        li    a3, 22
        bne   a2, a3, fail

        # ---- 3: distance-3 dependency (needs write-first regfile) ----
        li    t0, 3
        addi  s1, x0, 99
        nop
        nop
        add   a2, s1, x0            # s1 written exactly 3 instructions back
        li    a3, 99
        bne   a2, a3, fail

        # ---- 4: SLLI past bit 15 (needs a 5-bit shamt) ----
        li    t0, 4
        addi  a0, x0, 1
        slli  a2, a0, 20
        lui   a3, 0x100             # 0x00100000
        bne   a2, a3, fail

        # ---- 5: SRAI must be arithmetic ----
        li    t0, 5
        addi  a0, x0, -16
        srai  a2, a0, 2
        li    a3, -4
        bne   a2, a3, fail

        # ---- 6: SRLI must be logical ----
        li    t0, 6
        addi  a0, x0, -1
        srli  a2, a0, 28
        li    a3, 15
        bne   a2, a3, fail

        # ---- 7: SW/LW at a non-zero offset (needs imm_s) ----
        li    t0, 7
        addi  s0, x0, 64
        li    a0, 0x123
        sw    a0, 32(s0)
        lw    a2, 32(s0)
        bne   a2, a0, fail

        # ---- 8: load-use hazard, consumer immediately after ----
        li    t0, 8
        lw    a2, 32(s0)
        addi  a2, a2, 1
        li    a3, 0x124
        bne   a2, a3, fail

        # ---- 9: SB then LB, sign extended ----
        li    t0, 9
        addi  s0, x0, 128
        li    a0, -2
        sb    a0, 1(s0)
        lb    a2, 1(s0)
        li    a3, -2
        bne   a2, a3, fail

        # ---- 10: LBU, zero extended ----
        li    t0, 10
        lbu   a2, 1(s0)
        li    a3, 254
        bne   a2, a3, fail

        # ---- 11: SH then LH, sign extended ----
        li    t0, 11
        lui   a0, 0xFFFF8
        addi  a0, a0, 1             # 0xFFFF8001
        sh    a0, 2(s0)
        lh    a2, 2(s0)
        bne   a2, a0, fail

        # ---- 12: LHU, zero extended ----
        li    t0, 12
        lhu   a2, 2(s0)
        lui   a3, 0x8
        addi  a3, a3, 1             # 0x00008001
        bne   a2, a3, fail

        # ---- 13: BLTU is unsigned, so -1 is the large value ----
        li    t0, 13
        li    a0, -1
        li    a1, 1
        bltu  a0, a1, fail

        # ---- 14: BGEU ----
        li    t0, 14
        bgeu  a0, a1, ok14
        j     fail
ok14:

        # ---- 15: BLT is signed, so -1 < 1 ----
        li    t0, 15
        blt   a0, a1, ok15
        j     fail
ok15:

        # ---- 16: BGE signed, -1 >= 1 is false ----
        li    t0, 16
        bge   a0, a1, fail

        # ---- 17: LUI places the immediate in the upper 20 bits ----
        li    t0, 17
        lui   a2, 0x12345
        srli  a2, a2, 20
        li    a3, 0x123
        bne   a2, a3, fail

        # ---- 18: AUIPC must use imm_u, not imm_i ----
        li    t0, 18
        auipc a2, 0x1               # pc + 0x1000
        auipc a3, 0x0               # (pc+4) + 0
        sub   a4, a2, a3            # 0x1000 - 4
        lui   a5, 0x1
        addi  a5, a5, -4
        bne   a4, a5, fail

        # ---- 19: JAL writes pc+4 into the link register ----
        li    t0, 19
        auipc a4, 0x0               # a4 = X
        jal   ra, t19               # at X+4, link should be X+8
        j     fail
t19:
        addi  a5, a4, 8
        bne   ra, a5, fail

        # ---- 20: JALR jumps to rs1+imm and links pc+4 ----
        li    t0, 20
        auipc a4, 0x0               # a4 = Y
        addi  a4, a4, 16            # target Y+16
        jalr  ra, a4, 0             # at Y+8, link = Y+12
        j     fail                  # Y+12, skipped
t20:                                # Y+16
        addi  a5, a4, -4            # Y+12
        bne   ra, a5, fail

        # ---- 21: a 20-iteration loop, to exercise the predictor ----
        li    t0, 21
        li    a0, 0
        li    a1, 0
        li    a2, 20
loop21:
        add   a0, a0, a1
        addi  a1, a1, 1
        blt   a1, a2, loop21
        li    a3, 190               # sum 0..19
        bne   a0, a3, fail

        # ---- 22: writes to x0 are discarded ----
        li    t0, 22
        addi  x0, x0, 55
        li    a3, 0
        bne   x0, a3, fail

        # ---- 23: one JALR instruction with two different targets ----
        # The BTB caches the target from the first pass. On the second
        # pass the direction prediction is still right but the target is
        # stale, so only the target comparison in the misprediction check
        # catches it.
        li    t0, 23
        li    s4, 0
        li    s2, 0
loop23:
        beq   s2, x0, pick_a23
        li    a4, t23b
        j     do23
pick_a23:
        li    a4, t23a
do23:
        jalr  x0, a4, 0
t23a:
        addi  s4, s4, 1
        j     after23
t23b:
        addi  s4, s4, 10
after23:
        addi  s2, s2, 1
        li    a3, 2
        blt   s2, a3, loop23
        li    a3, 11                # 1 on the first pass, 10 on the second
        bne   s4, a3, fail

        # ---- all passed ----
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
