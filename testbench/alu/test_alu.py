#ALU — VERIFICATION SUITE
# ══════════════════════════════════════════════════════════════════

import cocotb
from cocotb.triggers import Timer
import random

# ── Colours ────────────────────────────────────────────────────────
G = "\033[92m"; R = "\033[91m"; Y = "\033[93m"
C = "\033[96m"; M = "\033[95m"; D = "\033[2m"; B = "\033[1m"; X = "\033[0m"

# ── ALU control codes (mirrors holy_core_pkg.sv) ───────────────────
ALU_ADD  = 0b0000
ALU_SUB  = 0b0001
ALU_AND  = 0b0010
ALU_OR   = 0b0011
ALU_SLL  = 0b0100
ALU_SLT  = 0b0101
ALU_SRL  = 0b0110
ALU_SLTU = 0b0111
ALU_XOR  = 0b1000
ALU_SRA  = 0b1001

OP_NAME = {
    ALU_ADD:"ADD", ALU_SUB:"SUB", ALU_AND:"AND", ALU_OR:"OR",
    ALU_SLL:"SLL", ALU_SLT:"SLT", ALU_SRL:"SRL", ALU_SLTU:"SLTU",
    ALU_XOR:"XOR", ALU_SRA:"SRA",
}

M32  = 0xFFFF_FFFF
ITERS = 200
RNG  = random.Random(0x57AC_E17E)

# ══════════════════════════════════════════════════════════════════
# SCOREBOARD
# ══════════════════════════════════════════════════════════════════
class Board:
    def __init__(self):
        self._log     = []
        self._section = "–"
        self.ok = self.fail = 0

    def section(self, title, sub=""):
        w = 66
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
            print(f"  {G}▸{X} {label:<56} {D}{detail}{X}")
        else:
            self.fail += 1
            print(f"  {R}✗{X} {label:<56} {R}{detail}{X}")

    def eq(self, label, got, want):
        gv = int(got) & M32
        wv = int(want) & M32
        ok = gv == wv
        detail = f"{C}0x{gv:08X}{X}" if ok \
                 else f"want 0x{wv:08X}  got {R}0x{gv:08X}{X}"
        self._emit(label, ok, detail)
        assert ok, f"[{label}]  want 0x{wv:08X}, got 0x{gv:08X}"

    def flag(self, label, got, want):
        ok = int(got) == int(want)
        detail = f"{C}{int(got)}{X}" if ok else f"want {want}  got {R}{int(got)}{X}"
        self._emit(label, ok, detail)
        assert ok, f"[{label}]  want {want}, got {int(got)}"

    def true(self, label, cond, detail=""):
        self._emit(label, bool(cond), detail)
        assert cond, f"[{label}] condition was False"

    def summary(self):
        total = self.ok + self.fail
        pct   = 100 * self.ok / total if total else 0
        w     = 66
        print(f"\n{B}{'-' * w}{X}")
        print(f"{B}  ALU MODULE - FULL RESULTS{X}")
        print(f"{'-' * w}")
        prev = None
        for sec, lbl, passed in self._log:
            if sec != prev:
                print(f"\n  {Y}{B}{sec}{X}")
                prev = sec
            icon = f"{G}PASS{X}" if passed else f"{R}FAIL{X}"
            print(f"    [{icon}]  {lbl}")
        print(f"\n{'-' * w}")
        bar_w  = 50
        filled = int(bar_w * self.ok / total) if total else 0
        bar    = f"{G}{'█' * filled}{D}{'░' * (bar_w - filled)}{X}"
        colour = G if self.fail == 0 else R
        print(f"  {bar}")
        print(f"  {B}{colour}{self.ok}/{total} checks passed  ({pct:.1f}%){X}")
        msg = "ALU is fully compliant with the RV32I spec" if self.fail == 0 \
              else f"{self.fail} failure(s) detected"
        print(f"\n  {B}{colour}{msg}{X}")
        print(f"{B}{'-' * w}{X}\n")


SB = Board()


# ── DUT helpers ────────────────────────────────────────────────────
async def run(dut, ctrl, a, b):
    dut.operation_sel.value = ctrl
    dut.operand_a.value        = int(a) & M32
    dut.operand_b.value        = int(b) & M32
    await Timer(2, units="ns")
    return int(dut.result.value), int(dut.zero_flag.value), int(dut.lsb_flag.value)

def s32(v):
    """Interpret 32-bit unsigned as signed."""
    v &= M32
    return v if v < 0x8000_0000 else v - 0x1_0000_0000


# ══════════════════════════════════════════════════════════════════
# ADD
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_add(dut):
    SB.section("ADD  (ALU_ADD=0000)",
               "result = src1 + src2 mod 2³²")

    cases = [
        (0x0000_0000, 0x0000_0000, 0x0000_0000, "0 + 0 = 0"),
        (0x0000_0001, 0x0000_0001, 0x0000_0002, "1 + 1 = 2"),
        (0x7FFF_FFFF, 0x0000_0001, 0x8000_0000, "INT_MAX + 1 flips MSB"),
        (0xFFFF_FFFF, 0x0000_0001, 0x0000_0000, "UINT_MAX + 1 wraps to 0"),
        (0xFFFF_FFFF, 0xFFFF_FFFF, 0xFFFF_FFFE, "UINT_MAX + UINT_MAX"),
        (0xC0DE_0000, 0x0000_CAFE, 0xC0DE_CAFE, "word halves combine"),
        (0x1111_1111, 0x2222_2222, 0x3333_3333, "nibble pattern"),
        (0x8000_0000, 0x8000_0000, 0x0000_0000, "MSB + MSB wraps"),
    ]
    for a, b, exp, lbl in cases:
        res, z, lb = await run(dut, ALU_ADD, a, b)
        SB.eq(f"ADD  {lbl}", res, exp)
        SB.flag(f"ADD  zero flag for {lbl}", z, 1 if exp == 0 else 0)
        SB.flag(f"ADD  last_bit for {lbl}", lb, exp & 1)

    # randomised: compare against Python
    for _ in range(ITERS):
        a = RNG.randint(0, M32); b = RNG.randint(0, M32)
        exp = (a + b) & M32
        res, z, lb = await run(dut, ALU_ADD, a, b)
        SB.eq(f"ADD  random 0x{a:08X}+0x{b:08X}", res, exp)


# ══════════════════════════════════════════════════════════════════
# SUB
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_sub(dut):
    SB.section("SUB  (ALU_SUB=0001)",
               "result = src1 - src2 mod 2³²  via two's-complement")

    cases = [
        (0x0000_0010, 0x0000_0003, 0x0000_000D, "16 - 3 = 13"),
        (0x0000_0000, 0x0000_0001, 0xFFFF_FFFF, "0 - 1 wraps to UINT_MAX"),
        (0x8000_0000, 0x0000_0001, 0x7FFF_FFFF, "INT_MIN - 1 = INT_MAX"),
        (0xF00D_CAFE, 0xF00D_CAFE, 0x0000_0000, "x - x = 0"),
        (0xFFFF_FFFF, 0x0000_0001, 0xFFFF_FFFE, "UINT_MAX - 1"),
        (0x0000_0000, 0xFFFF_FFFF, 0x0000_0001, "0 - UINT_MAX = 1"),
        (0x5555_5555, 0x1111_1111, 0x4444_4444, "nibble pattern"),
    ]
    for a, b, exp, lbl in cases:
        res, z, lb = await run(dut, ALU_SUB, a, b)
        SB.eq(f"SUB  {lbl}", res, exp)
        SB.flag(f"SUB  zero flag for {lbl}", z, 1 if exp == 0 else 0)

    for _ in range(ITERS):
        a = RNG.randint(0, M32); b = RNG.randint(0, M32)
        exp = (a - b) & M32
        res, z, lb = await run(dut, ALU_SUB, a, b)
        SB.eq(f"SUB  random 0x{a:08X}-0x{b:08X}", res, exp)


# ══════════════════════════════════════════════════════════════════
# AND
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_and(dut):
    SB.section("AND  (ALU_AND=0010)",
               "result = src1 & src2 bitwise")

    cases = [
        (0xFFFF_FFFF, 0xA5A5_A5A5, 0xA5A5_A5A5, "identity mask (all-ones)"),
        (0x0000_0000, 0xFFFF_FFFF, 0x0000_0000, "zero mask"),
        (0xF0F0_F0F0, 0x0F0F_0F0F, 0x0000_0000, "complementary nibbles"),
        (0xFFFF_0000, 0x0000_FFFF, 0x0000_0000, "non-overlapping halves"),
        (0xBEEF_BABE, 0xFFFF_FFFF, 0xBEEF_BABE, "AND with all-ones = identity"),
        (0x1234_5678, 0xFF00_FF00, 0x1200_5600, "byte mask"),
        (0xAAAA_AAAA, 0xAAAA_AAAA, 0xAAAA_AAAA, "idempotent: x & x = x"),
    ]
    for a, b, exp, lbl in cases:
        res, z, lb = await run(dut, ALU_AND, a, b)
        SB.eq(f"AND  {lbl}", res, exp)

    for _ in range(ITERS):
        a = RNG.randint(0, M32); b = RNG.randint(0, M32)
        res, _, _ = await run(dut, ALU_AND, a, b)
        SB.eq(f"AND  random 0x{a:08X}&0x{b:08X}", res, a & b)

    # commutativity
    for _ in range(40):
        a = RNG.randint(0, M32); b = RNG.randint(0, M32)
        r1, _, _ = await run(dut, ALU_AND, a, b)
        r2, _, _ = await run(dut, ALU_AND, b, a)
        SB.true(f"AND  commutative 0x{a:08X}&0x{b:08X}", r1 == r2,
                f"0x{r1:08X}==0x{r2:08X}")


# ══════════════════════════════════════════════════════════════════
# OR
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_or(dut):
    SB.section("OR  (ALU_OR=0011)",
               "result = src1 | src2 bitwise")

    cases = [
        (0x0000_0000, 0x0000_0000, 0x0000_0000, "0 OR 0 = 0"),
        (0xFFFF_0000, 0x0000_FFFF, 0xFFFF_FFFF, "halves fill all bits"),
        (0xA0A0_A0A0, 0x0B0B_0B0B, 0xABAB_ABAB, "interleaved nibbles"),
        (0x1234_5678, 0x0000_0000, 0x1234_5678, "OR with zero = identity"),
        (0x5555_5555, 0xAAAA_AAAA, 0xFFFF_FFFF, "alternating bits combine"),
        (0xBEEF_CAFE, 0xBEEF_CAFE, 0xBEEF_CAFE, "idempotent: x|x = x"),
    ]
    for a, b, exp, lbl in cases:
        res, z, lb = await run(dut, ALU_OR, a, b)
        SB.eq(f"OR   {lbl}", res, exp)

    for _ in range(ITERS):
        a = RNG.randint(0, M32); b = RNG.randint(0, M32)
        res, _, _ = await run(dut, ALU_OR, a, b)
        SB.eq(f"OR   random 0x{a:08X}|0x{b:08X}", res, a | b)

    # commutativity
    for _ in range(40):
        a = RNG.randint(0, M32); b = RNG.randint(0, M32)
        r1, _, _ = await run(dut, ALU_OR, a, b)
        r2, _, _ = await run(dut, ALU_OR, b, a)
        SB.true(f"OR   commutative 0x{a:08X}|0x{b:08X}", r1 == r2)


# ══════════════════════════════════════════════════════════════════
# XOR
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_xor(dut):
    SB.section("XOR  (ALU_XOR=1000)",
               "result = src1 ^ src2 bitwise")

    cases = [
        (0xAAAA_AAAA, 0x5555_5555, 0xFFFF_FFFF, "alternating bits -> all-ones"),
        (0xDEAD_BEEF, 0xDEAD_BEEF, 0x0000_0000, "x XOR x = 0 (self-inverse)"),
        (0xFFFF_FFFF, 0x0000_0000, 0xFFFF_FFFF, "x XOR 0 = x (identity)"),
        (0xFFFF_FFFF, 0xFFFF_FFFF, 0x0000_0000, "all-ones XOR all-ones = 0"),
        (0x0F0F_0F0F, 0xF0F0_F0F0, 0xFFFF_FFFF, "checkerboard complement"),
        (0x1357_9BDF, 0xFECA_8642, 0xED9D_1D9D, "arbitrary"),  # fixed: was 0xEDBD_3D9D
    ]
    for a, b, exp, lbl in cases:
        res, z, lb = await run(dut, ALU_XOR, a, b)
        SB.eq(f"XOR  {lbl}", res, exp)

    for _ in range(ITERS):
        a = RNG.randint(0, M32); b = RNG.randint(0, M32)
        res, _, _ = await run(dut, ALU_XOR, a, b)
        SB.eq(f"XOR  random 0x{a:08X}^0x{b:08X}", res, a ^ b)

    # double application = identity: (a XOR b) XOR b == a
    for _ in range(40):
        a = RNG.randint(0, M32); b = RNG.randint(0, M32)
        r1, _, _ = await run(dut, ALU_XOR, a, b)
        r2, _, _ = await run(dut, ALU_XOR, r1, b)
        SB.eq(f"XOR  double-apply identity 0x{a:08X}", r2, a)


# ══════════════════════════════════════════════════════════════════
# SLL
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_sll(dut):
    SB.section("SLL  (ALU_SLL=0100) — logical left shift",
               "shamt = src2[4:0]; vacated low bits are zero")

    cases = [
        (0x0000_0001,  0, 0x0000_0001, "shift by 0 = identity"),
        (0x0000_0001,  1, 0x0000_0002, "1 << 1"),
        (0x0000_0001,  8, 0x0000_0100, "1 << 8"),
        (0x0000_0001, 31, 0x8000_0000, "1 << 31 sets MSB"),
        (0xFFFF_FFFF,  4, 0xFFFF_FFF0, "all-ones << 4"),
        (0x0000_00FF,  8, 0x0000_FF00, "byte shift left one byte"),
        (0x0000_00FF, 16, 0x00FF_0000, "byte shift left two bytes"),
        (0x0000_00FF, 24, 0xFF00_0000, "byte shift to MSB lane"),
        (0x1234_5678,  4, 0x2345_6780, "nibble shift"),
        # RISC-V: shamt is src2[4:0], so shamt=32 uses low 5 bits = 0
        (0x0000_0001, 32, 0x0000_0001, "shamt=32 → low5=0 → no shift"),
        (0x0000_0001, 33, 0x0000_0002, "shamt=33 → low5=1 → shift 1"),
    ]
    for a, shamt, exp, lbl in cases:
        res, z, lb = await run(dut, ALU_SLL, a, shamt)
        SB.eq(f"SLL  {lbl}", res, exp)

    for _ in range(ITERS):
        a = RNG.randint(0, M32)
        sh = RNG.randint(0, 31)
        exp = (a << sh) & M32
        res, _, _ = await run(dut, ALU_SLL, a, sh)
        SB.eq(f"SLL  random 0x{a:08X}<<{sh}", res, exp)


# ══════════════════════════════════════════════════════════════════
# SRL
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_srl(dut):
    SB.section("SRL  (ALU_SRL=0110) — logical right shift",
               "shamt = src2[4:0]; vacated high bits are zero")

    cases = [
        (0x8000_0000,  0, 0x8000_0000, "shift by 0 = identity"),
        (0x8000_0000,  1, 0x4000_0000, "MSB >> 1, zero fills"),
        (0xFFFF_FFFF,  8, 0x00FF_FFFF, "all-ones >> 8"),
        (0xFFFF_FFFF, 31, 0x0000_0001, "all-ones >> 31 = 1"),
        (0x0000_0001,  1, 0x0000_0000, "1 >> 1 = 0"),
        (0xFF00_0000, 24, 0x0000_00FF, "MSB lane to byte"),
        (0x1234_5678,  4, 0x0123_4567, "nibble shift"),
        (0xDEAD_BEEF, 16, 0x0000_DEAD, "word half"),
    ]
    for a, sh, exp, lbl in cases:
        res, z, lb = await run(dut, ALU_SRL, a, sh)
        SB.eq(f"SRL  {lbl}", res, exp)

    for _ in range(ITERS):
        a = RNG.randint(0, M32); sh = RNG.randint(0, 31)
        res, _, _ = await run(dut, ALU_SRL, a, sh)
        SB.eq(f"SRL  random 0x{a:08X}>>{sh}", res, a >> sh)

    # logical: MSB of result must be 0 when sh >= 1
    for _ in range(60):
        a = RNG.randint(0, M32)
        res, _, _ = await run(dut, ALU_SRL, a, 1)
        SB.true(f"SRL  MSB=0 after >>1 on 0x{a:08X}", (res >> 31) == 0,
                f"MSB={res>>31}")


# ══════════════════════════════════════════════════════════════════
# SRA
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_sra(dut):
    SB.section("SRA  (ALU_SRA=1001) — arithmetic right shift",
               "shamt = src2[4:0]; MSB (sign) propagates into vacated bits")

    cases = [
        (0x8000_0000,  0, 0x8000_0000, "shift by 0 = identity"),
        (0x8000_0000,  1, 0xC000_0000, "neg MSB >> 1, sign fills"),
        (0xFFFF_FFFF,  1, 0xFFFF_FFFF, "-1 >> 1 = -1"),
        (0xFFFF_FFFF, 31, 0xFFFF_FFFF, "-1 >> 31 = -1"),
        (0x8000_0000, 31, 0xFFFF_FFFF, "INT_MIN >> 31 = -1"),
        (0x7FFF_FFFF,  1, 0x3FFF_FFFF, "INT_MAX >> 1, zero fills"),
        (0x4000_0000,  2, 0x1000_0000, "large pos >> 2"),
        (0x0000_00F0,  4, 0x0000_000F, "small pos >> 4"),
        (0xF000_0000,  4, 0xFF00_0000, "neg nibble >> 4"),
    ]
    for a, sh, exp, lbl in cases:
        res, z, lb = await run(dut, ALU_SRA, a, sh)
        SB.eq(f"SRA  {lbl}", res, exp)

    for _ in range(ITERS):
        a = RNG.randint(0, M32); sh = RNG.randint(0, 31)
        # Python arithmetic shift on signed value
        exp = (s32(a) >> sh) & M32
        res, _, _ = await run(dut, ALU_SRA, a, sh)
        SB.eq(f"SRA  random 0x{a:08X}>>a{sh}", res, exp)

    # sign preservation: if input is negative, output must still have MSB set
    for _ in range(60):
        a = RNG.randint(0x8000_0000, M32)   # negative value
        sh = RNG.randint(0, 30)
        res, _, _ = await run(dut, ALU_SRA, a, sh)
        SB.true(f"SRA  sign preserved for neg 0x{a:08X}>>{sh}",
                (res >> 31) == 1, f"MSB={res>>31}")


# ══════════════════════════════════════════════════════════════════
# SLT
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_slt(dut):
    SB.section("SLT  (ALU_SLT=0101) — signed less-than",
               "result is 0 or 1; both operands treated as two's-complement")

    cases = [
        # (src1_signed, src2_signed, expected, label)
        (-1,            0,           1, "-1 < 0"),
        ( 0,           -1,           0, "0 is not < -1"),
        (-2,           -1,           1, "-2 < -1"),
        (-1,           -2,           0, "-1 is not < -2"),
        ( 1,            2,           1, "1 < 2"),
        ( 2,            1,           0, "2 is not < 1"),
        ( 0,            0,           0, "equal → 0"),
        (-2147483648,   2147483647,  1, "INT_MIN < INT_MAX"),
        ( 2147483647,  -2147483648,  0, "INT_MAX is not < INT_MIN"),
        (-2147483648,  -2147483647,  1, "INT_MIN < INT_MIN+1"),
        ( 2147483646,   2147483647,  1, "INT_MAX-1 < INT_MAX"),
    ]
    for a_s, b_s, exp, lbl in cases:
        res, z, lb = await run(dut, ALU_SLT, a_s & M32, b_s & M32)
        SB.eq(f"SLT  {lbl}", res, exp)
        SB.true(f"SLT  result is 0 or 1 for {lbl}", res in (0, 1))

    for _ in range(ITERS):
        a = RNG.randint(0, M32); b = RNG.randint(0, M32)
        exp = 1 if s32(a) < s32(b) else 0
        res, _, _ = await run(dut, ALU_SLT, a, b)
        SB.eq(f"SLT  random 0x{a:08X}<s0x{b:08X}", res, exp)


# ══════════════════════════════════════════════════════════════════
# SLTU
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_sltu(dut):
    SB.section("SLTU  (ALU_SLTU=0111) — unsigned less-than",
               "result is 0 or 1; both operands treated as unsigned")

    cases = [
        (0x0000_0000, 0x0000_0001, 1, "0 <u 1"),
        (0x0000_0001, 0x0000_0000, 0, "1 is not <u 0"),
        (0xFFFF_FFFF, 0x0000_0000, 0, "UINT_MAX is not <u 0"),
        (0x0000_0000, 0xFFFF_FFFF, 1, "0 <u UINT_MAX"),
        (0x7FFF_FFFF, 0x8000_0000, 1, "INT_MAX <u INT_MIN (unsigned view)"),
        (0x8000_0000, 0x7FFF_FFFF, 0, "INT_MIN not <u INT_MAX (unsigned view)"),
        (0xABCD_1234, 0xABCD_1234, 0, "equal → 0"),
        (0x0000_0001, 0x0000_0002, 1, "1 <u 2"),
        (0xFFFE_FFFF, 0xFFFF_0000, 1, "large unsigned comparison"),
    ]
    for a, b, exp, lbl in cases:
        res, z, lb = await run(dut, ALU_SLTU, a, b)
        SB.eq(f"SLTU {lbl}", res, exp)
        SB.true(f"SLTU result is 0 or 1 for {lbl}", res in (0, 1))

    for _ in range(ITERS):
        a = RNG.randint(0, M32); b = RNG.randint(0, M32)
        exp = 1 if a < b else 0
        res, _, _ = await run(dut, ALU_SLTU, a, b)
        SB.eq(f"SLTU random 0x{a:08X}<u0x{b:08X}", res, exp)


# ══════════════════════════════════════════════════════════════════
# STATUS FLAGS  (zero & last_bit)
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_status_flags(dut):
    SB.section("STATUS FLAGS — zero and last_bit correctness",
               "zero = (result==0); last_bit = result[0]")

    # (ctrl, src1, src2, exp_result, exp_zero, exp_lb, label)
    cases = [
        (ALU_ADD,  0xFFFF_FFFF, 0x0000_0001, 0x0000_0000, 1, 0, "ADD overflow → zero=1"),
        (ALU_SUB,  0xCAFE_BABE, 0xCAFE_BABE, 0x0000_0000, 1, 0, "SUB x-x → zero=1"),
        (ALU_AND,  0xAAAA_AAAA, 0x5555_5555, 0x0000_0000, 1, 0, "AND checkerboard → zero=1"),
        (ALU_XOR,  0xDEAD_BEEF, 0xDEAD_BEEF, 0x0000_0000, 1, 0, "XOR x^x → zero=1"),
        (ALU_ADD,  0x0000_0001, 0x0000_0002, 0x0000_0003, 0, 1, "ADD odd result → lb=1"),
        (ALU_OR,   0x0000_0001, 0x0000_0000, 0x0000_0001, 0, 1, "OR lsb → lb=1"),
        (ALU_SRL,  0x0000_0003, 1,           0x0000_0001, 0, 1, "SRL odd → lb=1"),
        (ALU_SLL,  0x0000_0001, 1,           0x0000_0002, 0, 0, "SLL 1<<1 even → lb=0"),
        (ALU_SUB,  0x0000_0001, 0x0000_0000, 0x0000_0001, 0, 1, "SUB = 1 → lb=1"),
        (ALU_AND,  0xFFFF_FFFF, 0xFFFF_FFFE, 0xFFFF_FFFE, 0, 0, "AND even → lb=0"),
    ]
    for ctrl, a, b, exp_r, exp_z, exp_lb, lbl in cases:
        op = OP_NAME.get(ctrl, f"0b{ctrl:04b}")
        res, z, lb = await run(dut, ctrl, a, b)
        SB.eq(  f"FLAGS [{op}] result  {lbl}", res, exp_r)
        SB.flag(f"FLAGS [{op}] zero    {lbl}", z,   exp_z)
        SB.flag(f"FLAGS [{op}] last_bit {lbl}", lb,  exp_lb)

    # randomised: verify zero and lb derived correctly from alu_result
    for _ in range(100):
        ctrl = RNG.choice(list(OP_NAME.keys()))
        a = RNG.randint(0, M32); b = RNG.randint(0, M32)
        res, z, lb = await run(dut, ctrl, a, b)
        SB.flag(f"FLAGS zero consistency ctrl={ctrl:04b}", z, 1 if res == 0 else 0)
        SB.flag(f"FLAGS lb   consistency ctrl={ctrl:04b}", lb, res & 1)


# ══════════════════════════════════════════════════════════════════
# UNUSED CONTROL CODES  → result must be 0
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_unused_codes(dut):
    SB.section("UNUSED CONTROL CODES  (0b1010 – 0b1111) → result = 0",
               "hardware default: unimplemented opcodes must not produce garbage")

    UNUSED = [0b1010, 0b1011, 0b1100, 0b1101, 0b1110, 0b1111]
    POISONS = [0xDEAD_BEEF, 0xCAFE_BABE, 0xFFFF_FFFF, 0x0000_0001,
               0x8000_0000, 0xAAAA_AAAA]

    for code in UNUSED:
        for a in POISONS:
            for b in (0x0000_0001, 0xFFFF_FFFF):
                res, z, lb = await run(dut, code, a, b)
                SB.eq(  f"DFLT ctrl=0b{code:04b} src1=0x{a:08X} → 0",     res, 0)
                SB.flag(f"DFLT ctrl=0b{code:04b} zero=1",                   z,   1)
                SB.flag(f"DFLT ctrl=0b{code:04b} last_bit=0",               lb,  0)


# ══════════════════════════════════════════════════════════════════
# CROSS-OPERATION PROPERTIES
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_algebraic_properties(dut):
    SB.section("ALGEBRAIC PROPERTIES — invariants that must hold across operations",
               "DeMorgan, distributivity samples, shift-add equivalence, etc.")

    for _ in range(60):
        a = RNG.randint(0, M32); b = RNG.randint(0, M32)

        # DeMorgan: ~(A&B) == ~A | ~B   →   (A&B) XOR FFFF == (A XOR FFFF) OR (B XOR FFFF)
        ab,  _, _ = await run(dut, ALU_AND, a, b)
        not_ab, _, _ = await run(dut, ALU_XOR, ab, M32)
        na, _, _  = await run(dut, ALU_XOR, a, M32)
        nb, _, _  = await run(dut, ALU_XOR, b, M32)
        na_or_nb, _, _ = await run(dut, ALU_OR, na, nb)
        SB.true(f"DeMorgan ~(A&B)==~A|~B  A=0x{a:08X}", not_ab == na_or_nb,
                f"0x{not_ab:08X}==0x{na_or_nb:08X}")

        # ADD then SUB = identity: (A+B)-B == A
        apb, _, _ = await run(dut, ALU_ADD, a, b)
        back, _, _ = await run(dut, ALU_SUB, apb, b)
        SB.eq(f"(A+B)-B=A  A=0x{a:08X}", back, a)

        # SLL by 1 == ADD with itself: A<<1 == A+A
        sll1, _, _ = await run(dut, ALU_SLL, a, 1)
        add2, _, _ = await run(dut, ALU_ADD, a, a)
        SB.eq(f"A<<1==A+A  A=0x{a:08X}", sll1, add2)

        # XOR self-inverse: (A XOR B) XOR B == A
        axb, _, _ = await run(dut, ALU_XOR, a, b)
        inv, _, _ = await run(dut, ALU_XOR, axb, b)
        SB.eq(f"XOR self-inverse A=0x{a:08X}", inv, a)

        # SLT antisymmetry: if A<B then !(B<A)
        slt_ab, _, _ = await run(dut, ALU_SLT, a, b)
        slt_ba, _, _ = await run(dut, ALU_SLT, b, a)
        if s32(a) != s32(b):
            SB.true(f"SLT antisymmetry 0x{a:08X} vs 0x{b:08X}",
                    slt_ab != slt_ba,
                    f"slt(a,b)={slt_ab} slt(b,a)={slt_ba}")


# ══════════════════════════════════════════════════════════════════
# FINAL SUMMARY
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def print_summary(dut):
    await Timer(1, units="ns")
    SB.summary()
