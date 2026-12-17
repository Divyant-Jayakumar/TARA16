; Immediates and shifts: LIL zero-extends, LIH keeps the low byte, ADDI sign-extends, SHR is logical.
        LIL R1, 0x34
        LIH R1, 0x12        ; R1 = 0x1234
        MOV R2, R1
        SHL R2, 4           ; 0x2340
        MOV R3, R1
        SHR R3, 4           ; 0x0123
        MOV R4, R1
        SHL R4, 15          ; only the lowest bit reaches the top: 0x0000
        LIL R5, 0x80
        LIH R5, 0x80        ; 0x8080
        SHR R5, 7           ; logical shift (no sign copy): 0x0101
        LIL R6, 200         ; zero-extended: 0x00C8
        LIL R0, 5
        ADDI R0, -10        ; 5 - 10 = 0xFFFB
        HLT
