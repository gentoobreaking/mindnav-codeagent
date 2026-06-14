---
name: speak
description: 語音通知 — 在關鍵時機透過 macOS `say` 指令朗讀通知，支援三種模式切換
version: 1.0.0
triggers:
  - task.start
  - task.status_change
  - task.complete
  - task.focus_change
  - task.major_progress
platform: macos
dependencies:
  - bash
  - say (macOS built-in)
---

# Speak — 語音通知系統

## 概述

在 AI agent 執行任務過程中的關鍵節點，透過 macOS 內建 `say` 指令以語音朗讀通知，讓使用者無需持續盯著畫面即可掌握進度。支援**三種模式**動態切換，適應不同專注需求。

---

## 架構

```
事件觸發 → settings.json hook → scripts/notification.sh → macOS say 指令 → 語音輸出
```

| 元件 | 路徑 | 職責 |
|---|---|---|
| Hook 註冊 | `settings.json` | 監聽 `Notification` 事件，轉發至腳本 |
| 執行腳本 | `scripts/notification.sh` | 接收 JSON 輸入，決定是否播放及播放內容 |
| 語音引擎 | macOS `say` | 系統內建 TTS，參數 `-r 180` 設定語速 |

---

## 模式切換

使用者可透過對話指令切換模式：

> 「語音模式：精簡」
> 「語音模式：安靜」
> 「語音模式：預設」

### 三種模式行為對照

| 觸發時機 | 預設模式 | 精簡模式 | 安靜模式 |
|---|---|---|---|
| 任務開始 | ✅ 語音通知 | ❌ 無 | ❌ 無 |
| 狀態變更 | ✅ 語音通知 | ❌ 無 | ❌ 無 |
| 切換工作焦點 | ✅ 語音通知 | ❌ 無 | ❌ 無 |
| 重大進展 | ✅ 語音通知 | ❌ 無 | ❌ 無 |
| 任務完成 | ✅ 語音通知 | ✅ 僅結束通知 | ❌ 無 |

---

## 輸入格式

Hook 系統傳入的 JSON 格式：

```json
{
  "message": "通知訊息文字",
  "title": "通知標題（選填，預設 Agent 名稱）",
  "status": "current task status",
  "progress": "進度描述"
}
```

---

## 執行規則

### 語音內容規範

| 規則 | 說明 |
|---|---|
| 語速 | `-r 180`（每分鐘字數） |
| 長度上限 | 20 字內 |
| 語氣 | 專業自信，口語自然 |
| 句子結構 | 使用「我正在…」「已…」完整句子 |
| 避免 | 技術術語、程式碼、數字細節 |

### 稱謂選擇（隨機）

| 稱謂 | 使用情境 |
|---|---|
| 主人 | 正式／恭敬 |
| 帥哥 | 輕鬆／友好 |
| 爸爸 | 親暱／調皮 |

### 通知時機與範例

#### a. 任務開始 / 焦點切換
```
bash 指令: say -r 180 "我正在處理登入功能"
```

#### b. 重大進展
```
bash 指令: say -r 180 "主人，資料庫查詢已經最佳化了"
```

#### c. 任務完成
```
bash 指令: say -r 180 "帥哥，登入修好了，任務完成"
```

> **前綴規則**: 訊息前自動加上 `"{稱謂}，"`（限完成通知），狀態通知用「我正在…」開頭。

---

## 條件邏輯

`notification.sh` 內部判斷邏輯：

```
IF message 包含 "Claude is waiting for your input"
→ 跳過語音（避免打斷使用者思考）
ELSE
→ 從隨機訊息池選一句播放
END IF
```

---

## 整合方式

### 作為其他技能的依賴

若其他技能需要觸發語音通知，可在其 `settings.json` 中註冊同一個 hook：

```json
{
  "hooks": {
    "Notification": [
      { "matcher": "", "hooks": [{ "type": "command", "command": "skills/speak/scripts/notification.sh" }] }
    ]
  }
}
```

---

## 注意事項

1. **僅支援 macOS**：依賴內建 `say` 指令
2. **語音內容限制 20 字**：過長會影響使用體驗
3. **安靜模式下完全靜音**：即使手動觸發也不播放
4. **不在日誌中記錄語音內容**：notification.sh 本身不寫日誌檔

