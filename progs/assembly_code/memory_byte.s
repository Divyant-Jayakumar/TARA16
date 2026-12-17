; Byte stores change only their own byte; LDB zero-extends; a word can start at an odd address.
        LIL R1, 0x80
        LIL R2, 0xFF
        LIH R2, 0xFF
        STW R2, [R1 + 0]    ; mem[0x80..0x81] = FF FF
        LIL R3, 0x12
        STB R3, [R1 + 1]    ; odd address: only the low byte changes -> FF 12
        LDW R4, [R1 + 0]    ; 0xFF12
        STB R3, [R1 + 2]    ; even address 0x82 (was 00 00) -> 12 00
        LDW R5, [R1 + 2]    ; 0x1200
        LDB R6, [R1 + 1]    ; 0x0012
        LDB R7, [R1 + 2]    ; 0x0012
        LDW R0, [R1 + 1]    ; word at the odd address 0x81: 12 12 -> 0x1212
        HLT
