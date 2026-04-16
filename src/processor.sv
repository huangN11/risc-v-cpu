`timescale 1ns/1ps

module processor (
    input logic clk,
    input logic rst_n
);

// ─────────────────────────────────────────────────────────────────
// PROGRAM COUNTER
// ─────────────────────────────────────────────────────────────────

reg  [31:0] prog_counter;
wire [31:0] pc_next_seq;
logic [31:0] branch_target;  // resolved destination for jumps & branches
wire [31:0] pc_final;

assign pc_next_seq = prog_counter + 32'd4;

// Multi-way: compute the jump/branch target from one of three sources.
// This wire is also used as write-back data for JAL/JALR/AUIPC/LUI.
always_comb begin : second_add_select
    case (target_adder_sel)
        2'b00 : branch_target = prog_counter        + imm_value; // JAL, branches, AUIPC
        2'b01 : branch_target = imm_value;             // LUI (adds to zero)
        2'b10 : branch_target = rs1_data + imm_value; // JALR
        default: branch_target = 32'd0;
    endcase
end

// 2-to-1: normal advance vs. taken branch/jump.
// Expressed as a ternary assign — no always_comb needed for a 1-bit select.
assign pc_final = pc_jump_sel ? branch_target : pc_next_seq;

always @(posedge clk) begin
    if (!rst_n)
        prog_counter <= 32'b0;
    else
        prog_counter <= pc_final;
end

// ─────────────────────────────────────────────────────────────────
// INSTRUCTION MEMORY  (acts as ROM — write_enable hardwired low)
// ─────────────────────────────────────────────────────────────────

wire [31:0] instr_word;

storage_array #(
    .init_file("./test_imemory.hex")
) instr_store (
    .clk(clk),
    .addr(prog_counter),
    .input_data(32'b0),
    .write_en(1'b0),
    .rst_n(1'b1),
    .byte_mask(4'b0000),
    .output_data(instr_word)
);

// ─────────────────────────────────────────────────────────────────
// INSTRUCTION DECODE (field extraction)
// ─────────────────────────────────────────────────────────────────

logic [6:0] opcode;   assign opcode = instr_word[6:0];
logic [2:0] funct3;   assign funct3 = instr_word[14:12];
logic [6:0] funct7;   assign funct7 = instr_word[31:25];

logic [4:0] rs1_addr; assign rs1_addr = instr_word[19:15];
logic [4:0] rs2_addr; assign rs2_addr = instr_word[24:20];
logic [4:0] rd_addr;    assign rd_addr    = instr_word[11:7];

logic [24:0] imm_raw;    assign imm_raw     = instr_word[31:7];

// ─────────────────────────────────────────────────────────────────
// CONTROL UNIT
// ─────────────────────────────────────────────────────────────────

wire        zero_in;
wire        lsb_in;
wire [3:0]  alu_op;
wire [2:0]  imm_format;
wire        store_en;
wire        dest_en;
wire        src_b_sel;
wire [1:0]  wb_mux_sel;
wire        pc_jump_sel;
wire [1:0]  target_adder_sel;

control decoder (
    .opcode(opcode),
    .f3_code(funct3),
    .f7_code(funct7),
    .zero_in(zero_in),
    .lsb_in(lsb_in),
    .alu_op(alu_op),
    .imm_format(imm_format),
    .store_en(store_en),
    .dest_en(dest_en),
    .src_b_sel(src_b_sel),
    .wb_mux_sel(wb_mux_sel),
    .pc_jump_sel(pc_jump_sel),
    .target_adder_sel(target_adder_sel)
);

// ─────────────────────────────────────────────────────────────────
// SIGN EXTENDER
// ─────────────────────────────────────────────────────────────────

wire [31:0] imm_value;

immediate_gen imm_gen (
    .instr_bits(imm_raw),
    .format_sel(imm_format),
    .imm_out(imm_value)
);

// ─────────────────────────────────────────────────────────────────
// REGISTER FILE
// ─────────────────────────────────────────────────────────────────

wire [31:0] rs1_data;
wire [31:0] rs2_data;
logic       wb_enable;
logic [31:0] wb_data;

// Multi-way: select what gets written back to the register file.
always_comb begin : write_back_source_select
    case (wb_mux_sel)
        2'b00 : begin
            wb_data = alu_out;
            wb_enable        = 1'b1;
        end
        2'b01 : begin
            wb_data = load_formatted;
            wb_enable        = load_valid;
        end
        2'b10 : begin
            wb_data = pc_next_seq; // return address for JAL/JALR
            wb_enable        = 1'b1;
        end
        2'b11 : begin
            wb_data = branch_target;    // AUIPC / LUI result
            wb_enable        = 1'b1;
        end
    endcase
end

register_file reg_bank (
    .clk(clk),
    .rst_n(rst_n),
    .read_addr_a(rs1_addr),
    .read_addr_b(rs2_addr),
    .read_out_a(rs1_data),
    .read_out_b(rs2_data),
    .write_en(dest_en & wb_enable),
    .write_in(wb_data),
    .write_addr(rd_addr)
);

// ─────────────────────────────────────────────────────────────────
// ALU
// ─────────────────────────────────────────────────────────────────

wire [31:0] alu_out;
wire [31:0] alu_input_b;

// 2-to-1: register vs immediate as ALU source 2.
assign alu_input_b = src_b_sel ? imm_value : rs2_data;

alu compute (
    .operation_sel(alu_op),
    .operand_a(rs1_data),
    .operand_b(alu_input_b),
    .result(alu_out),
    .zero_flag(zero_in),
    .lsb_flag(lsb_in)
);

// ─────────────────────────────────────────────────────────────────
// LOAD / STORE DECODER
// Sits between the ALU address output and data memory.
// Produces the byte-enable mask and correctly-shifted write data.
// ─────────────────────────────────────────────────────────────────

wire [3:0]  byte_mask;
wire [31:0] store_data;

memory_interface mem_decoder (
    .byte_addr(alu_out),
    .store_value(rs2_data),
    .access_type(funct3),
    .write_mask(byte_mask),
    .aligned_data(store_data)
);

// ─────────────────────────────────────────────────────────────────
// DATA MEMORY
// Lower two address bits are forced to zero — the load/store decoder
// already handles the byte-lane selection via byte_mask.
// ─────────────────────────────────────────────────────────────────

wire [31:0] load_data;

storage_array #(
    .init_file("./test_dmemory.hex")
) data_store (
    .clk(clk),
    .addr({alu_out[31:2], 2'b00}),
    .input_data(store_data),
    .write_en(store_en),
    .byte_mask(byte_mask),
    .rst_n(1'b1),
    .output_data(load_data)
);

// ─────────────────────────────────────────────────────────────────
// READER
// Post-processes raw memory output for byte and halfword loads.
// Handles sign extension (LB, LH) and zero extension (LBU, LHU).
// Emits a valid flag that gates dest_en for misaligned accesses.
// ─────────────────────────────────────────────────────────────────

wire [31:0] load_formatted;
wire        load_valid;

data_formatter formatter (
    .raw_input(load_data),
    .lane_mask(byte_mask),
    .load_type(funct3),
    .formatted_out(load_formatted),
    .data_valid(load_valid)
);

endmodule
