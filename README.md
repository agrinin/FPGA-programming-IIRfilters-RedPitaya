# FPGA-programming-IIRfilters-RedPitaya

IIR filter integration for Red Pitaya (STEMlab 125-14 Z20): FPGA RTL integration into the v0.94 bitstream and a Python GUI for designing and uploading filter coefficients.

**Author:** [agrinin](https://github.com/agrinin) (alexey.grinin@gmail.com)

---

## What Was Done

### 1. FPGA integration (v0.94 bitstream)

- **IIR RTL** (from [PyRPL](https://github.com/pyrpl-fpga/pyrpl), GPL v3): IIR block and submodules were added to a Red Pitaya v0.94 FPGA project:
  - `red_pitaya_iir_block.v` – biquad IIR core (synthesis-safe)
  - `red_pitaya_iir_wrapper.sv` – system bus, channel select, ADC mux
  - `red_pitaya_filter_block.v`, `red_pitaya_lpf_block.v`, `red_pitaya_saturate.v`, `red_pitaya_product_sat.v`
- **Top-level:** IIR on system bus slave 7; ADC IN1/IN2 → IIR input (mux); IIR output added to DAC OUT1/OUT2 when enabled.
- **Register map** (base `0x40370000`): loops, on/bypass, overflow, channel select (`0x10C`), input filter, IIR constants (read-only), biquad coefficients at `0x8000+`.

### 2. Python GUI and communication

- **GUI** (`src/iir_gui.py`): poles/zeros in Hz (comma-separated), DC gain, loops (decimation), Bode plot, channel selection (in1/in2, out1/out2), “Update Filter” and “Apply to FPGA”.
- **Communication** (`src/redpitaya_comm.py`): TCP (monitor server on port 2222) or SSH; physical register addresses for v0.94; `set_iir_channels()`, `set_iir_coefficients()`, etc.
- **Theory** (`src/iir_theory.py`): PyRPL-derived pole/zero → discrete-time biquad coefficients; denominator sign fixed so a single real pole yields a lowpass (not highpass).
- **Monitor server** (`monitor_server/monitor_server.c`): C program on the Red Pitaya for TCP read/write of FPGA registers; used by the GUI when not using SSH.

### 3. Defaults and tooling

- Default filter: first-order lowpass, 300 kHz corner (real pole `-300000` Hz).
- Deploy script uses `/root` on the board (avoids read-only `/tmp`).
- Optional script `src/calc_lp300k_coeffs.py` (scipy) for 300 kHz lowpass coefficients.

---

## Requirements

- Python 3.7+
- NumPy, SciPy, Matplotlib, Paramiko (see `requirements.txt`)
- Tkinter (usually with Python)
- Red Pitaya with v0.94-based bitstream that includes the IIR block (see “FPGA bitstream” below)

---

## Quick start

1. **Deploy monitor server on the Red Pitaya** (from this repo root):
   ```bash
   ./deploy_monitor_server.sh <RED_PITAYA_IP>
   ```
   Example: `./deploy_monitor_server.sh 192.168.43.33`

2. **Run the GUI:**
   ```bash
   pip install -r requirements.txt
   cd src && python3 iir_gui.py
   ```
   - Host: Red Pitaya IP, Port: `2222`, leave “Use SSH” unchecked for TCP.
   - Set poles/zeros (e.g. Real Poles: `-300000` for 300 kHz lowpass), click **Update Filter**, then **Apply to FPGA**.
   - Choose Input (in1/in2) and Output (out1/out2) as needed.

3. **Test connection (no GUI):**
   ```bash
   python3 test_connection.py --hostname <RED_PITAYA_IP>
   ```

---

## FPGA bitstream

The IIR block lives in a **separate** Red Pitaya FPGA project (v0.94). This repo contains the **GUI, monitor server, and integration docs**; it does **not** include the full Vivado/RedPitaya-FPGA tree.

To build a bitstream that includes the IIR:

- Integrate the same RTL files and top-level changes into your v0.94 project (see `docs/INTEGRATION-V094.md` in this repo for register map and wiring summary).
- Build with Vivado (e.g. STEMlab 125-14 Z20, ~20–60 min), then load the resulting `.bit.bin` onto the Red Pitaya (e.g. via overlay or your usual method).

---

## Repository layout

```
.
├── README.md                 # This file
├── requirements.txt
├── deploy_monitor_server.sh  # Deploy monitor server to Red Pitaya
├── test_connection.py        # Quick register/connection test
├── docs/
│   └── INTEGRATION-V094.md   # Register map, build/load notes
├── src/
│   ├── iir_gui.py            # Main GUI
│   ├── iir_theory.py         # Pole/zero → biquad (PyRPL-derived)
│   ├── redpitaya_comm.py     # TCP/SSH register access
│   └── calc_lp300k_coeffs.py # 300 kHz lowpass coeffs (scipy)
└── monitor_server/
    └── monitor_server.c      # TCP register server for Red Pitaya
```

---

## Channel select (register 0x10C)

- Bit 0: input – 0 = IN1 (ADC ch0), 1 = IN2 (ADC ch1)
- Bit 1: add IIR output to OUT1 (DAC ch0)
- Bit 2: add IIR output to OUT2 (DAC ch1)

---

## Known issues / notes

- **Output level:** The PyRPL IIR block applies a fixed output scaling (right-shift by 17 bits) to 14-bit; the level at the DAC can be low unless gain is compensated elsewhere.
- **SSH:** On some boards, `/dev/mem` is not accessible over SSH and devmem2 may be missing; use TCP (monitor server) for reliable operation.
- **Coefficient sign:** The GUI uses denominator sign `invert = +1` so a single real pole (e.g. `-300000`) gives a lowpass; the original PyRPL theory used `-1`.

---

## References

- [PyRPL](https://pyrpl.readthedocs.io/) – IIR design and RTL origin (GPL v3)
- [Red Pitaya](https://redpitaya.readthedocs.io/) – hardware and ecosystem

---

## License

GUI, communication, and integration docs in this repo: use under the same terms as PyRPL (GPL v3) where applicable. PyRPL-derived RTL remains GPL v3.
