; Recursive sum(n) = n + sum(n-1), with n = 10. Each level saves R6 and n on the stack.
        LIL R7, 0
        LIH R7, 2           ; stack pointer = 0x0200
        LIL R0, 10
        CALL sum
        HLT                 ; R0 = 55
sum:
        BZ R0, .base
        PUSH R6
        PUSH R0
        ADDI R0, -1
        CALL sum
        POP R1              ; n
        ADD R0, R0, R1
        POP R6
.base:
        RET
