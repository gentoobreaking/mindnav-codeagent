---
name: send-telegram-msg
description: Telegram 通知 — 在關鍵時機透過 Bot API 傳送即時訊息至指定聊天或回報頻道
version: 1.0.0
triggers:
  - task.complete
  - task.error
  - task.status_change
  - task.major_progress
  - task.report
platform: any
dependencies:
  - bash
  - curl
  - jq
  - TELEGRAM_BOT_TOKEN (環境變數)
  - TELEGRAM_CHAT_ID (環境變數，選填)
  - TELEGRAM_REPORT_CHANNEL_ID (環境變數，選填)
---

# Send Telegram Message — Telegram 通知系統

## 概述

在 AI agent 執行任務過程中的關鍵節點，透過 Telegram Bot API 發送即時訊息到指定聊天或回報頻道。支援**四種訊息等級**與**兩個目標**，讓使用者即使不在電腦前也能掌握進度。

---

## 架構

```
事件觸發 → settings.json hook → scripts/send_message.sh → curl → Telegram Bot API → 使用者手機
```

| 元件 | 路徑 | 職責 |
|---|---|---|
| Hook 註冊 | `settings.json` | 監聽 `Notification` 事件，轉發至腳本 |
| 執行腳本 | `scripts/send_message.sh` | 接收 JSON 輸入，解析目標與等級，呼叫 Telegram API |
| Telegram Bot API | `https://api.telegram.org/bot<token>/sendMessage` | 官方 API，傳送 HTML 格式訊息 |
| 環境變數 | `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` / `TELEGRAM_REPORT_CHANNEL_ID` | 認證與路由 |

---

## 前置條件

### 環境變數

| 變數 | 必填 | 用途 |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | ✅ | Bot 身份認證（透過 @BotFather 取得） |
| `TELEGRAM_CHAT_ID` | ❌ | 主要通知目標（預設） |
| `TELEGRAM_REPORT_CHANNEL_ID` | ❌ | 回報頻道目標 |

### 注意

- 若 `TELEGRAM_BOT_TOKEN` 未設定或為佔位值（`your_telegram_bot_token_here`），腳本會**自動跳過**，不中斷流程
- 若目標 ID 未設定或為佔位值，腳本同樣**安全跳過**

---

## 輸入格式

Hook 系統傳入的 JSON 格式：

```json
{
  "message": "通知內容",
  "title": "通知標題（選填，預設 MindNav Notification）",
  "level": "info | warning | error | success（選填，預設 info）",
  "destination": "chat | report（選填，預設 chat）"
}
```

---

## 訊息等級與圖示

| 等級 | 圖示 | 使用時機 |
|---|---|---|
| `info` | ℹ️ | 一般進度通知、狀態變更 |
| `warning` | ⚠️ | 需注意的狀況、重試、降級 |
| `error` | ❌ | 任務失敗、例外錯誤 |
| `success` | ✅ | 任務成功完成 |

---

## 目標路由

| `destination` 值 | 對應環境變數 | 用途 |
|---|---|---|
| `chat`（預設） | `TELEGRAM_CHAT_ID` | 直接發送給使用者 |
| `report` | `TELEGRAM_REPORT_CHANNEL_ID` | 發送至回報頻道（團隊共享） |

---

## 訊息格式

所有訊息使用 **HTML parse_mode**，包含：

- 圖示（依等級自動選擇）
- **粗體標題**
- 空行分隔的內文

範例輸出：

```
ℹ️ <b>任務開始</b>

正在處理登入功能的重構，預計需要 5 分鐘
```

---

## 觸發時機與範例

### a. 任務完成
```json
{
  "message": "登入功能重構已完成，測試通過 ✅",
  "title": "任務完成",
  "level": "success",
  "destination": "chat"
}
```

### b. 任務錯誤
```json
{
  "message": "資料庫連線逾時，已自動重試 3 次仍失敗",
  "title": "執行錯誤",
  "level": "error",
  "destination": "report"
}
```

### c. 狀態變更
```json
{
  "message": "正在進行程式碼審查...",
  "title": "狀態更新",
  "level": "info"
}
```

### d. 日報回報
```json
{
  "message": "今日完成: T072 Logs Viewer, T074 API Keys Manager\n進行中: T075 Analytics Dashboard",
  "title": "📅 日報",
  "level": "info",
  "destination": "report"
}
```

---

## 執行邏輯（偽碼）

```
INPUT ← parse stdin JSON
TOKEN ← $TELEGRAM_BOT_TOKEN

IF TOKEN 未設定 或 為佔位值 THEN
  跳過（不中斷流程）
END IF

TARGET ← 依 destination 選擇 chat_id 或 report_channel_id

IF TARGET 未設定 或 為佔位值 THEN
  跳過（不中斷流程）
END IF

ICON ← 依 level 選擇 ℹ️ ⚠️ ❌ ✅
TEXT ← "<b>{title}</b>\n\n{message}"
RESPONSE ← curl POST https://api.telegram.org/bot{TOKEN}/sendMessage

IF RESPONSE.ok == true THEN
  記錄成功
ELSE
  記錄錯誤但不拋出例外
END IF
```

---

## 條件行為

| 條件 | 行為 |
|---|---|
| Token 未設定 | 靜默跳過，不發送、不報錯 |
| 目標 ID 未設定 | 靜默跳過 |
| 訊息內容為空 | 跳過 |
| API 回傳錯誤 | 記錄錯誤訊息但**不中斷**主流程 |
| 網路連線失敗 | 同上，安全降級 |

---

## 整合方式

### 作為其他技能的依賴

若其他技能需要主動發送 Telegram 通知，可在其 `settings.json` 中註冊同一個 hook：

```json
{
  "hooks": {
    "Notification": [
      { "matcher": "", "hooks": [{ "type": "command", "command": "skills/send-telegram-msg/scripts/send_message.sh" }] }
    ]
  }
}
```

### 同時搭配語音通知

若同時啟用 `speak` 與 `send-telegram-msg`，可在同一 Hook 陣列中註冊多個腳本，事件觸發時會依序執行：

```json
{
  "hooks": {
    "Notification": [
      {
        "matcher": "",
        "hooks": [
          { "type": "command", "command": "skills/speak/scripts/notification.sh" },
          { "type": "command", "command": "skills/send-telegram-msg/scripts/send_message.sh" }
        ]
      }
    ]
  }
}
```

---

## 注意事項

1. **Token 安全**：腳本不會將 token 輸出到日誌或錯誤訊息中
2. **錯誤降級**：任何 API 失敗都不會影響主流程執行
3. **佔位值偵測**：自動忽略 `your_telegram_bot_token_here` 等預設佔位值
4. **不重複發送**：同一事件觸發多次 hook 時，腳本僅執行一次
5. **訊息長度**：Telegram API 單次訊息上限 4096 字元，超長訊息會被截斷
6. **僅文字訊息**：目前不支援圖片、檔案等附件
