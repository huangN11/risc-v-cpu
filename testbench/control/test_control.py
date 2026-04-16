#control test 
#   · mem_write must never assert outside STORE
#   · reg_write must never assert inside STORE or BRANCH
# ══════════════════════════════════════════════════════════════════

import cocotb
from cocotb.triggers import Timer
from cocotb.types import LogicArray
import random

# ── Colours ────────────────────────────────────────────────────────
G = "\033[92m"; R = "\033[91m"; Y = "\033[93m"
C = "\033[96m"; M = "\033[95m"; D = "\033[2m"; B = "\033[1m"; X = "\033[0m"

RNG = random.Random(0xC0DE_C0DE)

# ── Opcode constants ───────────────────────────────────────────────
OP_LOAD      = 0b0000011
OP_STORE     = 0b0100011
OP_RTYPE     = 0b0110011
OP_ITYPE_ALU = 0b0010011
OP_BRANCH    = 0b1100011
OP_LUI       = 0b0110111
OP_AUIPC     = 0b0010111
OP_JAL       = 0b1101111
OP_JALR      = 0b1100111

# ── func3 constants ────────────────────────────────────────────────
F3_ADD_SUB = 0b000; F3_SLL = 0b001; F3_SLT  = 0b010; F3_SLTU = 0b011
F3_XOR     = 0b100; F3_SRA = 0b101; F3_OR   = 0b110; F3_AND  = 0b111
F3_BEQ     = 0b000; F3_BNE = 0b001; F3_BLT  = 0b100; F3_BGE  = 0b101
F3_BLTU    = 0b110; F3_BGEU= 0b111

F7_NORM = 0b0000000
F7_ALT  = 0b0100000   # SUB / SRA / SRAI

# ── ALU control codes (expected values in binary strings) ──────────
ALU_ADD  = "0000"; ALU_SUB  = "0001"; ALU_AND  = "0010"; ALU_OR   = "0011"
ALU_SLL  = "0100"; ALU_SLT  = "0101"; ALU_SRL  = "0110"; ALU_SLTU = "0111"
ALU_XOR  = "1000"; ALU_SRA  = "1001"

# ══════════════════════════════════════════════════════════════════
# SCOREBOARD
# ══════════════════════════════════════════════════════════════════
class Board:
    def __init__(self):
        self._log     = []
        self._section = "–"
        self.ok = self.fail = 0

    def section(self, title, sub=""):
        w = 68
        self._section = title
        print(f"\n{B}{M}{'━' * w}{X}")
        print(f"{B}{M}  {title}{X}")
        if sub:
            print(f"  {D}{sub}{X}")
        print(f"{D}{'┄' * w}{X}")

    def _emit(self, label, passed, detail=""):
        self._log.append((self._section, label, passed))
        if passed:
            self.ok += 1
            print(f"  {G}▸{X} {label:<58} {D}{detail}{X}")
        else:
            self.fail += 1
            print(f"  {R}✗{X} {label:<58} {R}{detail}{X}")

    def sig(self, instr, signal, got, want):
        ok = str(got) == str(want)
        detail = f"{C}{got}{X}" if ok else f"want {want}  got {R}{got}{X}"
        label  = f"{instr:<8}  {signal}"
        self._emit(label, ok, detail)
        assert ok, f"[{instr}] {signal}: want {want}, got {got}"

    def true(self, label, cond, detail=""):
        self._emit(label, bool(cond), detail)
        assert cond, f"[{label}] condition was False — {detail}"

    def summary(self):
        total = self.ok + self.fail
        pct   = 100 * self.ok / total if total else 0
        w     = 68
        print(f"\n{B}{'-' * w}{X}")
        print(f"{B}  CONTROL UNIT - FULL RESULTS{X}")
        print(f"{'-' * w}")
        prev = None
        for sec, lbl, passed in self._log:
            if sec != prev:
                print(f"\n  {Y}{B}{sec}{X}")
                prev = sec
            icon = f"{G}PASS{X}" if passed else f"{R}FAIL{X}"
            print(f"    [{icon}]  {lbl}")
        print(f"\n{'-' * w}")
        bar_w  = 52
        filled = int(bar_w * self.ok / total) if total else 0
        bar    = f"{G}{'█' * filled}{D}{'░' * (bar_w - filled)}{X}"
        colour = G if self.fail == 0 else R
        print(f"  {bar}")
        print(f"  {B}{colour}{self.ok}/{total} checks passed  ({pct:.1f}%){X}")
        msg = "control unit is fully compliant" if self.fail == 0 \
              else f"{self.fail} failure(s) detected"
        print(f"\n  {B}{colour}{msg}{X}")
        print(f"{B}{'-' * w}{X}\n")


SB = Board()


# ── DUT helpers ────────────────────────────────────────────────────
async def idle(dut):
    """Drive all inputs to a known-X state between tests."""
    dut.opcode.value           = LogicArray("XXXXXXX")
    dut.f3_code.value        = LogicArray("XXX")
    dut.f7_code.value        = LogicArray("XXXXXXX")
    dut.zero_in.value     = LogicArray("X")
    dut.lsb_in.value = LogicArray("X")
    await Timer(2, units="ns")

async def drive(dut, op, f3=None, f7=None, zero=None, lb=None, settle=2):
    dut.opcode.value = op
    if f3   is not None: dut.f3_code.value        = f3
    if f7   is not None: dut.f7_code.value        = f7
    if zero is not None: dut.zero_in.value     = zero
    if lb   is not None: dut.lsb_in.value = lb
    await Timer(settle, units="ns")

def s(dut, sig):
    """Return a signal value as a plain string."""
    return str(getattr(dut, sig).value)


# ══════════════════════════════════════════════════════════════════
# LOADS  (lw / lb / lbu / lh / lhu — control identical for all)
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_load(dut):
    SB.section("LOAD  (op=0000011) — I-type memory read",
               "ALU adds base+offset; write-back comes from memory reader")
    await idle(dut)
    await drive(dut, op=OP_LOAD)

    SB.sig("LOAD", "alu_op",       s(dut,"alu_op"),       ALU_ADD)
    SB.sig("LOAD", "imm_format",        s(dut,"imm_format"),        "000")
    SB.sig("LOAD", "src_b_sel",        s(dut,"src_b_sel"),        "1")
    SB.sig("LOAD", "wb_mux_sel", s(dut,"wb_mux_sel"), "01")
    SB.sig("LOAD", "store_en",         s(dut,"store_en"),         "0")
    SB.sig("LOAD", "dest_en",         s(dut,"dest_en"),         "1")
    SB.sig("LOAD", "pc_jump_sel",         s(dut,"pc_jump_sel"),         "0")


# ══════════════════════════════════════════════════════════════════
# STORE  (sw / sb / sh)
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_store(dut):
    SB.section("STORE  (op=0100011) — S-type memory write",
               "ALU adds base+offset; scattered immediate; reg_write must be 0")
    await idle(dut)
    await drive(dut, op=OP_STORE)

    SB.sig("STORE", "alu_op", s(dut,"alu_op"), ALU_ADD)
    SB.sig("STORE", "imm_format",  s(dut,"imm_format"),  "001")
    SB.sig("STORE", "src_b_sel",  s(dut,"src_b_sel"),  "1")
    SB.sig("STORE", "store_en",   s(dut,"store_en"),   "1")
    SB.sig("STORE", "dest_en",   s(dut,"dest_en"),   "0")
    SB.sig("STORE", "pc_jump_sel",   s(dut,"pc_jump_sel"),   "0")


# ══════════════════════════════════════════════════════════════════
# R-TYPE — all 10 arithmetic operations
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_rtype(dut):
    SB.section("R-TYPE  (op=0110011) — register-register arithmetic",
               "alu_source=0 (both operands from regs); write_back_source=00")
    await idle(dut)

    CASES = [
        # (f3,         f7,       exp_alu,  name)
        (F3_ADD_SUB,  F7_NORM, ALU_ADD,  "ADD"),
        (F3_ADD_SUB,  F7_ALT,  ALU_SUB,  "SUB"),
        (F3_AND,      F7_NORM, ALU_AND,  "AND"),
        (F3_OR,       F7_NORM, ALU_OR,   "OR"),
        (F3_XOR,      F7_NORM, ALU_XOR,  "XOR"),
        (F3_SLL,      F7_NORM, ALU_SLL,  "SLL"),
        (F3_SRA,      F7_NORM, ALU_SRL,  "SRL"),
        (F3_SRA,      F7_ALT,  ALU_SRA,  "SRA"),
        (F3_SLT,      F7_NORM, ALU_SLT,  "SLT"),
        (F3_SLTU,     F7_NORM, ALU_SLTU, "SLTU"),
    ]
    for f3, f7, exp_alu, name in CASES:
        await drive(dut, op=OP_RTYPE, f3=f3, f7=f7)
        SB.sig(name, "alu_op",       s(dut,"alu_op"),       exp_alu)
        SB.sig(name, "src_b_sel",        s(dut,"src_b_sel"),        "0")
        SB.sig(name, "wb_mux_sel", s(dut,"wb_mux_sel"), "00")
        SB.sig(name, "store_en",         s(dut,"store_en"),         "0")
        SB.sig(name, "dest_en",         s(dut,"dest_en"),         "1")
        SB.sig(name, "pc_jump_sel",         s(dut,"pc_jump_sel"),         "0")


# ══════════════════════════════════════════════════════════════════
# I-TYPE ALU — immediate variants of the arithmetic instructions
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_itype_alu(dut):
    SB.section("I-TYPE ALU  (op=0010011) — register-immediate arithmetic",
               "alu_source=1 (src2 from immediate); imm_source=000")
    await idle(dut)

    CASES = [
        (F3_ADD_SUB, F7_NORM, ALU_ADD,  "ADDI"),
        (F3_SLT,     F7_NORM, ALU_SLT,  "SLTI"),
        (F3_SLTU,    F7_NORM, ALU_SLTU, "SLTIU"),
        (F3_XOR,     F7_NORM, ALU_XOR,  "XORI"),
        (F3_OR,      F7_NORM, ALU_OR,   "ORI"),
        (F3_AND,     F7_NORM, ALU_AND,  "ANDI"),
    ]
    for f3, f7, exp_alu, name in CASES:
        await drive(dut, op=OP_ITYPE_ALU, f3=f3, f7=f7)
        SB.sig(name, "alu_op",       s(dut,"alu_op"),       exp_alu)
        SB.sig(name, "imm_format",        s(dut,"imm_format"),        "000")
        SB.sig(name, "src_b_sel",        s(dut,"src_b_sel"),        "1")
        SB.sig(name, "wb_mux_sel", s(dut,"wb_mux_sel"), "00")
        SB.sig(name, "store_en",         s(dut,"store_en"),         "0")
        SB.sig(name, "dest_en",         s(dut,"dest_en"),         "1")
        SB.sig(name, "pc_jump_sel",         s(dut,"pc_jump_sel"),         "0")


# ══════════════════════════════════════════════════════════════════
# SHIFT IMMEDIATES — f7 validation gate
# SLLI, SRLI, SRAI: only specific f7 values are legal;
# all others must suppress reg_write.
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_shift_immediates(dut):
    SB.section("SHIFT IMMEDIATES — f7 validation gate",
               "valid f7 → correct alu_control + reg_write=1; any other f7 → reg_write=0")
    await idle(dut)

    # ── SLLI ──────────────────────────────────────────────────────
    await drive(dut, op=OP_ITYPE_ALU, f3=F3_SLL, f7=F7_NORM)
    SB.sig("SLLI", "alu_op", s(dut,"alu_op"), ALU_SLL)
    SB.sig("SLLI", "dest_en",   s(dut,"dest_en"),   "1")
    SB.sig("SLLI", "src_b_sel",  s(dut,"src_b_sel"),  "1")
    SB.sig("SLLI", "pc_jump_sel",   s(dut,"pc_jump_sel"),   "0")

    invalid_f7_pool = [f for f in range(128) if f != F7_NORM]
    for f7 in RNG.sample(invalid_f7_pool, 40):
        await drive(dut, op=OP_ITYPE_ALU, f3=F3_SLL, f7=f7, settle=1)
        SB.sig(f"SLLI f7=0b{f7:07b}", "dest_en", s(dut,"dest_en"), "0")

    # ── SRLI ──────────────────────────────────────────────────────
    await drive(dut, op=OP_ITYPE_ALU, f3=F3_SRA, f7=F7_NORM)
    SB.sig("SRLI", "alu_op", s(dut,"alu_op"), ALU_SRL)
    SB.sig("SRLI", "dest_en",   s(dut,"dest_en"),   "1")

    invalid_sr = [f for f in range(128) if f not in (F7_NORM, F7_ALT)]
    for f7 in RNG.sample(invalid_sr, 40):
        await drive(dut, op=OP_ITYPE_ALU, f3=F3_SRA, f7=f7, settle=1)
        SB.sig(f"SRLI f7=0b{f7:07b}", "dest_en", s(dut,"dest_en"), "0")

    # ── SRAI ──────────────────────────────────────────────────────
    await drive(dut, op=OP_ITYPE_ALU, f3=F3_SRA, f7=F7_ALT)
    SB.sig("SRAI", "alu_op", s(dut,"alu_op"), ALU_SRA)
    SB.sig("SRAI", "dest_en",   s(dut,"dest_en"),   "1")

    for f7 in RNG.sample(invalid_sr, 40):
        await drive(dut, op=OP_ITYPE_ALU, f3=F3_SRA, f7=f7, settle=1)
        SB.sig(f"SRAI f7=0b{f7:07b}", "dest_en", s(dut,"dest_en"), "0")


# ══════════════════════════════════════════════════════════════════
# U-TYPE — LUI and AUIPC
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_utype(dut):
    SB.section("U-TYPE — LUI (op=0110111) and AUIPC (op=0010111)",
               "write_back_source=11 (second adder); differ only in second_add_source")
    await idle(dut)

    # LUI: second adder adds immediate to zero → target_adder_sel=01
    await drive(dut, op=OP_LUI)
    SB.sig("LUI",   "imm_format",        s(dut,"imm_format"),        "100")
    SB.sig("LUI",   "wb_mux_sel", s(dut,"wb_mux_sel"), "11")
    SB.sig("LUI",   "target_adder_sel", s(dut,"target_adder_sel"), "01")
    SB.sig("LUI",   "store_en",         s(dut,"store_en"),         "0")
    SB.sig("LUI",   "dest_en",         s(dut,"dest_en"),         "1")
    SB.sig("LUI",   "pc_jump_sel",         s(dut,"pc_jump_sel"),         "0")

    # AUIPC: second adder adds immediate to PC → target_adder_sel=00
    await drive(dut, op=OP_AUIPC)
    SB.sig("AUIPC", "imm_format",        s(dut,"imm_format"),        "100")
    SB.sig("AUIPC", "wb_mux_sel", s(dut,"wb_mux_sel"), "11")
    SB.sig("AUIPC", "target_adder_sel", s(dut,"target_adder_sel"), "00")
    SB.sig("AUIPC", "store_en",         s(dut,"store_en"),         "0")
    SB.sig("AUIPC", "dest_en",         s(dut,"dest_en"),         "1")
    SB.sig("AUIPC", "pc_jump_sel",         s(dut,"pc_jump_sel"),         "0")


# ══════════════════════════════════════════════════════════════════
# JUMPS — JAL and JALR
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_jumps(dut):
    SB.section("JUMPS — JAL (op=1101111) and JALR (op=1100111)",
               "pc_source=1 unconditionally; write_back_source=10 (saves PC+4)")
    await idle(dut)

    # JAL: target = PC + J-imm → target_adder_sel=00, imm_format=011
    await drive(dut, op=OP_JAL)
    SB.sig("JAL",  "imm_format",        s(dut,"imm_format"),        "011")
    SB.sig("JAL",  "wb_mux_sel", s(dut,"wb_mux_sel"), "10")
    SB.sig("JAL",  "target_adder_sel", s(dut,"target_adder_sel"), "00")
    SB.sig("JAL",  "store_en",         s(dut,"store_en"),         "0")
    SB.sig("JAL",  "dest_en",         s(dut,"dest_en"),         "1")
    SB.sig("JAL",  "pc_jump_sel",         s(dut,"pc_jump_sel"),         "1")

    # JALR: target = rs1 + I-imm → target_adder_sel=10, imm_format=000
    await drive(dut, op=OP_JALR)
    SB.sig("JALR", "imm_format",        s(dut,"imm_format"),        "000")
    SB.sig("JALR", "wb_mux_sel", s(dut,"wb_mux_sel"), "10")
    SB.sig("JALR", "target_adder_sel", s(dut,"target_adder_sel"), "10")
    SB.sig("JALR", "store_en",         s(dut,"store_en"),         "0")
    SB.sig("JALR", "dest_en",         s(dut,"dest_en"),         "1")
    SB.sig("JALR", "pc_jump_sel",         s(dut,"pc_jump_sel"),         "1")


# ══════════════════════════════════════════════════════════════════
# BRANCHES — all six, both taken and not-taken
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_branches(dut):
    SB.section("BRANCHES  (op=1100011) — all six conditions, both taken and not-taken",
               "branch=1, reg_write=0, mem_write=0; pc_source follows the condition")
    await idle(dut)

    # Common signals every branch must assert
    COMMON = [
        ("imm_format",  "010"),
        ("dest_en",   "0"),
        ("store_en",   "0"),
        ("src_b_sel",  "0"),
        ("target_adder_sel", "00"),
    ]

    # (f3, exp_alu, taken_when, name)
    # taken_when: dict of {zero:v, lb:v} that makes pc_source=1
    BRANCHES = [
        (F3_BEQ,  ALU_SUB,  {"zero":1, "lb":0}, {"zero":0, "lb":0}, "BEQ"),
        (F3_BNE,  ALU_SUB,  {"zero":0, "lb":0}, {"zero":1, "lb":0}, "BNE"),
        (F3_BLT,  ALU_SLT,  {"zero":0, "lb":1}, {"zero":0, "lb":0}, "BLT"),
        (F3_BGE,  ALU_SLT,  {"zero":0, "lb":0}, {"zero":0, "lb":1}, "BGE"),
        (F3_BLTU, ALU_SLTU, {"zero":0, "lb":1}, {"zero":0, "lb":0}, "BLTU"),
        (F3_BGEU, ALU_SLTU, {"zero":0, "lb":0}, {"zero":0, "lb":1}, "BGEU"),
    ]

    for f3, exp_alu, taken_cond, not_taken_cond, name in BRANCHES:
        # ── NOT TAKEN ──────────────────────────────────────────────
        await drive(dut, op=OP_BRANCH, f3=f3,
                    zero=not_taken_cond["zero"], lb=not_taken_cond["lb"])
        for sig, want in COMMON:
            SB.sig(f"{name}↛", sig, s(dut, sig), want)
        SB.sig(f"{name}↛", "alu_op",   s(dut,"alu_op"), exp_alu)
        SB.sig(f"{name}↛", "pc_jump_sel",     s(dut,"pc_jump_sel"),   "0")

        # ── TAKEN ──────────────────────────────────────────────────
        await drive(dut, op=OP_BRANCH, f3=f3,
                    zero=taken_cond["zero"], lb=taken_cond["lb"])
        SB.sig(f"{name}↗", "pc_jump_sel", s(dut,"pc_jump_sel"), "1")
        SB.sig(f"{name}↗", "dest_en", s(dut,"dest_en"), "0")
        SB.sig(f"{name}↗", "store_en", s(dut,"store_en"), "0")


# ══════════════════════════════════════════════════════════════════
# MEM_WRITE SAFETY — every non-STORE opcode must keep mem_write=0
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_mem_write_safety(dut):
    SB.section("MEM_WRITE SAFETY — mem_write=0 for all non-STORE opcodes",
               "a spurious mem_write=1 would silently corrupt memory state")
    await idle(dut)

    SAFE_OPS = [
        (OP_LOAD,      F3_ADD_SUB, F7_NORM, 0, 0, "LOAD"),
        (OP_RTYPE,     F3_ADD_SUB, F7_NORM, 0, 0, "ADD"),
        (OP_RTYPE,     F3_ADD_SUB, F7_ALT,  0, 0, "SUB"),
        (OP_RTYPE,     F3_AND,     F7_NORM, 0, 0, "AND"),
        (OP_RTYPE,     F3_OR,      F7_NORM, 0, 0, "OR"),
        (OP_RTYPE,     F3_XOR,     F7_NORM, 0, 0, "XOR"),
        (OP_RTYPE,     F3_SLL,     F7_NORM, 0, 0, "SLL"),
        (OP_RTYPE,     F3_SRA,     F7_NORM, 0, 0, "SRL"),
        (OP_RTYPE,     F3_SRA,     F7_ALT,  0, 0, "SRA"),
        (OP_RTYPE,     F3_SLT,     F7_NORM, 0, 0, "SLT"),
        (OP_RTYPE,     F3_SLTU,    F7_NORM, 0, 0, "SLTU"),
        (OP_ITYPE_ALU, F3_ADD_SUB, F7_NORM, 0, 0, "ADDI"),
        (OP_ITYPE_ALU, F3_XOR,     F7_NORM, 0, 0, "XORI"),
        (OP_ITYPE_ALU, F3_OR,      F7_NORM, 0, 0, "ORI"),
        (OP_ITYPE_ALU, F3_AND,     F7_NORM, 0, 0, "ANDI"),
        (OP_ITYPE_ALU, F3_SLL,     F7_NORM, 0, 0, "SLLI"),
        (OP_ITYPE_ALU, F3_SRA,     F7_NORM, 0, 0, "SRLI"),
        (OP_ITYPE_ALU, F3_SRA,     F7_ALT,  0, 0, "SRAI"),
        (OP_BRANCH,    F3_BEQ,     F7_NORM, 0, 0, "BEQ"),
        (OP_BRANCH,    F3_BNE,     F7_NORM, 0, 0, "BNE"),
        (OP_BRANCH,    F3_BLT,     F7_NORM, 0, 0, "BLT"),
        (OP_BRANCH,    F3_BGE,     F7_NORM, 0, 0, "BGE"),
        (OP_BRANCH,    F3_BLTU,    F7_NORM, 0, 0, "BLTU"),
        (OP_BRANCH,    F3_BGEU,    F7_NORM, 0, 0, "BGEU"),
        (OP_LUI,       F3_ADD_SUB, F7_NORM, 0, 0, "LUI"),
        (OP_AUIPC,     F3_ADD_SUB, F7_NORM, 0, 0, "AUIPC"),
        (OP_JAL,       F3_ADD_SUB, F7_NORM, 0, 0, "JAL"),
        (OP_JALR,      F3_ADD_SUB, F7_NORM, 0, 0, "JALR"),
    ]
    for op, f3, f7, z, lb, name in SAFE_OPS:
        await drive(dut, op=op, f3=f3, f7=f7, zero=z, lb=lb, settle=1)
        SB.sig(f"mem_write=0 / {name}", "store_en", s(dut,"store_en"), "0")


# ══════════════════════════════════════════════════════════════════
# REG_WRITE SAFETY — STORE and BRANCH must never write registers
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_reg_write_safety(dut):
    SB.section("REG_WRITE SAFETY — reg_write=0 for STORE and all BRANCH variants",
               "writing back on a store/branch would silently corrupt register state")
    await idle(dut)

    NO_WB = [
        (OP_STORE,  F3_ADD_SUB, F7_NORM, 0, 0, "STORE"),
        (OP_BRANCH, F3_BEQ,     F7_NORM, 0, 0, "BEQ not-taken"),
        (OP_BRANCH, F3_BEQ,     F7_NORM, 1, 0, "BEQ taken"),
        (OP_BRANCH, F3_BNE,     F7_NORM, 0, 0, "BNE not-taken"),
        (OP_BRANCH, F3_BNE,     F7_NORM, 1, 0, "BNE taken"),
        (OP_BRANCH, F3_BLT,     F7_NORM, 0, 0, "BLT not-taken"),
        (OP_BRANCH, F3_BLT,     F7_NORM, 0, 1, "BLT taken"),
        (OP_BRANCH, F3_BGE,     F7_NORM, 0, 0, "BGE not-taken"),
        (OP_BRANCH, F3_BGE,     F7_NORM, 0, 1, "BGE taken"),
        (OP_BRANCH, F3_BLTU,    F7_NORM, 0, 0, "BLTU not-taken"),
        (OP_BRANCH, F3_BLTU,    F7_NORM, 0, 1, "BLTU taken"),
        (OP_BRANCH, F3_BGEU,    F7_NORM, 0, 0, "BGEU not-taken"),
        (OP_BRANCH, F3_BGEU,    F7_NORM, 0, 1, "BGEU taken"),
    ]
    for op, f3, f7, z, lb, name in NO_WB:
        await drive(dut, op=op, f3=f3, f7=f7, zero=z, lb=lb, settle=1)
        SB.sig(f"reg_write=0 / {name}", "dest_en", s(dut,"dest_en"), "0")


# ══════════════════════════════════════════════════════════════════
# PC_SOURCE CONSISTENCY — unconditional sources and flag-gated sources
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_pc_source_consistency(dut):
    SB.section("PC_SOURCE CONSISTENCY — pc_source follows instruction type and condition",
               "JAL/JALR always=1; non-branch/jump always=0; branches follow flag")
    await idle(dut)

    # Always 0 — normal instructions
    ALWAYS_ZERO = [
        (OP_LOAD,      None,      None,    "LOAD"),
        (OP_STORE,     None,      None,    "STORE"),
        (OP_RTYPE,     F3_ADD_SUB,F7_NORM, "ADD"),
        (OP_ITYPE_ALU, F3_ADD_SUB,F7_NORM, "ADDI"),
        (OP_LUI,       None,      None,    "LUI"),
        (OP_AUIPC,     None,      None,    "AUIPC"),
    ]
    for op, f3, f7, name in ALWAYS_ZERO:
        await drive(dut, op=op, f3=f3, f7=f7, zero=0, lb=0, settle=1)
        SB.sig(f"pc_source=0 always / {name}", "pc_jump_sel", s(dut,"pc_jump_sel"), "0")

    # Always 1 — jumps
    for op, name in ((OP_JAL, "JAL"), (OP_JALR, "JALR")):
        await drive(dut, op=op, zero=0, lb=0, settle=1)
        SB.sig(f"pc_source=1 always / {name}", "pc_jump_sel", s(dut,"pc_jump_sel"), "1")

    # Branches — sweep both flag combinations for every f3
    BRANCH_CASES = [
        (F3_BEQ,  "BEQ",  (("zero",1), ("zero",0))),
        (F3_BNE,  "BNE",  (("zero",0), ("zero",1))),
        (F3_BLT,  "BLT",  (("lb",  1), ("lb",  0))),
        (F3_BGE,  "BGE",  (("lb",  0), ("lb",  1))),
        (F3_BLTU, "BLTU", (("lb",  1), ("lb",  0))),
        (F3_BGEU, "BGEU", (("lb",  0), ("lb",  1))),
    ]
    for f3, name, (taken_cond, not_taken_cond) in BRANCH_CASES:
        flag_name, flag_val = taken_cond
        kw_taken = {"zero": flag_val, "lb": 0} if flag_name == "zero" \
                   else {"zero": 0,  "lb": flag_val}
        await drive(dut, op=OP_BRANCH, f3=f3, **kw_taken)
        SB.sig(f"pc_source=1 taken   / {name}", "pc_jump_sel", s(dut,"pc_jump_sel"), "1")

        flag_name2, flag_val2 = not_taken_cond
        kw_nt = {"zero": flag_val2, "lb": 0} if flag_name2 == "zero" \
                else {"zero": 0, "lb": flag_val2}
        await drive(dut, op=OP_BRANCH, f3=f3, **kw_nt)
        SB.sig(f"pc_source=0 not-tkn / {name}", "pc_jump_sel", s(dut,"pc_jump_sel"), "0")


# ══════════════════════════════════════════════════════════════════
# SUMMARY
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def print_summary(dut):
    await Timer(1, units="ns")
    SB.summary()
