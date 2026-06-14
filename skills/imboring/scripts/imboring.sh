#!/bin/bash
# imboring — 閒置通知腳本
# 掃描 ~/Tasks/ 檢查任務狀態，發送狀態摘要通知
# 模式：speak / telegram / both（從 ~/.imboring_mode 或環境變數讀取）
set -uo pipefail

MODE_FILE="$HOME/.imboring_mode"
MODE="${IMBORING_MODE:-$(cat "$MODE_FILE" 2>/dev/null || echo "both")}"

# 完全關閉
if [ "$MODE" = "off" ]; then
  exit 0
fi

tasks_dir="$HOME/Tasks"

# ---- 任務掃描 ----

active_count=0
in_progress_count=0
last_done_name=""
last_done_date=""
last_done_title=""
last_done_project=""
next_name=""
next_title=""

if [ -d "$tasks_dir" ]; then
  while IFS= read -r -d '' tf; do
    status=$(grep -m1 '^status:' "$tf" 2>/dev/null | sed 's/^status: *//')
    title=$(grep -m1 '^title:' "$tf" 2>/dev/null | sed 's/^title: *//')
    basename=$(basename "$tf" .md)
    project=$(echo "$tf" | sed 's|.*/Tasks/\([^/]*\)/.*|\1|')

    if [ "$status" = "in-progress" ] || [ "$status" = "pending" ]; then
      active_count=$((active_count + 1))
    fi
    if [ "$status" = "in-progress" ]; then
      in_progress_count=$((in_progress_count + 1))
    fi

    if [ "$status" = "done" ]; then
      updated=$(grep -m1 '^updated:' "$tf" 2>/dev/null | sed 's/^updated: *//')
      if [ -n "$updated" ] && { [ -z "$last_done_date" ] || [ "$updated" \> "$last_done_date" ]; }; then
        last_done_date="$updated"
        last_done_name="$basename"
        last_done_title="$title"
        last_done_project="$project"
      fi
    fi
  done < <(find "$tasks_dir" -path '*/tasks/*.md' -print0 2>/dev/null | sort -z)

  # second pass: next pending scoped to same project as last completed
  while IFS= read -r -d '' tf; do
    status=$(grep -m1 '^status:' "$tf" 2>/dev/null | sed 's/^status: *//')
    title=$(grep -m1 '^title:' "$tf" 2>/dev/null | sed 's/^title: *//')
    basename=$(basename "$tf" .md)
    project=$(echo "$tf" | sed 's|.*/Tasks/\([^/]*\)/.*|\1|')

    if [ "$status" = "pending" ] && [ -z "$next_name" ] && [ "$project" = "$last_done_project" ]; then
      next_name="$basename"
      next_title="$title"
    fi
  done < <(find "$tasks_dir" -path '*/tasks/*.md' -print0 2>/dev/null | sort -z)

  # fallback: if no pending in same project, take any pending
  if [ -z "$next_name" ]; then
    while IFS= read -r -d '' tf; do
      status=$(grep -m1 '^status:' "$tf" 2>/dev/null | sed 's/^status: *//')
      if [ "$status" = "pending" ]; then
        next_name=$(basename "$tf" .md)
        next_title=$(grep -m1 '^title:' "$tf" 2>/dev/null | sed 's/^title: *//')
        break
      fi
    done < <(find "$tasks_dir" -path '*/tasks/*.md' -print0 2>/dev/null | sort -z)
  fi
fi

# ---- 組合訊息 ----

if [ "$active_count" -gt 0 ]; then
  if [ "$in_progress_count" -gt 0 ]; then
    MSG_HEAD="還有 $active_count 個任務在跑喔"
  else
    MSG_HEAD="$active_count 個任務待處理，快來指派吧"
  fi
else
  BORED_MSGS=(
    "好無聊喔，都沒有任務可以跑"
    "主人，我快發霉了，給我點事做吧"
    "Bored... no tasks to run"
    "閒置中，有人要理我嗎"
    "所有任務都完成了，我待命中"
    "空虛寂寞覺得冷，來點任務吧"
    "沒有任務的一天，是浪費的一天"
    "I'm so bored I could sleep"
    "喂～有人在嗎，我好無聊"
  )
  MSG_HEAD="${BORED_MSGS[$RANDOM % ${#BORED_MSGS[@]}]}"
fi

FULL_MSG="$MSG_HEAD"
if [ -n "$last_done_name" ]; then
  FULL_MSG+=" | 最近完成: $last_done_name${last_done_title:+ - $last_done_title}"
fi
if [ -n "$next_name" ]; then
  FULL_MSG+=" | 下個任務: $next_name${next_title:+ - $next_title}"
fi

echo "😴 [imboring] $FULL_MSG ($MODE mode)"

send_speak() {
  if command -v say &>/dev/null; then
    say -r 180 "$FULL_MSG" &
    echo "🔊 [imboring] 語音播放完成"
  else
    echo "⚠️ [imboring] 'say' 指令不存在（僅 macOS）"
  fi
}

send_telegram() {
  local bot_token="${TELEGRAM_BOT_TOKEN:-}"
  local chat_id="${TELEGRAM_CHAT_ID:-}"
  if [ -z "$bot_token" ] || [ -z "$chat_id" ]; then
    echo "⚠️ [imboring] TELEGRAM_BOT_TOKEN 或 TELEGRAM_CHAT_ID 未設定"
    return
  fi
  local json
  json=$(jq -n \
    --arg chat_id "$chat_id" \
    --arg text "😴 <b>imboring</b>

$FULL_MSG

💬 回覆「go」執行下一任務 | 「開始 TXXX」指定任務 | 「列表」查看待辦 | 「狀態」查看進度" \
    '{chat_id: $chat_id, text: $text, parse_mode: "HTML", disable_web_page_preview: true}')
  curl -s --connect-timeout 5 --max-time 10 -X POST "https://api.telegram.org/bot${bot_token}/sendMessage" \
    -H "Content-Type: application/json" \
    -d "$json" >/dev/null 2>&1 && \
    echo "📨 [imboring] Telegram 已發送" || \
    echo "⚠️ [imboring] Telegram 發送逾時或失敗"
}

case "$MODE" in
  speak)
    send_speak
    ;;
  telegram)
    send_telegram
    ;;
  both|*)
    send_speak
    send_telegram
    ;;
esac
