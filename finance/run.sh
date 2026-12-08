#!/bin/sh
# Everything the app stores lives in /data, which Home Assistant backs up.
export DATA_DIR=/data
cd /opt/finance
echo "Finance is starting on port 8099"
exec python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8099 --no-proxy-headers --log-level warning
