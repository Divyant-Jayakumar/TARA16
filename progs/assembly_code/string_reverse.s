; Reverse an 11-byte string in place with LDB and STB (touches odd and even addresses).
        LIL R1, 0
        LIH R1, 1           ; start = 0x0100
        LIL R2, 10
        ADD R2, R1, R2      ; end = 0x010A
.loop:
        SLT R3, R1, R2
        BZ R3, .done
        LDB R4, [R1 + 0]
        LDB R5, [R2 + 0]
        STB R5, [R1 + 0]
        STB R4, [R2 + 0]
        ADDI R1, 1
        ADDI R2, -1
        JMP .loop
.done:
        HLT                 ; "TARA16 CPU!" becomes "!UPC 61ARAT"
.data
.org 0x100
        .ascii "TARA16 CPU!"
