#!/bin/bash
# Notification Hook
# 用途: 當需要通知使用者時執行語音通知（無日誌記錄）
# 讀取來自 stdin 的 JSON 輸入 (標準格式)
INPUT_JSON=$(cat)
# 解析 JSON 資料
MESSAGE=$(echo "$INPUT_JSON" | jq -r '.message // "Claude Code 通知"')
TITLE=$(echo "$INPUT_JSON" | jq -r '.title // "Claude Code"')
# 輸出通知訊息到終端機
echo "📢 [Notification Hook] $(date '+%H:%M:%S'): $TITLE - $MESSAGE"
# 隨機語音訊息陣列
msgs=(
    '廢物,別廢了,該工作了'
    '嘿,醒醒啊'
    '爸爸,這裡有程式需要你的確認'
    '主人,這樣真的可以嗎，我不敢自己決定啦'
    '拜託你！快點選！'
    '主人,只有你能決定這段程式的命運'
    '求你了,看看他'
    '帥哥,看這裡'
    '寶貝！我完成了'
)
# 條件語音播放 - 跳過等待輸入的通知
if [[ "$MESSAGE" == *"Claude is waiting for your input"* ]]; then
    echo "🔇 跳過語音播放 (等待使用者輸入)"
else
    # 播放隨機語音通知
    random_msg="${msgs[RANDOM % ${#msgs[@]}]}"
    echo "🔊 播放語音: $random_msg"
    say -r 180 "$random_msg" &
fi
# 成功完成
exit 0

