
`timescale 1ns/1ps

module memory_interface (
    input  logic [31:0] byte_addr,
    input  logic [2:0]  access_type,
    input  logic [31:0] store_value,
    output logic [3:0]  write_mask,
    output logic [31:0] aligned_data
);

import core_defs_package::*;

// Lower two address bits select the byte lane within the target word.
wire [1:0] addr_offset = byte_addr[1:0];

// access_type[1:0] encodes the transfer width:
//   2'b00 → byte      (F3_BYTE / F3_BYTE_U     — access_type[2] ignored here)
//   2'b01 → halfword  (F3_HALFWORD / F3_HALFWORD_U)
//   2'b10 → word      (F3_WORD)
// The signed/unsigned distinction lives in access_type[2] and is handled by
// the reader module, not here.
wire [1:0] transfer_size = access_type[1:0];

// Flat decode: all mask and data decisions in one place.
// The 4-bit key {transfer_size, addr_offset} covers every meaningful combination.
always_comb begin

    // Safe defaults — no memory effect if key falls through.
    write_mask = 4'b0000;
    aligned_data        = store_value;

    case ({transfer_size, addr_offset})

        // ── Byte (transfer_size = 2'b00) ─────────────────────────────────
        // Mask: exactly one byte lane. Data: low byte of store_value
        // shifted into the target lane.
        4'b00_00 : begin write_mask = 4'b0001; aligned_data = store_value & 32'h000000FF;        end
        4'b00_01 : begin write_mask = 4'b0010; aligned_data = (store_value & 32'h000000FF) << 8; end
        4'b00_10 : begin write_mask = 4'b0100; aligned_data = (store_value & 32'h000000FF) << 16;end
        4'b00_11 : begin write_mask = 4'b1000; aligned_data = (store_value & 32'h000000FF) << 24;end

        // ── Halfword (transfer_size = 2'b01) ──────────────────────────────
        // Only even offsets are valid (2-byte alignment required).
        // Odd offsets fall through to the default (write_mask = 0).
        4'b01_00 : begin write_mask = 4'b0011; aligned_data = store_value & 32'h0000FFFF;         end
        4'b01_10 : begin write_mask = 4'b1100; aligned_data = (store_value & 32'h0000FFFF) << 16; end
        // 4'b01_01 and 4'b01_11 → misaligned, default (no write)

        // ── Word (transfer_size = 2'b10) ──────────────────────────────────
        // Only a zero offset is valid (4-byte alignment required).
        4'b10_00 : begin write_mask = 4'b1111; aligned_data = store_value; end
        // 4'b10_01..11 → misaligned, default (no write)

        // ── Everything else → no memory effect ───────────────────────
        default : begin write_mask = 4'b0000; aligned_data = store_value; end

    endcase
end

endmodule
