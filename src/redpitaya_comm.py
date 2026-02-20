"""
Communication module for Red Pitaya FPGA register access.
Supports both TCP (monitor server) and SSH-based access.
"""

import base64
import socket
import struct
import paramiko
import subprocess
import numpy as np
from typing import Optional, List, Tuple

class RedPitayaComm:
    """
    Communication interface to Red Pitaya FPGA registers.
    Can use TCP (monitor server) or SSH (direct register access).
    """
    
    # Base address for FPGA memory mapping
    FPGA_BASE = 0x40000000
    
    # IIR module base: v0.94 uses sys[7] at 0x40370000 (slave 7, 64K block)
    IIR_BASE = 0x40370000
    
    # IIR register addresses (full physical address for v0.94 bitstream)
    IIR_LOOPS = IIR_BASE + 0x100
    IIR_ON_BYPASS = IIR_BASE + 0x104
    IIR_OVERFLOW = IIR_BASE + 0x108
    IIR_IIRBITS = IIR_BASE + 0x200
    IIR_IIRSHIFT = IIR_BASE + 0x204
    IIR_IIRSTAGES = IIR_BASE + 0x208
    IIR_COEFF_BASE = IIR_BASE + 0x8000
    IIR_CHAN_SEL = IIR_BASE + 0x10C   # [0]=input (0=in1, 1=in2), [1]=to out1, [2]=to out2
    
    def __init__(self, hostname: str, port: int = 2222, use_ssh: bool = False, 
                 ssh_user: str = "root", ssh_password: Optional[str] = None):
        """
        Initialize communication with Red Pitaya.
        
        Parameters:
        -----------
        hostname: str
            IP address or hostname of Red Pitaya
        port: int
            Port for monitor server (default 2222)
        use_ssh: bool
            If True, use SSH for register access (slower but no server needed)
            If False, use TCP monitor server (faster, requires server running)
        ssh_user: str
            SSH username (default "root")
        ssh_password: str, optional
            SSH password (if None, uses key-based auth)
        """
        self.hostname = hostname
        self.port = port
        self.use_ssh = use_ssh
        self.ssh_user = ssh_user
        self.ssh_password = ssh_password
        self.sock = None
        self.ssh_client = None
        
        if use_ssh:
            self._connect_ssh()
        else:
            self._connect_tcp()
    
    def _connect_tcp(self):
        """Connect to monitor server via TCP."""
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(10)
            self.sock.connect((self.hostname, self.port))
            print(f"Connected to monitor server at {self.hostname}:{self.port}")
        except Exception as e:
            raise ConnectionError(f"Failed to connect to monitor server: {e}")
    
    def _connect_ssh(self):
        """Connect via SSH."""
        try:
            self.ssh_client = paramiko.SSHClient()
            self.ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            if self.ssh_password:
                self.ssh_client.connect(self.hostname, username=self.ssh_user, 
                                       password=self.ssh_password)
            else:
                self.ssh_client.connect(self.hostname, username=self.ssh_user)
            print(f"Connected via SSH to {self.hostname}")
        except Exception as e:
            raise ConnectionError(f"Failed to connect via SSH: {e}")
    
    def _read_tcp(self, address: int, length: int) -> List[int]:
        """Read registers via TCP monitor server."""
        if self.sock is None:
            raise RuntimeError("TCP connection not established")
        
        # Prepare header: [cmd='r', reserved=0, n_low, n_high, addr0-3]
        header = struct.pack('<BBBBL', ord('r'), 0, length & 0xFF, (length >> 8) & 0xFF, address)
        self.sock.sendall(header)
        
        # Receive response: header + data
        response = self.sock.recv(8 + length * 4)
        if len(response) != 8 + length * 4:
            raise RuntimeError(f"Incomplete response: got {len(response)} bytes, expected {8 + length * 4}")
        
        # Parse data (skip 8-byte header)
        data = struct.unpack(f'<{length}I', response[8:])
        return list(data)
    
    def _write_tcp(self, address: int, values: List[int]) -> None:
        """Write registers via TCP monitor server."""
        if self.sock is None:
            raise RuntimeError("TCP connection not established")
        
        length = len(values)
        header = struct.pack('<BBBBL', ord('w'), 0, length & 0xFF, (length >> 8) & 0xFF, address)
        data = struct.pack(f'<{length}I', *values)
        
        self.sock.sendall(header + data)
        
        # Receive acknowledgment
        ack = self.sock.recv(8)
        if len(ack) != 8:
            raise RuntimeError("Failed to receive write acknowledgment")
    
    def _parse_devmem_values(self, output: str, length: int) -> List[int]:
        """Parse devmem2 output: 'Value at address 0x... (0x...): 0xVALUE' -> value is last field."""
        values = []
        for line in output.strip().splitlines():
            line = line.strip()
            if not line or "Value" not in line:
                continue
            parts = line.split()
            if not parts:
                continue
            last = parts[-1]
            try:
                values.append(int(last, 0))
            except ValueError:
                continue
        return values

    def _read_ssh(self, address: int, length: int) -> List[int]:
        """Read registers via SSH (using devmem2 or direct /dev/mem access).
        address is the full physical address (e.g. 0x40370100).
        """
        if self.ssh_client is None:
            raise RuntimeError("SSH connection not established")

        map_base = address & ~0x1FFFF
        addr_offset = address & 0x1FFFF

        # Try devmem2 first (output: "Value at address 0x... (0x...): 0xVALUE" -> last field is value)
        cmd = f"for i in {{0..{length-1}}}; do devmem2 $(({address} + i*4)) w 2>/dev/null; done"
        stdin, stdout, stderr = self.ssh_client.exec_command(cmd)
        output = stdout.read().decode().strip()
        values = self._parse_devmem_values(output, length)

        if len(values) != length:
            # Fallback: Python /dev/mem read (base64 to avoid SSH quoting)
            python_script = (
                "import mmap,struct\n"
                "f=open('/dev/mem','rb')\n"
                f"m=mmap.mmap(f.fileno(),131072,offset={map_base})\n"
                f"for i in range({length}):\n"
                f"  v=struct.unpack('<I',m[{addr_offset}+i*4:{addr_offset}+i*4+4])[0]\n"
                "  print(v)\n"
                "m.close();f.close()\n"
            )
            b64 = base64.b64encode(python_script.encode()).decode()
            stdin, stdout, stderr = self.ssh_client.exec_command(f"echo {b64} | base64 -d | python3")
            output = stdout.read().decode().strip()
            values = []
            for x in output.split():
                try:
                    values.append(int(x, 0))
                except ValueError:
                    pass
        if len(values) != length:
            raise RuntimeError(f"Expected {length} values, got {len(values)} (SSH read failed; try TCP with monitor server)")
        return values
    
    def _write_ssh(self, address: int, values: List[int]) -> None:
        """Write registers via SSH. address is the full physical address."""
        if self.ssh_client is None:
            raise RuntimeError("SSH connection not established")
        
        for i, val in enumerate(values):
            addr = address + i * 4
            cmd = f"devmem2 {addr} w {val} 2>/dev/null || python3 -c \"import mmap, struct; fd=open('/dev/mem','r+b'); mm=mmap.mmap(fd.fileno(),131072,offset={addr & ~0x1FFFF}); struct.pack_into('<I',mm,{addr & 0x1FFFF},{val}); mm.close(); fd.close()\""
            stdin, stdout, stderr = self.ssh_client.exec_command(cmd)
            stdout.read()  # Wait for completion
    
    def read(self, address: int, length: int = 1) -> List[int]:
        """Read FPGA registers."""
        if self.use_ssh:
            return self._read_ssh(address, length)
        else:
            return self._read_tcp(address, length)
    
    def write(self, address: int, values: List[int]) -> None:
        """Write FPGA registers."""
        if self.use_ssh:
            self._write_ssh(address, values)
        else:
            self._write_tcp(address, values)
    
    def read_register(self, address: int) -> int:
        """Read a single register."""
        return self.read(address, 1)[0]
    
    def write_register(self, address: int, value: int) -> None:
        """Write a single register."""
        self.write(address, [value])
    
    # IIR-specific methods
    def get_iir_constants(self) -> Tuple[int, int, int]:
        """Get IIR filter constants: (IIRBITS, IIRSHIFT, IIRSTAGES).
        If the bitstream does not expose these registers (read as 0), returns defaults.
        """
        iirbits = self.read_register(self.IIR_IIRBITS)
        iirshift = self.read_register(self.IIR_IIRSHIFT)
        iirstages = self.read_register(self.IIR_IIRSTAGES)
        if (iirbits, iirshift, iirstages) == (0, 0, 0):
            iirbits, iirshift, iirstages = 32, 29, 14
        return iirbits, iirshift, iirstages
    
    def set_iir_loops(self, loops: int) -> None:
        """Set IIR decimation factor (loops)."""
        self.write_register(self.IIR_LOOPS, loops)
    
    def set_iir_on(self, on: bool, bypass: bool = False) -> None:
        """Set IIR on/off and bypass state."""
        value = (1 if bypass else 0) | ((1 if on else 0) << 1)
        self.write_register(self.IIR_ON_BYPASS, value)

    def set_iir_channels(self, input_in2: bool = False, output_out1: bool = True, output_out2: bool = False) -> None:
        """Set IIR channel selection: input_in2=True for IN2, else IN1; output_out1/out2 enable DAC outputs."""
        value = (1 if input_in2 else 0) | ((1 if output_out1 else 0) << 1) | ((1 if output_out2 else 0) << 2)
        self.write_register(self.IIR_CHAN_SEL, value)
    
    def get_iir_overflow(self) -> int:
        """Get IIR overflow status."""
        return self.read_register(self.IIR_OVERFLOW)
    
    def set_iir_coefficients(self, coefficients: np.ndarray) -> None:
        """
        Set IIR filter coefficients.
        
        Parameters:
        -----------
        coefficients: np.ndarray, shape (N, 6)
            Biquad coefficients [b0, b1, b2, a0, a1, a2]
            Note: b2 should be 0, a0 should be 1.0
        """
        iirbits, iirshift, iirstages = self.get_iir_constants()
        n_stages = len(coefficients)
        
        if n_stages > iirstages:
            raise ValueError(f"Too many stages: {n_stages} > {iirstages}")
        
        # Convert coefficients to fixed-point format
        data = []
        for i in range(n_stages):
            b0, b1, b2, a0, a1, a2 = coefficients[i]
            # Pack each coefficient as two 32-bit words (high, low)
            for coeff in [b0, b1, a1, a2]:
                coeff_int = int(np.round(coeff * (2 ** iirshift)))
                # Handle sign extension for negative values
                if coeff_int < 0:
                    coeff_int = coeff_int & ((1 << iirbits) - 1)
                hi = (coeff_int >> 32) & 0xFFFFFFFF
                lo = coeff_int & 0xFFFFFFFF
                data.extend([lo, hi])
        
        # Write coefficients starting at IIR_COEFF_BASE
        # Each biquad uses 8 words (4 coefficients * 2 words each)
        self.write(self.IIR_COEFF_BASE, data)
    
    def close(self):
        """Close connection."""
        if self.sock:
            try:
                # Send close command
                header = struct.pack('<BBBBL', ord('c'), 0, 0, 0, 0)
                self.sock.sendall(header)
            except:
                pass
            self.sock.close()
            self.sock = None
        if self.ssh_client:
            self.ssh_client.close()
            self.ssh_client = None
