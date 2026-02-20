#!/usr/bin/env python3
"""
IIR Filter GUI for Red Pitaya
Provides interface to set IIR filter coefficients and view Bode plots.
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import threading
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from iir_theory import IirFilter, bodeplot
from redpitaya_comm import RedPitayaComm


class IIRFilterGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Red Pitaya IIR Filter")
        self.root.geometry("1200x800")
        
        self.comm = None
        self.iir_filter = None
        
        # Default values
        self.hostname = tk.StringVar(value="192.168.43.33")
        self.port = tk.IntVar(value=2222)
        self.use_ssh = tk.BooleanVar(value=False)
        self.input_channel = tk.StringVar(value="in1")
        self.output_channel = tk.StringVar(value="out1")
        
        # Filter parameters
        self.poles_real = []
        self.poles_complex = []
        self.zeros_real = []
        self.zeros_complex = []
        self.gain = tk.DoubleVar(value=1.0)
        self.loops = tk.IntVar(value=5)
        
        self.create_widgets()
        self.update_bode_plot()
    
    def create_widgets(self):
        # Main container
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        
        # Left panel: Connection and filter parameters
        left_panel = ttk.Frame(main_frame)
        left_panel.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=(0, 10))
        main_frame.columnconfigure(0, weight=0)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(0, weight=1)
        
        # Connection frame
        conn_frame = ttk.LabelFrame(left_panel, text="Connection", padding="5")
        conn_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(conn_frame, text="Hostname:").grid(row=0, column=0, sticky=tk.W, pady=2)
        ttk.Entry(conn_frame, textvariable=self.hostname, width=15).grid(row=0, column=1, pady=2)
        
        ttk.Label(conn_frame, text="Port:").grid(row=1, column=0, sticky=tk.W, pady=2)
        ttk.Entry(conn_frame, textvariable=self.port, width=15).grid(row=1, column=1, pady=2)
        
        ttk.Checkbutton(conn_frame, text="Use SSH", variable=self.use_ssh).grid(row=2, column=0, columnspan=2, pady=2)
        
        ttk.Button(conn_frame, text="Connect", command=self.connect).grid(row=3, column=0, columnspan=2, pady=5)
        ttk.Button(conn_frame, text="Disconnect", command=self.disconnect).grid(row=4, column=0, columnspan=2, pady=2)
        
        # Channel selection
        channel_frame = ttk.LabelFrame(left_panel, text="Channels", padding="5")
        channel_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(channel_frame, text="Input:").grid(row=0, column=0, sticky=tk.W, pady=2)
        input_combo = ttk.Combobox(channel_frame, textvariable=self.input_channel, 
                                   values=["in1", "in2"], state="readonly", width=12)
        input_combo.grid(row=0, column=1, pady=2)
        
        ttk.Label(channel_frame, text="Output:").grid(row=1, column=0, sticky=tk.W, pady=2)
        output_combo = ttk.Combobox(channel_frame, textvariable=self.output_channel,
                                    values=["out1", "out2"], state="readonly", width=12)
        output_combo.grid(row=1, column=1, pady=2)
        
        # Filter parameters frame
        filter_frame = ttk.LabelFrame(left_panel, text="IIR Filter Parameters", padding="5")
        filter_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        
        # Poles and zeros input
        poles_frame = ttk.Frame(filter_frame)
        poles_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        # Real poles (default: 1st-order lowpass 300 kHz)
        ttk.Label(poles_frame, text="Real Poles (Hz, comma-separated):").pack(anchor=tk.W)
        self.poles_real_entry = ttk.Entry(poles_frame, width=30)
        self.poles_real_entry.pack(fill=tk.X, pady=2)
        self.poles_real_entry.insert(0, "-300000")
        
        # Complex poles
        ttk.Label(poles_frame, text="Complex Poles (real±imag j, Hz, comma-separated):").pack(anchor=tk.W, pady=(10, 0))
        self.poles_complex_entry = ttk.Entry(poles_frame, width=30)
        self.poles_complex_entry.pack(fill=tk.X, pady=2)
        
        # Real zeros
        ttk.Label(poles_frame, text="Real Zeros (Hz, comma-separated):").pack(anchor=tk.W, pady=(10, 0))
        self.zeros_real_entry = ttk.Entry(poles_frame, width=30)
        self.zeros_real_entry.pack(fill=tk.X, pady=2)
        
        # Complex zeros
        ttk.Label(poles_frame, text="Complex Zeros (real±imag j, Hz, comma-separated):").pack(anchor=tk.W, pady=(10, 0))
        self.zeros_complex_entry = ttk.Entry(poles_frame, width=30)
        self.zeros_complex_entry.pack(fill=tk.X, pady=2)
        
        # Gain and loops
        params_frame = ttk.Frame(filter_frame)
        params_frame.pack(fill=tk.X, pady=5)
        
        ttk.Label(params_frame, text="DC Gain:").grid(row=0, column=0, sticky=tk.W, pady=2)
        ttk.Entry(params_frame, textvariable=self.gain, width=15).grid(row=0, column=1, pady=2)
        
        ttk.Label(params_frame, text="Loops (decimation):").grid(row=1, column=0, sticky=tk.W, pady=2)
        ttk.Entry(params_frame, textvariable=self.loops, width=15).grid(row=1, column=1, pady=2)
        
        # Buttons
        button_frame = ttk.Frame(filter_frame)
        button_frame.pack(fill=tk.X, pady=10)
        
        ttk.Button(button_frame, text="Update Filter", command=self.update_filter).pack(fill=tk.X, pady=2)
        ttk.Button(button_frame, text="Apply to FPGA", command=self.apply_filter).pack(fill=tk.X, pady=2)
        ttk.Button(button_frame, text="Update Plot", command=self.update_bode_plot).pack(fill=tk.X, pady=2)
        
        # Status/log
        log_frame = ttk.LabelFrame(left_panel, text="Status", padding="5")
        log_frame.pack(fill=tk.BOTH, expand=True)
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=10, width=40)
        self.log_text.pack(fill=tk.BOTH, expand=True)
        self.log("Ready. Connect to Red Pitaya to start.")
        
        # Right panel: Bode plot
        plot_frame = ttk.LabelFrame(main_frame, text="Bode Plot", padding="5")
        plot_frame.grid(row=0, column=1, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Create matplotlib figure
        self.fig, (self.ax_mag, self.ax_phase) = plt.subplots(2, 1, figsize=(8, 6))
        self.canvas = FigureCanvasTkAgg(self.fig, plot_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
    
    def log(self, message):
        """Add message to log."""
        self.log_text.insert(tk.END, f"{message}\n")
        self.log_text.see(tk.END)
        self.root.update_idletasks()
    
    def connect(self):
        """Connect to Red Pitaya."""
        try:
            self.comm = RedPitayaComm(
                hostname=self.hostname.get(),
                port=self.port.get(),
                use_ssh=self.use_ssh.get()
            )
            self.log(f"Connected to {self.hostname.get()}")
            
            # Read IIR constants
            iirbits, iirshift, iirstages = self.comm.get_iir_constants()
            self.log(f"IIR constants: bits={iirbits}, shift={iirshift}, stages={iirstages}")
        except Exception as e:
            if self.comm:
                try:
                    self.comm.close()
                except Exception:
                    pass
                self.comm = None
            msg = str(e)
            if "Connection refused" in msg or "Errno 111" in msg:
                msg += "\n\nStart the monitor server on the Red Pitaya:\n  ./IIR-filter/deploy_monitor_server.sh " + self.hostname.get()
            elif "Expected" in msg and "values, got 0" in msg:
                msg += "\n\nOr use TCP: uncheck 'Use SSH' and start the monitor server on the board (see above)."
            messagebox.showerror("Connection Error", msg)
            self.log(f"Connection failed: {e}")
    
    def disconnect(self):
        """Disconnect from Red Pitaya."""
        if self.comm:
            self.comm.close()
            self.comm = None
            self.log("Disconnected")
    
    def parse_poles_zeros(self):
        """Parse poles and zeros from entry fields."""
        try:
            # Parse real poles
            poles_real_str = self.poles_real_entry.get().strip()
            if poles_real_str:
                self.poles_real = [float(x.strip()) for x in poles_real_str.split(',')]
            else:
                self.poles_real = []
            
            # Parse complex poles
            poles_complex_str = self.poles_complex_entry.get().strip()
            if poles_complex_str:
                # Parse complex numbers like "-1000+10000j" or "-1000-10000j"
                self.poles_complex = []
                for s in poles_complex_str.split(','):
                    s = s.strip()
                    # Replace 'j' with 'j' for Python complex parsing
                    if 'j' in s.lower():
                        # Handle formats like "a+bj" or "a-bj"
                        s = s.replace('j', 'j').replace('J', 'j')
                        if s[0] != '-' and '+' not in s[1:] and '-' not in s[1:]:
                            s = s.replace('j', '+0j')
                    else:
                        s = s + '+0j'
                    self.poles_complex.append(complex(s))
            else:
                self.poles_complex = []
            
            # Parse real zeros
            zeros_real_str = self.zeros_real_entry.get().strip()
            if zeros_real_str:
                self.zeros_real = [float(x.strip()) for x in zeros_real_str.split(',')]
            else:
                self.zeros_real = []
            
            # Parse complex zeros
            zeros_complex_str = self.zeros_complex_entry.get().strip()
            if zeros_complex_str:
                self.zeros_complex = []
                for s in zeros_complex_str.split(','):
                    s = s.strip()
                    if 'j' in s.lower():
                        s = s.replace('j', 'j').replace('J', 'j')
                        if s[0] != '-' and '+' not in s[1:] and '-' not in s[1:]:
                            s = s.replace('j', '+0j')
                    else:
                        s = s + '+0j'
                    self.zeros_complex.append(complex(s))
            else:
                self.zeros_complex = []
            
            return True
        except Exception as e:
            messagebox.showerror("Parse Error", f"Failed to parse poles/zeros: {e}")
            self.log(f"Parse error: {e}")
            return False
    
    def update_filter(self):
        """Update filter from parameters."""
        if not self.parse_poles_zeros():
            return
        
        try:
            # Combine real and complex poles/zeros
            poles = self.poles_real + self.poles_complex
            zeros = self.zeros_real + self.zeros_complex
            
            if not poles:
                messagebox.showwarning("Warning", "At least one pole is required")
                return
            
            # Create IIR filter
            self.iir_filter = IirFilter(
                zeros=zeros,
                poles=poles,
                gain=self.gain.get(),
                loops=self.loops.get() if self.loops.get() > 0 else None,
                dt=8e-9,
                minloops=4,
                maxloops=1023,
                iirstages=16,
                totalbits=32,
                shiftbits=29
            )
            
            self.log(f"Filter updated: {len(poles)} poles, {len(zeros)} zeros")
            self.log(f"Sampling frequency: {self.iir_filter.sampling_frequency/1e6:.3f} MHz")
            self.log(f"Loops: {self.iir_filter.loops}")
            
            # Update plot
            self.update_bode_plot()
        except Exception as e:
            messagebox.showerror("Filter Error", f"Failed to create filter: {e}")
            self.log(f"Filter error: {e}")
    
    def apply_filter(self):
        """Apply filter coefficients to FPGA."""
        if self.comm is None:
            messagebox.showerror("Error", "Not connected to Red Pitaya")
            return
        
        if self.iir_filter is None:
            messagebox.showerror("Error", "No filter defined. Update filter first.")
            return
        
        try:
            # Set loops
            self.comm.set_iir_loops(self.iir_filter.loops)
            self.log(f"Set loops to {self.iir_filter.loops}")
            
            # Set coefficients
            coefficients = self.iir_filter.coefficients_rounded
            self.comm.set_iir_coefficients(coefficients)
            self.log(f"Set {len(coefficients)} biquad stages")
            
            # Channel selection: input (in1=0, in2=1), output (bit1=out1, bit2=out2)
            in2 = (self.input_channel.get().lower() == "in2")
            out1 = (self.output_channel.get().lower() == "out1")
            out2 = (self.output_channel.get().lower() == "out2")
            self.comm.set_iir_channels(input_in2=in2, output_out1=out1, output_out2=out2)
            self.log(f"Channels: input={self.input_channel.get()}, output={self.output_channel.get()}")

            # Enable IIR
            self.comm.set_iir_on(on=True, bypass=False)
            self.log("IIR filter enabled")
            
            # Check overflow
            overflow = self.comm.get_iir_overflow()
            if overflow:
                self.log(f"Warning: Overflow detected: {overflow:08x}")
            else:
                self.log("No overflow detected")
        except Exception as e:
            messagebox.showerror("Apply Error", f"Failed to apply filter: {e}")
            self.log(f"Apply error: {e}")
    
    def update_bode_plot(self):
        """Update Bode plot."""
        if self.iir_filter is None:
            # Show empty plot
            self.ax_mag.clear()
            self.ax_phase.clear()
            self.ax_mag.set_ylabel('Magnitude [dB]')
            self.ax_phase.set_xlabel('Frequency [Hz]')
            self.ax_phase.set_ylabel('Phase [deg]')
            self.ax_mag.set_xscale('log')
            self.ax_phase.set_xscale('log')
            self.canvas.draw()
            return
        
        try:
            frequencies = np.logspace(1, 7, 1000)  # 10 Hz to 10 MHz
            tf = self.iir_filter.tf_final(frequencies=frequencies)
            
            # Clear axes
            self.ax_mag.clear()
            self.ax_phase.clear()
            
            # Plot magnitude
            self.ax_mag.semilogx(frequencies, 20 * np.log10(np.abs(tf)))
            self.ax_mag.set_ylabel('Magnitude [dB]')
            self.ax_mag.grid(True, which="both", ls="-", alpha=0.3)
            self.ax_mag.set_title('IIR Filter Transfer Function')
            
            # Plot phase
            self.ax_phase.semilogx(frequencies, np.angle(tf, deg=True))
            self.ax_phase.set_xlabel('Frequency [Hz]')
            self.ax_phase.set_ylabel('Phase [deg]')
            self.ax_phase.grid(True, which="both", ls="-", alpha=0.3)
            
            self.canvas.draw()
        except Exception as e:
            self.log(f"Plot error: {e}")


def main():
    root = tk.Tk()
    app = IIRFilterGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
