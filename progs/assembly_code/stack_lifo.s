; PUSH and POP are last-in first-out; the stack grows down by 2 bytes per word.
        LIL R7, 0
        LIH R7, 2           ; stack pointer = 0x0200
        LIL R1, 11
        LIL R2, 22
        LIL R3, 33
        LIL R4, 44
        PUSH R1
        PUSH R2
        PUSH R3
        PUSH R4
        LIL R1, 0           ; wipe the registers
        LIL R2, 0
        LIL R3, 0
        LIL R4, 0
        POP R5              ; 44
        POP R6              ; 33
        POP R0              ; 22
        POP R1              ; 11
        HLT                 ; R7 is back at 0x0200; mem[0x1F8..0x1FF] = 11 22 33 44
