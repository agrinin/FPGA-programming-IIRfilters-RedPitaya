#!/bin/bash
# Deploy monitor server to Red Pitaya
# Usage: ./deploy_monitor_server.sh [red-pitaya-ip]

set -e

RED_PITAYA_IP="${1:-192.168.43.33}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MONITOR_SERVER_SRC="${SCRIPT_DIR}/monitor_server/monitor_server.c"
MONITOR_SERVER_BIN="/root/monitor_server"

echo "=== Deploying monitor server to Red Pitaya ($RED_PITAYA_IP) ==="

# Check if source exists
if [[ ! -f "$MONITOR_SERVER_SRC" ]]; then
    echo "Error: monitor_server.c not found at $MONITOR_SERVER_SRC"
    exit 1
fi

# Copy source to Red Pitaya (/root writable when / is remounted rw)
echo "Copying source to Red Pitaya..."
ssh -o ConnectTimeout=10 "root@${RED_PITAYA_IP}" "mount -o remount,rw / 2>/dev/null || true"
scp -o ConnectTimeout=10 "$MONITOR_SERVER_SRC" "root@${RED_PITAYA_IP}:/root/monitor_server.c"

# Compile on Red Pitaya
echo "Compiling on Red Pitaya..."
ssh -o ConnectTimeout=10 "root@${RED_PITAYA_IP}" "
    gcc -o $MONITOR_SERVER_BIN /root/monitor_server.c -lrt
    chmod +x $MONITOR_SERVER_BIN
    rm -f /root/monitor_server.c
"

# Check if monitor server is already running
echo "Checking for existing monitor server..."
PID=$(ssh -o ConnectTimeout=10 "root@${RED_PITAYA_IP}" "pgrep -f 'monitor_server' || echo ''" | tr -d '\n')

if [[ -n "$PID" ]]; then
    echo "Monitor server already running (PID: $PID). Stopping..."
    ssh -o ConnectTimeout=10 "root@${RED_PITAYA_IP}" "kill $PID 2>/dev/null || true"
    sleep 1
fi

# Start monitor server
echo "Starting monitor server on port 2222..."
ssh -o ConnectTimeout=10 "root@${RED_PITAYA_IP}" "
    nohup $MONITOR_SERVER_BIN 2222 > /root/monitor_server.log 2>&1 &
    sleep 1
    if pgrep -f 'monitor_server' > /dev/null; then
        echo 'Monitor server started successfully'
    else
        echo 'Error: Monitor server failed to start'
        cat /root/monitor_server.log
        exit 1
    fi
"

echo "Done! Monitor server is running on $RED_PITAYA_IP:2222"
echo "To stop: ssh root@${RED_PITAYA_IP} 'pkill monitor_server'"
