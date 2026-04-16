# ══════════════════════════════════════════════════════════════════
# REGISTER FILE 
#reset clearing, synchronous write / asynchronous read,
# x0 hardwire, write-enable gating, simultaneous dual-port reads,
# back-to-back writes to the same register, and a software-model
# stress test across all 31 writable registers.
# ══════════════════════════════════════════════════════════════════

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer
import random

# ── Colours ────────────────────────────────────────────────────────
G = "\033[92m"; R = "\033[91m"; Y = "\033[93m"
C = "\033[96m"; M = "\033[95m"; D = "\033[2m"; B = "\033[1m"; X = "\033[0m"

ITERS = 500
RNG   = random.Random(0x0FF0_C0DE)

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
        gv = int(got) & 0xFFFF_FFFF
        wv = int(want) & 0xFFFF_FFFF
        ok = gv == wv
        detail = f"{C}0x{gv:08X}{X}" if ok \
                 else f"want 0x{wv:08X}  got {R}0x{gv:08X}{X}"
        self._emit(label, ok, detail)
        assert ok, f"[{label}]  want 0x{wv:08X}, got 0x{gv:08X}"

    def zero(self, label, got):
        self.eq(label, got, 0)

    def summary(self):
        total = self.ok + self.fail
        pct   = 100 * self.ok / total if total else 0
        w     = 64
        print(f"\n{B}{'-' * w}{X}")
        print(f"{B}  REGISTER FILE - FULL RESULTS{X}")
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
        msg = "register file is fully compliant" if self.fail == 0 \
              else f"{self.fail} failure(s) detected"
        print(f"\n  {B}{colour}{msg}{X}")
        print(f"{B}{'-' * w}{X}\n")


SB = Board()   # module-level — shared across all test functions


# ── Helpers ────────────────────────────────────────────────────────
async def boot(dut):
    """Start clock and assert reset. Call at the top of every test."""
    cocotb.start_soon(Clock(dut.clk, 4, units="ns").start())
    await RisingEdge(dut.clk)
    dut.rst_n.value        = 0
    dut.write_en.value = 0
    dut.read_addr_a.value     = 0
    dut.read_addr_b.value     = 0
    dut.write_addr.value     = 0
    dut.write_in.value   = 0
    await RisingEdge(dut.clk)
    await RisingEdge(dut.clk)
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)

async def write_reg(dut, addr, data):
    """Synchronous write: assert WE for one rising edge then release."""
    dut.write_addr.value     = addr
    dut.write_in.value   = data
    dut.write_en.value = 1
    await RisingEdge(dut.clk)
    dut.write_en.value = 0

async def read1(dut, addr):
    """Async read from port 1; settle 2 ns with no clock edge."""
    dut.read_addr_a.value = addr
    await Timer(1, unit="ns")
    return int(dut.read_out_a.value)

async def read2(dut, addr):
    """Async read from port 2; settle 2 ns with no clock edge."""
    dut.read_addr_b.value = addr
    await Timer(1, unit="ns")
    return int(dut.read_out_b.value)


# ══════════════════════════════════════════════════════════════════
# 1 — RESET
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_reset(dut):
    SB.section("RESET — all 32 registers cleared to zero",
               "read every register via both ports after rst_n pulse")

    await boot(dut)

    for reg in range(32):
        SB.zero(f"port1 x{reg:02d} = 0x00000000 after reset", await read1(dut, reg))
        SB.zero(f"port2 x{reg:02d} = 0x00000000 after reset", await read2(dut, reg))


# ══════════════════════════════════════════════════════════════════
# 2 — X0 HARDWIRE
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_x0_hardwire(dut):
    SB.section("X0 HARDWIRE — register 0 must always read as zero",
               "attempt writes with many data patterns; x0 must never change")

    await boot(dut)

    POISONS = [
        0xFFFF_FFFF, 0xDEAD_BEEF, 0xAAAA_AAAA, 0x5555_5555,
        0x8000_0000, 0x7FFF_FFFF, 0x0000_0001, 0xC0DE_C0DE,
    ]
    for poison in POISONS:
        await write_reg(dut, addr=0, data=poison)
        SB.zero(f"port1 x0 = 0 after write_data=0x{poison:08X}", await read1(dut, 0))
        SB.zero(f"port2 x0 = 0 after write_data=0x{poison:08X}", await read2(dut, 0))

    for _ in range(40):
        poison = RNG.randint(1, 0xFFFF_FFFF)
        await write_reg(dut, addr=0, data=poison)
        SB.zero(f"x0 = 0 after random poison 0x{poison:08X}", await read1(dut, 0))


# ══════════════════════════════════════════════════════════════════
# 3 — WRITE-ENABLE GATE
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_write_enable_gate(dut):
    SB.section("WRITE-ENABLE GATE — WE=0 must never alter any register",
               "pre-load sentinels, then drive write_data with WE=0 for every register")

    await boot(dut)

    sentinels = {}
    for reg in range(1, 32):
        val = 0xBEEF_0000 | reg
        await write_reg(dut, addr=reg, data=val)
        sentinels[reg] = val

    # attempt overwrite with write_enable=0
    dut.write_en.value = 0
    for reg in range(1, 32):
        dut.write_addr.value   = reg
        dut.write_in.value = 0xDEAD_DEAD
        await RisingEdge(dut.clk)
        await RisingEdge(dut.clk)

    for reg in range(1, 32):
        SB.eq(f"x{reg:02d} sentinel 0x{sentinels[reg]:08X} survived WE=0",
              await read1(dut, reg), sentinels[reg])


# ══════════════════════════════════════════════════════════════════
# 4 — ASYNCHRONOUS READ
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_async_read(dut):
    SB.section("ASYNCHRONOUS READ — output updates without a clock edge",
               "change address mid-cycle; data must follow within 2 ns")

    await boot(dut)

    FIXTURES = {3: 0x1111_1111, 7: 0x2222_2222, 15: 0x3333_3333, 24: 0x4444_4444}
    for reg, val in FIXTURES.items():
        await write_reg(dut, addr=reg, data=val)

    for reg, expected in FIXTURES.items():
        SB.eq(f"async read1 x{reg:02d} = 0x{expected:08X} (no clock edge)",
              await read1(dut, reg), expected)

    for reg, expected in FIXTURES.items():
        SB.eq(f"async read2 x{reg:02d} = 0x{expected:08X} (no clock edge)",
              await read2(dut, reg), expected)


# ══════════════════════════════════════════════════════════════════
# 5 — SIMULTANEOUS DUAL-PORT READ
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_dual_port_read(dut):
    SB.section("DUAL-PORT READ — both ports readable simultaneously",
               "set address1 ≠ address2; both must return the correct value")

    await boot(dut)

    for reg in range(1, 32):
        await write_reg(dut, addr=reg, data=reg * 0x0101_0101)

    for _ in range(60):
        a1 = RNG.randint(1, 31)
        a2 = RNG.randint(1, 31)
        dut.read_addr_a.value = a1
        dut.read_addr_b.value = a2
        await Timer(1, unit="ns")
        SB.eq(f"dual port1 x{a1:02d}", dut.read_out_a.value, a1 * 0x0101_0101)
        SB.eq(f"dual port2 x{a2:02d}", dut.read_out_b.value, a2 * 0x0101_0101)


# ══════════════════════════════════════════════════════════════════
# 6 — BACK-TO-BACK WRITES
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_back_to_back_writes(dut):
    SB.section("BACK-TO-BACK WRITES — last write wins",
               "write the same register twice in consecutive cycles; read must return second value")

    await boot(dut)

    PAIRS = [
        (5,  0xAAAA_0001, 0xBBBB_0002),
        (12, 0x1234_5678, 0x8765_4321),
        (31, 0x0000_0001, 0xFFFF_FFFE),
        (1,  0xDEAD_BEEF, 0xCAFE_BABE),
    ]
    for reg, first, second in PAIRS:
        await write_reg(dut, addr=reg, data=first)
        await write_reg(dut, addr=reg, data=second)
        SB.eq(f"x{reg:02d}: 0x{first:08X}→0x{second:08X} reads 0x{second:08X}",
              await read1(dut, reg), second)


# ══════════════════════════════════════════════════════════════════
# 7 — SOFTWARE-MODEL STRESS TEST
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_stress(dut):
    SB.section("SOFTWARE-MODEL STRESS — 500 random write/read pairs",
               "Python model tracks expected state; hardware must always agree")

    await boot(dut)

    model = [0] * 32

    for trial in range(ITERS):
        wr   = RNG.randint(1, 31)
        data = RNG.randint(0, 0xFFFF_FFFF)
        await write_reg(dut, addr=wr, data=data)
        model[wr] = data

        r1 = RNG.randint(0, 31)
        r2 = RNG.randint(0, 31)
        SB.eq(f"trial {trial:03d} port1 x{r1:02d} = 0x{model[r1]:08X}",
              await read1(dut, r1), model[r1])
        SB.eq(f"trial {trial:03d} port2 x{r2:02d} = 0x{model[r2]:08X}",
              await read2(dut, r2), model[r2])

        if trial % 50 == 0:
            SB.zero(f"trial {trial:03d} x0 hardwire check", await read1(dut, 0))


# ══════════════════════════════════════════════════════════════════
# 8 — CORNER DATA VALUES
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def test_corner_data(dut):
    SB.section("CORNER DATA VALUES — boundary bit patterns",
               "0x00000000 / 0xFFFFFFFF / alternating / MSB-only / LSB-only")

    await boot(dut)

    CORNERS = [
        0x0000_0000, 0xFFFF_FFFF, 0xAAAA_AAAA, 0x5555_5555,
        0x8000_0000, 0x0000_0001, 0x7FFF_FFFF, 0x8000_0001,
    ]
    for idx, val in enumerate(CORNERS):
        reg = (idx % 30) + 1
        await write_reg(dut, addr=reg, data=val)
        SB.eq(f"corner 0x{val:08X} → x{reg:02d} port1", await read1(dut, reg), val)
        SB.eq(f"corner 0x{val:08X} → x{reg:02d} port2", await read2(dut, reg), val)


# ══════════════════════════════════════════════════════════════════
# 9 — FINAL SUMMARY
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def print_summary(dut):
    await boot(dut)   # clock must be running for the sim to stay alive
    SB.summary()
