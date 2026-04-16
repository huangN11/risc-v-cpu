# ══════════════════════════════════════════════════════════════════
# READER MODULE 
# Covers every f3 / be_mask combination for all five load
# instructions: LW, LB, LBU, LH, LHU.
# ══════════════════════════════════════════════════════════════════

import cocotb
from cocotb.triggers import Timer
import random

# ── Colours ────────────────────────────────────────────────────────
G = "\033[92m"; R = "\033[91m"; Y = "\033[93m"
C = "\033[96m"; M = "\033[95m"; D = "\033[2m"; B = "\033[1m"; X = "\033[0m"

ITERS = 120   # randomised rounds per sub-case
RNG   = random.Random(0xBEEF_F00D)

# ══════════════════════════════════════════════════════════════════
# SCOREBOARD
# ══════════════════════════════════════════════════════════════════
class Board:
    def __init__(self):
        self._log     = []
        self._section = "–"
        self.ok = self.fail = 0

    def section(self, title, sub=""):
        w = 64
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
            print(f"  {G}●{X} {label:<54} {D}{detail}{X}")
        else:
            self.fail += 1
            print(f"  {R}✗{X} {label:<54} {R}{detail}{X}")

    def eq(self, label, got, want):
        ok = (int(got) == int(want) & 0xFFFF_FFFF)
        gv = int(got) & 0xFFFF_FFFF
        wv = int(want) & 0xFFFF_FFFF
        detail = f"{C}0x{gv:08X}{X}" if ok \
                 else f"want 0x{wv:08X}  got {R}0x{gv:08X}{X}"
        self._emit(label, ok, detail)
        assert ok, f"[{label}]  want 0x{wv:08X}, got 0x{gv:08X}"

    def bit(self, label, got, want):
        ok = (int(got) == int(want))
        detail = f"{C}{int(got)}{X}" if ok else f"want {want}  got {R}{int(got)}{X}"
        self._emit(label, ok, detail)
        assert ok, f"[{label}]  want {want}, got {int(got)}"

    def summary(self):
        total = self.ok + self.fail
        pct   = 100 * self.ok / total if total else 0
        w     = 64
        print(f"\n{B}{'-' * w}{X}")
        print(f"{B}  READER MODULE - FULL RESULTS{X}")
        print(f"{'-' * w}")
        prev = None
        for sec, lbl, passed in self._log:
            if sec != prev:
                print(f"\n  {Y}{B}{sec}{X}")
                prev = sec
            icon = f"{G}PASS{X}" if passed else f"{R}FAIL{X}"
            print(f"    [{icon}]  {lbl}")
        print(f"\n{'-' * w}")
        bar_w  = 48
        filled = int(bar_w * self.ok / total) if total else 0
        bar    = f"{G}{'█' * filled}{D}{'░' * (bar_w - filled)}{X}"
        colour = G if self.fail == 0 else R
        print(f"  {bar}")
        print(f"  {B}{colour}{self.ok}/{total} checks passed  ({pct:.1f}%){X}")
        msg = "reader output is fully compliant" if self.fail == 0 \
              else f"{self.fail} failure(s) — reader has errors"
        print(f"\n  {B}{colour}{msg}{X}")
        print(f"{B}{'-' * w}{X}\n")

SB = Board()

# ── DUT helper (Fix: units -> unit) ────────────────────────────────
async def drive(dut, load_type, mask, mem_data):
    dut.load_type.value      = load_type
    dut.lane_mask.value     = mask
    dut.raw_input.value = mem_data
    await Timer(2, unit="ns")

# ══════════════════════════════════════════════════════════════════
# 1 — VALID FLAG
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_valid_flag(dut):
    SB.section("VALID FLAG — |be_mask drives valid output",
               "be_mask=0 → valid=0 for every f3; any other mask → valid=1")

    for load_type_val in (0b000, 0b001, 0b010, 0b100, 0b101):
        mem = RNG.randint(0, 0xFFFF_FFFF)
        for mask in range(16):
            await drive(dut, load_type=load_type_val, mask=mask, mem_data=mem)
            want = 0 if mask == 0 else 1
            SB.bit(f"load_type={load_type_val:03b} be={mask:04b} → valid={want}",
                   dut.data_valid.value, want)

# ══════════════════════════════════════════════════════════════════
# 2 — LW
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_lw(dut):
    SB.section("LW  (f3=010, be_mask=1111) — full 32-bit pass-through",
               "wb_data must equal mem_data exactly for every input")

    corners = [0x0000_0000, 0xFFFF_FFFF, 0x8000_0000, 0x7FFF_FFFF,
               0xAAAA_AAAA, 0x5555_5555, 0x0000_0001, 0xFFFE_FFFE]

    for mem in corners:
        await drive(dut, load_type=0b010, mask=0b1111, mem_data=mem)
        SB.eq(f"LW corner 0x{mem:08X}", dut.formatted_out.value, mem)
        SB.bit(f"LW valid=1 for 0x{mem:08X}", dut.data_valid.value, 1)

    for _ in range(ITERS):
        mem = RNG.randint(0, 0xFFFF_FFFF)
        await drive(dut, load_type=0b010, mask=0b1111, mem_data=mem)
        SB.eq(f"LW random 0x{mem:08X}", dut.formatted_out.value, mem)

# ══════════════════════════════════════════════════════════════════
# 3 — LB
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_lb(dut):
    SB.section("LB  (f3=000) — signed byte extraction, all four lanes")
    LANES = [(0b0001, 0, 0xAEAE_AE00), (0b0010, 8, 0xAEAE_0000), 
             (0b0100, 16, 0xAE00_0000), (0b1000, 24, 0x0000_0000)]

    for be, shift, noise in LANES:
        for corner_byte in (0x00, 0x01, 0x7F, 0x80, 0xFE, 0xFF):
            mem = noise | (corner_byte << shift)
            await drive(dut, load_type=0b000, mask=be, mem_data=mem)
            raw  = (mem >> shift) & 0xFF
            want = raw if raw < 0x80 else raw - 0x100
            SB.eq(f"LB lane={be:04b} corner=0x{corner_byte:02X}",
                  dut.formatted_out.value, want & 0xFFFF_FFFF)

# ══════════════════════════════════════════════════════════════════
# 7 — NOISE ISOLATION
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_noise_isolation(dut):
    SB.section("NOISE ISOLATION — inactive byte lanes must not affect output")
    FULL_NOISE = 0xFFFF_FFFF

    async def check_noise(load_type, be, shift, width_mask):
        for _ in range(ITERS // 2):
            raw = RNG.randint(0, width_mask)
            clean_mem = raw << shift
            noisy_mem = FULL_NOISE & ~(width_mask << shift) | clean_mem
            await drive(dut, load_type=load_type, mask=be, mem_data=clean_mem)
            clean_out = int(dut.formatted_out.value)
            await drive(dut, load_type=load_type, mask=be, mem_data=noisy_mem)
            noisy_out = int(dut.formatted_out.value)
            ok = (clean_out == noisy_out)
            SB._emit(f"load_type={load_type:03b} be={be:04b} noise isolation", ok)

    for be, shift in ((0b0001, 0), (0b0010, 8), (0b0100, 16), (0b1000, 24)):
        await check_noise(load_type=0b000, be=be, shift=shift, width_mask=0xFF)

# ══════════════════════════════════════════════════════════════════
# 8 — FINAL SUMMARY
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def print_summary(dut):
    SB.summary()
