; ALU basics: 16-bit wraparound, AND / OR / XOR / NOT.
        LIL R1, 0xFF
        LIH R1, 0x7F        ; R1 = 0x7FFF (largest positive number)
        LIL R2, 1
        ADD R3, R1, R2      ; 0x7FFF + 1 wraps to 0x8000
        SUB R4, R2, R1      ; 1 - 0x7FFF = 0x8002
        AND R5, R1, R3      ; 0x7FFF & 0x8000 = 0
        OR  R6, R1, R3      ; 0xFFFF
        XOR R0, R1, R6      ; 0x7FFF ^ 0xFFFF = 0x8000
        NOT R7, R2          ; ~1 = 0xFFFE
        HLT
