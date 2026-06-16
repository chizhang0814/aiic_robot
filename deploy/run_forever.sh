#!/usr/bin/env bash
# 不用 systemd 时的简易看门狗：进程退出后自动重启。
# 用法： nohup ./deploy/run_forever.sh > robot.log 2>&1 &
set -u
cd "$(dirname "$0")/.."
while true; do
  echo "[watchdog] $(date '+%F %T') 启动 robot"
  python -m src.main
  code=$?
  echo "[watchdog] $(date '+%F %T') robot 退出(code=$code)，3s 后重启"
  sleep 3
done
