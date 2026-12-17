; 123 * 45 by repeated addition (TARA16 has no hardware multiplier).
        LIL R1, 123
        LIL R2, 45
        LIL R0, 0
.loop:
        BZ R2, .done
        ADD R0, R0, R1
        ADDI R2, -1
        JMP .loop
.done:
        HLT                 ; R0 = 5535 = 0x159F
