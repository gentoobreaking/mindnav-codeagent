# MindNav CodeAgent 使用手冊

## 目錄

1. [什麼是 MindNav CodeAgent？](#什麼是-mindnav-codeagent)
2. [系統需求](#系統需求)
3. [安裝與環境建置](#安裝與環境建置)
4. [配置指南](#配置指南)
5. [啟動系統](#啟動系統)
6. [Telegram Bot 操作](#telegram-bot-操作)
7. [Git 代碼審查](#git-代碼審查)
8. [管理知識庫 (RAG)](#管理知識庫-rag)
9. [多代理協作工作流](#多代理協作工作流)
10. [模型管理與 Fallback](#模型管理與-fallback)
11. [系統維護](#系統維護)
12. [故障排除](#故障排除)

---

## 什麼是 MindNav CodeAgent？

MindNav CodeAgent 是一個**多代理 AI 編碼協作系統**，由 9 個專門的 AI 代理（Agent）組成，協同完成從需求分析到代碼交付的完整開發流程。

```
你 (用戶) → PO → PM → Architect → Coder → Security → QA → DevOps → Doc
             ↑                                                     │
             └───────────────── FINISHED ──────────────────────────┘
```

**一句話：** 你給一個需求，系統自動幫你拆任務、設計架構、寫程式、測安全、跑測試、部署、寫文件。

### 適用場景

- 個人開發者想要 AI 輔助全流程開發
- 團隊想建立自動化編碼協作流水線
- 需要在本地私有化部署的程式碼生成方案

---

## 系統需求

### 硬體最低需求

| 元件 | 需求 | 建議 |
|------|------|------|
| RAM | 8GB | 16GB+（若使用 7B 以上模型） |
| 硬碟 | 10GB | 50GB+（存放模型 + ChromaDB） |
| GPU | 選配（MPS/CUDA） | Apple Silicon 或 NVIDIA 6GB+ VRAM |
| 網路 | 選配（本地模式可離線） | 下載模型與依賴時需要 |

### 軟體需求

- **Python 3.10+**
- **Redis**（用於對話持久化，可選）
- **Ollama** 或 **llama-cpp-python**（執行本地模型）
- **Git**（用於代碼審查功能）

---

## 安裝與環境建置

### 步驟 1：克隆或進入專案

```bash
cd ~/Projects/mindnav-codeagent
```

### 步驟 2：安裝 Python 依賴

依使用場景選擇：

```bash
# 完整功能（Telegram Bot + Worker）
pip install -r requirements-bot.txt

# 只需 Git Review API（輕量）
pip install -r requirements-git-api.txt

# 只需前端儀表板（最輕量）
pip install -r requirements-frontend.txt
```

> 💡 建議使用虛擬環境：`python3 -m venv .venv && source .venv/bin/activate`

### 步驟 3：下載模型

**選項 A：使用 GGUF 模型（推薦，資源需求低）**

```bash
# 執行下載腳本
./scripts/download_model.sh

# 或手動下載 Qwen2.5-Coder-7B
# 放到 models/ 目錄
```

**選項 B：使用 Ollama**

```bash
ollama pull qwen2.5-coder:7b
```

> 預設使用雲端 API，本地 GGUF 模型 (`models/qwen2.5-coder-7b-instruct.Q4_K_M.gguf`) 可作為 fallback

### 步驟 4：確認 Redis 可用（可選）

```bash
# 啟動 Redis（macOS）
redis-server --daemonize yes --port 6379

# 確認連線
redis-cli ping  # 應回 PONG
```

> 若無 Redis，系統仍可運行但使用記憶體儲存，重啟後對話紀錄會遺失。

---

## 配置指南

### 配置模型與 API Keys

**核心原則：** `config/agents.yaml` 管理所有模型設定（provider URL、角色模型、fallback 鏈），`.env` 僅存放 API Keys（secrets）。

#### 步驟 1：複製 .env

```bash
cp .env.example .env
```

#### 步驟 2：填入 API Keys

```env
NVIDIA_API_KEY=nvapi-xxx       # 註冊 https://build.nvidia.com
HF_API_KEY=hf_xxx              # https://huggingface.co/settings/tokens
TAVILY_API_KEY=tvly-xxx        # 選用，用於聯網搜尋
```

#### 步驟 3：編輯 config/agents.yaml 設定模型

預設所有角色共用 `nvidia:mistralai/codestral-22b-instruct-v0.1`（免費 NVIDIA NIM API），無需修改即可使用雲端模式。

**內建 Provider：** URL 定義在 YAML `providers` 區段，API Key 從 `.env` 讀取：

| Prefix | URL (agents.yaml) | API Key (.env) |
|--------|-------------------|----------------|
| `nvidia:` | `providers.nvidia.api_url` | `NVIDIA_API_KEY` |
| `hf:` | `providers.hf.api_url` | `HF_API_KEY` |

**本地模型：** 將 `model:` 改為純名稱（無 `provider:` 前綴），系統會嘗試 `LOCAL_LLM_URL` 環境變數（預設 `http://localhost:8000/v1`）：

```yaml
# config/agents.yaml
agents:
  coder:
    model: qwen2.5-coder-7b    # 無 provider prefix → 取 LOCAL_LLM_URL
```

**自訂 Provider（如 OpenRouter）：** 在 `providers` 區段加入自訂端點：

```yaml
providers:
  openrouter:
    api_url: https://openrouter.ai/api/v1

agents:
  coder:
    model: openrouter:deepseek/deepseek-v4-pro-free
```

並在 `.env` 設定 `OPENROUTER_API_KEY=sk-xxx`。

#### 啟用多層 Fallback

fallback 鏈定義在 `config/agents.yaml`，無需環境變數：

```yaml
fallback:
  default:
    - nvidia:deepseek-ai/deepseek-coder-6.7b-instruct
    - nvidia:google/codegemma-1.1-7b
    - hf:microsoft/Phi-3-mini-4k-instruct
    - hf:Qwen/Qwen2.5-Coder-1.5B-Instruct
```

可為特定角色設定專屬 fallback（優先於 `fallback.default`）：

```yaml
agents:
  coder:
    model: qwen2.5-coder-7b
    fallback:
      - nvidia:mistralai/codestral-22b-instruct-v0.1
      - http://localhost:11434/v1|qwen2.5-coder:7b
```

#### Telegram 配置（如要使用 Bot）

```env
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklmNOPqrstUVwxyz
TELEGRAM_CHAT_ID=-1001234567890
TELEGRAM_REPORT_CHANNEL_ID=-1009876543210
```

> 如何取得這些值？
> - `TELEGRAM_BOT_TOKEN`：在 Telegram 搜尋 `@BotFather` → `/newbot` → 複製 token
> - `TELEGRAM_CHAT_ID`：把 Bot 加入群組 → 傳送任意訊息 → 瀏覽器開 `https://api.telegram.org/bot<你的TOKEN>/getUpdates` → 找 `chat.id`
> - `TELEGRAM_REPORT_CHANNEL_ID`：建立頻道 → 新增 Bot 為管理員 → 同上方法取得

### 驗證配置是否正確

```bash
python -c "
from engine.llm_factory import LLMFactory
llm = LLMFactory.get_llm(role='coder')
print('✅ LLM 工廠初始化成功')
print(f'   base_url: {llm.base_url}')
print(f'   model: {llm.model}')
"
```

---

## 啟動系統

### 方法 1：一鍵啟動（推薦）

```bash
./scripts/start_all.sh
```

這個腳本會依序啟動：
1. Redis（若未運行）
2. 推理伺服器（llama-cpp-python，若 GGUF 模型存在）
3. Git Review API（port 8001）
4. Telegram Bot
5. Coder Workers（2 個實例）

按 `Ctrl+C` 優雅停止所有服務。

### 方法 2：個別啟動

```bash
# 終端 1：啟動推理伺服器
python3 -m llama_cpp.server \
  --model models/qwen2.5-coder-7b-instruct.Q4_K_M.gguf \
  --n_gpu_layers -1 --host 0.0.0.0 --port 8000 --n_slots 4

# 終端 2：啟動 Telegram Bot
python3 interface/tg_bot.py

# 終端 3：啟動 Git Review API
python3 interface/git_review_api.py
```

### 方法 3：Docker 部署

```bash
# 一鍵啟動全部
docker-compose up -d

# 或使用建置腳本
./scripts/build.sh all          # 逐一建置
./scripts/build.sh git-api      # 只建置單一服務
./scripts/build.sh list         # 列出可用服務
./scripts/build.sh check        # 檢查哪些 image 已建置
```

> 第一次啟動需編譯映像。每個服務只安裝所需套件（`requirements-*.txt`），`git-api` 約 2 分鐘即可完成。完整全部約 5-10 分鐘。

---

## Telegram Bot 操作

### 指令一覽

| 指令 | 範例 | 說明 |
|------|------|------|
| `/start` | `/start` | 顯示幫助訊息 |
| `/set_project <路徑>` | `/set_project /Users/claw/Projects/myapp` | 設定專案並建立 RAG 索引 |
| `/sync_rag` | `/sync_rag` | 手動強制 RAG 同步 |
| `/forget` | `/forget` | 清除當前對話記憶 |
| `/memory_stats` | `/memory_stats` | 查看 Token 用量 |

### 完整使用流程

#### 第一次使用

```
你: /start
Bot: 你好！我是 智海編碼協作代理...
     指令列表：
     /set_project <路徑> - 切換目前專案路徑
     ...

你: /set_project /Users/claw/Projects/myapp
Bot: 正在掃描專案並建立索引...
Bot: ✅ 專案索引建立完成: /Users/claw/Projects/myapp (已啟用自動監控)
```

#### 開始開發任務

```
你: 幫我寫一個 Flask REST API，有三個端點：使用者註冊、登入、取得個人資料

Bot: 🤖 [PO]: 需求已結構化，以下為需求分析：
     1. 使用者註冊端點 - POST /api/register
     2. 使用者登入端點 - POST /api/login
     3. 取得個人資料端點 - GET /api/profile
     驗收標準：...
     
Bot: 🤖 [PM]: 已拆解為以下任務：
     1. 建立 Flask 專案結構
     2. 實作 User Model 與資料庫
     3. 實作註冊/登入/Profile 端點
     4. 撰寫測試
     ...

Bot: 🤖 [Architect]: 技術決策記錄 (ADR)：
     採用 Flask + SQLAlchemy + JWT
     資料庫使用 SQLite（開發階段）
     ...

Bot: 🤖 [Coder]: 已產生 app.py，內容如下：
     from flask import Flask
     ...

Bot: 🤖 [Security]: 代碼安全審查結果：
     ✅ 無 SQL Injection 風險
     ⚠️ JWT Secret 建議使用環境變數
     ...

Bot: 🤖 [QA]: 測試結果：
     ✅ 3/3 測試通過
     覆蓋率: 85%
     ...

Bot: 🤖 [PM]: 任務已完成 FINISHED
     [✅ 確認並報告]  [❌ 退回修改]
```

#### 審查工作成果

當 PM 輸出 `FINISHED` 時，會附帶兩個按鈕：

- **✅ 確認並報告**：變更被核准，結果發送至報告頻道
- **❌ 退回修改**：退回給 Coder 修正

### 多專案支援

你可以對不同專案目錄執行 `/set_project`，系統會自動隔離：
- 獨立的 ChromaDB Collection
- 獨立的檔案監聽器
- 獨立的對話 Thread

---

## Git 代碼審查

### 啟動審查 API

```bash
python3 interface/git_review_api.py
# FastAPI 啟動於 http://localhost:8001
```

### 安裝 pre-commit Hook

```bash
ln -s ../../scripts/pre-commit-review.sh .git/hooks/pre-commit
```

### 運作流程

```
1. git add .
2. git commit -m "feat: add login endpoint"
       │
       ▼
3. pre-commit hook 自動觸發
       │
       ▼
4. 擷取 staged diff → POST /git/review
       │
       ▼
5. LLM 審查代碼
       │
       ├── approved → commit 繼續
       └── rejected → commit 中止，顯示原因
```

### 手動測試審查 API

```bash
curl -X POST http://localhost:8001/git/review \
  -H "Content-Type: application/json" \
  -d '{
    "diff": "+def login():\n+    print('hello')",
    "project_name": "myapp"
  }'
```

### 故障處理

若審查 API 未啟動，pre-commit hook 會自動跳過並提示：

```
⚠️ Git Review API 無法連接 (http://localhost:8001/git/review)，跳過審查。
   請確認 FastAPI 服務已啟動。
```

---

## 管理知識庫 (RAG)

### 初始化

透過 Telegram `/set_project` 或直接在程式碼中初始化：

```python
from engine.knowledge_base.local_kb import LocalProjectKnowledgeBase

kb = LocalProjectKnowledgeBase(
    project_path="/path/to/project",
    persist_directory="./data/chroma_db"
)
kb.load_documents()
```

### 自動同步

檔案監聽器會自動偵測專案目錄下的變更：

- 支援檔案類型：`.py`, `.js`, `.ts`, `.md`
- 防彈跳間隔：600 秒（可透過 `agents.yaml` 的 `sync_interval_seconds` 調整）
- 透過 `.gitignore` 規則過濾（使用 `pathspec`）

### 手動同步

在 Telegram 中發送：

```
/sync_rag
```

### 搜尋知識庫

```python
# 混合檢索（Vector 0.7 + BM25 0.3）
results = kb.search("flask login 實作", k=3)

# 依類型過濾
code_results = kb.search_with_filter("login 實作", source_type="code")
```

### 版本與過期管理

- Collection 以日期命名：`project_repo_20260516`
- 超過 `retention_days`（預設 30 天）的 Collection 自動歸檔 + 淬鍊
- 歸檔目錄：`./data/chroma_db/archives/`

---

## 多代理協作工作流

### 手動觸發工作流（Python）

```python
import asyncio
from engine.graph import build_project_graph
from langchain_core.messages import HumanMessage

async def run():
    graph = build_project_graph()
    config = {"configurable": {"thread_id": "my_task_001"}}
    state = {
        "messages": [HumanMessage(content="幫我寫一個 CLI 工具")],
        "tasks": [],
        "current_code": "",
        "docs": "",
        "iteration_count": 0,
        "sender": "user",
    }
    async for event in graph.astream(state, config, stream_mode="updates"):
        for node_name, output in event.items():
            if "messages" in output:
                print(f"[{node_name}]: {output['messages'][-1].content}")

asyncio.run(run())
```

### 工作流路徑規則

| 當前節點 | 可前往 |
|---------|--------|
| PO | PM |
| PM | Architect, Coder, Doc, Researcher, QA, DevOps |
| Architect | Coder, Doc |
| Coder | PM, Security, QA |
| Security | QA, Coder |
| QA | PM, Coder |
| Doc | PM |
| Researcher | PM |
| DevOps | PM |

### 自訂工作流

編輯 `config/agents.yaml` 的 `supervisor_workflow.transitions`：

```yaml
supervisor_workflow:
  default_next: "PO"
  transitions:
    PM: ["Coder", "Doc", "QA"]  # 只允許 PM 指派給 Coder/Doc/QA
    Coder: ["PM"]                # Coder 只能回到 PM
    Doc: ["PM"]
    QA: ["PM", "Coder"]
```

---

## 模型管理與 Fallback

### 設定角色專屬模型

所有模型設定集中在 `config/agents.yaml`，依 `providers` 區段解析 URL、`.env` 提供 API Key：

```yaml
providers:
  nvidia:
    api_url: https://integrate.api.nvidia.com/v1
  hf:
    api_url: https://api-inference.huggingface.co/v1

agents:
  coder:
    model: nvidia:mistralai/codestral-22b-instruct-v0.1
```

### 設定多層 Fallback

fallback 鏈定義在 `config/agents.yaml` 的 `fallback` 區段，全域或角色專屬：

```yaml
# 全域預設（所有角色共用）
fallback:
  default:
    - nvidia:deepseek-ai/deepseek-coder-6.7b-instruct
    - nvidia:google/codegemma-1.1-7b
    - hf:microsoft/Phi-3-mini-4k-instruct

# 角色專屬（優先於全域）
agents:
  coder:
    model: qwen2.5-coder-7b
    fallback:
      - nvidia:mistralai/codestral-22b-instruct-v0.1
```

**fallback 格式：** `provider:model`，與主模型相同語法。無 provider prefix 時使用同主模型的 base URL。

### 測試 Fallback

```python
from engine.llm_factory import LLMFactory
import logging
logging.basicConfig(level=logging.INFO)

# 會依次嘗試 primary → fallback #1 → fallback #2
llm = LLMFactory.get_llm(role="coder")
```

若全部端點都失敗，會拋出：

```
RuntimeError: 所有推理端點均無法連接 (3 個候選全部失敗)
```

---

## 系統維護

### 檢查系統健康狀態

```bash
# 執行全系統驗證
python engine/tests/verify_all.py

# 執行整合測試
python engine/tests/integration_test.py

# 執行單元測試
python -m pytest tests/ engine/tests/ -v
```

### 清除對話記憶

```bash
# 透過 Telegram
/forget

# 或手動清除 Redis
redis-cli FLUSHDB
```

### 查看對話記憶用量

```bash
# 透過 Telegram
/memory_stats

# 輸出範例：當前 Token 數量: 1245 / 3500
```

### 管理 ChromaDB 儲存空間

```bash
# 查看 ChromaDB 佔用
du -sh data/chroma_db/

# 查看歸檔目錄
du -sh data/chroma_db/archives/

# 手動清理過期 Collection（會自動執行）
python -c "
from engine.knowledge_base.local_kb import LocalProjectKnowledgeBase
kb = LocalProjectKnowledgeBase(project_path='.')
kb._prune_old_collections()
"
```

### AC 驗收確認

自動檢查所有任務的 Acceptance Criteria 是否滿足：

```bash
# 檢查全部任務
python scripts/verify_ac.py

# 只檢查特定任務
python scripts/verify_ac.py --task T001

# 預覽模式（不修改檔案）
python scripts/verify_ac.py --dry-run
```

---

## 故障排除

### LLMFactory 無法初始化

```
錯誤：所有推理端點均無法連接 (3 個候選全部失敗)
```

**解決方法：**
- 確認推理伺服器是否已啟動：`curl http://localhost:8000/v1/models`
- 若用本地模型，設 `LOCAL_LLM_URL` 指向可用端點（如 Ollama: `http://localhost:11434/v1`）
- 若用雲端 API，確認 `config/agents.yaml` 的 `providers` URL 正確，以及 `.env` 的 API Key 有效

### Telegeram Bot 無回應

```
錯誤：TELEGRAM_BOT_TOKEN not set in .env. Bot cannot start.
```

**解決方法：**
- 確認 `.env` 中有正確的 `TELEGRAM_BOT_TOKEN`
- 確認 Bot 已加入你的群組/頻道
- 確認 `TELEGRAM_CHAT_ID` 正確（參考上方的取得方式）

### Pre-commit Hook 阻塞提交

```
❌ 代碼審查未通過，Commit 已中止。
原因：...
```

**解決方法：**
- 修正代碼中的問題後重新提交
- 緊急情況可略過 hook：`git commit --no-verify -m "message"`

### RAG 同步未生效

```
檔案變更頻率過高，略過自動同步:...
```

**解決方法：**
- 這是 Debounce 機制正常運作，等待 `sync_interval_seconds`（預設 600 秒）後自動觸發
- 或手動觸發 `/sync_rag`

### 記憶體不足

```
錯誤: 指令執行超時。（60 秒）
```

**解決方法：**
- 減少一次請求的任務複雜度
- 使用更小的模型（如 Qwen2.5-Coder-7B 替代 32B）
- 調整 `memory_policy.max_token_size`（`config/agents.yaml`）

### Docker 無法啟動

```bash
# 查看各服務日誌
docker-compose logs bot-service
docker-compose logs inference-server
docker-compose logs redis

# 重建特定服務
docker-compose build --no-cache git-api

# 或使用建置腳本
./scripts/build.sh git-api
docker-compose up -d git-api
```
