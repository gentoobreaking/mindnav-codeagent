#!/bin/bash
# start_all.sh
# 使用 docker-compose 啟動完整系統
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_DIR"

COMPOSE_FILE="docker-compose.yml"

# 載入 ~/.env（不覆蓋已存在的 shell 環境變數，實現: shell > ~/.env > ./.env）
if [ -f ~/.env ]; then
    while IFS='=' read -r k v; do
        case "$k" in
            ''|'#'*) continue ;;
        esac
        [ -z "${!k}" ] && export "$k=$v"
    done < ~/.env
fi

_mask() { local v="$1"; echo "${v:0:4}****${v: -4}"; }

echo "🚀 啟動 MindNav CodeAgent 系統 (docker-compose)"
echo "========================================"
echo "  服務: inference-server, redis, bot-service,"
echo "        git-api, coder-worker(x2), frontend_api, frontend-react"
echo ""
echo "  環境變數狀態:"
for _var in NVIDIA_API_KEY NVIDIA_API_URL HF_API_KEY HF_API_URL TAVILY_API_KEY TELEGRAM_BOT_TOKEN; do
    _val="${!_var}"
    if [ -n "$_val" ]; then
        case "$_var" in
            *_KEY|*_TOKEN) echo "    ✅ $_var=$(_mask "$_val")" ;;
            *)             echo "    ✅ $_var=$_val" ;;
        esac
    else
        echo "    ⚠️  $_var= (未設定)"
    fi
done
echo "========================================"

if [ ! -f "$COMPOSE_FILE" ]; then
    echo "❌ 找不到 $COMPOSE_FILE"
    exit 1
fi

# 檢查 Docker
if ! command -v docker &>/dev/null; then
    echo "❌ 需要 Docker 但未安裝"
    echo "   請先安裝 Docker Desktop: https://www.docker.com/products/docker-desktop/"
    exit 1
fi

# 若已有 container 在跑，先停掉
RUNNING=$(docker compose -f "$COMPOSE_FILE" ps -q 2>/dev/null)
if [ -n "$RUNNING" ]; then
    echo "  偵測到已有服務在運行，先停止..."
    docker compose -f "$COMPOSE_FILE" down
    sleep 5
    echo ""
fi

docker compose -f "$COMPOSE_FILE" up -d

echo ""
echo "✅ 系統已啟動"
echo "   - 推理伺服器: http://localhost:8000/v1"
echo "   - Git Review:  http://localhost:8001/docs"
echo "   - 後端 API:    http://localhost:18080/docs"
echo "   - 前端儀表板:  https://localhost"
echo ""
echo "   停止: docker compose -f \"$COMPOSE_FILE\" down"

sleep 5
docker-compose ps -a

