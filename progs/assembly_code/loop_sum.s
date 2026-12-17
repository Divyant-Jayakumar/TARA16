; Sum of 1..10 with a backward jump.
        LIL R0, 0           ; total
        LIL R1, 10          ; counter
.loop:
        BZ R1, .done
        ADD R0, R0, R1
        ADDI R1, -1
        JMP .loop
.done:
        HLT                 ; R0 = 55
