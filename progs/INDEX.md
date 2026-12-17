# Test programs

Each program is in `assembly_code/`; the generated RAM images and listing are in `machine_instruction/`.
Load `<name>_RAM_even.hex` into `ram_even` and `<name>_RAM_odd.hex` into `ram_odd`, reset, run until HLT, then compare with the table.

The expected values come from the instruction-level model built into `assembly_to_machine_code.py` (run it with `--run`). It follows the instruction set, and each result was also worked out by hand from the program.

| Program | Group | What it checks | Expected at HLT |
|---|---|---|---|
| `alu_basic` | ALU | 16-bit wraparound, AND, OR, XOR, NOT, SUB | R0=8000 R1=7FFF R2=0001 R3=8000 R4=8002 R6=FFFF R7=FFFE; PC=0014; 10 instructions |
| `slt_signed` | ALU | SLT compares as signed numbers (-1 < 1, 0x8000 is the smallest value) | R0=0001 R1=FFFF R2=0001 R3=0001 R6=8000; PC=0016; 11 instructions |
| `shifts_immediates` | ALU | LIL zero-extends, LIH keeps the low byte, ADDI sign-extends, SHL, logical SHR | R0=FFFB R1=1234 R2=2340 R3=0123 R5=0101 R6=00C8; PC=001E; 15 instructions |
| `memory_word` | Memory | STW and LDW with offsets 0, 2 and 30, big-endian byte order checked with LDB | R0=00AB R1=0080 R2=ABCD R3=1234 R4=ABCD R5=1234 R6=1234 R7=00CD; PC=001C; 14 instructions; mem[0x0080..]: AB CD 12 34 00 00 00 00 |
| `memory_byte` | Memory | STB changes only its own byte, LDB zero-extends, word access at an odd address | R0=1212 R1=0080 R2=FFFF R3=0012 R4=FF12 R5=1200 R6=0012 R7=0012; PC=001A; 13 instructions; mem[0x0080..]: FF 12 12 00 |
| `branches` | Branches | BZ and BN taken and not taken, with a poison instruction for every branch | R0=0003 R2=0005 R3=FFFD R5=0001 R7=0002; PC=001E; 13 instructions |
| `loop_sum` | Branches | Backward JMP and BZ loop: 1 + 2 + ... + 10 | R0=0037; PC=000E; 44 instructions |
| `multiply` | Branches | 123 x 45 by repeated addition | R0=159F R1=007B; PC=0010; 185 instructions |
| `call_nested` | Calls and stack | Nested CALL and RET, R6 saved on the stack | R0=0070 R6=0008 R7=0200; PC=000A; 13 instructions |
| `stack_lifo` | Calls and stack | PUSH and POP are last-in first-out; stack layout in memory | R0=0016 R1=000B R5=002C R6=0021 R7=0200; PC=0026; 19 instructions; mem[0x01F8..]: 00 2C 00 21 00 16 00 0B |
| `recursion_sum` | Calls and stack | Recursive sum(10), each level saves R6 and n | R0=0037 R1=000A R6=0008 R7=0200; PC=000A; 97 instructions |
| `gcd` | Mixed | GCD(1071, 462) by subtraction | R0=0015 R1=0015 R2=0015; PC=001C; 74 instructions |
| `bubble_sort` | Mixed | Bubble sort of 8 signed words | R1=0100 R3=0102 R5=FFF8 R6=FFFD; PC=0026; 301 instructions; mem[0x0100..]: FF F8 FF FD 00 00 00 01 00 02 00 05 00 07 00 09 |
| `string_reverse` | Mixed | In-place string reversal with LDB and STB | R1=0105 R2=0105 R4=0031 R5=0020; PC=001C; 52 instructions; mem[0x0100..]: 21 55 50 43 20 36 31 41 52 41 54 00 |
| `fibonacci` | Mixed | Compiler output (C to TARA): 10th Fibonacci number with a crt0 and a stack | R0=0037 R1=0059 R6=0006 R7=05FE; PC=0008; 73 instructions |

Registers not listed are 0. `PC` is the address after the HLT.
