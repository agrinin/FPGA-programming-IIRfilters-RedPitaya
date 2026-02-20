# IIR Block Integration into v0.94 Bitstream

Summary of RTL and register map for integrating the IIR block into a Red Pitaya v0.94 FPGA project.

## What Was Done (in the FPGA project)

1. **RTL added under `RedPitaya-FPGA/prj/v0.94/rtl/`:**
   - `red_pitaya_iir_block.v` – PyRPL IIR core (synthesis-safe: no `$display`/`$fwrite`)
   - `red_pitaya_iir_wrapper.sv` – SystemVerilog wrapper: sys_bus_if, channel select, ADC mux
   - `red_pitaya_filter_block.v`, `red_pitaya_lpf_block.v` – IIR input filter
   - `red_pitaya_saturate.v`, `red_pitaya_product_sat.v` – IIR arithmetic

2. **Top-level changes in `red_pitaya_top_Z20.sv`:**
   - IIR wrapper on **sys[7]** (replaces `sys_bus_stub_7`)
   - ADC → IIR input mux (IN1/IN2) and IIR output added to DAC (OUT1/OUT2) with enables
   - DAC sums: `dac_a_sum` and `dac_b_sum` now include IIR when channel enables are set

3. **Register map (physical base `0x40370000`):**
   - `0x100` – loops (decimation)
   - `0x104` – on / bypass
   - `0x108` – overflow
   - `0x10C` – **channel select**: [0]=input (0=IN1, 1=IN2), [1]=to OUT1, [2]=to OUT2
   - `0x120` – input filter
   - `0x200` / `0x204` / `0x208` – IIRBITS, IIRSHIFT, IIRSTAGES (read-only)
   - `0x8000+` – biquad coefficients (8 words per stage)

4. **This repo (IIR GUI):**
   - `redpitaya_comm.py`: `IIR_BASE = 0x40370000`, `set_iir_channels()`
   - GUI “Apply to FPGA” sets channels and writes IIR registers

## Build (in your FPGA project)

With Vivado in PATH, from the FPGA project root:

```bash
cd RedPitaya-FPGA
rm -f prj/v0.94/out/red_pitaya.bit prj/v0.94/out/red_pitaya.bit.bin  # if forcing rebuild
source /tools/Xilinx/Vivado/2023.2/settings64.sh   # or your Vivado path
make prj/v0.94/out/red_pitaya.bit.bin PRJ=v0.94 MODEL=Z20_14
```

Build can take 20–60 minutes.

## Load and Test (using this repo)

1. Load your bitstream onto the Red Pitaya (overlay or your usual method).
2. From this repo root: `./deploy_monitor_server.sh <RED_PITAYA_IP>`
3. `cd src && python3 iir_gui.py` — connect (TCP, port 2222), Update Filter, Apply to FPGA.
4. Optional: `python3 test_connection.py --hostname <RED_PITAYA_IP>`

## Channel Select Register (0x10C)

- **Bit 0:** Input select – 0 = IN1 (ADC ch0), 1 = IN2 (ADC ch1)
- **Bit 1:** Add IIR output to OUT1 (DAC ch0)
- **Bit 2:** Add IIR output to OUT2 (DAC ch1)

Default after reset: `001` → input IN1, output to OUT1 only.
