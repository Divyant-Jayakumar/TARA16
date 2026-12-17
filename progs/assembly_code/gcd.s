; GCD(1071, 462) by repeated subtraction. Uses SLT, BZ and SUB.
        LIL R1, 0x2F
        LIH R1, 0x04        ; a = 1071
        LIL R2, 0xCE
        LIH R2, 0x01        ; b = 462
.loop:
        SUB R3, R1, R2
        BZ R3, .done        ; a == b
        SLT R4, R1, R2
        BZ R4, .agtb        ; a > b
        SUB R2, R2, R1      ; b = b - a
        JMP .loop
.agtb:
        SUB R1, R1, R2      ; a = a - b
        JMP .loop
.done:
        MOV R0, R1          ; R0 = 21
        HLT
