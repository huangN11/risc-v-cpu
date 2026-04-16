
`timescale 1ns/1ps

module data_formatter (
    input  logic [31:0] raw_input,
    input  logic [3:0]  lane_mask,
    input  logic [2:0]  load_type,
    output logic [31:0] formatted_out,
    output logic        data_valid
);

import core_defs_package::*;

// load_type[2] == 0 → signed load (LB, LH)  → sign-extend
// load_type[2] == 1 → unsigned load (LBU, LHU) → zero-extend
wire do_sign_ext = ~load_type[2];

// ─────────────────────────────────────────────────────────────────
// Single-stage direct extraction + extension
//
// For bytes and halfwords, lane_mask encodes which lane(s) in raw_input
// hold the relevant data. Rather than masking the full word and then
// shifting the result, we bit-select the specific byte or halfword
// directly from raw_input and sign/zero-extend it in one expression.
//
// For a full word (F3_WORD), lane_mask is always 4'b1111 and raw_input
// is passed through unchanged.
// ─────────────────────────────────────────────────────────────────

always_comb begin

    formatted_out = 32'd0; // safe default

    case (load_type)

        // ── Full word ────────────────────────────────────────────────
        F3_WORD :
            formatted_out = raw_input;

        // ── Byte (signed LB / unsigned LBU) ─────────────────────────
        // lane_mask identifies which of the four byte lanes is active.
        // Bit-select that byte directly; sign- or zero-extend to 32b.
        F3_BYTE, F3_BYTE_U : begin
            case (lane_mask)
                4'b0001 : formatted_out = do_sign_ext
                              ? {{24{raw_input[7]}},  raw_input[7:0]}
                              : {24'd0,              raw_input[7:0]};
                4'b0010 : formatted_out = do_sign_ext
                              ? {{24{raw_input[15]}}, raw_input[15:8]}
                              : {24'd0,              raw_input[15:8]};
                4'b0100 : formatted_out = do_sign_ext
                              ? {{24{raw_input[23]}}, raw_input[23:16]}
                              : {24'd0,              raw_input[23:16]};
                4'b1000 : formatted_out = do_sign_ext
                              ? {{24{raw_input[31]}}, raw_input[31:24]}
                              : {24'd0,              raw_input[31:24]};
                default : formatted_out = 32'd0;
            endcase
        end

        // ── Halfword (signed LH / unsigned LHU) ─────────────────────
        // lane_mask is either 4'b0011 (low halfword) or 4'b1100 (high).
        // Bit-select the relevant 16 bits; sign- or zero-extend to 32b.
        F3_HALFWORD, F3_HALFWORD_U : begin
            case (lane_mask)
                4'b0011 : formatted_out = do_sign_ext
                              ? {{16{raw_input[15]}}, raw_input[15:0]}
                              : {16'd0,              raw_input[15:0]};
                4'b1100 : formatted_out = do_sign_ext
                              ? {{16{raw_input[31]}}, raw_input[31:16]}
                              : {16'd0,              raw_input[31:16]};
                default : formatted_out = 32'd0;
            endcase
        end

        default : formatted_out = 32'd0;

    endcase
end

// ─────────────────────────────────────────────────────────────────
// Valid flag
//
// A zero mask means no byte lane was selected — the address was
// misaligned and the load should not write to the register file.
// This is independent of load_type and raw_input, so it lives outside the
// always_comb block as a plain assign.
// ─────────────────────────────────────────────────────────────────

assign data_valid = |lane_mask;

endmodule
