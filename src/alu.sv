`timescale 1ns/1ps

module alu (
    // IN
    input  logic [3:0]  operation_sel,
    input  logic [31:0] operand_a,
    input  logic [31:0] operand_b,
    // OUT
    output logic [31:0] result,
    output logic        zero_flag,
    output logic        lsb_flag
);

import core_defs_package::*;

// ──────────────────────────────────────────────
// Shift amount: only the low 5 bits are used
// (RISC-V spec §2.6 — shift amount is operand_b[4:0])
// ──────────────────────────────────────────────
wire [4:0] shift_amount = operand_b[4:0];

// ──────────────────────────────────────────────
// Pre-compute every possible result in parallel.
// All wires are driven combinationally and always
// "live" — the mux below simply picks one.
// ──────────────────────────────────────────────

// Addition
wire [31:0] sum_out  = operand_a + operand_b;

// Subtraction via two's complement: -B = (~B + 1)
wire [31:0] operand_b_neg    = ~operand_b + 1'b1;
wire [31:0] diff_out  = operand_a + operand_b_neg;

// Bitwise
wire [31:0] and_out  = operand_a & operand_b;
wire [31:0] or_out   = operand_a | operand_b;
wire [31:0] xor_out  = operand_a ^ operand_b;

// Shifts
wire [31:0] shift_left_out  = operand_a << shift_amount;             // logical left
wire [31:0] shift_right_log_out  = operand_a >> shift_amount;             // logical right (zero-fill)
wire [31:0] shift_right_arith_out  = $signed(operand_a) >>> shift_amount;   // arithmetic right (sign-fill)

// Signed less-than: treat both operands as signed, return 0 or 1
// The XOR of the sign bits detects a sign difference; if signs differ
// operand_a is smaller iff its sign bit is 1 (it is negative).
// If signs are the same, the subtraction result's sign bit tells us.
wire        sign_a   = operand_a[31];
wire        sign_b   = operand_b[31];
wire        sign_mismatch = sign_a ^ sign_b;
wire        diff_negative = diff_out[31];            // sign bit of (operand_a - operand_b)
wire        slt_result     = sign_mismatch ? sign_a : diff_negative;
wire [31:0] slt_out  = {31'b0, slt_result};

// Unsigned less-than: straightforward comparison
wire [31:0] sltu_out = {31'b0, (operand_a < operand_b)};

// ──────────────────────────────────────────────
// Output mux — select computed result
// ──────────────────────────────────────────────
always_comb begin
    case (operation_sel)
        OP_ADD  : result = sum_out;
        OP_SUB  : result = diff_out;
        OP_AND  : result = and_out;
        OP_OR   : result = or_out;
        OP_XOR  : result = xor_out;
        OP_SLL  : result = shift_left_out;
        OP_SRL  : result = shift_right_log_out;
        OP_SRA  : result = shift_right_arith_out;
        OP_SLT  : result = slt_out;
        OP_SLTU : result = sltu_out;
        default  : result = 32'd0;
    endcase
end

// ──────────────────────────────────────────────
// Status outputs
// ──────────────────────────────────────────────
assign zero_flag     = (result == 32'b0);
assign lsb_flag = result[0];

endmodule
