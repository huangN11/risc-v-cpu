# --- Simulator Configuration ---
SIM ?= verilator
TOPLEVEL_LANG ?= verilog
WAVES ?= 1

# --- Project Paths & Sources ---
VERILOG_SOURCES += $(PWD)/../../packages/core_defs_package.sv
VERILOG_SOURCES += $(PWD)/../../src/storage_array.sv
PACKAGE_DIR      = $(PWD)/../../packages/core_defs_package.sv

# --- Simulator Arguments ---
EXTRA_ARGS += --trace --trace-structs

# --- Cocotb Setup ---
TOPLEVEL = storage_array
MODULE = test_storage_array

# --- Cocotb Simulation Rules ---
include $(shell cocotb-config --makefiles)/Makefile.sim
