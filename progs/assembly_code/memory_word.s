; Word loads and stores with offsets 0, 2 and 30. Memory is big-endian:
; the high byte of a word sits at the lower address.
        LIL R1, 0x80        ; base address
        LIL R2, 0xCD
        LIH R2, 0xAB        ; R2 = 0xABCD
        STW R2, [R1 + 0]
        LIL R3, 0x34
        LIH R3, 0x12        ; R3 = 0x1234
        STW R3, [R1 + 2]
        STW R3, [R1 + 30]   ; largest offset (off5 = 30)
        LDW R4, [R1 + 0]
        LDW R5, [R1 + 2]
        LDW R6, [R1 + 30]
        LDB R0, [R1 + 0]    ; 0xAB: high byte is at the lower address
        LDB R7, [R1 + 1]    ; 0xCD
        HLT
