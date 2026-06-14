#!/bin/bash
# Telegram Message Hook
# 用途: 透過 Telegram Bot API 發送通知訊息
# 輸入: stdin JSON (標準 hook 格式: { message, title, level?, destination? })
# 環境變數: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_REPORT_CHANNEL_ID

set -uo pipefail

INPUT_JSON=$(cat) || {
  echo "send-telegram-msg: stdin 無資料，跳過" >&2
  exit 0
}

PLACEHOLDER_BOT_TOKEN="your_telegram_bot_token_here"
PLACEHOLDER_CHAT_ID="your_telegram_chat_id_here"
PLACEHOLDER_REPORT_ID="your_telegram_report_channel_id_here"

INPUT=$(echo "$INPUT_JSON" | jq -r '{message: (.message // ""), title: (.title // "MindNav Notification"), level: (.level // "info"), destination: (.destination // "chat")}') || {
  echo "send-telegram-msg: JSON 解析失敗" >&2
  exit 0
}

MESSAGE=$(echo "$INPUT" | jq -r '.message')
TITLE=$(echo "$INPUT" | jq -r '.title')
LEVEL=$(echo "$INPUT" | jq -r '.level')
DESTINATION=$(echo "$INPUT" | jq -r '.destination')

BOT_TOKEN="${TELEGRAM_BOT_TOKEN:-}"
CHAT_ID="${TELEGRAM_CHAT_ID:-}"
REPORT_CHANNEL_ID="${TELEGRAM_REPORT_CHANNEL_ID:-}"

if [ -z "$BOT_TOKEN" ] || [ "$BOT_TOKEN" = "$PLACEHOLDER_BOT_TOKEN" ]; then
  exit 0
fi

if [ -z "$MESSAGE" ]; then
  exit 0
fi

case "$DESTINATION" in
  report)
    TARGET_ID="$REPORT_CHANNEL_ID"
    ;;
  *)
    TARGET_ID="$CHAT_ID"
    ;;
esac

if [ -z "$TARGET_ID" ] || [ "$TARGET_ID" = "$PLACEHOLDER_CHAT_ID" ] || [ "$TARGET_ID" = "$PLACEHOLDER_REPORT_ID" ]; then
  exit 0
fi

case "$LEVEL" in
  error)   ICON="❌";;
  warning) ICON="⚠️";;
  success) ICON="✅";;
  *)       ICON="ℹ️";;
esac

TEXT="${ICON} <b>${TITLE}</b>

${MESSAGE}"

RESPONSE=$(curl -s --connect-timeout 5 --max-time 10 -X POST "https://api.telegram.org/bot${BOT_TOKEN}/sendMessage" \
  -H "Content-Type: application/json" \
  -d "$(jq -n \
    --arg chat_id "$TARGET_ID" \
    --arg text "$TEXT" \
    --arg parse_mode "HTML" \
    '{chat_id: $chat_id, text: $text, parse_mode: $parse_mode, disable_web_page_preview: true}')" 2>&1) || true

OK=$(echo "$RESPONSE" | jq -r '.ok // false' 2>/dev/null || echo "false")

if [ "$OK" = "true" ]; then
  echo "✅ Telegram 訊息已發送至 $DESTINATION"
else
  ERROR_MSG=$(echo "$RESPONSE" | jq -r '.description // "unknown error"' 2>/dev/null || echo "unknown error")
  echo "⚠️ Telegram 發送失敗: $ERROR_MSG（不中斷流程）" >&2
fi

exit 0
