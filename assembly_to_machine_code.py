#!/usr/bin/env python3
"""TARA16 assembler: turns a TARA assembly file into Logisim RAM images.

    python3 assembly_to_machine_code.py progs/assembly_code/fibonacci.s

writes, into progs/machine_instruction/ (a sibling of assembly_code/):

    fibonacci_RAM_even.hex   bytes at even addresses  -> load into ram_even
    fibonacci_RAM_odd.hex    bytes at odd addresses   -> load into ram_odd
    fibonacci.lst            listing: address, machine word, source line

If the input is not inside an assembly_code/ folder, the files go next to it
(or to the folder given with --outdir).

Options:
    --run          also run the program on a built-in model of the processor
                   and print the registers when it halts
    --dump A:N     with --run, print N words of memory starting at address A
    --outdir DIR   write the output files to DIR
    --map          print the symbol table

Instruction syntax (case-insensitive; ';' starts a comment):

    NOP | HLT | RET
    ADD/SUB/AND/OR/XOR/SLT  rd, ra, rb
    MOV/NOT                 rd, rs
    LIL/LIH/ADDI/SHL/SHR    rd, imm8
    LDW/STW/LDB/STB         rd, [rbase + off5]     (also: rd, rbase, off5 or rd, off5(rbase))
    BZ/BN                   rt, target             (target: label, or a plain word distance)
    JMP/CALL                target
    PUSH/POP                r

Pseudo-instructions:  LA rd, label  (LIL + LIH)   and   LI rd, imm16  (LIL + LIH).
Directives: .text .data .init .org .align .word .byte .ascii .asciz .space .equ
            (.chunk and .keep are accepted and ignored).
Sections are placed in the order .init, .text, .data.  Expressions may use + - * / << >>
parentheses, labels, .equ names, lo(x) and hi(x).

Branch and jump distances are in words, measured from the address of the NEXT
instruction (PC_next), so  target = PC_next + 2 * distance.
"""
import argparse
import os
import re
import sys

OPCODES = {
    "NOP": 0, "HLT": 1, "MOV": 2, "LIL": 3, "LIH": 4, "LDW": 5, "STW": 6,
    "LDB": 7, "STB": 8, "ADD": 9, "SUB": 10, "ADDI": 11, "MUL": 12, "AND": 13,
    "OR": 14, "XOR": 15, "NOT": 16, "SHL": 17, "SHR": 18, "SLT": 19, "BZ": 20,
    "BN": 21, "JMP": 22, "CALL": 23, "RET": 24, "PUSH": 25, "POP": 26,
}
FORMAT = {
    "NOP": "F0", "HLT": "F0", "RET": "F0",
    "ADD": "F1", "SUB": "F1", "AND": "F1", "OR": "F1", "XOR": "F1", "SLT": "F1",
    "MOV": "F2", "NOT": "F2",
    "LIL": "F3", "LIH": "F3", "ADDI": "F3", "SHL": "F3", "SHR": "F3",
    "LDW": "F4", "STW": "F4", "LDB": "F4", "STB": "F4",
    "BZ": "F5", "BN": "F5", "JMP": "F6", "CALL": "F6", "PUSH": "F7", "POP": "F7",
}
MEM_SIZE = 1 << 16


class AsmError(Exception):
    pass


# ------------------------------------------------------------ expressions
def eval_expr(text, symbols, line_no, allow_undefined=False):
    """Evaluate an integer expression; names are looked up in `symbols`."""
    src = text.strip()
    if not src:
        raise AsmError("line %d: missing value" % line_no)

    def repl_char(m):
        return str(ord(m.group(1)))
    src = re.sub(r"'(.)'", repl_char, src)

    def repl_name(m):
        name = m.group(0)
        if name.lower() in ("lo", "hi"):
            return name.lower()
        if name in symbols:
            return str(symbols[name])
        if re.fullmatch(r"0[xX][0-9a-fA-F]+|0[bB][01]+|\d+", name):
            return name
        if allow_undefined:
            return "0"
        raise AsmError("line %d: undefined symbol '%s'" % (line_no, name))

    src = re.sub(r"[A-Za-z_.$][\w.$]*|0[xX][0-9a-fA-F]+|0[bB][01]+|\d+", repl_name, src)
    if not re.fullmatch(r"[\w\s+\-*/()<>&|^~%]*", src):
        raise AsmError("line %d: bad expression '%s'" % (line_no, text))
    try:
        return int(eval(src, {"__builtins__": {}},
                        {"lo": lambda v: v & 0xFF, "hi": lambda v: (v >> 8) & 0xFF}))
    except Exception:
        raise AsmError("line %d: bad expression '%s'" % (line_no, text))


def parse_reg(tok, line_no):
    m = re.fullmatch(r"[rR]([0-7])", tok.strip())
    if not m:
        raise AsmError("line %d: expected a register R0..R7, got '%s'" % (line_no, tok.strip()))
    return int(m.group(1))


def split_operands(text):
    """Split on commas that are not inside brackets or parentheses."""
    out, depth, cur = [], 0, ""
    for ch in text:
        if ch in "[(":
            depth += 1
        elif ch in "])":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


# ------------------------------------------------------------ parsing
class Item:
    """One thing that occupies memory: an instruction (2 bytes) or data."""
    def __init__(self, kind, line_no, text, section):
        self.kind = kind          # "ins" or "data"
        self.line_no = line_no
        self.text = text
        self.section = section
        self.addr = 0
        self.size = 0
        self.mnemonic = None
        self.operands = []
        self.data = b""           # for directives, resolved in pass 2
        self.directive = None


def strip_comment(line):
    out, in_str, i = "", False, 0
    while i < len(line):
        ch = line[i]
        if in_str:
            out += ch
            if ch == "\\":
                out += line[i + 1:i + 2]
                i += 1
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
            out += ch
        elif ch in ";#" or line.startswith("//", i):
            break
        else:
            out += ch
        i += 1
    return out.strip()


def unescape(s):
    return bytes(s, "utf-8").decode("unicode_escape").encode("latin-1")


def parse(source):
    items, labels_at, symbols = [], [], {}
    section = ".text"
    sec_order = {".init": 0, ".text": 1, ".data": 2}
    pending_labels = []
    for line_no, raw in enumerate(source.splitlines(), 1):
        line = strip_comment(raw)
        while True:                           # leading labels
            m = re.match(r"^([A-Za-z_.$][\w.$]*)\s*:\s*(.*)$", line)
            if not m:
                break
            pending_labels.append((m.group(1), line_no))
            line = m.group(2)
        if not line:
            continue
        head, _, rest = line.partition(" ")
        head = head.strip()
        rest = rest.strip()
        if head.startswith("."):
            d = head.lower()
            if d in (".text", ".data", ".init"):
                section = d
                continue
            if d in (".chunk", ".keep", ".globl", ".global", ".section", ".type", ".size"):
                continue
            if d == ".equ" or d == ".set":
                parts = split_operands(rest)
                if len(parts) != 2:
                    raise AsmError("line %d: .equ needs a name and a value" % line_no)
                symbols[parts[0]] = ("EQU", parts[1], line_no)
                continue
            it = Item("data", line_no, raw.rstrip(), section)
            it.directive = d
            it.operands = split_operands(rest) if d not in (".ascii", ".asciz") else [rest]
            for name, ln in pending_labels:
                labels_at.append((name, ln, it))
            pending_labels = []
            items.append(it)
            continue
        it = Item("ins", line_no, raw.rstrip(), section)
        it.mnemonic = head.upper()
        it.operands = split_operands(rest)
        for name, ln in pending_labels:
            labels_at.append((name, ln, it))
        pending_labels = []
        items.append(it)
    if pending_labels:                        # labels at the very end
        it = Item("data", pending_labels[-1][1], "", section)
        it.directive = ".space"
        it.operands = ["0"]
        for name, ln in pending_labels:
            labels_at.append((name, ln, it))
        items.append(it)
    return items, labels_at, symbols, sec_order


def ins_size(it):
    m = it.mnemonic
    if m in ("LA", "LI"):
        return 4
    if m in OPCODES:
        return 2
    raise AsmError("line %d: unknown instruction '%s'" % (it.line_no, m))


def data_size(it, symbols):
    d, ops = it.directive, it.operands
    ln = it.line_no
    if d == ".word":
        return 2 * len(ops)
    if d == ".byte":
        return len(ops)
    if d in (".ascii", ".asciz"):
        m = re.fullmatch(r'"(.*)"', ops[0].strip())
        if not m:
            raise AsmError("line %d: %s needs a quoted string" % (ln, d))
        return len(unescape(m.group(1))) + (1 if d == ".asciz" else 0)
    if d == ".space":
        return eval_expr(ops[0], symbols, ln)
    if d in (".org", ".align"):
        return 0
    raise AsmError("line %d: unknown directive '%s'" % (ln, d))


def layout(items, labels_at, equs, sec_order):
    """Pass 1: assign addresses and collect labels."""
    symbols = {}
    for name, (_, expr, ln) in equs.items():
        symbols[name] = eval_expr(expr, symbols, ln)
    ordered = sorted(range(len(items)), key=lambda i: (sec_order[items[i].section], i))
    addr = 0
    for i in ordered:
        it = items[i]
        if it.kind == "data" and it.directive == ".org":
            target = eval_expr(it.operands[0], symbols, it.line_no)
            if target < addr:
                raise AsmError("line %d: .org 0x%X is below the current address 0x%X"
                               % (it.line_no, target, addr))
            addr = target
        if it.kind == "data" and it.directive == ".align":
            a = eval_expr(it.operands[0], symbols, it.line_no)
            if a <= 0:
                raise AsmError("line %d: bad alignment" % it.line_no)
            addr = (addr + a - 1) // a * a
        if it.kind == "ins" and addr % 2:
            raise AsmError("line %d: instruction at odd address 0x%04X" % (it.line_no, addr))
        it.addr = addr
        it.size = ins_size(it) if it.kind == "ins" else data_size(it, symbols)
        addr += it.size
        if addr > MEM_SIZE:
            raise AsmError("line %d: program does not fit in 64 KiB" % it.line_no)
    for name, ln, it in labels_at:
        if name in symbols:
            raise AsmError("line %d: label '%s' is already defined" % (ln, name))
        symbols[name] = it.addr
    return symbols, ordered


# ------------------------------------------------------------ encoding
def check_range(value, lo, hi, what, ln):
    if not lo <= value <= hi:
        raise AsmError("line %d: %s %d is out of range (%d to %d)" % (ln, what, value, lo, hi))


def encode_ins(it, symbols):
    """Return a list of 16-bit words for one instruction."""
    m, ops, ln = it.mnemonic, it.operands, it.line_no

    def need(n):
        if len(ops) != n:
            raise AsmError("line %d: %s takes %d operand(s), got %d" % (ln, m, n, len(ops)))

    if m in ("LA", "LI"):
        need(2)
        rd = parse_reg(ops[0], ln)
        v = eval_expr(ops[1], symbols, ln)
        if m == "LI":
            check_range(v, -32768, 65535, "immediate", ln)
        v &= 0xFFFF
        return [(OPCODES["LIL"] << 11) | (rd << 8) | (v & 0xFF),
                (OPCODES["LIH"] << 11) | (rd << 8) | (v >> 8)]

    op = OPCODES[m]
    fmt = FORMAT.get(m)
    if fmt is None:
        raise AsmError("line %d: %s is not implemented in TARA16" % (ln, m))
    if fmt == "F0":
        need(0)
        return [op << 11]
    if fmt == "F1":
        need(3)
        rd, ra, rb = (parse_reg(o, ln) for o in ops)
        return [(op << 11) | (rd << 8) | (ra << 5) | (rb << 2)]
    if fmt == "F2":
        need(2)
        rd, rs = parse_reg(ops[0], ln), parse_reg(ops[1], ln)
        return [(op << 11) | (rd << 8) | (rs << 5)]
    if fmt == "F3":
        need(2)
        rd = parse_reg(ops[0], ln)
        v = eval_expr(ops[1], symbols, ln)
        if m == "ADDI":
            check_range(v, -128, 127, "immediate", ln)
        elif m in ("SHL", "SHR"):
            check_range(v, 0, 31, "shift amount", ln)
        else:
            check_range(v, -128, 255, "immediate", ln)
        return [(op << 11) | (rd << 8) | (v & 0xFF)]
    if fmt == "F4":
        rd = parse_reg(ops[0], ln) if ops else 0
        if len(ops) == 2:                       # rd, [rb + off]   or   rd, off(rb)
            mm = re.fullmatch(r"\[\s*([rR][0-7])\s*(?:([+\-])\s*(.+?))?\s*\]", ops[1])
            m2 = re.fullmatch(r"(.+)\(\s*([rR][0-7])\s*\)", ops[1])
            if mm:
                rb = parse_reg(mm.group(1), ln)
                off = 0
                if mm.group(3):
                    off = eval_expr(mm.group(3), symbols, ln) * (-1 if mm.group(2) == "-" else 1)
            elif m2:
                rb = parse_reg(m2.group(2), ln)
                off = eval_expr(m2.group(1), symbols, ln)
            else:
                raise AsmError("line %d: expected [Rbase + offset], got '%s'" % (ln, ops[1]))
        elif len(ops) == 3:
            rb = parse_reg(ops[1], ln)
            off = eval_expr(ops[2], symbols, ln)
        else:
            raise AsmError("line %d: %s needs  rd, [rbase + off5]" % (ln, m))
        check_range(off, 0, 31, "memory offset", ln)
        return [(op << 11) | (rd << 8) | (rb << 5) | off]
    if fmt == "F5":
        need(2)
        rt = parse_reg(ops[0], ln)
        rel = branch_distance(ops[1], it, symbols, ln)
        check_range(rel, -128, 127, "branch distance (words)", ln)
        return [(op << 11) | (rt << 8) | (rel & 0xFF)]
    if fmt == "F6":
        need(1)
        rel = branch_distance(ops[0], it, symbols, ln)
        check_range(rel, -1024, 1023, "jump distance (words)", ln)
        return [(op << 11) | (rel & 0x7FF)]
    if fmt == "F7":
        need(1)
        return [(op << 11) | (parse_reg(ops[0], ln) << 8)]
    raise AsmError("line %d: cannot encode %s" % (ln, m))


def branch_distance(text, it, symbols, ln):
    """A label means 'go there'; a plain number is a raw distance in words."""
    t = text.strip()
    if re.fullmatch(r"[+-]?(0[xX][0-9a-fA-F]+|\d+)", t):
        return int(t, 0)
    target = eval_expr(t, symbols, ln)
    delta = target - (it.addr + 2)
    if delta % 2:
        raise AsmError("line %d: branch target 0x%04X is at an odd address" % (ln, target))
    return delta // 2


def encode_data(it, symbols):
    d, ops, ln = it.directive, it.operands, it.line_no
    if d == ".word":
        out = b""
        for o in ops:
            v = eval_expr(o, symbols, ln)
            check_range(v, -32768, 65535, ".word value", ln)
            out += (v & 0xFFFF).to_bytes(2, "big")
        return out
    if d == ".byte":
        out = b""
        for o in ops:
            v = eval_expr(o, symbols, ln)
            check_range(v, -128, 255, ".byte value", ln)
            out += bytes([v & 0xFF])
        return out
    if d in (".ascii", ".asciz"):
        s = re.fullmatch(r'"(.*)"', ops[0].strip()).group(1)
        return unescape(s) + (b"\0" if d == ".asciz" else b"")
    if d == ".space":
        return bytes(it.size)
    return b""


def assemble(source):
    items, labels_at, equs, sec_order = parse(source)
    symbols, ordered = layout(items, labels_at, equs, sec_order)
    memory = bytearray()
    listing = []
    for i in ordered:
        it = items[i]
        if it.size == 0 and it.kind == "data":
            continue
        if it.kind == "ins":
            words = encode_ins(it, symbols)
            blob = b"".join(w.to_bytes(2, "big") for w in words)
        else:
            blob = encode_data(it, symbols)
        if len(memory) < it.addr:
            memory.extend(bytes(it.addr - len(memory)))
        memory[it.addr:it.addr + len(blob)] = blob
        listing.append((it.addr, blob, it.line_no, it.text.strip()))
    if len(memory) % 2:
        memory.append(0)
    return bytes(memory), listing, symbols


# ------------------------------------------------------------ output
def write_image(path, data):
    with open(path, "w") as f:
        f.write("v2.0 raw\n")
        for i in range(0, len(data), 16):
            f.write(" ".join("%02x" % b for b in data[i:i + 16]) + "\n")


def write_listing(path, listing, symbols):
    with open(path, "w") as f:
        f.write("addr  words           line  source\n")
        for addr, blob, ln, text in listing:
            words = " ".join(blob[i:i + 2].hex() for i in range(0, min(len(blob), 8), 2))
            f.write("%04X  %-15s %4d  %s\n" % (addr, words, ln, text))
        f.write("\nsymbols\n")
        for name, v in sorted(symbols.items(), key=lambda kv: (kv[1], kv[0])):
            f.write("  %-24s 0x%04X\n" % (name, v & 0xFFFF))


# ------------------------------------------------------------ reference model
def run_model(image, max_steps=2_000_000):
    """Instruction-level model of TARA16 (same behaviour as the circuit).

    Returns (registers, pc, memory, steps).
    """
    mem = bytearray(MEM_SIZE)
    mem[:len(image)] = image
    r = [0] * 8
    pc = 0

    def rd_word(a):
        return (mem[a & 0xFFFF] << 8) | mem[(a + 1) & 0xFFFF]

    def wr_word(a, v):
        mem[a & 0xFFFF] = (v >> 8) & 0xFF
        mem[(a + 1) & 0xFFFF] = v & 0xFF

    def sx(v, bits):
        return v - (1 << bits) if v & (1 << (bits - 1)) else v

    for steps in range(max_steps):
        w = rd_word(pc)
        pc = (pc + 2) & 0xFFFF
        op, f1, f2, f3 = w >> 11, (w >> 8) & 7, (w >> 5) & 7, (w >> 2) & 7
        imm8, off5, rel8, rel11 = w & 0xFF, w & 31, sx(w & 0xFF, 8), sx(w & 0x7FF, 11)
        if op == 0:
            pass
        elif op == 1:
            return r, pc, mem, steps + 1
        elif op == 2:
            r[f1] = r[f2]
        elif op == 3:
            r[f1] = imm8
        elif op == 4:
            r[f1] = (imm8 << 8) | (r[f1] & 0xFF)
        elif op == 5:
            r[f1] = rd_word(r[f2] + off5)
        elif op == 6:
            wr_word(r[f2] + off5, r[f1])
        elif op == 7:
            r[f1] = mem[(r[f2] + off5) & 0xFFFF]
        elif op == 8:
            mem[(r[f2] + off5) & 0xFFFF] = r[f1] & 0xFF
        elif op == 9:
            r[f1] = (r[f2] + r[f3]) & 0xFFFF
        elif op == 10:
            r[f1] = (r[f2] - r[f3]) & 0xFFFF
        elif op == 11:
            r[f1] = (r[f1] + sx(imm8, 8)) & 0xFFFF
        elif op == 13:
            r[f1] = r[f2] & r[f3]
        elif op == 14:
            r[f1] = r[f2] | r[f3]
        elif op == 15:
            r[f1] = r[f2] ^ r[f3]
        elif op == 16:
            r[f1] = ~r[f2] & 0xFFFF
        elif op == 17:
            r[f1] = (r[f1] << (imm8 & 31)) & 0xFFFF
        elif op == 18:
            r[f1] = r[f1] >> (imm8 & 31)
        elif op == 19:
            r[f1] = 1 if sx(r[f2], 16) < sx(r[f3], 16) else 0
        elif op == 20:
            if r[f1] == 0:
                pc = (pc + 2 * rel8) & 0xFFFF
        elif op == 21:
            if r[f1] & 0x8000:
                pc = (pc + 2 * rel8) & 0xFFFF
        elif op == 22:
            pc = (pc + 2 * rel11) & 0xFFFF
        elif op == 23:
            r[6] = pc
            pc = (pc + 2 * rel11) & 0xFFFF
        elif op == 24:
            pc = r[6]
        elif op == 25:
            r[7] = (r[7] - 2) & 0xFFFF
            wr_word(r[7], r[f1])
        elif op == 26:
            r[f1] = rd_word(r[7])
            r[7] = (r[7] + 2) & 0xFFFF
    raise AsmError("model: no HLT after %d instructions" % max_steps)


# ------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description="Assemble a TARA program into Logisim RAM images.")
    ap.add_argument("source", help="assembly file (.s)")
    ap.add_argument("--outdir", help="output folder (default: ../machine_instruction next to assembly_code/)")
    ap.add_argument("--run", action="store_true", help="run on the built-in model and print registers")
    ap.add_argument("--dump", metavar="ADDR:WORDS", help="with --run: print memory words, e.g. 0x400:10")
    ap.add_argument("--map", action="store_true", help="print the symbol table")
    args = ap.parse_args()

    try:
        with open(args.source) as f:
            source = f.read()
    except OSError as e:
        sys.exit("cannot read %s: %s" % (args.source, e.strerror))

    try:
        image, listing, symbols = assemble(source)
    except AsmError as e:
        sys.exit("error: %s" % e)

    src_dir = os.path.dirname(os.path.abspath(args.source))
    if args.outdir:
        outdir = args.outdir
    elif os.path.basename(src_dir) == "assembly_code":
        outdir = os.path.join(os.path.dirname(src_dir), "machine_instruction")
    else:
        outdir = src_dir
    os.makedirs(outdir, exist_ok=True)
    base = os.path.splitext(os.path.basename(args.source))[0]

    even, odd = image[0::2], image[1::2]
    if not even:
        sys.exit("error: the program is empty")
    p_even = os.path.join(outdir, base + "_RAM_even.hex")
    p_odd = os.path.join(outdir, base + "_RAM_odd.hex")
    p_lst = os.path.join(outdir, base + ".lst")
    write_image(p_even, even)
    write_image(p_odd, odd)
    write_listing(p_lst, listing, symbols)
    print("assembled %d bytes (%d words)" % (len(image), len(image) // 2))
    print("  %s   -> load into ram_even" % p_even)
    print("  %s    -> load into ram_odd" % p_odd)
    print("  %s" % p_lst)

    if args.map:
        for name, v in sorted(symbols.items(), key=lambda kv: kv[1]):
            print("  %-24s 0x%04X" % (name, v & 0xFFFF))

    if args.run:
        try:
            regs, pc, mem, steps = run_model(image)
        except AsmError as e:
            sys.exit("error: %s" % e)
        print("halted after %d instructions, PC = 0x%04X" % (steps, pc))
        print("  " + "  ".join("R%d=%04X" % (i, v) for i, v in enumerate(regs)))
        if args.dump:
            a, n = args.dump.split(":")
            a, n = int(a, 0), int(n, 0)
            print("  mem[0x%04X..] = " % a + " ".join("%04X" % ((mem[a + 2 * i] << 8) | mem[a + 2 * i + 1])
                                                   for i in range(n)))


if __name__ == "__main__":
    main()
