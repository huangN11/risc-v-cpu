`timescale 1ns/1ps

package core_defs_package;

  // ---------------------------------------------------------------
  // INSTRUCTION OPCODES
  // RISC-V base ISA opcode field [6:0]
  // ---------------------------------------------------------------
  typedef enum logic [6:0] {
    OP_ALU_REG  = 7'b0110011,  // register-register arithmetic
    OP_ALU_IMM  = 7'b0010011,  // register-immediate arithmetic
    OP_LOAD     = 7'b0000011,  // loads
    OP_STORE    = 7'b0100011,  // stores
    OP_BRANCH   = 7'b1100011,  // conditional branches
    OP_LUI      = 7'b0110111,  // load upper immediate
    OP_AUIPC    = 7'b0010111,  // add upper immediate to PC
    OP_JAL      = 7'b1101111,  // JAL
    OP_JALR     = 7'b1100111   // JALR
  } opcode_enum;

  // ---------------------------------------------------------------
  // ALU OPERATION CLASS
  // Intermediate 2-bit code used by the ALU decoder stage.
  // ---------------------------------------------------------------
  typedef enum logic [1:0] {
    ALU_OP_LOAD_STORE = 2'b00,  // loads and stores: always ADD
    ALU_OP_BRANCHES   = 2'b01,  // branches: SUB or SLT/SLTU
    ALU_OP_MATH       = 2'b10   // R-type and I-type ALU: use f3/f7
  } alu_op_enum;

  // ---------------------------------------------------------------
  // FUNCT3 — arithmetic and shift (R-type and I-type ALU)
  // ---------------------------------------------------------------
  typedef enum logic [2:0] {
    F3_MATH    = 3'b000,  // ADD, SUB, ADDI
    F3_SHIFT_L = 3'b001,  // SLL, SLLI
    F3_LT      = 3'b010,  // SLT, SLTI
    F3_LTU     = 3'b011,  // SLTU, SLTIU
    F3_XOR     = 3'b100,  // XOR, XORI
    F3_SHIFT_R = 3'b101,  // SRL, SRA, SRLI, SRAI
    F3_OR      = 3'b110,  // OR, ORI
    F3_AND     = 3'b111   // AND, ANDI
  } funct3_enum;

  // ---------------------------------------------------------------
  // FUNCT3 — conditional branches
  // ---------------------------------------------------------------
  typedef enum logic [2:0] {
    F3_EQ  = 3'b000,  // branch if equal
    F3_NE  = 3'b001,  // branch if not equal
    F3_BLT = 3'b100,  // branch if less than (signed)
    F3_BGE = 3'b101,  // branch if greater or equal (signed)
    F3_BLTU = 3'b110, // branch if less than (unsigned)
    F3_BGEU = 3'b111  // branch if greater or equal (unsigned)
  } branch_f3_enum;

  // ---------------------------------------------------------------
  // FUNCT3 — loads and stores
  // f3[1:0] encodes transfer width; f3[2] encodes signed vs unsigned.
  // ---------------------------------------------------------------
  typedef enum logic [2:0] {
    F3_BYTE       = 3'b000,  // LB  / SB
    F3_HALFWORD   = 3'b001,  // LH  / SH
    F3_WORD       = 3'b010,  // LW  / SW
    F3_BYTE_U     = 3'b100,  // LBU (unsigned — load only)
    F3_HALFWORD_U = 3'b101   // LHU (unsigned — load only)
  } mem_f3_enum;

  // ---------------------------------------------------------------
  // FUNCT7
  //
  // Only two distinct encodings exist in RV32I.  The original pkg
  // defined them twice across two enums (shifts_f7_t + rtype_f7_t)
  // which Icarus accepted but Verilator rejects.
  //
  // Fix: one enum with the canonical names, plus localparam aliases
  // so any existing code using F7_ADD or F7_SUB still compiles.
  // ---------------------------------------------------------------
  typedef enum logic [6:0] {
    F7_SLL_SRL = 7'b0000000,  // normal shift / add
    F7_SRA     = 7'b0100000   // arithmetic shift / subtract
  } funct7_enum;

  // Aliases — same bit values, all four names remain usable.
  localparam funct7_enum F7_ADD = F7_SLL_SRL;
  localparam funct7_enum F7_SUB = F7_SRA;
  localparam funct7_enum F7_NEG = F7_SRA;
  localparam funct7_enum F7_ARITH = F7_SRA;

  // ---------------------------------------------------------------
  // ALU CONTROL — final operation select sent to the ALU
  // ---------------------------------------------------------------
  typedef enum logic [3:0] {
    OP_ADD  = 4'b0000,  // addition
    OP_SUB  = 4'b0001,  // subtraction
    OP_AND  = 4'b0010,  // bitwise AND
    OP_OR   = 4'b0011,  // bitwise OR
    OP_SLL  = 4'b0100,  // shift left logical
    OP_SLT  = 4'b0101,  // set less than (signed)
    OP_SRL  = 4'b0110,  // shift right logical
    OP_SLTU = 4'b0111,  // set less than (unsigned)
    OP_XOR  = 4'b1000,  // bitwise XOR
    OP_SRA  = 4'b1001   // shift right arithmetic
  } alu_ctrl_enum;

  // ---------------------------------------------------------------
  // WRITE-BACK BUNDLE
  // Groups the write-back data word and its validity flag so they
  // travel together through the datapath as a single signal.
  // ---------------------------------------------------------------
  typedef struct {
    logic [31:0] word;
    logic        is_valid;
  } wb_bundle;

endpackage: core_defs_package
