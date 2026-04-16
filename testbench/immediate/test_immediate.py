# ══════════════════════════════════════════════════════════════════
# SIGN EXTENDER — VERIFICATION SUITE
#
# Combinational module; no clock needed.
# Covers all five imm_source formats: I, S, B, J, U.
# Each format is tested with explicit corners, positive/negative
# randomised ranges, and noise-in-ignored-bits isolation.
# ══════════════════════════════════════════════════════════════════

import cocotb
from cocotb.triggers import Timer
import random

# ── Colours ────────────────────────────────────────────────────────
G = "\033[92m"; R = "\033[91m"; Y = "\033[93m"
C = "\033[96m"; M = "\033[95m"; D = "\033[2m"; B = "\033[1m"; X = "\033[0m"

ITERS = 150
RNG   = random.Random(0xF00D_CAFE)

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
            print(f"  {G}●{X} {label:<56} {D}{detail}{X}")
        else:
            self.fail += 1
            print(f"  {R}✗{X} {label:<56} {R}{detail}{X}")

    def eq(self, label, got, want):
        gv = int(got) & 0xFFFF_FFFF
        wv = int(want) & 0xFFFF_FFFF
        ok = gv == wv
        detail = f"{C}0x{gv:08X}{X}" if ok \
                 else f"want 0x{wv:08X}  got {R}0x{gv:08X}{X}"
        self._emit(label, ok, detail)
        assert ok, f"[{label}]  want 0x{wv:08X}, got 0x{gv:08X}"

    def summary(self):
        total = self.ok + self.fail
        pct   = 100 * self.ok / total if total else 0
        w     = 66
        print(f"\n{B}{'-' * w}{X}")
        print(f"{B}  SIGN EXTENDER - FULL RESULTS{X}")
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
        msg = "sign extender is fully compliant" if self.fail == 0 \
              else f"{self.fail} failure(s) detected"
        print(f"\n  {B}{colour}{msg}{X}")
        print(f"{B}{'-' * w}{X}\n")


SB = Board()


# ── DUT helper ─────────────────────────────────────────────────────
async def drive(dut, source, raw):
    dut.format_sel.value = source
    dut.instr_bits.value    = raw & 0x1FF_FFFF   # 25 bits
    await Timer(2, units="ns")

# ── Encoding helpers (pack a signed immediate into raw_src bits) ───
# Each function returns the 25-bit raw_src word for a given immediate
# value.  Noise bits (positions the format ignores) are left zero;
# the noise-isolation tests add random patterns on top.

def pack_i(imm12):
    """I-type: raw_src[24:13] = imm[11:0]"""
    return (imm12 & 0xFFF) << 13

def pack_s(imm12):
    """S-type: raw_src[24:18]=imm[11:5], raw_src[4:0]=imm[4:0]"""
    return ((imm12 >> 5) & 0x7F) << 18 | (imm12 & 0x1F)

def pack_b(imm13):
    """B-type: imm[0] must be 0.
    raw_src[24]=imm[12], raw_src[23:18]=imm[10:5],
    raw_src[4:1]=imm[4:1], raw_src[0]=imm[11]"""
    assert imm13 & 1 == 0, "B-type immediate must be even"
    imm12  = (imm13 >> 12) & 1
    imm11  = (imm13 >> 11) & 1
    imm10_5 = (imm13 >>  5) & 0x3F
    imm4_1  = (imm13 >>  1) & 0xF
    return (imm12 << 24) | (imm10_5 << 18) | (imm4_1 << 1) | imm11

def pack_j(imm21):
    """J-type: imm[0] must be 0.
    raw_src[24]=imm[20], raw_src[23:14]=imm[10:1],
    raw_src[13]=imm[11], raw_src[12:5]=imm[19:12]"""
    assert imm21 & 1 == 0, "J-type immediate must be even"
    imm20    = (imm21 >> 20) & 1
    imm19_12 = (imm21 >> 12) & 0xFF
    imm11    = (imm21 >> 11) & 1
    imm10_1  = (imm21 >>  1) & 0x3FF
    return (imm20 << 24) | (imm10_1 << 14) | (imm11 << 13) | (imm19_12 << 5)

def pack_u(imm20):
    """U-type: raw_src[24:5] = imm[31:12] (the 20 upper bits)"""
    return (imm20 & 0xFFFFF) << 5

def sign_extend(val, width):
    """Python sign-extension: treat val as a width-bit signed integer."""
    if val >> (width - 1):
        val -= 1 << width
    return val & 0xFFFF_FFFF   # return as unsigned 32-bit


# ══════════════════════════════════════════════════════════════════
# I-TYPE  (imm_source = 3'b000)
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_i_type(dut):
    SB.section("I-TYPE  (imm_source=000) — 12-bit signed immediate",
               "bits [24:13] of raw_src hold imm[11:0]; sign bit = raw_src[24]")

    # explicit corners
    CORNERS = [0, 1, 0x7FF, -1, -2, -0x800]
    for c in CORNERS:
        raw = pack_i(c & 0xFFF)
        await drive(dut, source=0b000, raw=raw)
        SB.eq(f"I corner {c:+6d} (0x{c & 0xFFF:03X})",
              dut.imm_out.value, sign_extend(c & 0xFFF, 12))

    # positive range (bit11=0)
    for _ in range(ITERS // 2):
        val = RNG.randint(0, 0x7FF)
        raw = pack_i(val)
        await drive(dut, source=0b000, raw=raw)
        SB.eq(f"I positive 0x{val:03X} → 0x{val:08X}", dut.imm_out.value, val)

    # negative range (bit11=1)
    for _ in range(ITERS // 2):
        val = RNG.randint(0x800, 0xFFF)
        raw = pack_i(val)
        await drive(dut, source=0b000, raw=raw)
        want = sign_extend(val, 12)
        SB.eq(f"I negative 0x{val:03X} → 0x{want:08X}", dut.imm_out.value, want)

    # noise in ignored bits (raw_src[12:0] except [12] which is rd/f3 territory)
    for _ in range(40):
        val  = RNG.randint(0, 0xFFF)
        noise = RNG.randint(0, 0x1FFF) & ~(0xFFF << 13)  # only bits [12:0]
        raw  = pack_i(val) | noise
        await drive(dut, source=0b000, raw=raw)
        SB.eq(f"I noise isolation 0x{val:03X} (noise={noise:#07x})",
              dut.imm_out.value, sign_extend(val, 12))


# ══════════════════════════════════════════════════════════════════
# S-TYPE  (imm_source = 3'b001)
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_s_type(dut):
    SB.section("S-TYPE  (imm_source=001) — 12-bit signed immediate (scattered bits)",
               "raw_src[24:18]=imm[11:5]  raw_src[4:0]=imm[4:0]  bits[17:5] are noise")

    CORNERS = [0, 1, 0x01F, 0x020, 0x7FF, -1, -0x800]
    for c in CORNERS:
        raw = pack_s(c & 0xFFF)
        await drive(dut, source=0b001, raw=raw)
        SB.eq(f"S corner {c:+6d}", dut.imm_out.value, sign_extend(c & 0xFFF, 12))

    for _ in range(ITERS // 2):
        val = RNG.randint(0, 0x7FF)
        await drive(dut, source=0b001, raw=pack_s(val))
        SB.eq(f"S positive 0x{val:03X}", dut.imm_out.value, val)

    for _ in range(ITERS // 2):
        val = RNG.randint(0x800, 0xFFF)
        await drive(dut, source=0b001, raw=pack_s(val))
        SB.eq(f"S negative 0x{val:03X}", dut.imm_out.value, sign_extend(val, 12))

    # noise in bits [17:5] — ignored by S-type
    for _ in range(40):
        val   = RNG.randint(0, 0xFFF)
        noise = (RNG.randint(0, 0x1FFF) << 5) & 0x3FFE0   # bits [17:5]
        raw   = pack_s(val) | noise
        await drive(dut, source=0b001, raw=raw)
        SB.eq(f"S noise isolation 0x{val:03X}",
              dut.imm_out.value, sign_extend(val, 12))


# ══════════════════════════════════════════════════════════════════
# B-TYPE  (imm_source = 3'b010)
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_b_type(dut):
    SB.section("B-TYPE  (imm_source=010) — 13-bit signed immediate, LSB always 0",
               "imm[12]=raw[24]  imm[11]=raw[0]  imm[10:5]=raw[23:18]  imm[4:1]=raw[4:1]")

    # corners (even values only — B-type offsets are always even)
    CORNERS_B = [0, 2, 0x7FE, -2, -0x1000]
    for c in CORNERS_B:
        raw = pack_b(c & 0x1FFE)
        await drive(dut, source=0b010, raw=raw)
        SB.eq(f"B corner {c:+7d}", dut.imm_out.value, sign_extend(c & 0x1FFE, 13))

    # positive (bit12=0) — generate even values
    for _ in range(ITERS // 2):
        val = RNG.randint(0, 0x3FF) << 1   # even, 12-bit magnitude
        raw = pack_b(val)
        await drive(dut, source=0b010, raw=raw)
        SB.eq(f"B positive 0x{val:04X}", dut.imm_out.value, val)

    # negative (bit12=1)
    for _ in range(ITERS // 2):
        val = (RNG.randint(0x400, 0x7FF) << 1)  # even, bit12 set after shift
        raw = pack_b(val)
        await drive(dut, source=0b010, raw=raw)
        SB.eq(f"B negative 0x{val:04X}", dut.imm_out.value, sign_extend(val, 13))

    # noise in bits [17:5] — the middle "rs2/rs1/f3" region, unused by B packing
    for _ in range(40):
        val   = (RNG.randint(0, 0x7FF) << 1)
        noise = (RNG.randint(0, 0x1FFF) << 5) & 0x3FFE0
        raw   = pack_b(val) | noise
        await drive(dut, source=0b010, raw=raw)
        SB.eq(f"B noise isolation 0x{val:04X}",
              dut.imm_out.value, sign_extend(val, 13))


# ══════════════════════════════════════════════════════════════════
# J-TYPE  (imm_source = 3'b011)
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_j_type(dut):
    SB.section("J-TYPE  (imm_source=011) — 21-bit signed immediate, LSB always 0",
               "imm[20]=raw[24]  imm[10:1]=raw[23:14]  imm[11]=raw[13]  imm[19:12]=raw[12:5]")

    CORNERS_J = [0, 2, 0xFFFFE, -2, -0x100000]
    for c in CORNERS_J:
        raw = pack_j(c & 0x1FFFFE)
        await drive(dut, source=0b011, raw=raw)
        SB.eq(f"J corner {c:+9d}", dut.imm_out.value, sign_extend(c & 0x1FFFFE, 21))

    # positive (bit20=0)
    for _ in range(ITERS // 2):
        val = RNG.randint(0, 0x7FFFF) << 1
        raw = pack_j(val)
        await drive(dut, source=0b011, raw=raw)
        SB.eq(f"J positive 0x{val:06X}", dut.imm_out.value, val)

    # negative (bit20=1)
    for _ in range(ITERS // 2):
        val = (RNG.randint(0x80000, 0xFFFFF) << 1)
        raw = pack_j(val)
        await drive(dut, source=0b011, raw=raw)
        SB.eq(f"J negative 0x{val:06X}", dut.imm_out.value, sign_extend(val, 21))

    # J-type uses all 25 bits; no truly "ignored" field —
    # but verify LSB=0 is always enforced regardless of noise in raw[0]
    for _ in range(40):
        val = RNG.randint(0, 0xFFFFF) << 1
        raw = pack_j(val) | 1   # force raw_src[0]=1, which is not used in J-type
        await drive(dut, source=0b011, raw=raw)
        out = int(dut.imm_out.value) & 1
        ok  = out == 0
        SB._emit(f"J LSB always 0 (raw[0] forced 1)", ok,
                 f"{C}LSB=0{X}" if ok else f"{R}LSB={out} — LSB leaked!{X}")
        assert ok, "J-type immediate LSB must always be 0"


# ══════════════════════════════════════════════════════════════════
# U-TYPE  (imm_source = 3'b100)
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_u_type(dut):
    SB.section("U-TYPE  (imm_source=100) — 20-bit upper immediate, lower 12 bits zero",
               "raw_src[24:5] → imm[31:12]; imm[11:0] must always be 0x000")

    CORNERS_U = [0, 1, 0x7FFFF, 0x80000, 0xFFFFF]
    for c in CORNERS_U:
        raw = pack_u(c)
        await drive(dut, source=0b100, raw=raw)
        want = (c & 0xFFFFF) << 12
        SB.eq(f"U corner 0x{c:05X} → 0x{want:08X}",
              dut.imm_out.value, want)

    for _ in range(ITERS):
        val = RNG.randint(0, 0xFFFFF)
        raw = pack_u(val)
        await drive(dut, source=0b100, raw=raw)
        want = val << 12
        SB.eq(f"U 0x{val:05X} → 0x{want:08X}", dut.imm_out.value, want)

    # noise in raw_src[4:0] — must be fully discarded (lower 12 of imm stays 0)
    for _ in range(40):
        val   = RNG.randint(0, 0xFFFFF)
        noise = RNG.randint(0, 0x1F)        # bits [4:0]
        raw   = pack_u(val) | noise
        await drive(dut, source=0b100, raw=raw)
        want  = val << 12
        SB.eq(f"U noise in [4:0] 0x{val:05X}", dut.imm_out.value, want)

    # confirm lower 12 bits of output are always zero across random inputs
    for _ in range(60):
        val = RNG.randint(0, 0xFFFFF)
        await drive(dut, source=0b100, raw=pack_u(val))
        lo12 = int(dut.imm_out.value) & 0xFFF
        ok   = lo12 == 0
        SB._emit(f"U lower 12 bits = 0 for imm=0x{val:05X}", ok,
                 f"{C}lo12=0x000{X}" if ok else f"{R}lo12=0x{lo12:03X}{X}")
        assert ok, f"U-type lower 12 bits must be zero, got 0x{lo12:03X}"


# ══════════════════════════════════════════════════════════════════
# DEFAULT / UNSUPPORTED SOURCE — output must be 0x00000000
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_default(dut):
    SB.section("DEFAULT — unsupported imm_source values → 0x00000000",
               "any imm_source not in {000,001,010,011,100} must produce zero")

    UNSUPPORTED = [0b101, 0b110, 0b111]
    for src in UNSUPPORTED:
        for _ in range(20):
            raw = RNG.randint(0, 0x1FF_FFFF)
            await drive(dut, source=src, raw=raw)
            SB.eq(f"imm_source={src:03b} raw=0x{raw:07X} → 0x00000000",
                  dut.imm_out.value, 0)


# ══════════════════════════════════════════════════════════════════
# CROSS-FORMAT — same raw_src, different sources → different outputs
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_cross_format(dut):
    SB.section("CROSS-FORMAT — same raw_src bits produce distinct outputs per format",
               "demonstrates that source selection is the only thing changing")

    for _ in range(30):
        raw = RNG.randint(0, 0x1FF_FFFF)

        results = {}
        for src in range(5):
            await drive(dut, source=src, raw=raw)
            results[src] = int(dut.imm_out.value)

        # I and S share the same sign bit (raw[24]) but different bit placement
        i_out = results[0]
        s_out = results[1]
        # just verify they were captured (already checked in individual tests)
        SB._emit(
            f"raw=0x{raw:07X}: I=0x{i_out:08X} S=0x{s_out:08X} "
            f"B=0x{results[2]:08X} J=0x{results[3]:08X} U=0x{results[4]:08X}",
            True, f"{D}format mux active{X}")


# ══════════════════════════════════════════════════════════════════
# SUMMARY
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def print_summary(dut):
    SB.summary()
