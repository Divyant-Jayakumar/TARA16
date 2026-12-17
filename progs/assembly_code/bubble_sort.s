; Bubble sort of 8 signed words at 0x0100 (uses LDW, STW, SLT, BZ).
        LIL R1, 0
        LIH R1, 1           ; base = 0x0100
        LIL R2, 7           ; passes
.outer:
        BZ R2, .done
        MOV R3, R1          ; pointer
        MOV R4, R2          ; compares left in this pass
.inner:
        BZ R4, .next
        LDW R5, [R3 + 0]
        LDW R6, [R3 + 2]
        SLT R0, R6, R5      ; next < current ?
        BZ R0, .noswap
        STW R6, [R3 + 0]
        STW R5, [R3 + 2]
.noswap:
        ADDI R3, 2
        ADDI R4, -1
        JMP .inner
.next:
        ADDI R2, -1
        JMP .outer
.done:
        HLT                 ; sorted: -8 -3 0 1 2 5 7 9
.data
.org 0x100
        .word 5, -3, 9, 0, -8, 7, 2, 1
