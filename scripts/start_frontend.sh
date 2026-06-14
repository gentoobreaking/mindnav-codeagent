#!/usr/bin/env bash
# start_frontend.sh
# 使用 docker-compose 啟動前端儀表板
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_DIR"

COMPOSE_FILE="docker-compose.yml"

echo "🚀 啟動 MindNav 任務儀表板..."
echo "   URL: http://localhost:18080"
echo ""

if [ ! -f "$COMPOSE_FILE" ]; then
    echo "❌ 找不到 $COMPOSE_FILE"
    exit 1
fi

docker compose -f "$COMPOSE_FILE" up --build -d frontend_api

echo ""
echo "✅ 後端 API 已啟動: http://localhost:18080"
echo "   停止: docker compose -f \"$COMPOSE_FILE\" stop frontend_api"
