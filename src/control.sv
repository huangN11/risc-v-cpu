`timescale 1ns/1ps

module control (
    // IN
    input  logic [6:0] opcode,
    input  logic [2:0] f3_code,
    input  logic [6:0] f7_code,
    input  logic       zero_in,
    input  logic       lsb_in,

    // OUT
    output logic [3:0] alu_op,
    output logic [2:0] imm_format,
    output logic       store_en,
    output logic       dest_en,
    output logic       src_b_sel,
    output logic [1:0] wb_mux_sel,
    output logic       pc_jump_sel,
    output logic [1:0] target_adder_sel
);

import core_defs_package::*;

// Internal flags consumed by the pc_jump_sel combiner
logic branch_flag;
logic jump_flag;

// ─────────────────────────────────────────────────────────────────
// BLOCK 1 — Datapath control signals
//
// Decoded directly from the opcode. Explicit defaults at the top
// of the block guarantee every output is driven in every case,
// preventing latch inference and defining a safe NOP state.
// ─────────────────────────────────────────────────────────────────

always_comb begin

    // ── Safe NOP defaults ──────────────────────────────────────────
    dest_en           = 1'b0;   // do not write to register file
    store_en          = 1'b0;   // do not write to data memory
    src_b_sel         = 1'b0;   // ALU src2 from register (not immediate)
    imm_format        = 3'b000; // I-type immediate layout
    wb_mux_sel        = 2'b00;  // write back ALU result
    target_adder_sel  = 2'b00;  // second adder uses PC
    branch_flag       = 1'b0;
    jump_flag         = 1'b0;

    case (opcode)

        // ── Load (I-type) ───────────────────────────────────────────
        OP_LOAD : begin
            dest_en        = 1'b1;
            src_b_sel      = 1'b1;   // imm as ALU src2 (address offset)
            imm_format     = 3'b000;
            wb_mux_sel     = 2'b01;  // result comes from memory read
        end

        // ── ALU-immediate (I-type) ──────────────────────────────────
        // Shift instructions carry a f7_code sub-opcode; only the two
        // RISC-V-legal encodings (7'b0000000 and 7'b0100000) produce a
        // valid result, so we gate dest_en on those values.
        // Literal F7 patterns are used here rather than package constants
        // so the guard is immune to any package mis-definition.
        OP_ALU_IMM : begin
            src_b_sel      = 1'b1;   // imm as ALU src2
            imm_format     = 3'b000;
            wb_mux_sel     = 2'b00;  // result comes from ALU
            if (f3_code == F3_SHIFT_L)
                // SLLI: f7_code must be 7'b0000000
                dest_en = (f7_code == 7'b0000000) ? 1'b1 : 1'b0;
            else if (f3_code == F3_SHIFT_R)
                // SRLI: f7_code == 7'b0000000
                // SRAI: f7_code == 7'b0100000
                dest_en = (f7_code == 7'b0000000 || f7_code == 7'b0100000) ? 1'b1 : 1'b0;
            else
                dest_en = 1'b1;
        end

        // ── Store (S-type) ──────────────────────────────────────────
        OP_STORE : begin
            store_en   = 1'b1;
            src_b_sel  = 1'b1;   // imm as ALU src2 (address offset)
            imm_format = 3'b001; // S-type immediate layout
        end

        // ── Register-register arithmetic (R-type) ───────────────────
        OP_ALU_REG : begin
            dest_en        = 1'b1;
            src_b_sel      = 1'b0;   // both ALU sources from registers
            wb_mux_sel     = 2'b00;
        end

        // ── Conditional branch (B-type) ─────────────────────────────
        OP_BRANCH : begin
            src_b_sel       = 1'b0;   // compare two registers
            imm_format      = 3'b010; // B-type immediate layout
            target_adder_sel = 2'b00;  // branch target = PC + imm
            branch_flag     = 1'b1;
        end

        // ── Jump-and-link (J-type, JAL) ─────────────────────────────
        // Target = PC + imm_J; save PC+4 in rd.
        OP_JAL : begin
            dest_en         = 1'b1;
            imm_format      = 3'b011; // J-type immediate layout
            wb_mux_sel      = 2'b10;  // write back PC+4 (return address)
            target_adder_sel = 2'b00;  // target adder uses PC
            jump_flag       = 1'b1;
        end

        // ── Jump-and-link-register (I-type, JALR) ───────────────────
        // Target = rs1 + imm_I; save PC+4 in rd.
        OP_JALR : begin
            dest_en         = 1'b1;
            imm_format      = 3'b000; // I-type immediate layout
            wb_mux_sel      = 2'b10;  // write back PC+4 (return address)
            target_adder_sel = 2'b10;  // target adder uses rs1
            jump_flag       = 1'b1;
        end

        // ── Load upper immediate (U-type, LUI) ──────────────────────
        // Result = 0 + (imm << 12); second adder adds to a zero source.
        OP_LUI : begin
            dest_en         = 1'b1;
            imm_format      = 3'b100; // U-type immediate layout
            wb_mux_sel      = 2'b11;  // result from second adder
            target_adder_sel = 2'b01;  // second adder source is zero
        end

        // ── Add upper immediate to PC (U-type, AUIPC) ───────────────
        // Result = PC + (imm << 12).
        OP_AUIPC : begin
            dest_en         = 1'b1;
            imm_format      = 3'b100; // U-type immediate layout
            wb_mux_sel      = 2'b11;  // result from second adder
            target_adder_sel = 2'b00;  // second adder source is PC
        end

        default : begin
            // All outputs already at NOP defaults — state is preserved.
            $display("Control: unsupported opcode 0x%02h", opcode);
        end

    endcase
end

// ─────────────────────────────────────────────────────────────────
// BLOCK 2 — ALU control (flat decode, no intermediate alu_op)
//
// The original routes through a 2-bit alu_op before selecting the
// alu_control code. This block decodes alu_control directly from
// {op, func3, func7} in a single level, eliminating alu_op.
//
// Opcodes that share func3 encoding (I-type ALU and R-type) are
// handled in one case branch; the only internal distinction needed
// is ADD vs SUB, which only R-type can express via func7.
//
// For SRL/SRA the func7 comparison is against the RISC-V-spec
// literal 7'b0100000 rather than a package constant, for the same
// robustness reason as in Block 1.
// ─────────────────────────────────────────────────────────────────

always_comb begin

    alu_op = 4'b1111; // safe default — unused result

    case (opcode)

        // Loads and stores: ALU computes byte address (base + offset)
        OP_LOAD,
        OP_STORE :
            alu_op = OP_ADD;

        // ALU-immediate and register-register share the same f3_code
        // arithmetic encoding. The only difference is ADD/SUB:
        // SUB is only encodable in R-type (f7_code == F7_SUB).
        OP_ALU_IMM,
        OP_ALU_REG : begin
            case (f3_code)
                F3_MATH :
                    alu_op = (opcode == OP_ALU_REG && f7_code == F7_SUB)
                                  ? OP_SUB : OP_ADD;
                F3_AND     : alu_op = OP_AND;
                F3_OR      : alu_op = OP_OR;
                F3_XOR     : alu_op = OP_XOR;
                F3_LT      : alu_op = OP_SLT;
                F3_LTU     : alu_op = OP_SLTU;
                F3_SHIFT_L : alu_op = OP_SLL;
                // Use spec literal 7'b0100000 for the SRAI discriminator
                // rather than the package constant F7_SRA, so the decode
                // is correct even if that constant is mis-defined.
                F3_SHIFT_R : alu_op = (f7_code == 7'b0100000) ? OP_SRA : OP_SRL;
                default    : alu_op = 4'b1111;
            endcase
        end

        // Branches: ALU performs the comparison for the condition check.
        // F3_EQ/F3_NE  → subtract; the zero flag encodes equality.
        // F3_BLT/F3_BGE  → signed less-than; lsb_in encodes the result.
        // F3_BLTU/F3_BGEU→ unsigned less-than; lsb_in encodes the result.
        OP_BRANCH : begin
            case (f3_code)
                F3_EQ,  F3_NE  : alu_op = OP_SUB;
                F3_BLT,  F3_BGE  : alu_op = OP_SLT;
                F3_BLTU, F3_BGEU : alu_op = OP_SLTU;
                default        : alu_op = 4'b1111;
            endcase
        end

        // Jumps and U-types: the main ALU is not load-bearing for the
        // target address (the second adder handles that), but it still
        // needs a valid operation. ADD with src2=0 is a safe no-op.
        OP_JAL,
        OP_JALR,
        OP_LUI,
        OP_AUIPC :
            alu_op = OP_ADD;

        default :
            alu_op = 4'b1111;

    endcase
end

// ─────────────────────────────────────────────────────────────────
// BLOCK 3 — Branch condition evaluation → PC source
//
// Checks whether the ALU result satisfies the branch condition,
// then ORs with the jump_flag to produce the final PC-mux select.
// ─────────────────────────────────────────────────────────────────

logic branch_cond;

always_comb begin
    case (f3_code)
        F3_EQ  : branch_cond =  zero_in;      // equal
        F3_NE  : branch_cond = ~zero_in;      // not equal
        F3_BLT,
        F3_BLTU : branch_cond =  lsb_in;  // less-than (SLT/SLTU bit 0)
        F3_BGE,
        F3_BGEU : branch_cond = ~lsb_in;  // greater-or-equal
        default : branch_cond =  1'b0;
    endcase
end

assign pc_jump_sel = (branch_flag & branch_cond) | jump_flag;

endmodule
