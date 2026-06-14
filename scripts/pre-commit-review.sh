#!/bin/bash
# pre-commit-review.sh
# Git pre-commit hook: sends staged diff to local FastAPI review service.
# If the review returns "rejected", the commit is aborted.

API_URL="${GIT_REVIEW_API_URL:-http://localhost:8001/git/review}"

# Get staged diff
DIFF=$(git diff --cached --diff-filter=ACMR)
if [ -z "$DIFF" ]; then
    exit 0
fi

# Call review API
RESPONSE=$(curl -s -X POST "$API_URL" \
    -H "Content-Type: application/json" \
    -d "$(jq -n --arg diff "$DIFF" '{diff: $diff, project_name: "mindnav"}')" 2>/dev/null)

if [ $? -ne 0 ]; then
    echo "⚠️  Git Review API 無法連接 ($API_URL)，跳過審查。"
    echo "   請確認 FastAPI 服務已啟動。"
    exit 0
fi

STATUS=$(echo "$RESPONSE" | jq -r '.status' 2>/dev/null)
REASON=$(echo "$RESPONSE" | jq -r '.reason' 2>/dev/null)

if [ "$STATUS" = "rejected" ]; then
    echo "❌ 代碼審查未通過，Commit 已中止。"
    echo "原因: $REASON"
    exit 1
elif [ "$STATUS" = "approved" ]; then
    echo "✅ 代碼審查通過。"
else
    echo "⚠️  無法解析審查結果，跳過。"
fi

exit 0
