---
name: imboring
description: |
  當沒有活躍任務或專案在跑時，自動發送「好無聊」通知。
  支援三種模式：
  - speak：語音朗讀
  - telegram：Telegram 訊息
  - both：兩者並行（預設）
  設定模式：/imboring speak | telegram | both | off
triggers:
  - /imboring
  - 好無聊
  - 沒任務
  - 沒事做
commands:
  - name: /imboring
    description: 設定通知模式並檢查閒置狀態
    options:
      - name: mode
        description: speak / telegram / both
        type: string
        required: false
metadata:
  emoji: "😴"
  version: "1.0.0"
  last_update: "2026-05-19"
---

# imboring — 閒置通知技能

當所有專案任務都已完成，沒有任何進行中的工作時，自動發送「好無聊」通知。

---

## 模式設定

| 指令 | 模式 | 行為 |
|---|---|---|
| `/imboring speak` | `speak` | 僅語音朗讀（macOS `say`） |
| `/imboring telegram` | `telegram` | 僅發 Telegram 訊息 |
| `/imboring both` | `both` | 語音 + Telegram（預設） |
| `/imboring off` | `off` | 關閉閒置通知 |

模式會寫入 `~/.imboring_mode` 檔案永久保存。也可透過環境變數 `IMBORING_MODE` 覆蓋。

---

## 如何觸發

### 被動（UserPromptSubmit hook）
設定檔 `settings.json` 註冊了 UserPromptSubmit hook，每次對話開始時自動執行 `scripts/imboring.sh`：

1. 自動啟動 `interface/tg_bot.py`（若未在背景執行），讓回覆指令可運作
2. 掃描 `~/Tasks/*/tasks/*.md` 檢查是否有 `status: in-progress` 或 `status: pending`
3. 若完全閒置 → 發送通知
4. 若還有活躍任務 → 顯示「還有 X 個任務在跑」

### 手動（斜線指令）
直接輸入 `/imboring` 強制執行檢查，可指定模式。

---

## 環境變數（Telegram 模式需要）

```bash
export TELEGRAM_BOT_TOKEN="your_bot_token"
export TELEGRAM_CHAT_ID="your_chat_id"
```

---

## 通知內容

偵測到閒置時會隨機挑選一句：

- 「好無聊喔，都沒有任務可以跑...」
- 「主人，我快發霉了，給我點事做吧」
- 「Bored... no tasks to run」
- 「閒置中～有人要理我嗎？」
- 「所有任務都完成了，我待命中～」
