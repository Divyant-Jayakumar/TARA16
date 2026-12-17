; SLT compares as signed numbers (0xFFFF is -1, 0x8000 is the most negative value).
        LIL R1, 0
        ADDI R1, -1         ; R1 = 0xFFFF = -1
        LIL R2, 1
        SLT R3, R1, R2      ; -1 < 1            -> 1
        SLT R4, R2, R1      ; 1 < -1            -> 0
        SLT R5, R1, R1      ; -1 < -1           -> 0
        LIL R6, 0
        LIH R6, 0x80        ; R6 = 0x8000
        SLT R0, R6, R2      ; most negative < 1 -> 1
        SLT R7, R2, R6      ; 1 < most negative -> 0
        HLT
