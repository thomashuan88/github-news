#!/usr/bin/env bash
# GitHub 淘金日报 —— cron 入口（纯本地脚本，不调用任何 AI，零 token）
set -euo pipefail

export HOME="/home/thomas"
export PATH="/usr/local/bin:/usr/bin:/bin"
export LANG="zh_CN.UTF-8"
export LC_ALL="C.UTF-8"

cd "$(dirname "$(readlink -f "$0")")"
mkdir -p logs data

exec /usr/bin/flock -n /tmp/github-treasure-hunter.lock \
  /usr/bin/python3 daily_report.py "$@"
