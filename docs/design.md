# RISC-V 5-Stage Pipelined Processor

## Pipeline Stages
1. IF – Instruction Fetch
2. ID – Instruction Decode & Register Fetch
3. EX – Execute / Branch Decision
4. MEM – Data Memory Access
5. WB – Write Back

## Implemented Features
- Data forwarding (EX/MEM and MEM/WB)
- Load-use hazard detection with stall
- Branch and jump flushing
- Supports: ADD, ADDI, LW, SW, BEQ, JAL, JALR, LUI, AUIPC

## Hazard Handling
- ForwardA / ForwardB signals select correct operands
- Load-use hazard inserts bubble in ID/EX
