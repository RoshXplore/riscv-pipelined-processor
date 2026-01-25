# riscv-pipelined-core
5-Stage Pipelined RV32I CPU in Verilog
This project implements a fully functional 5-stage pipelined RV32I RISC-V processor in Verilog.
The design includes hazard detection, data forwarding, load-use stalling, branch flushing, and correct handling of control-flow instructions (BEQ/BNE/BLT/BGE, JAL, JALR, AUIPC, LUI).
The focus of this repository is microarchitectural correctness and pipeline behavior, verified through simulation and waveform analysis.
