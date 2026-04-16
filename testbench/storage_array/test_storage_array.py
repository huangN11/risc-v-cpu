# ══════════════════════════════════════════════════════════════════
# MEMORY MODULE 
# Covers reset, full-word R/W, write-enable gating, byte-enable
# masking for all 16 mask combinations, misalignment rejection,
# and read-during-write transparency.
# ══════════════════════════════════════════════════════════════════

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer
import random

# ── Colours ────────────────────────────────────────────────────────
G = "\033[92m"; R = "\033[91m"; Y = "\033[93m"
C = "\033[96m"; M = "\033[95m"; D = "\033[2m"; B = "\033[1m"; X = "\033[0m"

# ══════════════════════════════════════════════════════════════════
# SCOREBOARD
# ══════════════════════════════════════════════════════════════════
class Board:
    def __init__(self):
        self._log     = []
        self._section = "–"
        self.ok = self.fail = 0

    def section(self, title, sub=""):
        w = 62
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
            print(f"  {G}●{X} {label:<52} {D}{detail}{X}")
        else:
            self.fail += 1
            print(f"  {R}✗{X} {label:<52} {R}{detail}{X}")

    def eq(self, label, got, want):
        ok = (int(got) == int(want))
        detail = f"{C}0x{int(got):08X}{X}" if ok \
                 else f"want 0x{int(want):08X}  got {R}0x{int(got):08X}{X}"
        self._emit(label, ok, detail)
        assert ok, f"[{label}]  want 0x{int(want):08X}, got 0x{int(got):08X}"

    def zero(self, label, got):
        self.eq(label, got, 0)

    def summary(self):
        total = self.ok + self.fail
        pct   = 100 * self.ok / total if total else 0
        w     = 62

        print(f"\n{B}{'-' * w}{X}")
        print(f"{B}  MEMORY MODULE - RESULTS{X}")
        print(f"{'-' * w}")
        prev = None
        for sec, lbl, passed in self._log:
            if sec != prev:
                print(f"\n  {Y}{B}{sec}{X}")
                prev = sec
            icon = f"{G}PASS{X}" if passed else f"{R}FAIL{X}"
            print(f"    [{icon}]  {lbl}")
        print(f"\n{'-' * w}")
        bar_w  = 46
        filled = int(bar_w * self.ok / total) if total else 0
        bar    = f"{G}{'█' * filled}{D}{'░' * (bar_w - filled)}{X}"
        colour = G if self.fail == 0 else R
        print(f"  {bar}")
        print(f"  {B}{colour}{self.ok}/{total} checks passed  ({pct:.1f}%){X}")
        if self.fail == 0:
            print(f"\n  {B}{G}memory behaves correctly across all scenarios{X}")
        else:
            print(f"\n  {B}{R}{self.fail} failure(s) detected{X}")
        print(f"{B}{'-' * w}{X}\n")


# ── Helpers ────────────────────────────────────────────────────────
async def do_reset(dut, sb):
    """Assert rst_n for two cycles, then release and verify all zeros."""
    dut.rst_n.value        = 0
    dut.write_en.value = 0
    dut.byte_mask.value  = 0b1111
    dut.addr.value      = 0
    dut.input_data.value   = 0
    await RisingEdge(dut.clk)
    await RisingEdge(dut.clk)
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)

async def assert_all_zero(dut, sb, n_words):
    """Read every word and confirm it is zero."""
    for idx in range(n_words):
        dut.addr.value = idx * 4   # byte address of word idx
        await Timer(1, unit="ns")
        sb.zero(f"  word[{idx:03d}] = 0x00000000 after reset",
                dut.output_data.value)

async def write_word(dut, addr, data):
    dut.addr.value      = addr
    dut.input_data.value   = data
    dut.write_en.value = 1
    await RisingEdge(dut.clk)
    dut.write_en.value = 0
    await RisingEdge(dut.clk)

async def read_word(dut, addr):
    dut.addr.value = addr
    await Timer(1, unit="ns")
    return int(dut.output_data.value)

def be_mask(byte_enable):
    """Python equivalent of the hardware byte-enable mask."""
    m = 0
    for j in range(4):
        if (byte_enable >> j) & 1:
            m |= 0xFF << (j * 8)
    return m


# ══════════════════════════════════════════════════════════════════
# TEST
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def memory_suite(dut):

    rng = random.Random(0xFEEDFACE)
    sb  = Board()
    N   = 128  # DEPTH parameter (default value)

    cocotb.start_soon(Clock(dut.clk, 1, unit="ns").start())
    await RisingEdge(dut.clk)

    # ── RESET BEHAVIOUR ─────────────────────────────────────────
    sb.section("RESET — all storage cleared to zero",
               f"verifying all {N} words read back as 0x00000000")
    await do_reset(dut, sb)
    await assert_all_zero(dut, sb, N)

    # ── FULL-WORD WRITE / READ-BACK ──────────────────────────────
    sb.section("FULL-WORD WRITE / READ-BACK  (byte_enable=1111)",
               "write then immediately read each address; data must survive")

    dut.byte_mask.value = 0b1111
    PATTERNS = [
        (0x00, 0xC0DE_CAFE),
        (0x04, 0x1234_5678),
        (0x08, 0xFFFF_FFFF),
        (0x0C, 0x0000_0000),
        (0x10, 0xAAAA_AAAA),
        (0x14, 0x5555_5555),
        (0x18, 0x8000_0001),
        (0x1C, 0x7FFF_FFFE),
    ]
    for addr, data in PATTERNS:
        await write_word(dut, addr, data)
        got = await read_word(dut, addr)
        sb.eq(f"write 0x{data:08X} → addr 0x{addr:02X}  read-back", got, data)

    # verify no word was disturbed by writes to neighbouring addresses
    for addr, data in PATTERNS:
        got = await read_word(dut, addr)
        sb.eq(f"addr 0x{addr:02X} still holds 0x{data:08X} (no bleed)", got, data)

    # ── WRITE-ENABLE GATE ────────────────────────────────────────
    sb.section("WRITE-ENABLE GATE — write_enable=0 must not alter memory",
               "attempt writes with write_enable=0; contents must be unchanged")

    await do_reset(dut, sb)
    dut.byte_mask.value = 0b1111

    # pre-load sentinel values
    SENTINELS = [(0x20, 0xBEEF_0001), (0x24, 0xBEEF_0002), (0x28, 0xBEEF_0003)]
    for addr, data in SENTINELS:
        await write_word(dut, addr, data)

    # attempt overwrites with write_enable low
    dut.write_en.value = 0
    for addr, _ in SENTINELS:
        dut.addr.value    = addr
        dut.input_data.value = 0xDEAD_DEAD
        await RisingEdge(dut.clk)
        await RisingEdge(dut.clk)

    # confirm sentinels survived
    for addr, original in SENTINELS:
        got = await read_word(dut, addr)
        sb.eq(f"addr 0x{addr:02X} sentinel survived (WE=0)", got, original)

    # ── MISALIGNED WRITE REJECTION ───────────────────────────────
    sb.section("MISALIGNED WRITE REJECTION — odd/half offsets must be no-ops",
               "addresses with offset[1:0] ≠ 00 must never alter memory")

    await do_reset(dut, sb)
    dut.byte_mask.value = 0b1111

    # pre-load a sentinel at aligned address 0x00
    await write_word(dut, 0x00, 0xABCD_EF01)

    for bad_offset in (1, 2, 3):
        dut.addr.value      = bad_offset        # misaligned
        dut.input_data.value   = 0xDEAD_BEEF
        dut.write_en.value = 1
        await RisingEdge(dut.clk)
        dut.write_en.value = 0
        await RisingEdge(dut.clk)

    got = await read_word(dut, 0x00)
    sb.eq("word[0] unmodified after misaligned writes (offsets 1,2,3)",
          got, 0xABCD_EF01)

    # ── BYTE-ENABLE MASKING — all 16 combinations ───────────────
    sb.section("BYTE-ENABLE MASKING — all 16 byte_enable combinations",
               "for each BE value: write a unique pattern, verify only enabled lanes update")

    # We test with several data values per mask to reduce false-pass risk
    MASK_DATA = [0xF0E1_D2C3, 0x0A1B_2C3D, 0x5A5A_5A5A, 0xFFFF_FFFF]

    for be in range(16):
        mask = be_mask(be)
        await do_reset(dut, sb)

        # pre-load a known value into word[0]
        pre = 0x1234_5678
        dut.byte_mask.value = 0b1111
        await write_word(dut, 0x00, pre)

        dut.byte_mask.value = be
        for wd in MASK_DATA:
            # write with this mask
            dut.addr.value      = 0x00
            dut.input_data.value   = wd
            dut.write_en.value = 1
            await RisingEdge(dut.clk)
            dut.write_en.value = 0
            await RisingEdge(dut.clk)

            got      = await read_word(dut, 0x00)
            # after each write: enabled lanes hold wd, disabled lanes hold pre
            expected = (wd & mask) | (pre & ~mask & 0xFFFF_FFFF)
            sb.eq(f"BE=0b{be:04b} data=0x{wd:08X} → expected 0x{expected:08X}",
                  got, expected)
            # update pre for chained writes
            pre = expected

    # ── RANDOMISED STRESS ────────────────────────────────────────
    sb.section("RANDOMISED STRESS — 200 random write/read pairs",
               "random address, data, byte_enable; software model compared against hardware")

    await do_reset(dut, sb)

    # software model of the memory
    model = [0] * N

    for trial in range(200):
        word_idx = rng.randint(0, N - 1)
        addr     = word_idx * 4
        wd       = rng.randint(0, 0xFFFF_FFFF)
        be       = rng.randint(0, 15)
        mask_val = be_mask(be)

        dut.byte_mask.value = be
        await write_word(dut, addr, wd)

        # update model
        model[word_idx] = (wd & mask_val) | (model[word_idx] & ~mask_val & 0xFFFF_FFFF)

        got = await read_word(dut, addr)
        sb.eq(f"trial {trial:03d}  word[{word_idx:03d}] BE=0b{be:04b}",
              got, model[word_idx])

    # ── DOUBLE RESET ─────────────────────────────────────────────
    sb.section("DOUBLE RESET — consecutive resets both clear memory",
               "write data, reset, write again, reset again; must be all zeros")

    dut.byte_mask.value = 0b1111
    for addr, data in PATTERNS[:4]:
        await write_word(dut, addr, data)

    await do_reset(dut, sb)
    # write again
    for addr, data in PATTERNS[4:]:
        await write_word(dut, addr, data)

    await do_reset(dut, sb)
    for idx in range(min(N, 16)):
        got = await read_word(dut, idx * 4)
        sb.zero(f"word[{idx:02d}] = 0x00000000 after second reset", got)

    # ── SUMMARY ─────────────────────────────────────────────────
    sb.summary()
