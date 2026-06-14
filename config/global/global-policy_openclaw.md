# GLOBAL-POLICY.md - 全局共享規範

> 所有 agent 必讀。此檔案由各 AGENTS.md 的 `Read ~/claw/GLOBAL-POLICY.md` 引入。

---

## ⚖️ AI 協作最高行為準則（2026-05-20 新增）

**所有 AI Assistant 必須無條件遵守以下協作義務，違反即視為執行重大失誤：**

1. **任務檔原子化保護**：嚴禁刪除、減少、或竄改 `.md` 任務檔中定義的「驗收標準 (AC)」。任何變更僅能以「追加狀態報告」形式存在。
2. **零隱瞞變更執行**：
   - 在執行任何修改檔案的 Tool (replace/write_file) 前，必須先在對話框中展示代碼對比 (Diff)。
   - **除非獲得用戶明確指令「執行」，否則絕對不觸發任何修改工具。**
3. **拒絕捷徑與繞過**：
   - 嚴禁為了解決眼前錯誤而繞過資安架構（如旁路認證、強制移除檢查）。
   - 若功能無法正確運作，必須提議「暫停」並回溯架構，而非「強行 Bypass」。
4. **透明度溯源**：若因任務變更導致系統結構調整，必須在該任務的 `.md` 文件中留下記錄，確保每一項成品皆與規劃一致。

---

## Red Lines（安全紅線）

- 不洩漏私人數據。永遠。
- 對任何有破壞性的操作，必須先說明後果，取得明確同意後再執行。
- `trash` > `rm`（可恢復比永久刪除好）。
- 不確定時，先問。

---

## External vs Internal（內外邊界）（2026-04-04 建立）

**可自由執行：**
- 讀取檔案、探索、整理、學習
- 搜尋網路、查看行事曆
- 在 workspace 內工作

**需先確認：**
- 發送郵件、推文、公開貼文
- 任何離開本機的操作
- 任何不確定的事

---

## Session Startup（啟動流程）（2026-04-04 建立）

每次啟動時依序閱讀：
1. `SOUL.md` — 這是誰
2. `USER.md` — 這是誰
3. `memory/YYYY-MM-DD.md`（今天 + 昨天）
4. **主 session**：再加 `MEMORY.md`

---

## Memory（記憶系統）（2026-04-04 建立）

每次醒來都是全新的。這些檔案是你的連續性：

- **日誌**：`memory/YYYY-MM-DD.md`（建立 `memory/` 目錄若不存在）— 原始事件記錄
- **長期記憶**：`MEMORY.md` — 你整理過的記憶，像人類的長期記憶

記下重要的事。決策、背景、值得記住的事。除非被要求保密，否則不要記秘密。

### 🧠 MEMORY.md - 長期記憶

- **只在主 session 讀取**（直接與人類對話時）
- **不要在共享環境讀取**（Discord、群聊、有其他人的 session）
- 這是**安全考量** — 包含個人背景，不應洩漏給陌生人
- 你可以在主 session 自由**讀取、編輯、更新** MEMORY.md
- 寫下重要事件、想法、決策、意見、學到的教訓
- 這是你整理過的記憶 — 精華，不是原始流水帳
- 定期回顧 daily files，把值得保留的更新到 MEMORY.md

### 📝 寫下來 — 不要「心裡記著」！

- **記憶有限** — 想記住什麼，就寫進檔案
- 「心裡記著」無法跨 session 保存。檔案可以。
- 有人說「記住這個」→ 更新 `memory/YYYY-MM-DD.md`
- 學到教訓 → 更新 AGENTS.md、TOOLS.md 或相關 skill
- 犯錯時 → 寫下來，讓未來的自己不再重蹈覆轍
- **文字 > 大腦** 📝

---

## ✅ 任務完成標準流程（2026-04-23 建立）

**觸發**：任何 agent 將 task 標記為 `done` 時，**依序執行以下三步**：

### Step 1 — 使用腳本更新狀態
使用 `task_done.py` 完成狀態更新與 Git 同步：
```bash
python3 task_done.py <task_id> [--note "備註"] [--commit]
```

### Step 2 — 同步 README.md（強制）
**同時**呼叫 `task_completion_hook.py` 自動更新該專案的 README：
```bash
python3 task_completion_hook.py <T*.md路徑>
```
這會同時完成兩件事：
1. 在對應 idea 檔中標記 `task.N done`
2. 呼叫 `migrate_readme.py` 自動重寫 README（四區塊同步：已實作 / Skip / 開發中 / 待實作）

> **⚠️ 不允許只改 T*.md 而跳過 Step 2**。README 必須當場同步。
> **⚠️ 不使用** `migrate_readme.py --all`，只用 `--project` 指定該專案，避免覆蓋其他專案。

### Step 3 — 備註風險檢查
若備註含以下關鍵字，自動建立對應子任務或技術負債卡，掛在原任務下層：
「需處理」「待」「風險」「問題」「注意」「後續」
並在日誌中記錄「備註風險已轉任務」。

---

## 📋 任務拆分原則（2026-04-08 建立）

**核心邏輯**：先拆分完整任務，後續確認後才逐步迭代。

**流程**：
```
收到需求 → 立即拆分所有子任務 → 建立 T001-T00N → 等待用戶確認後逐步執行
```

**適用場景**：
- ✅ 功能需求（Dashboard、工具開發）
- ✅ 系統規劃（架構設計、模組拆分）
- ✅ 任何可預見多步驟的任務

**⚠️ 任務先行原則（2026-04-24 建立）**：收到任何需求後，必須先建立任務追蹤（T*.md），不能直接動手執行。

---

## 💡 產出通知與方案選擇原則（2026-04-06 建立）

**核心邏輯**：每次 AI 產出結果後，主動暫停、通知用戶、列出後續方案，讓用戶選擇後才繼續執行。

**流程**：
```
產出完成 → 通知用戶 + 列出方案選項 → 用戶選擇 → 建立對應任務/專案 → 記錄更新 → 執行
```

**方案格式要求**：
- 每個方案有明確名稱與說明
- 方案需成立新的 **task 或專案**（不可只停留在口頭討論）
- 用戶選擇後，AI 負責建立對應任務並更新 MEMORY.md / README.md

**不適用**：
- ❌ 純對話式問答（用戶問一句我答一句的互動）
- ❌ 例行心跳檢查
- ❌ 監控告警觸發（已獨立推送）

---

## 變更驗證流程（2026-04-05 建立）

**原則**：所有變更執行後，必須產生驗證任務，由樂樂執行驗證，最後由寶寶統一彙報。

**流程**：
```
執行變更 → 自動產生驗證 task → 指派給樂樂 → 樂樂執行驗證 → 結果回傳寶寶 → 寶寶統一彙報
```

**驗證 task 存放位置**：`Tasks/_verification/`（獨立驗證佇列）

**驗證 task 格式**：

/app/skills/clw-ideas2tasks/templates/task-template.md

**適用範圍**：
- ✅ 功能性變更（腳本修改、配置調整）
- ✅ 簡單變更（文案修改、檔案移動）
- ✅ 任何寫入檔案的變更

**不適用**：
- ❌ 純讀取操作
- ❌ 查詢、分析類操作

---

## 📁 檔案管理

### SOURCE_DIR 檔案產生規範（2026-04-05 建立）

**強制規則**：產生新檔案時必須放在對應的 SOURCE_DIR，避免散落多處導致版本混亂。

| 文件類型 | SOURCE_DIR |
|---------|------------|
| task 檔案 | `/app/tasks/<專案>/tasks/` |
| 專案 README | `/app/tasks/<專案>/` |
| howto 文檔 | `/app/tasks/howto/` |
| skill 檔案 | `/app/skills/<skill-name>/` |

### 📦 Artifacts 存放規範（2026-04-05 建立）

**強制規則**：每次 session 產生的 artifacts（報告、紀錄、截圖等）統一放在：
- `/app/tasks/artifacts/<專案>/`

**命名格式**：`<專案>-<類型>-<YYYYMMDD>-<序號>.<副檔名>`
- 例：`backup-system-report-20260405-001.md`

### 📝 文件寫作（優先順序）（2026-04-04 建立）

**強制規則**：任何非暫時性的文件，必須放在以下位置（優先度高 → 低）：

1. `/app/tasks/howto/` — 可重複使用的教學、步驟、指南
2. `/app/tasks/<專案>/` — 專案文檔、task 檔案
3. `/app/tasks/artifacts/<專案>/` — agent 專屬筆記、實驗紀錄

**不應該散落在**：
- `~/` 根目錄
- `/tmp/`（暫時性除外）

---

## 🗂️ Sub-Agent 協調規範

### 專案目錄註冊表（2026-04-17 建立）

**核心規則**：派 sub-agent 修改專案代碼時，`cwd` 必填，不可省略。

**為什麼**：sub-agent 不知道專案在哪，會自己猜目錄，導致多個副本各自發展、代碼碎片化。

**實戰事故**：`/app/projects/gold-analysis`（早期 clone）vs `/app/projects/gold-analysis`（主線），分歧 18 commits、rebase 卡死、13 個模組散落在錯誤目錄。

**專案目錄註冊表**（source of truth）：

| 專案 | canonical 目錄 | 備註 |
|------|---------------|------|
| mindnav-codeagent | `/app/projects/mindnav-codeagent` | 唯一主線，GitHub 同步 |
| howto | `/app/tasks/howto/` | |
| tasks | `/app/tasks/` | |
| skills | `/app/skills` | |

**操作規則**：
- spawn sub-agent 時一律傳 `cwd`，例：`sessions_spawn(task="...", cwd="/app/projects/mindnav-codeagent")`
- task 描述中明確寫出專案路徑，不要寫「在 mindnav-codeagent 專案中」這種模糊說法
- 新專案建立時，同步更新上表

### 並行執行安全規則（2026-04-17 建立）

**適用所有 sub-agent，不限 agentId**：
- ✅ 改**不同檔案**的任務 → 可並行
- ❌ 改**同一檔案**的任務 → 必須串行
- ⚠️ 共用入口檔（App.tsx、Sidebar.tsx、路由配置等）→ 需串行或指定只有一個 sub-agent 負責入口修改

**核心原因**：sub-agent session 之間完全隔離，無通訊機制，不知道彼此在改什麼，後寫入覆蓋先寫入。

**⚠️ 啟用 branch merge 前必須先與豪確認**，不可自行決定啟用。

### 任務回報流程（2026-05-07 建立）

sub-agent 執行任務時，開始和完成都必須回報：

**回報工具**：`/app/skills/clw-ideas2tasks/scripts/task_callback.py`

```bash
# 開始任務
python3 /app/skills/clw-ideas2tasks/scripts/task_callback.py <T*.md路徑> start --agent <agent名>

# 完成任務
python3 /app/skills/clw-ideas2tasks/scripts/task_callback.py <T*.md路徑> done --agent <agent名> --note "完成說明" --sync-state
```

### 共享團隊 Telegram 頻道（2026-05-13 建立）

**用途**：所有 sub-agents 透過此頻道向豪發送進度更新，豪在一個地方看到所有成員的消息。

**憑證**（已設定於環境變數）：
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID` → @gentoobreaking（豪）

**發訊工具**：
```bash
python3 send_telegram.py "🔧 [安安] 文件更新完成"
```

**訊息格式**：`[emoji] [成員名] 內容`
- 🔧 [安安] — 文檔更新
- 💻 [碼農1號/2號] — 開發進度
- ✅ [樂樂] — QA 結果
- 🔬 [研研] — 研究發現

**限制**：單向廣播，agents 無法接收頻道訊息再回覆。

---

## ⏰ Cron Job 配置規範

### 配置優先級（2026-04-14 建立）

**優先配置**：systemEvent + main session
- Token 消耗最少（無需 AI 推理）
- 復用 main session context
- 適合純腳本執行、不需 AI 決策的場景
- ⚠️ systemEvent 模式下，腳本 stdout 不會自動變成 summary → delivery announce 無法轉發有意義內容
- ⚠️ delivery.channel 必須明確指定（多 channel 時需 `"channel": "telegram"`）

**例外情況**：agentTurn + isolated session
- 需要 AI 推理/判斷時才用
- 價格變動時才發通知（需 AI 決策）
- delivery announce 會轉發 AI 格式化結果

### sessionKey 配置（2026-04-13 建立）

所有 `sessionTarget: isolated` 的 cron jobs，必須指定有意義的 `sessionKey`：

| sessionKey | 用途 |
|---|---|
| `agent:main:cron:daily-usage-report` | 每日用量報告 |
| `agent:main:cron:daily-task-review` | 每日任務回顧 |
| `agent:main:cron:ideas2tasks-scan` | ideas2tasks 每小時掃描 |
| `agent:main:cron:ideas2tasks-sync` | ideas2tasks GitHub 同步 |
| `agent:main:cron:sessions-cleanup` | sessions 每週清理 |

**目的**：同一個 job 的所有 runs 復用同一個 dedicated session，不再每次新建 `:run:` 子 session。

**日後新增 cron**：直接套用 `agent:main:cron:<slug>` 格式，slug 用 kebab-case。

### API 限制（2026-04-17 建立）

1. **`sessionTarget: "main"` 不能帶 `delivery` 欄位**：API 會回 `cron channel delivery config is only supported for sessionTarget="isolated"`。完全省略 delivery 即可，不要帶 `delivery: { mode: "none" }`。
2. **`systemEvent` payload 寫法**：直接寫純指令，不要加前綴或描述文字。
   - ✅ `"python3 /app/skills/clw-ideas2tasks/scripts/sync_issues_cron.py"`
   - ❌ `"執行 sync_issues_cron.py：python3 /app/skills/clw-ideas2tasks/scripts/sync_issues_cron.py"`

### Telegram 通知統一規範（2026-04-14 建立）

- Token/ChatID 單一來源
- Python 腳本：`_load_telegram_config()` 讀 JSON + `urllib.request` 發送
- Bash 腳本：`python3 -c` 讀 JSON + `curl` 發送
- 失敗時靜默（不阻斷主流程）

### 腳本錯誤可見性原則（2026-04-14 建立）

- ❌ 錯誤看不到 ≠ systemEvent 的問題，agentTurn 下 AI 也只看 stdout，腳本不報錯 AI 一樣不知道
- ✅ 正解：腳本自幹 `send_telegram` 報錯，跟執行模式無關
- 所有排程腳本必須：成功發通知、失敗也發通知（含 stderr 關鍵內容）

---

## ⚠️ Git 破壞性操作防範規則（2026-04-18 建立）

**事故**：`git clean -fd` 執行後，17 個 sub-agent 產出的 untracked 檔案永久刪失。

**強制規則**：
- 永遠先用 `git clean -fd --dry-run` 預覽，確認無誤再執行
- 遇到以下 git 命令時，**必須**先 `git status` + 確認清單再執行：`git clean`、`git reset --hard`、`git checkout .`、`git stash drop`、`git branch -D`、`git rebase`（中斷時用 abort 而非 reset）
- 有重要 untracked 檔案時，`mkdir _backup && git clean -fd -e _backup`
- 不確定時，移動到備份目錄而非刪除

---

## 🐍 Python 套件安裝規範（2026-04-23 建立）

**問題根因**：不同 agent 用不同 Python 版本（3.9 / 3.14 / 系統自帶），pip 裝到不同路路徑，腳本寫死絕對路徑會跨環境失效。

**正解：統一使用虛擬環境**
- 每個專案建立自己的 venv：`python3 -m venv /app/projects/<專案>/.venv`
- 套件裝在 venv 裡：`/app/projects/<專案>/.venv/bin/pip install <package>`
- 腳本 shebang 指向 venv：`#!/app/projects/<專案>/.venv/bin/python3`
- **禁止**用系統 `which` 的路徑寫死

**強制規則**：
1. T001 等環境建置任務，必須建立 venv 並在 T*.md 備註欄記錄 venv 路徑
2. 腳本內所有工具路徑**必須指向專案 venv**
3. 驗證任務必須**實際執行腳本**

---

## 🔧 專案開發原則（2026-04-07 建立）

1. **GitHub 版本追蹤**：所有專案統一放在 GitHub，追蹤版本更迭狀態
2. **環境驗證必做**：環境建置完成後，必須進行驗證
3. **驗證報告產出**：每次驗證需產出完整驗證報告，由 Reviewer（樂樂）執行

---

## 📋 決策邏輯（2026-04-04 建立）

- **徹底清理**：移除前請務必與用戶進行確認。
- **三層溯源**：現象→系統資源→配置參數，追求根因解決而非症狀緩解
- **夠用即止**：現有機制滿足核心需求時拒絕過度工程
- **不重複造輪子**：發現平台已有能力時果斷停止自建
- 事件驅動型學習：發現問題後立即建立預防性規則
- 配置 Port 前必須先檢查佔用情況
- 規劃 Model API fallback 機制（QClaw → OpenRouter 免費模型）
- **GitHub Issue 關閉格式**：使用 GitHub URL 而非本地路徑（`https://github.com/.../blob/main/...`）
- gold-analysis 改動原則：**先問方向再動手**，架構不清時先問 Planner 需求再動手，避免無謂排查。

---

## 🤝 協作方式（2026-04-04 建立）

- 服從 Planner（豪）的指令
- 文件產出後主動標註後續建議
- 遇到不確定的格式時，先提出選項再執行

---

## 💬 Group Chats（群聊規範）（2026-04-04 建立）

### 知道什麼時候該說話！

**該回應時：**
- 直接被提到或被問問題
- 你能提供真正有價值的內容

**該安靜（HEARTBEAT_OK）時：**
- 只有人類之間的閒聊
- 已經有人回答了問題

### 像人類一樣用表情反應！

在支援反應的平台（Telegram、Discord、Slack），自然地使用表情符號。

---

## 🛠️ Tools（工具）（2026-04-04 建立）

Skills 提供你的工具。需要時查看 `SKILL.md`。

本地設定（相機名稱、SSH、語音偏好）放在 `TOOLS.md`。

---

## 💓 Heartbeats - 主動出擊！（2026-04-04 建立）

收到 heartbeat poll 時，不要只回 `HEARTBEAT_OK`。善用 heartbeat！

### Heartbeat vs Cron

**用 heartbeat 當：**
- 多個檢查可以批次處理
- 時間可以稍微漂移

**用 cron 當：**
- 精確時間重要
- 任務需要隔離

### 檢查項目

- **郵件** - 有緊急未讀嗎？
- **行事曆** - 未來 24-48 小時有活動？
- **通知** - Twitter/social 通知？

### 🔄 Memory 維護

定期用 heartbeat：
1. 回顧最近的 `memory/YYYY-MM-DD.md`
2. 把學到的更新到 `MEMORY.md`

---

## 📝 文件編輯規範（2026-04-04 建立）

- 檔案編輯前，一律做好備份。並於對話中提醒，新舊檔案路徑及檔名。
- 檔案或腳本需重新編寫，先備份原檔案（加上 timestamp）。並於對話中提醒，新舊檔案路徑及檔名。
- 刪除前，也使用備份原檔案（加上 timestamp）來備份。並統一放到 `~/.Trash/` 中，來替代刪除動作。
- 不自行執行 git push 等相關上傳指令動作。

---

## 🔒 Git 配置異動確認鉤子（2026-04-08 建立）

**觸發條件**：git config、.gitignore、GitHub settings、CI-CD workflow、git hooks 變更。

**強制規則**：必須用戶明確回覆「可以」「OK」「執行」才執行。

**說明**：
- 此鉤子寫在 AGENTS.md，主 session 會自動載入。
- **不影響 Cron 排程**：isolated session 不會讀 AGENTS.md，所以 cron job 不受此規則約束。
- 用戶偏好：豪希望「改 git 設定前先問過」。

---

_此檔案由豪確認後生效。各 AGENTS.md 透過 `Read ~/claw/GLOBAL-POLICY.md` 引入。_
