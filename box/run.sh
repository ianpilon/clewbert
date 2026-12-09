#!/bin/bash
# keeps the Clewbert box service up (started at boot by cron); one copy only
exec 9>/tmp/box-svc.lock; flock -n 9 || exit 0
cd "$(dirname "$0")"
export BOX_TOKEN=$(cat token)
while true; do python3 service.py 8791 >> service.log 2>&1; echo "$(date) service stopped, restarting" >> service.log; sleep 5; done
