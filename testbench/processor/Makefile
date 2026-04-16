# --- Simulator Configuration ---
SIM ?= verilator
TOPLEVEL_LANG ?= verilog
WAVES ?= 1

# --- Project Paths & Sources ---
VERILOG_SOURCES += $(PWD)/../../packages/core_defs_package.sv
VERILOG_SOURCES += $(PWD)/../../src/alu.sv
VERILOG_SOURCES += $(PWD)/../../src/control.sv
VERILOG_SOURCES += $(PWD)/../../src/data_formatter.sv
VERILOG_SOURCES += $(PWD)/../../src/immediate.sv
VERILOG_SOURCES += $(PWD)/../../src/memory_interface.sv
VERILOG_SOURCES += $(PWD)/../../src/register_file.sv
VERILOG_SOURCES += $(PWD)/../../src/storage_array.sv
VERILOG_SOURCES += $(PWD)/../../src/processor.sv
PACKAGE_DIR      = $(PWD)/../../packages/core_defs_package.sv

# --- Simulator Arguments ---
EXTRA_ARGS += --trace --trace-structs

# --- Cocotb Setup ---
TOPLEVEL = processor
MODULE = test_processor

# --- Cocotb Simulation Rules ---
include $(shell cocotb-config --makefiles)/Makefile.sim
