# TARA16: a 16-bit microcoded CPU in Logisim

A complete 16-bit processor, built from basic gates up in [Logisim-evolution](https://github.com/logisim-evolution/logisim-evolution) (v4.1.0). It has a custom instruction set (TARA), a microcoded control unit, a byte-addressable memory and an assembler that turns assembly programs into memory images you can load and run.

This was built for the **CS2310** computer architecture lab course, in a group of two (Group G10). It earned the **highest grade (S grade)**.

![TARA16 datapath](docs/images/datapath.png)

## Highlights

- **16-bit, big-endian CPU** with 8 registers (R0 to R7) and a hidden accumulator.
- **26 instructions** in 8 formats: ALU, immediates, loads and stores (word and byte), branches, jump, call and return, push and pop.
- **Microcoded control unit.** A ROM of 1024 words x 18 bits holds the control word for every opcode and step.
- **Single shared bus.** One source drives it and one register captures it each clock cycle.
- **Byte-addressable memory, built as separate even-address and odd-address RAMs**, so a byte store writes only its own byte and never disturbs its neighbour.
- **Toolchain.** A microcode generator (Python) and an assembler (Python), plus a test suite of programs with expected results.

## How it works, in brief

- **Instruction format:** every instruction is one 16-bit word. Bits `[15:11]` are the opcode and the other 11 bits depend on the format (F0 to F7).
- **Control address:** `{Z, N, opcode[4:0], T[2:0]}`, which is 10 bits. Z and N are the latched status flags and T is the step counter (T0 to T7).
- **Fetch:** the first three steps of every instruction are the same: `MAR <- PC`, `MDR <- Mem[MAR]` with `PC <- PC + 2`, then `IR <- MDR`.
- **Execute:** each instruction then takes 1 to 5 more steps, defined in the ROM.
- **Branches:** BZ and BN latch the flags of the tested register, then the ROM picks the taken or not-taken path. Distances are in words, measured from the address of the next instruction.
- **Registers with a special role:** R6 is the link register (CALL writes it, RET reads it) and R7 is the stack pointer (the stack grows down).

Full details are in [`docs/TARA16_architecture.pdf`](docs/TARA16_architecture.pdf): the circuit structure, the 18-bit control word, the step-by-step tables for every instruction and the bugs found while testing.

## Repository structure

```
TARA16/
├── README.md
├── LICENSE
├── TARA16.circ                      the processor (open in Logisim-evolution)
├── assembly_to_machine_code.py      assembler: .s file -> RAM images
├── microcode/
│   ├── microcode_gen.py             generates the control ROM contents
│   └── control_rom.hex              control ROM image (already stored in the circuit)
├── docs/
│   ├── TARA16_architecture.pdf      circuit structure, control word, T-states
│   ├── TARA16_ISA.pdf               instruction set and formats reference
│   └── images/                      circuit screenshots used in this README and the PDF
└── progs/
    ├── INDEX.md                     what each program does and its expected results
    ├── assembly_code/               input programs (.s)
    └── machine_instruction/         output images (_RAM_even.hex, _RAM_odd.hex, .lst)
```

## Circuit screenshots

| Instruction decoder | ALU |
|---|---|
| ![decoder](docs/images/decoder.png) | ![ALU](docs/images/alu.png) |

## Related tools

- [TARA CPU simulator](https://cse.iitm.ac.in/~ayon/courses/CS2300/taracpu/): run TARA programs and check expected results.
- [C to TARA assembly and machine code converter](https://cse.iitm.ac.in/~ayon/courses/CS2300/taracpu/compiler/web/): compile C into TARA assembly.

## Run a program yourself

**You need:** [Logisim-evolution 4.1.0](https://github.com/logisim-evolution/logisim-evolution/releases) and Python 3 (no extra packages).

**1. Get assembly code**
- Write TARA assembly yourself, or paste C code into the C to TARA converter above and save the assembly output.
- Save it as `progs/assembly_code/yourprog.s`.

**2. Convert it to machine code**
```
python3 assembly_to_machine_code.py progs/assembly_code/yourprog.s
```
This writes three files to `progs/machine_instruction/`:
- `yourprog_RAM_even.hex`: the bytes at even addresses (the high byte of every instruction).
- `yourprog_RAM_odd.hex`: the bytes at odd addresses (the low byte).
- `yourprog.lst`: a listing with the address and encoding of every line.

The script stops with a line number if there is an error, such as a branch that is too far or an unknown label.

**3. Load it into the processor**
1. Open `TARA16.circ` in Logisim-evolution.
2. Click the **Simulate** tab, next to **Design** at the top left.
3. In the left panel, click the arrow next to `datapath` to expand it, then double-click `memory`.
4. Right-click each RAM, choose **Load Image**, and pick the matching hex file:
   - the **left** RAM is `ram_even`, so load `yourprog_RAM_even.hex`
   - the **right** RAM is `ram_odd`, so load `yourprog_RAM_odd.hex`
5. Go back to the `datapath` view and press **Ctrl+R** to reset.
6. Turn on auto-tick with **Ctrl+K**, or step the clock by hand with **Ctrl+T**. To speed up or slow down auto-tick, change the **Auto-Tick Frequency** under the **Simulate** menu at the top.

**4. Read the result**
- The CPU stops at `HLT`. Check the register values and the RAM contents.
- Compare with `progs/INDEX.md` for the bundled programs, or with the TARA CPU simulator for your own.

**Example: `fibonacci` after it halts.** R0 = `0037` (55) and R1 = `0059` (89), as listed in `progs/INDEX.md`. The registers are shown on the right of the circuit.

![datapath after running fibonacci](docs/images/datapath_after_fibonacci.png)

The two RAMs after loading the program (left is `ram_even`, right is `ram_odd`):

![memory with the fibonacci program loaded](docs/images/memory.png)

**Tips**
- Swapping the two files scrambles every instruction. Even goes in `ram_even` and odd goes in `ram_odd`.
- The control ROM is already stored inside the circuit. You only need `microcode/control_rom.hex` if you rebuild or modify it.
- Long programs need many clock cycles (about 4 to 8 per instruction), so use auto-tick.

## Regenerating the control ROM

```
python3 microcode/microcode_gen.py
```
This rebuilds `microcode/control_rom.hex` from a symbolic description of every instruction (one entry per timing step) and runs consistency checks: every opcode starts with the common fetch and ends with a step reset or halt, and every word fits in 18 bits. To confirm it matches the ROM stored in the circuit:

```
python3 microcode/microcode_gen.py --check-circuit TARA16.circ
```

The ROM is loaded into the control ROM in Logisim the same way as a RAM image.

## Test programs

`progs/` holds programs that cover each instruction group: ALU and registers, loads and stores (including byte access at odd and even addresses), branches and loops, calls and the stack, and larger mixed programs such as sorting, recursion, GCD and primes. `progs/INDEX.md` lists the expected final registers for each one.

## Bugs found while testing

- **Byte-mode fetch bug:** the byte-access signal stayed on while the next instruction was fetched, so that instruction was read as half a word and silently became a NOP. Fixed by allowing byte mode only from step T3.
- **N flag never set:** the negative flag came from an unsigned comparison that can never be true, so BN never branched. Fixed by taking N directly from bit 15 of the result.

## Credits

- Built for the CS2310 computer architecture lab course. The ISA and assignment specification come from the course.
- Group G10: Divyant Jayakumar (CS25B024) & Gautam Suresh (CS25B026)

## License

MIT, see [LICENSE](LICENSE).
