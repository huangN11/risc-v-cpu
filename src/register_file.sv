

`timescale 1ns/1ps

module register_file (
    // basic signals
    input  logic        clk,
    input  logic        rst_n,
    // Reads (asynchronous)
    input  logic [4:0]  read_addr_a,
    input  logic [4:0]  read_addr_b,
    output logic [31:0] read_out_a,
    output logic [31:0] read_out_b,
    // Writes (synchronous)
    input  logic        write_en,
    input  logic [31:0] write_in,
    input  logic [4:0]  write_addr
);

// 32 × 32-bit storage.
// Slot 0 is never meaningful: reads short-circuit to 32'd0 before
// reaching the array, so its contents are irrelevant to correctness.
reg [31:0] storage [0:31];

// ─────────────────────────────────────────────────────────────────
// Write path (synchronous)
// ─────────────────────────────────────────────────────────────────

always @(posedge clk) begin
    if (!rst_n) begin
        // x0 (slot 0) is excluded: reads hardwire it to zero, so
        // there is no need to spend a cycle clearing it. Registers
        // 1–31 are the ones that actually hold program state.
        for (int i = 1; i < 32; i++)
            storage[i] <= 32'd0;
    end else if (write_en && write_addr != 5'd0) begin
        storage[write_addr] <= write_in;
    end
end

// ─────────────────────────────────────────────────────────────────
// Read path (asynchronous, combinational)
//
// x0 is the RISC-V zero register — reads always produce 0.
// The ternary makes this explicit in the logic rather than relying
// on the reset having cleared slot 0 and no write ever touching it.
// ─────────────────────────────────────────────────────────────────

assign read_out_a = (read_addr_a == 5'd0) ? 32'd0 : storage[read_addr_a];
assign read_out_b = (read_addr_b == 5'd0) ? 32'd0 : storage[read_addr_b];

endmodule
