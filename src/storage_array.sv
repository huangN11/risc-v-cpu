
`timescale 1ns/1ps

module storage_array #(
    parameter DEPTH    = 128,
    parameter init_file = ""
) (
    input  logic        clk,
    input  logic [31:0] addr,
    input  logic [31:0] input_data,
    input  logic [3:0]  byte_mask,
    input  logic        write_en,
    input  logic        rst_n,
    output logic [31:0] output_data
);

// ─────────────────────────────────────────────────────────────────
// Storage array
// ─────────────────────────────────────────────────────────────────

reg [31:0] storage [0:DEPTH-1];

initial begin
    if (init_file != "")
        $readmemh(init_file, storage);
end

// ─────────────────────────────────────────────────────────────────
// Combinational byte-merge
//
// For each of the four byte lanes, a ternary mux selects either
// the incoming write byte (when the lane's enable bit is set) or
// the byte already in memory (when it is not). The result is a
// complete 32-bit word ready to be latched on the clock edge,
// without any sequential loop.
//
// When write_en is low or the addr is misaligned the merged
// word is still computed but never written, so it has no effect.
//
// addr[31:2] is a 30-bit slice used as an array index into a
// DEPTH-entry array; Verilator warns on the width mismatch so the
// suppressor is applied wherever that index appears.
// ─────────────────────────────────────────────────────────────────

/* verilator lint_off WIDTHTRUNC */
wire [31:0] fetched_word = storage[addr[31:2]];
/* verilator lint_on WIDTHTRUNC */

wire [31:0] combined_word = {
    byte_mask[3] ? input_data[31:24] : fetched_word[31:24],
    byte_mask[2] ? input_data[23:16] : fetched_word[23:16],
    byte_mask[1] ? input_data[15:8]  : fetched_word[15:8],
    byte_mask[0] ? input_data[7:0]   : fetched_word[7:0]
};

// ─────────────────────────────────────────────────────────────────
// Write path
// ─────────────────────────────────────────────────────────────────

always @(posedge clk) begin
    if (!rst_n) begin
        // Single reset pass — clear every word to zero.
        for (int i = 0; i < DEPTH; i++)
            storage[i] <= 32'd0;
    end else if (write_en) begin
        if (addr[1:0] != 2'b00) begin
            $display("Memory: misaligned write at addr 0x%08h", addr);
        end else begin
            // Write the pre-merged word in one assignment.
            /* verilator lint_off WIDTHTRUNC */
            storage[addr[31:2]] <= combined_word;
            /* verilator lint_on WIDTHTRUNC */
        end
    end
end

// ─────────────────────────────────────────────────────────────────
// Read path (asynchronous / combinational)
// ─────────────────────────────────────────────────────────────────

/* verilator lint_off WIDTHTRUNC */
assign output_data = storage[addr[31:2]];
/* verilator lint_on WIDTHTRUNC */

endmodule
