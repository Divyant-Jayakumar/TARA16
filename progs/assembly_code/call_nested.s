; Nested calls. R6 holds only one return address, so 'outer' saves it on the stack
; before calling 'inner' and restores it before its own RET.
        LIL R7, 0
        LIH R7, 2           ; stack pointer = 0x0200
        LIL R0, 1
        CALL outer
        HLT
outer:
        PUSH R6
        ADDI R0, 1
        CALL inner
        ADDI R0, 100
        POP R6
        RET
inner:
        ADDI R0, 10
        RET                 ; R0 = 1 + 1 + 10 + 100 = 112
