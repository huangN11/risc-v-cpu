

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge

# ── Terminal colours ───────────────────────────────────────────────
GRN  = "\033[92m"
RED  = "\033[91m"
MAG  = "\033[95m"
CYN  = "\033[96m"
YLW  = "\033[93m"
DIM  = "\033[2m"
BLD  = "\033[1m"
OFF  = "\033[0m"

# ── Scoreboard ─────────────────────────────────────────────────────
class Scoreboard:
    """
    Accumulates pass/fail results, prints formatted lines, and
    emits a final summary table.  All assertions are routed here
    so the test is never silently wrong.
    """
    def __init__(self):
        self._log   = []   # (label, passed, note)
        self._group = ""
        self.passed = 0
        self.failed = 0

    # ── pretty helpers ──────────────────────────────────────────
    def group(self, title, opcode=""):
        w = 64
        self._group = title
        sub = f"  {DIM}opcode: {opcode}{OFF}" if opcode else ""
        print(f"\n{BLD}{MAG}{'▓' * w}{OFF}")
        print(f"{BLD}{MAG}  {title}{OFF}")
        if sub:
            print(sub)
        print(f"{BLD}{MAG}{'░' * w}{OFF}")

    def _record(self, label, ok, note=""):
        self._log.append((self._group, label, ok, note))
        if ok:
            self.passed += 1
            print(f"  {GRN}✔{OFF}  {label:<46} {DIM}{note}{OFF}")
        else:
            self.failed += 1
            print(f"  {RED}✘{OFF}  {label:<46} {RED}{note}{OFF}")

    # ── assertion primitives ────────────────────────────────────
    def eq(self, label, got, want):
        ok = (str(got).upper() == str(want).upper())
        self._record(label, ok, f"{CYN}{got}{OFF}" if ok else f"want {want}  got {RED}{got}{OFF}")
        assert ok, f"[{label}] expected {want}, got {got}"

    def ne(self, label, got, bad):
        ok = (str(got).upper() != str(bad).upper())
        self._record(label, ok, f"≠ {CYN}{bad}{OFF}" if ok else f"{RED}should not be {bad}{OFF}")
        assert ok, f"[{label}] must not equal {bad}, but it does"

    def true(self, label, value, note=""):
        ok = bool(value)
        self._record(label, ok, note)
        assert ok, f"[{label}] condition was False — {note}"

    # ── final summary ───────────────────────────────────────────
    def summary(self):
        total = self.passed + self.failed
        pct   = 100 * self.passed / total if total else 0
        w     = 64

        print(f"\n{BLD}{'-' * w}{OFF}")
        print(f"{BLD}  VERIFICATION RESULTS{OFF}")
        print(f"{'-' * w}")

        prev_group = None
        for group, label, ok, note in self._log:
            if group != prev_group:
                print(f"\n  {YLW}{BLD}{group}{OFF}")
                prev_group = group
            icon = f"{GRN}PASS{OFF}" if ok else f"{RED}FAIL{OFF}"
            print(f"    [{icon}]  {label}")

        print(f"\n{'-' * w}")
        colour = GRN if self.failed == 0 else RED
        bar_w   = 40
        filled  = int(bar_w * self.passed / total) if total else 0
        bar     = f"{GRN}{'█' * filled}{DIM}{'░' * (bar_w - filled)}{OFF}"
        print(f"  {bar}  {BLD}{colour}{self.passed}/{total}  ({pct:.1f}%){OFF}")

        if self.failed == 0:
            print(f"\n  {BLD}{GRN}ALL CHECKS PASSED - core is compliant{OFF}")
        else:
            print(f"\n  {BLD}{RED}{self.failed} FAILURE(S) DETECTED{OFF}")
        print(f"{BLD}{'-' * w}{OFF}\n")


# ── Signal helpers ──────────────────────────────────────────────────
def _b2h(v):
    return hex(int(str(v), 2))[2:].zfill(8).upper()

def r(dut, n):
    """Hex string for register x{n}."""
    return _b2h(dut.reg_bank.storage[n].value)

def m(dut, idx):
    """Hex string for data_memory word at index {idx}."""
    return _b2h(dut.data_store.storage[idx].value)

def pc(dut):
    return _b2h(dut.prog_counter.value)

def instr(dut):
    return _b2h(dut.instr_word.value)

def regwrite(dut):
    return str(dut.dest_en.value)


# ── Reset helper ────────────────────────────────────────────────────
async def cold_boot(dut):
    """Assert then release reset; leaves CPU at PC=0, registers cleared."""
    dut.rst_n.value = 0
    await RisingEdge(dut.clk)
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)


# ══════════════════════════════════════════════════════════════════
# MAIN TEST
# ══════════════════════════════════════════════════════════════════
@cocotb.test()
async def full_rv32i_suite(dut):

    sb = Scoreboard()
    cocotb.start_soon(Clock(dut.clk, 1, units="ns").start())
    await RisingEdge(dut.clk)
    await cold_boot(dut)

    # ── POST-RESET SANITY ────────────────────────────────────────
    sb.group("POST-RESET SANITY")
    sb.eq("PC initialises to zero",    pc(dut),   "00000000")
    sb.eq("x0  is hardwired zero",     r(dut, 0), "00000000")
    sb.eq("x18 cleared by reset",      r(dut, 18),"00000000")
    sb.eq("first instruction is LW",   instr(dut),"00802903")

    # ── LW ──────────────────────────────────────────────────────
    # lw x18, 0x8(x0)   →  x18 ← mem[0x08] = 0xDEADBEEF
    sb.group("LW — load word", "lw x18, 0x8(x0)")
    await RisingEdge(dut.clk)
    sb.eq("x18  ← mem[0x08] = BEEF1234", r(dut, 18), "BEEF1234")
    sb.eq("x0   unaffected",             r(dut, 0),  "00000000")
    sb.eq("PC   advanced to 0x04",       pc(dut),    "00000004")

    # ── SW ──────────────────────────────────────────────────────
    # sw x18, 0xC(x0)   →  mem[0xC] ← 0xDEADBEEF
    sb.group("SW — store word", "sw x18, 0xC(x0)")
    sb.eq("mem[0x0C] pre-store sentinel", m(dut, 3), "C3C3C3C3")
    await RisingEdge(dut.clk)
    sb.eq("mem[0x0C] post-store",         m(dut, 3), "BEEF1234")
    sb.eq("x18  unmodified by store",     r(dut, 18),"BEEF1234")

    # ── ADD ─────────────────────────────────────────────────────
    # lw  x19, 0x10(x0)  →  x19 ← 0x00000AAA
    # add x20, x18, x19  →  x20 ← DEADBEEF + 00000AAA = DEADC999
    sb.group("ADD — register addition", "add x20, x18, x19")
    await RisingEdge(dut.clk)   # lw x19
    sb.eq("x19  ← mem[0x10] = 00002468",  r(dut, 19), "00002468")
    await RisingEdge(dut.clk)   # add x20
    expected_add = (0xBEEF1234 + 0x00002468) & 0xFFFFFFFF
    sb.eq("x20  ← x18 + x19",             r(dut, 20), f"{expected_add:08X}")
    sb.eq("x18  unmodified by add",        r(dut, 18), "BEEF1234")
    sb.eq("x19  unmodified by add",        r(dut, 19), "00002468")

    # ── AND ─────────────────────────────────────────────────────
    # and x21, x18, x20  →  x21 ← DEADBEEF & DEADC999 = DEAD8889
    sb.group("AND — bitwise and", "and x21, x18, x20")
    await RisingEdge(dut.clk)
    sb.eq("x21  ← x18 & x20 = BEEF1214",  r(dut, 21), "BEEF1214")
    sb.eq("x18  unmodified by and",        r(dut, 18), "BEEF1234")

    # ── OR ──────────────────────────────────────────────────────
    # lw  x5, 0x14(x0)  →  x5 ← 0x125F552D
    # lw  x6, 0x18(x0)  →  x6 ← 0x7F4FD46A
    # or  x7, x5, x6    →  x7 ← 0x7F5FD56F
    sb.group("OR — bitwise or", "or x7, x5, x6")
    await RisingEdge(dut.clk)
    sb.eq("x5   ← mem[0x14] = 33333333",  r(dut, 5), "33333333")
    await RisingEdge(dut.clk)
    sb.eq("x6   ← mem[0x18] = 4C4C4C4C",  r(dut, 6), "4C4C4C4C")
    await RisingEdge(dut.clk)
    sb.eq("x7   ← x5 | x6  = 7F7F7F7F",  r(dut, 7), "7F7F7F7F")
    sb.eq("x5   unmodified by or",         r(dut, 5), "33333333")
    sb.eq("x6   unmodified by or",         r(dut, 6), "4C4C4C4C")

    # ── BEQ ─────────────────────────────────────────────────────
    # beq x6, x7, +0xC     → NOT TAKEN (x6 ≠ x7)
    # lw  x22, 0x8(x0)     → x22 ← DEADBEEF
    # beq x18, x22, +0x10  → TAKEN   (x18 == x22)
    # [2 NOPs skipped]
    # beq x0,  x0,  +0xC   → TAKEN #4 (forward, avoids loop)
    # lw  x22, 0x0(x0)     → x22 ← AEAEAEAE
    # beq x22, x22, -0x8   → TAKEN #3 (negative offset)
    # [arrives at final NOP]
    sb.group("BEQ — branch if equal", "beq (not-taken / taken / negative offset)")
    sb.eq("pre-BEQ instruction word",  instr(dut), "00730663")

    await RisingEdge(dut.clk)  # beq x6,x7 — NOT TAKEN
    sb.eq("#1 NOT TAKEN — fell through to LW", instr(dut), "00802B03")

    await RisingEdge(dut.clk)  # lw x22
    sb.eq("x22  ← mem[0x08] = BEEF1234",       r(dut, 22), "BEEF1234")

    await RisingEdge(dut.clk)  # beq x18,x22 — TAKEN (+offset)
    sb.eq("#2 TAKEN (+offset) — skipped 2 NOPs", instr(dut), "00002B03")

    await RisingEdge(dut.clk)  # lw x22 0x0(x0)
    sb.eq("x22  ← mem[0x00] = B4B4B4B4",       r(dut, 22), "B4B4B4B4")

    await RisingEdge(dut.clk)  # beq x22,x22 — TAKEN (negative offset)
    sb.eq("#3 TAKEN (negative offset) — landed at beq x0,x0", instr(dut), "00000663")

    await RisingEdge(dut.clk)  # beq x0,x0 — TAKEN (#4, forward escape)
    sb.eq("#4 TAKEN (forward) — landed at NOP", instr(dut), "00000013")
    await RisingEdge(dut.clk)  # consume NOP

    # ── JAL ─────────────────────────────────────────────────────
    # jal x1, +0xC   (PC=0x44) → jump to 0x50, x1=0x48
    # jal x1, -4     (PC=0x50) → jump to 0x4C, x1=0x54
    # jal x1, +0xC   (PC=0x4C) → jump to 0x58, x1=0x50
    # lw  x7, 0xC(x0)          → x7 ← DEADBEEF
    sb.group("JAL — jump and link", "jal x1, ±offset")
    sb.eq("pre-JAL PC",              pc(dut),    "00000044")
    sb.eq("pre-JAL instruction",     instr(dut), "00C000EF")

    await RisingEdge(dut.clk)  # jal x1 +0xC
    sb.eq("#1 landed at PC=0x50",    pc(dut),    "00000050")
    sb.eq("#1 return addr x1=0x48",  r(dut, 1),  "00000048")
    sb.eq("#1 next instr FFDFF0EF",  instr(dut), "FFDFF0EF")

    await RisingEdge(dut.clk)  # jal x1 -4
    sb.eq("#2 landed at PC=0x4C",    pc(dut),    "0000004C")
    sb.eq("#2 return addr x1=0x54",  r(dut, 1),  "00000054")
    sb.eq("#2 next instr 00C000EF",  instr(dut), "00C000EF")

    await RisingEdge(dut.clk)  # jal x1 +0xC
    sb.eq("#3 landed at PC=0x58",    pc(dut),    "00000058")
    sb.eq("#3 return addr x1=0x50",  r(dut, 1),  "00000050")

    await RisingEdge(dut.clk)  # lw x7 0xC(x0)
    sb.eq("x7   ← mem[0x0C] = BEEF1234", r(dut, 7), "BEEF1234")

    # ── ADDI ────────────────────────────────────────────────────
    # addi x26, x7,  0x1AB  →  x26 ← DEADBEEF + 1AB = DEADC09A
    # addi x25, x6,  0xF21  →  x25 ← 7F4FD46A + FFFFF21 ... = 7F4FD38B
    sb.group("ADDI — add immediate", "addi x26, x7, 0x1AB")
    sb.eq("pre-ADDI instruction",        instr(dut), "1AB38D13")
    sb.ne("x26  not yet written",        r(dut, 26), "BEEF13DF")

    await RisingEdge(dut.clk)  # addi x26
    sb.eq("x26  ← x7  + 0x1AB = BEEF13DF", r(dut, 26), "BEEF13DF")
    sb.eq("x7   unmodified",                r(dut, 7),  "BEEF1234")

    await RisingEdge(dut.clk)  # addi x25
    sb.eq("x25  ← x6  + 0xF21 = 4C4C4B6D", r(dut, 25), "4C4C4B6D")
    sb.eq("x6   unmodified",                 r(dut, 6),  "4C4C4C4C")

    # ── AUIPC ───────────────────────────────────────────────────
    # auipc x5, 0x1F1FA  (PC=0x64) →  x5 ← 0x64 + 0x1F1FA000 = 0x1F1FA064
    sb.group("AUIPC — add upper immediate to PC", "auipc x5, 0x1F1FA")
    sb.eq("pre-AUIPC instruction",      instr(dut), "1F1FA297")

    await RisingEdge(dut.clk)
    sb.eq("x5   ← PC(0x64) + imm = 1F1FA064", r(dut, 5), "1F1FA064")

    # ── LUI ─────────────────────────────────────────────────────
    # lui x5, 0x2F2FA  →  x5 ← 0x2F2FA000
    sb.group("LUI — load upper immediate", "lui x5, 0x2F2FA")
    sb.eq("pre-LUI instruction",        instr(dut), "2F2FA2B7")

    await RisingEdge(dut.clk)
    sb.eq("x5   ← 0x2F2FA000",         r(dut, 5), "2F2FA000")

    # ── SLTI ────────────────────────────────────────────────────
    # slti x23, x19, 0xFFF  →  x19=0xAAA, imm=-1 (signed) → 0xAAA < -1 is false → 0
    # slti x23, x23, 0x001  →  0 < 1 → 1
    sb.group("SLTI — set less than immediate (signed)", "slti x23, x19, 0xFFF")
    sb.eq("x19  = 00002468 pre-check",  r(dut, 19), "00002468")
    sb.eq("pre-SLTI instruction",       instr(dut), "FFF9AB93")

    await RisingEdge(dut.clk)  # 0xAAA signed < -1 signed → false
    sb.eq("x23  ← (0xAAA < -1) = 0",   r(dut, 23), "00000000")

    await RisingEdge(dut.clk)  # 0 < 1 → true
    sb.eq("x23  ← (0 < 1) = 1",        r(dut, 23), "00000001")

    # ── SLTIU ───────────────────────────────────────────────────
    # sltiu x22, x19, 0xFFF  → 0xAAA < 0xFFFFFFFFF (unsigned) → true → 1
    # sltiu x22, x19, 0x001  → 0xAAA < 1             → false → 0
    sb.group("SLTIU — set less than immediate (unsigned)", "sltiu x22, x19, 0xFFF")
    sb.eq("pre-SLTIU instruction",      instr(dut), "FFF9BB13")

    await RisingEdge(dut.clk)
    sb.eq("x22  ← (0xAAA <u 0xFFFFFFF) = 1", r(dut, 22), "00000001")

    await RisingEdge(dut.clk)
    sb.eq("x22  ← (0xAAA <u 1) = 0",          r(dut, 22), "00000000")

    # ── XORI ────────────────────────────────────────────────────
    # xori x18, x18, 0xAAA  →  DEADBEEF ^ FFFFFAAA = 21524445
    # xori x19, x18, 0x000  →  x19 ← x18 ^ 0 = x18
    sb.group("XORI — xor immediate", "xori x18, x18, 0xAAA")
    sb.eq("pre-XORI instruction",       instr(dut), "AAA94913")

    await RisingEdge(dut.clk)
    sb.eq("x18  ← x18 ^ 0xFFFFFAAA = 4110E89E", r(dut, 18), "4110E89E")

    await RisingEdge(dut.clk)  # xori x19, x18, 0
    sb.eq("x19  ← x18 ^ 0 = x18",              r(dut, 19), r(dut, 18))

    # ── ORI ─────────────────────────────────────────────────────
    # ori  x20, x19, 0xAAA  →  21524445 | FFFFFAAA = FFFFFEEF
    # ori  x21, x20, 0x000  →  x21 ← x20
    sb.group("ORI — or immediate", "ori x20, x19, 0xAAA")
    sb.eq("pre-ORI instruction",        instr(dut), "AAA9EA13")

    await RisingEdge(dut.clk)
    sb.eq("x20  ← x19 | 0xFFFFFAAA = FFFFFABE", r(dut, 20), "FFFFFABE")

    await RisingEdge(dut.clk)  # ori x21, x20, 0
    sb.eq("x21  ← x20 | 0 = x20",               r(dut, 21), r(dut, 20))

    # ── ANDI ────────────────────────────────────────────────────
    # andi x18, x20, 0x7FF  →  FFFFFEEF & 000007FF = 000006EF
    # andi x19, x21, 0xFFF  →  FFFFFEEF & FFFFFFFF = FFFFFEEF
    # andi x20, x21, 0x000  →  anything & 0 = 0
    sb.group("ANDI — and immediate", "andi x18, x20, 0x7FF")
    sb.eq("pre-ANDI instruction",       instr(dut), "7FFA7913")

    await RisingEdge(dut.clk)
    sb.eq("x18  ← FFFFFABE & 0x7FF = 000002BE",  r(dut, 18), "000002BE")

    await RisingEdge(dut.clk)
    sb.eq("x19  ← FFFFFABE & 0xFFF = FFFFFABE",  r(dut, 19), "FFFFFABE")

    await RisingEdge(dut.clk)
    sb.eq("x20  ← FFFFFEEF & 0x000 = 00000000",  r(dut, 20), "00000000")

    # ── SLLI ────────────────────────────────────────────────────
    # slli x19, x19, 4  →  FFFFFEEF << 4 = FFFFEEF0
    # [invalid encoding — wrong f7, must NOT write]
    sb.group("SLLI — shift left logical immediate", "slli x19, x19, 0x4")
    sb.eq("pre-SLLI instruction",       instr(dut), "00499993")

    await RisingEdge(dut.clk)
    sb.eq("x19  ← FFFFFABE << 4 = FFFFABE0",    r(dut, 19), "FFFFABE0")

    sb.eq("invalid-f7 variant: reg_write=0",     regwrite(dut), "0")
    await RisingEdge(dut.clk)  # invalid op
    sb.eq("x19  unchanged after invalid SLLI",   r(dut, 19), "FFFFABE0")
    sb.eq("x0   still zero after invalid op",    r(dut, 0),  "00000000")

    # ── SRLI ────────────────────────────────────────────────────
    # srli x20, x19, 4  →  FFFFEEF0 >> 4 = 0FFFFEEF (logical, zero-fill)
    # [invalid encoding — must NOT write]
    sb.group("SRLI — shift right logical immediate", "srli x20, x19, 0x4")
    sb.eq("pre-SRLI instruction",       instr(dut), "0049DA13")

    await RisingEdge(dut.clk)
    sb.eq("x20  ← FFFFABE0 >> 4 = 0FFFFABE",    r(dut, 20), "0FFFFABE")

    sb.eq("invalid-f7 variant: reg_write=0",     regwrite(dut), "0")
    await RisingEdge(dut.clk)  # invalid op
    sb.eq("x20  unchanged after invalid SRLI",   r(dut, 20), "0FFFFABE")

    # ── SRAI ────────────────────────────────────────────────────
    # srai x21, x21, 4  →  FFFFFFEE >>> 4 = FFFFFFEE (arith, sign-fill)
    # [invalid encoding — must NOT write]
    sb.group("SRAI — shift right arithmetic immediate", "srai x21, x21, 0x4")
    sb.eq("pre-SRAI instruction",       instr(dut), "404ADA93")

    await RisingEdge(dut.clk)
    sb.eq("x21  ← FFFFFABE >>> 4 = FFFFFFAB",    r(dut, 21), "FFFFFFAB")

    sb.eq("invalid-f7 variant: reg_write=0",     regwrite(dut), "0")
    await RisingEdge(dut.clk)  # invalid op
    sb.eq("x21  unchanged after invalid SRAI",   r(dut, 21), "FFFFFFAB")
    sb.eq("x18  unaffected by shift group",      r(dut, 18), "000002BE")

    # ── SUB ─────────────────────────────────────────────────────
    # sub x18, x21, x18  →  FFFFFFEE - 000006EF = FFFFF8FF
    sb.group("SUB — register subtraction", "sub x18, x21, x18")
    sb.eq("pre-SUB instruction",        instr(dut), "412A8933")

    await RisingEdge(dut.clk)
    sb.eq("x18  ← x21 - x18 = FFFFFCED",        r(dut, 18), "FFFFFCED")
    sb.eq("x21  unmodified by sub",               r(dut, 21), "FFFFFFAB")

    # ── SLL ─────────────────────────────────────────────────────
    # addi x7, x0, 8        →  x7 ← 8
    # sll  x18, x18, x7     →  FFFFF8FF << 8 = FFF8FF00
    sb.group("SLL — shift left logical (register)", "sll x18, x18, x7")
    sb.eq("pre-SLL instruction",        instr(dut), "00800393")

    await RisingEdge(dut.clk)  # addi x7, x0, 8
    sb.eq("x7   ← 0 + 8 = 00000008",            r(dut, 7), "00000008")

    await RisingEdge(dut.clk)  # sll x18
    sb.eq("x18  ← FFFFFCED << 8 = FFFCED00",    r(dut, 18), "FFFCED00")

    # ── SLT ─────────────────────────────────────────────────────
    # slt x17, x22, x23  →  x22=00000000, x23=00000001 → 0 < 1 signed → 1
    sb.group("SLT — set less than (signed)", "slt x17, x22, x23")
    sb.eq("pre-SLT instruction",        instr(dut), "013928B3")

    await RisingEdge(dut.clk)
    sb.eq("x17  ← (x22 <s x23) = 00000001",     r(dut, 17), "00000001")

    # ── SLTU ────────────────────────────────────────────────────
    # sltu x17, x22, x23  →  unsigned: 0 < 1 → 1
    sb.group("SLTU — set less than (unsigned)", "sltu x17, x22, x23")
    sb.eq("pre-SLTU instruction",       instr(dut), "013938B3")

    await RisingEdge(dut.clk)
    sb.eq("x17  ← (x22 <u x23) = 00000001",     r(dut, 17), "00000001")

    # ── XOR ─────────────────────────────────────────────────────
    # xor x17, x18, x19  →  FFF8FF00 ^ FFFFEEF0 = 000711F0
    sb.group("XOR — register xor", "xor x17, x18, x19")
    sb.eq("pre-XOR instruction",        instr(dut), "013948B3")

    await RisingEdge(dut.clk)
    sb.eq("x17  ← x18 ^ x19 = 000346E0",        r(dut, 17), "000346E0")
    sb.eq("x18  unmodified by xor",               r(dut, 18), "FFFCED00")
    sb.eq("x19  unmodified by xor",               r(dut, 19), "FFFFABE0")

    # ── SRL ─────────────────────────────────────────────────────
    # srl x8, x19, x7  →  FFFFEEF0 >> 8 = 00FFFFEE (zero-fill)
    sb.group("SRL — shift right logical (register)", "srl x8, x19, x7")
    sb.eq("pre-SRL instruction",        instr(dut), "0079D433")

    await RisingEdge(dut.clk)
    sb.eq("x8   ← FFFFABE0 >>l 8 = 00FFFFAB",   r(dut, 8), "00FFFFAB")

    # ── SRA ─────────────────────────────────────────────────────
    # sra x8, x19, x7  →  FFFFEEF0 >>> 8 = FFFFFFEE (sign-fill)
    sb.group("SRA — shift right arithmetic (register)", "sra x8, x19, x7")
    sb.eq("pre-SRA instruction",        instr(dut), "4079D433")

    await RisingEdge(dut.clk)
    sb.eq("x8   ← FFFFABE0 >>>a 8 = FFFFFFAB",  r(dut, 8), "FFFFFFAB")
    sb.eq("x19  unmodified by sra",               r(dut, 19),"FFFFABE0")

    # ── BLT ─────────────────────────────────────────────────────
    # blt x17, x8  (000711F0 < FFFFFFEE signed?) → NO  (pos > neg)
    # blt x8, x17  (FFFFFFEE < 000711F0 signed?) → YES (neg < pos)
    sb.group("BLT — branch if less than (signed)", "blt x8, x17 [taken]")
    sb.eq("x17  = 000346E0 (positive)",  r(dut, 17), "000346E0")
    sb.eq("x8   = FFFFFFAB (negative)",  r(dut, 8),  "FFFFFFAB")
    sb.eq("pre-BLT instruction",         instr(dut), "0088C463")

    await RisingEdge(dut.clk)  # blt x17,x8 NOT TAKEN
    sb.eq("blt x17,x8 — NOT taken (pos > neg)", instr(dut), "01144463")

    await RisingEdge(dut.clk)  # blt x8,x17 TAKEN
    sb.ne("blt x8,x17  — TAKEN (skipped addi)", instr(dut), "00C00413")
    sb.eq("x8   unaltered (addi skipped)",       r(dut, 8),  "FFFFFFAB")

    # ── BNE ─────────────────────────────────────────────────────
    # bne x8,  x8  → NOT TAKEN (equal)
    # bne x8,  x17 → TAKEN     (different)
    sb.group("BNE — branch if not equal", "bne x8, x17 [taken]")
    sb.eq("pre-BNE instruction",         instr(dut), "00841463")

    await RisingEdge(dut.clk)  # bne x8,x8 NOT TAKEN
    sb.eq("bne x8,x8   — NOT taken",    instr(dut), "01141463")

    await RisingEdge(dut.clk)  # bne x8,x17 TAKEN
    sb.ne("bne x8,x17  — TAKEN",        instr(dut), "00C00413")
    sb.eq("x8   unaltered (addi skipped)", r(dut, 8), "FFFFFFAB")

    # ── BGE ─────────────────────────────────────────────────────
    # bge x8,  x17 → NOT TAKEN (FFFFFFEE signed < 000711F0)
    # bge x8,  x8  → TAKEN     (equal → ≥)
    sb.group("BGE — branch if greater or equal (signed)", "bge x8, x8 [taken]")
    sb.eq("pre-BGE instruction",         instr(dut), "01145463")

    await RisingEdge(dut.clk)  # bge x8,x17 NOT TAKEN
    sb.eq("bge x8,x17  — NOT taken",    instr(dut), "00845463")

    await RisingEdge(dut.clk)  # bge x8,x8 TAKEN (equal)
    sb.ne("bge x8,x8   — TAKEN (equal)", instr(dut), "00C00413")
    sb.eq("x8   unaltered (addi skipped)", r(dut, 8), "FFFFFFAB")

    # ── BLTU ────────────────────────────────────────────────────
    # bltu x8,  x17 → NOT TAKEN (0xFFFFF... >u 0x000711F0)
    # bltu x17, x8  → TAKEN     (0x000711F0 <u 0xFFFFF...)
    sb.group("BLTU — branch if less than (unsigned)", "bltu x17, x8 [taken]")
    sb.eq("pre-BLTU instruction",        instr(dut), "01146463")

    await RisingEdge(dut.clk)  # bltu x8,x17 NOT TAKEN
    sb.eq("bltu x8,x17  — NOT taken",   instr(dut), "0088E463")

    await RisingEdge(dut.clk)  # bltu x17,x8 TAKEN
    sb.ne("bltu x17,x8  — TAKEN",       instr(dut), "00C00413")
    sb.eq("x8   unaltered (addi skipped)", r(dut, 8), "FFFFFFAB")

    # ── BGEU ────────────────────────────────────────────────────
    # bgeu x17, x8  → NOT TAKEN (0x000711F0 <u 0xFFFFF...)
    # bgeu x8,  x17 → TAKEN     (0xFFFFF... >u 0x000711F0)
    sb.group("BGEU — branch if greater or equal (unsigned)", "bgeu x8, x17 [taken]")
    sb.eq("pre-BGEU instruction",        instr(dut), "0088F463")

    await RisingEdge(dut.clk)  # bgeu x17,x8 NOT TAKEN
    sb.eq("bgeu x17,x8  — NOT taken",   instr(dut), "01147463")

    await RisingEdge(dut.clk)  # bgeu x8,x17 TAKEN
    sb.ne("bgeu x8,x17  — TAKEN",       instr(dut), "00C00413")
    sb.eq("x8   unaltered (addi skipped)", r(dut, 8), "FFFFFFAB")

    # ── JALR ────────────────────────────────────────────────────
    # auipc x7, 0x0       (PC=0x10C) → x7 ← 0x10C
    # addi  x7, x7, 0x14              → x7 ← 0x120
    # jalr  x1, -4(x7)               → jump to 0x11C, x1 ← 0x118
    sb.group("JALR — jump and link register", "jalr x1, -4(x7)")
    sb.eq("pre-JALR sequence instruction", instr(dut), "00000397")
    sb.eq("pre-JALR PC = 0x10C",          pc(dut),    "0000010C")

    await RisingEdge(dut.clk)  # auipc x7, 0
    await RisingEdge(dut.clk)  # addi  x7, x7, 0x14
    sb.eq("x7   ← auipc + 0x14 = 00000120", r(dut, 7), "00000120")

    await RisingEdge(dut.clk)  # jalr x1, -4(x7)
    sb.eq("x1   ← return addr 0x118",       r(dut, 1), "00000118")
    sb.eq("PC   jumped to 0x11C",            pc(dut),   "0000011C")
    sb.ne("addi after jalr — NOT executed",  instr(dut),"00C00413")
    sb.eq("x8   unaltered (addi skipped)",   r(dut, 8), "FFFFFFAB")

    # ── SB ──────────────────────────────────────────────────────
    # sw  x8, 0x1(x0) → misaligned word write — mem MUST NOT change
    # sb  x8, 0x6(x0) → write byte 2 of word @ 0x4 → mem[1] = 00EE0000
    #   (x8 = FFFFFFEE, so lowest byte = 0xEE)
    sb.group("SB — store byte", "sb x8, 0x6(x0)")
    sb.eq("pre-SB instruction",          instr(dut), "008020A3")

    await RisingEdge(dut.clk)  # misaligned sw — no effect
    sb.eq("mem[1] unaffected (misaligned sw)", m(dut, 1), "00000000")

    await RisingEdge(dut.clk)  # sb x8, 0x6(x0)
    sb.eq("mem[1] byte-2 written = 00AB0000",  m(dut, 1), "00AB0000")

    # ── SH ──────────────────────────────────────────────────────
    # sh x8, 1(x0) → misaligned (odd)  — no write
    # sh x8, 3(x0) → misaligned (odd)  — no write
    # sh x8, 6(x0) → aligned halfword @ 0x6 → mem[1][31:16] = FFEE → mem[1]=FFEE0000
    sb.group("SH — store halfword", "sh x8, 6(x0)")
    sb.eq("pre-SH instruction",          instr(dut), "008010A3")

    await RisingEdge(dut.clk)  # sh offset=1 misaligned
    sb.eq("mem[1] unaffected (offset 1, misaligned)", m(dut, 1), "00AB0000")

    await RisingEdge(dut.clk)  # sh offset=3 misaligned
    sb.eq("mem[1] unaffected (offset 3, misaligned)", m(dut, 1), "00AB0000")

    await RisingEdge(dut.clk)  # sh x8, 6(x0) — valid
    sb.eq("mem[1] high halfword = FFAB0000",           m(dut, 1), "FFAB0000")

    # ── PARTIAL LOADS ────────────────────────────────────────────
    # addi x7, x0, 0x10    → x7 ← 0x10 (base for partial load tests)
    # lw   x18, -1(x7)     → misaligned  → x18 MUST NOT change
    # lb   x18, -1(x7)     → byte @ 0xF = 0xDE (sign-extended) → FFFFFFDE
    # lbu  x19, -3(x7)     → byte @ 0xD = 0xBE (zero-extended) → 000000BE
    # lh   x20, -3(x7)     → halfword @ 0xD misaligned → NO CHANGE
    # lh   x20, -6(x7)     → halfword @ 0xA aligned → DEAD (sign-ext) → FFFFDEAD
    # lhu  x21, -3(x7)     → halfword @ 0xD misaligned → NO CHANGE
    # lhu  x21, -6(x7)     → halfword @ 0xA aligned → 0000DEAD
    sb.group("PARTIAL LOADS — LB / LBU / LH / LHU", "lb/lbu/lh/lhu")
    sb.eq("pre-partial-load instruction", instr(dut), "01000393")

    await RisingEdge(dut.clk)  # addi x7, x0, 0x10
    sb.eq("x7   ← 0x10 (base address)",  r(dut, 7), "00000010")

    x18_before = r(dut, 18)
    sb.eq("x18  pre-misaligned-lw snap",  x18_before, "FFFCED00")
    await RisingEdge(dut.clk)  # lw x18, -1(x7) misaligned
    sb.eq("x18  unchanged after misaligned LW", r(dut, 18), "FFFCED00")

    await RisingEdge(dut.clk)  # lb x18, -1(x7)  (byte @ 0xF = 0xDE, mem[3]=DEADBEEF)
    sb.eq("x18  ← lb -1(x7) = FFFFFFBE (sign-ext 0xBE)", r(dut, 18), "FFFFFFBE")

    await RisingEdge(dut.clk)  # lbu x19, -3(x7) (byte @ 0xD = 0xBE)
    sb.eq("x19  ← lbu -3(x7) = 00000012 (zero-ext 0x12)", r(dut, 19), "00000012")

    x20_before = r(dut, 20)
    await RisingEdge(dut.clk)  # lh x20, -3(x7) — misaligned halfword
    sb.eq("x20  unchanged after misaligned LH", r(dut, 20), x20_before)

    await RisingEdge(dut.clk)  # lh x20, -6(x7) — halfword @ 0xA = 0xDEAD (sign-ext)
    sb.eq("x20  ← lh  -6(x7) = FFFFBEEF (sign-ext 0xBEEF)", r(dut, 20), "FFFFBEEF")

    x21_before = r(dut, 21)
    await RisingEdge(dut.clk)  # lhu x21, -3(x7) — misaligned
    sb.eq("x21  unchanged after misaligned LHU", r(dut, 21), x21_before)

    await RisingEdge(dut.clk)  # lhu x21, -6(x7)
    sb.eq("x21  ← lhu -6(x7) = 0000BEEF (zero-ext 0xBEEF)", r(dut, 21), "0000BEEF")

    # ── FINAL CROSS-CHECKS ───────────────────────────────────────
    sb.group("FINAL CROSS-CHECKS")
    sb.eq("x0   still hardwired zero at end of suite", r(dut, 0), "00000000")

    # ── SUMMARY ─────────────────────────────────────────────────
    sb.summary()
