
# 5-Stage Pipelined RISC-V Processor (RV32I)

This repository contains the implementation of a **5-stage pipelined RISC-V processor (RV32I subset)** written in **Verilog**.
The design follows the classic pipeline organization and includes **data forwarding**, **load-use hazard detection**, and **basic control hazard handling**.
The processor has been verified using **cycle-accurate RTL simulation**.

---

## Key Features

* 5-stage pipeline: IF, ID, EX, MEM, WB
* Data forwarding from EX/MEM and MEM/WB stages
* Load-use hazard detection with pipeline stalling
* Branch handling with pipeline flush
* Modular and synthesizable Verilog RTL
* Verified using waveform-based simulation

---

## Instruction Set Support (RV32I Subset)

* **Arithmetic**: `ADD`, `SUB`, `ADDI`
* **Memory**: `LW`, `SW`
* **Branch**: `BEQ`, `BNE`, `BLT`, `BGE`
* **Immediate formats**: `I`, `S`, `B`, `U`, `J`

---

## Architecture Overview

The processor follows a standard RISC pipeline structure with separate datapath and control logic.
Pipeline registers isolate each stage and allow multiple instructions to be executed concurrently.

### Pipeline Diagram

![Pipeline Overview](docs/pipeline_diagram.png)

The diagram shows:

* Stage boundaries (IF / ID / EX / MEM / WB)
* Major datapath components
* Forwarding paths
* Control signal flow through pipeline registers

---

## RTL Structure

The design is composed of independent, reusable modules such as the datapath, control unit, ALU, and register file.

### Synthesized RTL View

![RTL Netlist](docs/rtl_netlist.png)

This schematic is generated from Quartus and confirms that:

* All logic is synthesizable
* Hazard and forwarding units are implemented as hardware
* No behavioral-only constructs are used

---

## Pipeline Operation

Each instruction progresses through the pipeline stages as shown below:

| Stage | Function                             |
| ----- | ------------------------------------ |
| IF    | Instruction fetch and PC update      |
| ID    | Instruction decode and register read |
| EX    | ALU operation or address calculation |
| MEM   | Data memory access                   |
| WB    | Register write-back                  |

---

## Hazard Handling

### Data Hazards (Forwarding)

To reduce stalls, operands are forwarded from later pipeline stages when required:

* EX/MEM → EX
* MEM/WB → EX

#### Forwarding Waveform

![Forwarding Waveform](waveforms/forwarding.png)

Relevant debug signals:

* `forwardA_debug`
* `forwardB_debug`

Encoding:

* `00` – No forwarding
* `01` – Forward from MEM/WB
* `10` – Forward from EX/MEM

---

### Load-Use Hazards (Stalling)

If an instruction depends on the result of a preceding load instruction, the pipeline is stalled for one cycle:

* IF and ID stages are stalled
* A bubble is inserted into the EX stage

#### Load-Use Hazard Detection

![Load Use Hazard](waveforms/load_use_hazard.png)

Debug signal:

* `load_use_hazard_debug`

---

## Branch Handling

Branches are resolved in the EX stage.
When a branch is taken:

* The IF/ID pipeline register is flushed
* The PC is updated with the branch target address

#### Branch Simulation

![Branch Waveform](waveforms/pipeline_overview.png)

---

## Simulation and Verification

### Tools

* ModelSim (Intel FPGA Edition)
* Quartus Prime

### Verification Approach

* Custom Verilog testbench
* Cycle-by-cycle waveform analysis
* Console-based execution traces

Example trace:

```text
PC=00000008 | INST=002081b3 | rs1=1 rs2=2 rd=3
ALU=0000001e | WB=00000014 | ForwardA=00 | ForwardB=10
```

---

## Repository Structure

```
.
├── rtl/
│   ├── top_riscv.v
│   ├── data_path.v
│   ├── control_unit.v
│   ├── alu.v
│   ├── register_file.v
│   └── instruction_memory.v
│
├── tb/
│   └── tb_top_riscv.v
│
├── docs/
│   ├── pipeline_diagram.png
│   ├── rtl_netlist.png
│
├── waveforms/
│   ├── forwarding.png
│   └── load_use_hazard.png
│   └── pipeline_overview.png
│
└── README.md
```

---

## Purpose of the Project

This project was developed to gain hands-on experience with:

* Pipelined processor design
* Hazard detection and resolution
* RTL-based hardware implementation
* Verification using simulation tools

The design avoids using existing processor cores to focus on understanding internal microarchitecture.

---

## Possible Extensions

* Branch prediction
* Instruction and data caches
* CSR support
* Peripheral interfaces (UART, GPIO)
* RV32IM extension

