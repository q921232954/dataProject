#!/bin/bash
set -eu
umask 077
cd /root/autodl-tmp/modelPrj
exec 9>review/start.lock
flock 9
alive() { curl -fsS --max-time 4 http://127.0.0.1:18760/ 2>/dev/null | grep '帧阅' >/dev/null; }
if alive; then exit 0; fi
nohup setsid envs/speech/bin/python -B review/app.py </dev/null >review/server.log 2>&1 9>&- &
echo $! >review/pid
for n in {1..30}; do
 sleep .4
 if alive; then exit 0; fi
done
tail -10 review/server.log >&2
exit 1
