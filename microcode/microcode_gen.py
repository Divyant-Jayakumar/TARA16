#!/usr/bin/env python3
"""TARA16 microcode generator.

Builds the control ROM (1024 words x 18 bits) from a symbolic description of
every instruction, runs consistency checks, and writes a Logisim ROM image.

ROM address (10 bits):   { Z, N, opcode[4:0], T[2:0] }
                           9  8     7..3        2..0
Control word (18 bits):

    bits   field         meaning
    [2:0]  BUS_SELECT    source driving the bus: 0 ACC, 1 ALU, 2 RF, 3 IMM, 4 IR, 5 MDR, 6 PC, 7 none
    [5:3]  BUS_LOAD      register capturing the bus: 0 MAR, 1 MDR, 2 IR, 3 PC, 4 RF, 5 ACC, 6/7 none
    6      DISABLE_BUS   bus off this cycle
    [8:7]  PC_CTRL       0 hold, 1 PC+2, 2 load PC from the bus
    9      RF_PORT_B     register file read port: 0 = port A, 1 = port B
    10     MDR_FROM_MEM  MDR input: 0 = bus, 1 = memory
    11     MEM_WRITE     write MDR to memory at MAR
    12     STATUS_WE     latch the Z/N/C/V flags
    13     ALU_A_PC      ALU A input: 0 = register file, 1 = PC
    14     RF_IDX_R7     register file index: 0 = decoded field, 1 = R7
    15     ACC_CLEAR     ACC <- 0
    16     STEP_RESET    return to T0 after this cycle
    17     HALT          freeze the T-state counter

Usage:
    python3 microcode/microcode_gen.py                      # writes microcode/control_rom.hex
    python3 microcode/microcode_gen.py --check-circuit TARA16.circ
"""
import argparse
import os
import re
import sys

# ---------------------------------------------------------------- fields
BUS_SRC = {"X": 0, "ACC": 0, "ALU": 1, "RF": 2, "IMM": 3, "IR": 4, "MDR": 5, "PC": 6, "NONE": 7}
BUS_DST = {"X": 0, "MAR": 0, "MDR": 1, "IR": 2, "PC": 3, "RF": 4, "ACC": 5, "NONE": 7}
PC_CTRL = {"HOLD": 0, "INC2": 1, "LOAD": 2}

WORD_BITS = 18
ROM_WORDS = 1024


def word(src="X", dst="X", disable=False, pc="HOLD", port_b=False,
         mdr_mem=False, mem_write=False, status_we=False, alu_a_pc=False,
         idx_r7=False, acc_clear=False, reset=False, halt=False):
    """Pack one control word from symbolic fields.

    src / dst "X" means unused (stored as 0); it only appears with the bus disabled or
    with no register capturing the bus.
    """
    w = BUS_SRC[src]
    w |= BUS_DST[dst] << 3
    w |= int(disable) << 6
    w |= PC_CTRL[pc] << 7
    w |= int(port_b) << 9
    w |= int(mdr_mem) << 10
    w |= int(mem_write) << 11
    w |= int(status_we) << 12
    w |= int(alu_a_pc) << 13
    w |= int(idx_r7) << 14
    w |= int(acc_clear) << 15
    w |= int(reset) << 16
    w |= int(halt) << 17
    return w


# ---------------------------------------------------------------- opcodes
OPCODES = {
    "NOP": 0, "HLT": 1, "MOV": 2, "LIL": 3, "LIH": 4, "LDW": 5, "STW": 6,
    "LDB": 7, "STB": 8, "ADD": 9, "SUB": 10, "ADDI": 11, "MUL": 12, "AND": 13,
    "OR": 14, "XOR": 15, "NOT": 16, "SHL": 17, "SHR": 18, "SLT": 19, "BZ": 20,
    "BN": 21, "JMP": 22, "CALL": 23, "RET": 24, "PUSH": 25, "POP": 26,
}

# ---------------------------------------------------------------- microsteps
# Every instruction starts with the same three fetch states.
FETCH = [
    word(src="PC", dst="MAR"),                        # T0: MAR <- PC
    word(disable=True, pc="INC2", mdr_mem=True),      # T1: MDR <- Mem[MAR], PC <- PC + 2
    word(src="MDR", dst="IR"),                        # T2: IR <- MDR
]

DONE = dict(disable=True, reset=True)                 # idle state that ends the instruction
STEP_RESET = word(**DONE)

# ACC <- immediate, then rd <- ALU(rd, ACC).  Used by LIL, LIH, ADDI, SHL, SHR.
IMM_OP = [word(src="IMM", dst="ACC"), word(src="ALU", dst="RF", reset=True)]
# ACC <- rsB, then rd <- ALU(rsA, ACC).  Used by the three-register ALU ops.
REG_OP = [word(src="RF", dst="ACC", port_b=True), word(src="ALU", dst="RF", reset=True)]
# Effective address: ACC <- off5, MAR <- base + ACC.
EA = [word(src="IMM", dst="ACC"), word(src="ALU", dst="MAR")]

EXECUTE = {
    "NOP":  [STEP_RESET],
    "HLT":  [word(disable=True, halt=True)],
    "MOV":  [word(src="RF", dst="RF", reset=True)],           # rd <- rs (decoder selects rs on port A)
    "LIL":  IMM_OP, "LIH": IMM_OP, "ADDI": IMM_OP, "SHL": IMM_OP, "SHR": IMM_OP,
    "LDW":  EA + [word(disable=True, mdr_mem=True), word(src="MDR", dst="RF", reset=True)],
    "LDB":  EA + [word(disable=True, mdr_mem=True), word(src="MDR", dst="RF", reset=True)],
    "STW":  EA + [word(src="RF", dst="MDR", port_b=True), word(disable=True, mem_write=True, reset=True)],
    "STB":  EA + [word(src="RF", dst="MDR", port_b=True), word(disable=True, mem_write=True, reset=True)],
    "ADD":  REG_OP, "SUB": REG_OP, "AND": REG_OP, "OR": REG_OP, "XOR": REG_OP, "SLT": REG_OP,
    "NOT":  [word(src="ALU", dst="RF", reset=True)],
    "MUL":  [STEP_RESET],                              # not implemented: treated as a no-op
    # BZ / BN: clear ACC, latch the flags of the tested register (ALU A + 0),
    # then the ROM is read again with the latched Z/N (see TAKEN below).
    "BZ":   [word(disable=True, acc_clear=True), word(disable=True, status_we=True)],
    "BN":   [word(disable=True, acc_clear=True), word(disable=True, status_we=True)],
    # Displacements are in words.  Adding the displacement to PC twice gives the x2.
    "JMP":  [word(src="IMM", dst="ACC"),
             word(src="ALU", dst="PC", pc="LOAD", alu_a_pc=True),
             word(src="ALU", dst="PC", pc="LOAD", alu_a_pc=True, reset=True)],
    "CALL": [word(src="PC", dst="RF"),                # R6 <- PC (return address); decoder forces R6
             word(src="IMM", dst="ACC"),
             word(src="ALU", dst="PC", pc="LOAD", alu_a_pc=True),
             word(src="ALU", dst="PC", pc="LOAD", alu_a_pc=True, reset=True)],
    "RET":  [word(src="RF", dst="PC", pc="LOAD", reset=True)],   # PC <- R6
    "PUSH": [word(src="ALU", dst="RF", idx_r7=True),             # R7 <- R7 - 2
             word(src="RF", dst="MAR", idx_r7=True),             # MAR <- R7
             word(src="RF", dst="MDR", port_b=True, idx_r7=True),  # MDR <- register to push
             word(disable=True, mem_write=True, idx_r7=True, reset=True)],
    "POP":  [word(src="RF", dst="MAR"),                          # MAR <- R7
             word(disable=True, mdr_mem=True),                   # MDR <- Mem[MAR]
             word(src="MDR", dst="RF"),                          # rd <- MDR
             word(src="ALU", dst="RF", idx_r7=True, reset=True)],  # R7 <- R7 + 2
}

# Taken-branch tail: ACC <- rel8, then PC <- PC + ACC twice.
TAKEN = [word(src="IMM", dst="ACC"),
         word(src="ALU", dst="PC", pc="LOAD", alu_a_pc=True),
         word(src="ALU", dst="PC", pc="LOAD", alu_a_pc=True, reset=True)]


NAMES = {v: k for k, v in OPCODES.items()}


def build():
    rom = [STEP_RESET] * ROM_WORDS
    for z in (0, 1):
        for n in (0, 1):
            for op in range(32):
                name = NAMES.get(op)
                # Unimplemented opcodes (MUL, 27..31) fetch, then do nothing.
                steps = FETCH + (EXECUTE[name] if name else [STEP_RESET])
                if (name == "BZ" and z) or (name == "BN" and n):
                    steps = steps + TAKEN
                if len(steps) > 8:
                    sys.exit("%s needs %d states, only 8 fit in T0..T7" % (name, len(steps)))
                for t, w in enumerate(steps):
                    rom[(z << 9) | (n << 8) | (op << 3) | t] = w
    return rom


# ---------------------------------------------------------------- checks
def check(rom):
    problems = []
    if len(rom) != ROM_WORDS:
        problems.append("ROM has %d words, expected %d" % (len(rom), ROM_WORDS))
    for i, w in enumerate(rom):
        if not 0 <= w < (1 << WORD_BITS):
            problems.append("word %03x does not fit in %d bits" % (i, WORD_BITS))
    names = {v: k for k, v in OPCODES.items()}
    for z in (0, 1):
        for n in (0, 1):
            for op in range(32):
                base = (z << 9) | (n << 8) | (op << 3)
                label = "%s (Z=%d N=%d)" % (names.get(op, "opcode %d" % op), z, n)
                ended = False
                for t in range(8):
                    w = rom[base + t]
                    if w & (1 << 16) or w & (1 << 17):          # STEP_RESET or HALT
                        ended = True
                        break
                if not ended:
                    problems.append("%s never asserts STEP_RESET or HALT" % label)
                if rom[base] != FETCH[0] or rom[base + 1] != FETCH[1] or rom[base + 2] != FETCH[2]:
                    problems.append("%s does not start with the common fetch" % label)
    return problems


# ---------------------------------------------------------------- output
def write_hex(rom, path):
    with open(path, "w") as f:
        f.write("v2.0 raw\n")
        for i in range(0, len(rom), 8):
            f.write(" ".join("%05x" % w for w in rom[i:i + 8]) + "\n")


def read_circuit_rom(path):
    text = open(path).read()
    m = re.search(r'<a name="contents">addr/data: 10 18\n(.*?)</a>', text, re.S)
    if not m:
        sys.exit("no 10x18 ROM found in %s" % path)
    words = []
    for tok in m.group(1).split():
        if "*" in tok:
            count, val = tok.split("*")
            words += [int(val, 16)] * int(count)
        else:
            words.append(int(tok, 16))
    return words


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--output", default=os.path.join(here, "control_rom.hex"))
    ap.add_argument("--check-circuit", metavar="CIRC",
                    help="compare the generated ROM with the ROM stored in a .circ file")
    args = ap.parse_args()

    rom = build()
    problems = check(rom)
    print("consistency checks: %s" % ("OK" if not problems else "%d problem(s)" % len(problems)))
    for p in problems:
        print("  -", p)
    if problems:
        sys.exit(1)
    write_hex(rom, args.output)
    print("wrote %s (%d words x %d bits)" % (args.output, len(rom), WORD_BITS))

    if args.check_circuit:
        stored = read_circuit_rom(args.check_circuit)
        diff = [i for i in range(ROM_WORDS) if stored[i] != rom[i]]
        if diff:
            print("circuit ROM differs in %d word(s), first at address 0x%03x" % (len(diff), diff[0]))
            sys.exit(1)
        print("matches the ROM stored in %s (0 of %d words differ)" % (args.check_circuit, ROM_WORDS))


if __name__ == "__main__":
    main()
