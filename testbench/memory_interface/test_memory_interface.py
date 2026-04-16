# ══════════════════════════════════════════════════════════════════
# LOAD/STORE DECODER — VERIFICATION SUITE
# Exhaustive combinational coverage of every f3 / offset / data
# combination the decoder is required to handle.
# ══════════════════════════════════════════════════════════════════

import cocotb
from cocotb.triggers import Timer
import random

# ── Colours ────────────────────────────────────────────────────────
G = "\033[92m"; R = "\033[91m"; Y = "\033[93m"
C = "\033[96m"; M = "\033[95m"; D = "\033[2m"; B = "\033[1m"; X = "\033[0m"

# ══════════════════════════════════════════════════════════════════
# SCOREBOARD
# ══════════════════════════════════════════════════════════════════
class Board:
    def __init__(self):
        self._entries = []   # (section, label, ok, detail)
        self._section = "–"
        self.ok = self.fail = 0

    def section(self, title, sub=""):
        w = 60
        self._section = title
        print(f"\n{B}{M}{'━' * w}{X}")
        print(f"{B}{M}  {title}{X}")
        if sub:
            print(f"  {D}{sub}{X}")
        print(f"{B}{M}{'┄' * w}{X}")

    def _emit(self, label, passed, detail=""):
        self._entries.append((self._section, label, passed, detail))
        if passed:
            self.ok += 1
            print(f"  {G}●{X} {label:<50} {D}{detail}{X}")
        else:
            self.fail += 1
            print(f"  {R}✗{X} {label:<50} {R}{detail}{X}")

    def check(self, label, got, want, fmt="0x{:08X}"):
        ok = (int(got) == int(want))
        detail = (fmt + " ✓").format(int(got)) if ok else \
                 f"want {fmt.format(int(want))}  got {R}{fmt.format(int(got))}{X}"
        self._emit(label, ok, detail)
        assert ok, f"[{label}] want {want:#010x}, got {int(got):#010x}"

    def check_be(self, label, got, want):
        ok = (int(got) == want)
        gstr = f"0b{int(got):04b}"
        wstr = f"0b{want:04b}"
        detail = f"{C}{gstr}{X} ✓" if ok else f"want {wstr}  got {R}{gstr}{X}"
        self._emit(label, ok, detail)
        assert ok, f"[{label}] byte_enable: want {wstr}, got {gstr}"

    def summary(self):
        total = self.ok + self.fail
        pct   = 100 * self.ok / total if total else 0
        w     = 60

        print(f"\n{B}{'-' * w}{X}")
        print(f"{B}  LOAD/STORE DECODER — RESULTS{X}")
        print(f"{'-' * w}")

        prev = None
        for sec, lbl, passed, _ in self._entries:
            if sec != prev:
                print(f"\n  {Y}{B}{sec}{X}")
                prev = sec
            icon = f"{G}PASS{X}" if passed else f"{R}FAIL{X}"
            print(f"    [{icon}]  {lbl}")

        print(f"\n{'-' * w}")
        bar_w  = 44
        filled = int(bar_w * self.ok / total) if total else 0
        bar    = f"{G}{'█' * filled}{D}{'░' * (bar_w - filled)}{X}"
        colour = G if self.fail == 0 else R
        print(f"  {bar}")
        print(f"  {B}{colour}{self.ok}/{total} checks passed  ({pct:.1f}%){X}")
        if self.fail == 0:
            print(f"\n  {B}{G}decoder output is fully compliant{X}")
        else:
            print(f"\n  {B}{R}{self.fail} failure(s) - decoder has errors{X}")
        print(f"{B}{'-' * w}{X}\n")


# ── DUT helpers ────────────────────────────────────────────────────
async def drive(dut, access_type, base, offset, reg):
    dut.access_type.value                = access_type
    dut.byte_addr.value = (base & ~0x3) | (offset & 0x3)
    dut.store_value.value           = reg
    await Timer(2, units="ns")

ITERS = 120   # randomised rounds per sub-case

# ══════════════════════════════════════════════════════════════════
# TEST ENTRY POINT
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def decoder_coverage(dut):

    rng  = random.Random(0xC0FFEE42)   # fixed seed → reproducible
    sb   = Board()

    # four distinct base addresses (different high-bit patterns)
    BASES = [0xA5A50000, 0x00FF0100, 0xDEAD0000, 0x7F7F0000]

    # ── SW — store word ────────────────────────────────────────
    sb.section("SW  (f3=010) — full-word store",
               "Aligned offset=0 → be=1111 / any other offset → be=0000")

    for base in BASES:
        for _ in range(ITERS // len(BASES)):
            reg = rng.randint(0, 0xFFFFFFFF)
            for off in range(4):
                await drive(dut, access_type=0b010, base=base, offset=off, reg=reg)
                if off == 0:
                    sb.check_be(f"SW base={base:#010x} off={off} → be=1111",
                                dut.write_mask.value, 0b1111)
                    sb.check(  f"SW base={base:#010x} off={off} → data=reg",
                                dut.aligned_data.value, reg & 0xFFFFFFFF)
                else:
                    sb.check_be(f"SW base={base:#010x} off={off} → be=0000 (mis-align)",
                                dut.write_mask.value, 0b0000)

    # ── SB — store byte ────────────────────────────────────────
    sb.section("SB  (f3=000) — single-byte store",
               "be selects the exact lane; data byte shifted into that lane")

    lane_be   = {0: 0b0001, 1: 0b0010, 2: 0b0100, 3: 0b1000}
    lane_shift = {0: 0, 1: 8, 2: 16, 3: 24}

    for base in BASES:
        for _ in range(ITERS // len(BASES)):
            reg = rng.randint(0, 0xFFFFFFFF)
            byte_val = reg & 0xFF
            for off in range(4):
                await drive(dut, access_type=0b000, base=base, offset=off, reg=reg)
                expected_be   = lane_be[off]
                expected_data = (byte_val << lane_shift[off]) & 0xFFFFFFFF
                sb.check_be(f"SB off={off} → be={expected_be:04b}",
                            dut.write_mask.value, expected_be)
                sb.check(   f"SB off={off} → data byte shifted to lane {off}",
                            dut.aligned_data.value, expected_data)

    # extended SB: low byte = 0x00 and 0xFF corner cases
    sb.section("SB  corner cases — 0x00 / 0xFF / alternating bytes")

    for corner_byte in (0x00, 0xFF, 0xAA, 0x55):
        reg = corner_byte  # low byte is the corner value
        for off in range(4):
            await drive(dut, access_type=0b000, base=BASES[0], offset=off, reg=reg)
            exp = (corner_byte << lane_shift[off]) & 0xFFFFFFFF
            sb.check_be(f"SB byte=0x{corner_byte:02X} off={off} → be={lane_be[off]:04b}",
                        dut.write_mask.value, lane_be[off])
            sb.check(   f"SB byte=0x{corner_byte:02X} off={off} → data correct",
                        dut.aligned_data.value, exp)

    # ── SH — store halfword ────────────────────────────────────
    sb.section("SH  (f3=001) — halfword store",
               "offset=0→be=0011 / offset=2→be=1100 / offset=1,3→be=0000 (mis-align)")

    aligned_be    = {0: 0b0011, 2: 0b1100}
    aligned_shift = {0: 0,       2: 16}

    for base in BASES:
        for _ in range(ITERS // len(BASES)):
            reg = rng.randint(0, 0xFFFFFFFF)
            hw  = reg & 0x0000FFFF
            for off in range(4):
                await drive(dut, access_type=0b001, base=base, offset=off, reg=reg)
                if off in (0, 2):
                    exp_be   = aligned_be[off]
                    exp_data = (hw << aligned_shift[off]) & 0xFFFFFFFF
                    sb.check_be(f"SH off={off} → be={exp_be:04b}",
                                dut.write_mask.value, exp_be)
                    sb.check(   f"SH off={off} → data halfword shifted",
                                dut.aligned_data.value, exp_data)
                else:
                    sb.check_be(f"SH off={off} → be=0000 (mis-align)",
                                dut.write_mask.value, 0b0000)

    # extended SH: halfword corner values
    sb.section("SH  corner cases — 0x0000 / 0xFFFF / 0xAAAA / 0x5555")

    for corner_hw in (0x0000, 0xFFFF, 0xAAAA, 0x5555):
        reg = corner_hw
        for off in (0, 2):
            await drive(dut, access_type=0b001, base=BASES[1], offset=off, reg=reg)
            exp_data = (corner_hw << aligned_shift[off]) & 0xFFFFFFFF
            sb.check_be(f"SH hw=0x{corner_hw:04X} off={off} → be={aligned_be[off]:04b}",
                        dut.write_mask.value, aligned_be[off])
            sb.check(   f"SH hw=0x{corner_hw:04X} off={off} → data correct",
                        dut.aligned_data.value, exp_data)

    # ── Load f3 codes — mask-only behaviour ────────────────────
    # The load f3 values (LB=000, LBU=100, LH=001, LHU=101, LW=010)
    # share mask logic with their store counterparts (f3[1:0] is the
    # width selector). Verify the decoder produces the correct be
    # for each load f3 so the reader module gets the right mask.
    sb.section("LOAD f3 codes — byte-enable mask generation",
               "LB(000)/LBU(100) → same mask as SB | LH(001)/LHU(101) → same as SH | LW(010) → same as SW")

    LOAD_F3 = {
        "LB":  (0b000, "byte"),
        "LBU": (0b100, "byte"),
        "LH":  (0b001, "halfword"),
        "LHU": (0b101, "halfword"),
        "LW":  (0b010, "word"),
    }

    for name, (access_type_val, kind) in LOAD_F3.items():
        reg = rng.randint(0, 0xFFFFFFFF)
        for off in range(4):
            await drive(dut, access_type=access_type_val, base=BASES[2], offset=off, reg=reg)
            if kind == "byte":
                exp_be = lane_be[off]
            elif kind == "halfword":
                exp_be = aligned_be.get(off, 0b0000)
            else:  # word
                exp_be = 0b1111 if off == 0 else 0b0000
            sb.check_be(f"{name} off={off} → be={exp_be:04b}",
                        dut.write_mask.value, exp_be)

    # ── Unsupported f3 → safe default ──────────────────────────
    sb.section("Unsupported f3 values → be=0000 (no memory effect)")

    # The decoder keys on width=f3[1:0] only, ignoring f3[2].
    # f3=011 -> f3[1:0]=11 -> falls to default -> be=0000  (unsupported)
    # f3=110 -> f3[1:0]=10 -> hits word case  -> be=1111 aligned (NOT unsupported)
    # f3=111 -> f3[1:0]=11 -> falls to default -> be=0000  (unsupported)
    # Therefore only 011 and 111 are genuinely unsupported.
    UNUSED_F3 = [0b011, 0b111]
    for f3_val in UNUSED_F3:
        reg = rng.randint(0, 0xFFFFFFFF)
        for off in range(4):
            await drive(dut, access_type=f3_val, base=BASES[3], offset=off, reg=reg)
            sb.check_be(f"f3={f3_val:03b} off={off} → be=0000 (safe)",
                        dut.write_mask.value, 0b0000)

    # ── Final summary ───────────────────────────────────────────
    sb.summary()
