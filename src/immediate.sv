
`timescale 1ns/1ps

module immediate_gen (
    // IN
    input  logic [24:0] instr_bits,
    input  logic [2:0]  format_sel,
    // OUT
    output logic [31:0] imm_out
);

// -----------------------------------------------------------------
// instr_bits is instruction[31:7], so instr_bits[24] == instruction[31]
// which is the sign bit for all formats that sign-extend.
//
// Bit mappings follow the RISC-V ISA spec directly.
// -----------------------------------------------------------------

// I-type: imm[11:0] = inst[31:20]
// In instr_bits terms:  instr_bits[24:13]
wire [31:0] imm_i_type = {{20{instr_bits[24]}}, instr_bits[24:13]};

// S-type: imm[11:5] = inst[31:25], imm[4:0] = inst[11:7]
// In instr_bits terms:  instr_bits[24:18] | instr_bits[4:0]
wire [31:0] imm_s_type = {{20{instr_bits[24]}}, instr_bits[24:18], instr_bits[4:0]};

// B-type: imm[12]=inst[31], imm[10:5]=inst[30:25], imm[4:1]=inst[11:8], imm[11]=inst[7], imm[0]=0
// In instr_bits terms:  instr_bits[24]=imm[12], instr_bits[23:18]=imm[10:5],
//                    instr_bits[4:1]=imm[4:1], instr_bits[0]=imm[11]
wire [31:0] imm_b_type = {{20{instr_bits[24]}}, instr_bits[0], instr_bits[23:18], instr_bits[4:1], 1'b0};

// J-type: imm[20]=inst[31], imm[10:1]=inst[30:21], imm[11]=inst[20], imm[19:12]=inst[19:12]
// In instr_bits terms:  instr_bits[24]=imm[20], instr_bits[23:14]=imm[10:1],
//                    instr_bits[13]=imm[11],  instr_bits[12:5]=imm[19:12]
wire [31:0] imm_j_type = {{12{instr_bits[24]}}, instr_bits[12:5], instr_bits[13], instr_bits[23:14], 1'b0};

// U-type: imm[31:12] = inst[31:12], imm[11:0] = 0
// In instr_bits terms:  instr_bits[24:5] (no sign extension -- all bits kept)
wire [31:0] imm_u_type = {instr_bits[24:5], 12'd0};

// -----------------------------------------------------------------
// Format selection 
// format_sel encoding matches the control unit:
//   3'b000 -> I-type    3'b001 -> S-type    3'b010 -> B-type
//   3'b011 -> J-type    3'b100 -> U-type
// -----------------------------------------------------------------

assign imm_out = (format_sel == 3'b000) ? imm_i_type :
                   (format_sel == 3'b001) ? imm_s_type :
                   (format_sel == 3'b010) ? imm_b_type :
                   (format_sel == 3'b011) ? imm_j_type :
                   (format_sel == 3'b100) ? imm_u_type :
                   32'd0;

endmodule
