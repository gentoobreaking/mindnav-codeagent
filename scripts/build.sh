#!/bin/bash
# scripts/build.sh
# 用法:
#   ./scripts/build.sh <service-name>   # 單一服務
#   ./scripts/build.sh all               # 全部逐一
#   ./scripts/build.sh --push <name>     # 推送至 Registry

set -euo pipefail

IMAGE_NAME="mindnav-codeagent"
PLATFORMS="linux/arm64"
PUSH_FLAG=""

SERVICES=("bot-service" "coder-worker" "git-api" "frontend_api" "frontend-react" "legacy-ideas2tasks")

usage() {
  echo "用法: $0 [--push] <service-name|all|list|check>"
  echo "服務: ${SERVICES[*]}"
  exit 1
}

build_service() {
  local service=$1
  echo "🏗️  建構: $service"

  if [[ -n "$PUSH_FLAG" ]]; then
    docker buildx build --no-cache \
      --platform "$PLATFORMS" \
      -t "$IMAGE_NAME-$service:latest" \
      -f docker/Dockerfile.slim \
      $PUSH_FLAG .
  else
    docker compose build "$service"
  fi

  echo "✅ $service 完成"
  echo ""
}

build_all() {
  for service in "${SERVICES[@]}"; do
    build_service "$service"
  done
}

check_images() {
  local missing=() found=()
  local missing_count=0 found_count=0

  for service in "${SERVICES[@]}"; do
    if docker images -q "mindnav-codeagent-$service" 2>/dev/null | grep -q .; then
      found+=("$service")
      found_count=$((found_count + 1))
    else
      missing+=("$service")
      missing_count=$((missing_count + 1))
    fi
  done

  echo "✅ 已建置 ($found_count):"
  for s in "${found[@]+"${found[@]}"}"; do
    echo "  $s"
  done

  if [[ $missing_count -gt 0 ]]; then
    echo ""
    echo "❌ 缺少 ($missing_count):"
    for s in "${missing[@]+"${missing[@]}"}"; do
      echo "  $s"
    done
    return 1
  fi
}

# ---- 參數解析 ----
while [[ $# -gt 0 ]]; do
  case "$1" in
    --push)
      PUSH_FLAG="--push"
      shift
      ;;
    -h|--help)
      usage
      ;;
    *)
      break
      ;;
  esac
done

if [[ $# -lt 1 ]]; then
  usage
fi

TARGET="$1"

case "$TARGET" in
  list)
    echo "可用的服務:"
    for s in "${SERVICES[@]}"; do
      echo "  $s"
    done
    ;;
  check)
    check_images
    ;;
  all)
    build_all
    ;;
  bot-service|coder-worker|git-api|frontend_api|frontend-react|legacy-ideas2tasks)
    build_service "$TARGET"
    ;;
  *)
    echo "❌ 未知的服務: $TARGET"
    usage
    ;;
esac
