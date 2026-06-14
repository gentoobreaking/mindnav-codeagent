#!/bin/bash
# start_all.sh
# 使用 docker-compose 啟動完整系統
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_DIR"

npm run deploy

