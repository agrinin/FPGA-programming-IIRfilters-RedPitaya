#!/usr/bin/env python3
"""
Compute IIR coefficients for 1st-order lowpass, fc = 300 kHz.
Uses scipy for filter design. Output for manual paste (no program changes).
Red Pitaya: dt=8e-9 s, loops=5 -> fs = 1/(8e-9*5) = 25 MHz.
"""
import numpy as np
import scipy.signal as sig

fc_hz = 300e3
fs_hz = 1.0 / (8e-9 * 5)  # 25 MHz (same as GUI with loops=5)
order = 1
totalbits = 32
shiftbits = 29

# Design 1st-order lowpass with scipy
b, a = sig.butter(order, fc_hz, btype='low', fs=fs_hz)
# Second-order sections (one section for order 1; a0=1)
sos = sig.tf2sos(b, a)
# sos shape (1, 6): [b0, b1, b2, a0, a1, a2]
b0, b1, b2, a0, a1, a2 = sos[0]

print("--- 1st-order lowpass, fc = 300 kHz, fs = 25 MHz (scipy) ---")
print("Continuous pole (rad/s):", -2 * np.pi * fc_hz)
print("SOS (float): [b0, b1, b2, a0, a1, a2]")
print(sos[0])
print()

# Fixed-point rounding (same as iir_theory.py finiteprecision)
coeffs = np.array([b0, b1, b2, a0, a1, a2], dtype=np.float64)
xmax = 2 ** (totalbits - 1)
coeffs_rounded = np.zeros(6)
for i, x in enumerate(coeffs):
    xr = np.round(x * (2 ** shiftbits))
    if xr > xmax - 1:
        xr = xmax - 1
    elif xr < -xmax:
        xr = -xmax
    coeffs_rounded[i] = (2 ** (-shiftbits)) * xr

print("Rounded (FPGA format, shiftbits=29):")
print("  b0 =", coeffs_rounded[0], "  b1 =", coeffs_rounded[1], "  b2 =", coeffs_rounded[2])
print("  a0 =", coeffs_rounded[3], "  a1 =", coeffs_rounded[4], "  a2 =", coeffs_rounded[5])
print()

# Single biquad row for FPGA (order of coeffs written: b0, b1, a1, a2 per stage)
print("One biquad stage for manual paste (b0, b1, a1, a2; b2=0, a0=1 not stored):")
row = [coeffs_rounded[0], coeffs_rounded[1], coeffs_rounded[4], coeffs_rounded[5]]
print("  ", row)
print()

# As integers (what gets packed to FPGA: coeff_int = round(coeff * 2^29))
print("Fixed-point integers (coeff * 2^29) for verification:")
for name, c in zip(["b0", "b1", "a1", "a2"], row):
    ci = int(np.round(c * (2 ** shiftbits)))
    if ci < 0:
        ci = ci & ((1 << totalbits) - 1)
    print(f"  {name}: {ci}   (0x{ci & 0xFFFFFFFF:08X})")
