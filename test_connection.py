#!/usr/bin/env python3
"""
Simple test script to verify Red Pitaya connection and IIR register access.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from redpitaya_comm import RedPitayaComm

def test_connection(hostname="192.168.43.33", port=2222, use_ssh=False):
    """Test connection to Red Pitaya and read IIR constants."""
    print(f"Testing connection to {hostname}...")
    print(f"Mode: {'SSH' if use_ssh else f'TCP (port {port})'}")
    print()
    
    try:
        comm = RedPitayaComm(hostname=hostname, port=port, use_ssh=use_ssh)
        print("✓ Connection established")
        
        # Read IIR constants
        try:
            iirbits, iirshift, iirstages = comm.get_iir_constants()
            print(f"✓ IIR constants read successfully:")
            print(f"  - IIRBITS: {iirbits}")
            print(f"  - IIRSHIFT: {iirshift}")
            print(f"  - IIRSTAGES: {iirstages}")
        except Exception as e:
            print(f"✗ Failed to read IIR constants: {e}")
            print("  This usually means the FPGA bitstream doesn't include the IIR block")
            print("  or the register addresses are different.")
            return False
        
        # Read current IIR state
        try:
            loops = comm.read_register(comm.IIR_LOOPS)
            on_bypass = comm.read_register(comm.IIR_ON_BYPASS)
            overflow = comm.read_register(comm.IIR_OVERFLOW)
            
            print(f"✓ Current IIR state:")
            print(f"  - Loops: {loops}")
            print(f"  - On: {bool(on_bypass & 0x2)}, Bypass: {bool(on_bypass & 0x1)}")
            print(f"  - Overflow: {overflow:08x}")
        except Exception as e:
            print(f"✗ Failed to read IIR state: {e}")
        
        comm.close()
        print()
        print("✓ All tests passed!")
        return True
        
    except ConnectionError as e:
        print(f"✗ Connection failed: {e}")
        if not use_ssh:
            print("  Try:")
            print("  1. Check if monitor server is running: ssh root@{} 'pgrep monitor_server'".format(hostname))
            print("  2. Deploy monitor server: ./deploy_monitor_server.sh {}".format(hostname))
            print("  3. Or use SSH mode: python3 test_connection.py --ssh")
        return False
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Test Red Pitaya IIR connection")
    parser.add_argument("--hostname", default="192.168.43.33", help="Red Pitaya IP address")
    parser.add_argument("--port", type=int, default=2222, help="Monitor server port")
    parser.add_argument("--ssh", action="store_true", help="Use SSH instead of TCP")
    
    args = parser.parse_args()
    
    success = test_connection(hostname=args.hostname, port=args.port, use_ssh=args.ssh)
    sys.exit(0 if success else 1)
