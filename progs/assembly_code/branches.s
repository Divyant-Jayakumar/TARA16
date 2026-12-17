; BZ and BN, taken and not taken. Every skipped instruction writes its own register,
; so a wrong branch is visible at the end.
        LIL R1, 0           ; zero
        LIL R2, 5           ; positive
        LIL R3, 0
        ADDI R3, -3         ; negative (0xFFFD)
        BZ R1, .a           ; taken
        LIL R4, 0xEE        ; skipped, R4 stays 0
.a:
        BZ R2, .b           ; not taken
        LIL R5, 1           ; runs
.b:
        BN R3, .c           ; taken
        LIL R6, 0xEE        ; skipped, R6 stays 0
.c:
        BN R2, .d           ; not taken (positive)
        LIL R7, 2           ; runs
.d:
        BN R1, .e           ; not taken (zero is not negative)
        LIL R0, 3           ; runs
.e:
        HLT
