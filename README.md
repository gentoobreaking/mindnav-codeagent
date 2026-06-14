# 智海編碼協作代理系統 (MindNav CodeAgent)

基於 **LangGraph** 的多代理協作框架，支援本地模型（GGUF/Ollama）與遠端 API（OpenAI/OpenRouter），提供自動化編碼協作、RAG 知識庫、安全沙盒、Telegram 互動與 Git 審查等功能。

---

## 目錄

- [架構總覽](#架構總覽)
- [九大角色工作流](#九大角色工作流)
- [功能特色](#功能特色)
- [LLM 工廠與多層 Fallback](#llm-工廠與多層-fallback)
- [推薦模型組合](#推薦模型組合)
- [快速啟動](#快速啟動)
- [配置指南](#配置指南)
- [RAG 知識庫](#rag-知識庫)
- [安全沙盒](#安全沙盒)
- [介面](#介面)
- [技能系統](#技能系統)
- [測試與驗證](#測試與驗證)
- [CI/CD](#cicd)
- [Docker 部署](#docker-部署)
- [任務狀態](#任務狀態)

---

## 架構總覽

```
┌──────────────────────────────────────────────────────┐
│                    Supervisor                         │
│  (路由調度 ─ 1-route bypass + route_optimization 配置) │
└────────┬──────────┬──────────┬──────────┬────────────┘
         │          │          │          │
    ┌────┴───┐ ┌───┴────┐ ┌──┴────┐ ┌───┴────┐
    │  PO    │ │  PM    │ │Arch.  │ │ Coder  │
    │(需求)  │ │(拆解)  │ │(設計)  │ │(實作)  │
    └───┬────┘ └───┬────┘ └──┬────┘ └────┬────┘
        │          │         │           │
   ┌────┴───┐ ┌───┴────┐ ┌──┴────┐ ┌───┴────┐
   │Security│ │  QA    │ │ Doc   │ │Res.    │
   │(審計)  │ │(測試)  │ │(文件) │ │(調研)  │
   └───┬────┘ └───┬────┘ └───┬───┘ └───┬────┘
       │          │          │         │
       └──────────┴── DevOps ─┴─────────┘
                     (維運/監控)
```

### 核心元件

| 元件 | 說明 | 實作位置 |
|------|------|---------|
| **LangGraph StateGraph** | 多代理協作圖拓撲，狀態驅動節點流轉 | `engine/graph.py` |
| **Agent 節點** | 各角色節點獨立檔案，透過 factory function 建立 | `engine/nodes/*.py` |
| **Supervisor** | 路由代理，支援 1-route bypass（跳過 LLM 呼叫） | `engine/core/supervisor.py` |
| **LLMFactory** | 統一推理接口，角色模型設定、多層 fallback、API Key 遮罩 | `engine/llm_factory.py` |
| **ConfigLoader** | YAML 配置載入器（Singleton 模式） | `engine/config_loader.py` |
| **ContextManager** | 對話訊息壓縮與摘要（使用 LLMFactory，無硬編碼） | `engine/context_mgmt.py` |
| **MemoryManager** | Redis 持久化 Checkpointer，Thread 隔離 | `engine/core/memory_mgmt.py` |
| **SafeShell** | 安全沙盒，支援 git 子指令白名單過濾 | `engine/security.py` |
| **Mock Test Graph** | 整合測試用 mock graph（不需 Redis/真實模型） | `engine/tests/mock_graph.py` |

---

## 九大角色工作流

預設工作流路徑（定義於 `config/agents.yaml`）：

```
User → PO → PM → Architect → Coder → Security → QA → DevOps → Doc
         ↑                                                    │
         └──────────────── FINISHED ──────────────────────────┘
```

| 角色 | 代號 | 預設模型 | 職責 | 可路由至 |
|------|------|---------|------|---------|
| 產品負責人 | PO | `nvidia:codestral-22b` | 需求結構化、AC 定義、優先級裁決 | PM |
| 項目經理 | PM | `nvidia:codestral-22b` | 任務拆解、進度審核、代碼審查 | Architect, Coder, Doc, Researcher, QA, DevOps |
| 架構師 | Architect | `nvidia:codestral-22b` | 技術選型、系統設計、ADR 產出 | Coder, Doc |
| 開發工程師 | Coder | `nvidia:codestral-22b` | 代碼生成、自我修正 | PM, Security, QA |
| 安全審計 | Security | `nvidia:codestral-22b` | OWASP 漏洞掃描、敏感資訊檢查 | QA, Coder |
| 測試工程師 | QA | `nvidia:codestral-22b` | 單元測試、邊界測試、Bug 挖掘 | PM, Coder |
| 技術文件 | Doc | `nvidia:codestral-22b` | 文件撰寫、更新、維護 | PM |
| 數據調研 | Researcher | `nvidia:codestral-22b` | 聯網資訊蒐集、競品分析 | PM |
| DevOps | DevOps | `nvidia:codestral-22b` | 容器監控、CI/CD、資源調度 | PM |

### 路由優化

Supervisor 支援兩種 bypass 機制，可在 `config/agents.yaml` 中透過 `route_optimization` 開關：

```yaml
route_optimization:
  enable_skip_llm_for_single_route: true    # 只有 1 個選項時跳過 LLM
  default_to_non_pm_when_two_options: true   # 2 選項含 PM 時預設非 PM
```

- PO, Architect, Security, Doc, Researcher, DevOps 均為 1-route → 零 LLM 呼叫
- 每輪工作流 LLM 呼叫從 9 次降至約 4 次

### Agent 節點客製化

六大簡單封裝節點（PO、PM、QA、Security、Doc、DevOps）已實作專業化邏輯：

| 節點 | 客製化功能 | 輸出模型 |
|------|----------|----------|
| **PO** | 需求結構化、UserStory 生成 | `POOutput` |
| **PM** | 任務拆解、DAG 依賴、進度追蹤 | `TaskPlan` |
| **QA** | 測試計畫生成、覆蓋率評估 | `TestPlan` |
| **Security** | OWASP Top 10 掃描、CWE 分類 | `SecurityReport` |
| **Doc** | README/API/變更日誌生成 | `Documentation` |
| **DevOps** | 部署流程、負載檢查、回滾 | `DeploymentResult` |

#### 結構化輸出範例

```python
# PO 節點 - 用戶故事
class UserStory(BaseModel):
    title: str
    as_a: str
    i_want: str
    so_that: str
    ac_items: List[str]
    priority: Priority
    story_points: int

# Security 節點 - 漏洞報告
class Vulnerability(BaseModel):
    type: str
    severity: Severity  # CRITICAL/HIGH/MEDIUM/LOW
    location: str
    cwe_id: str
    recommendation: str
```

#### 實作位置

| 檔案 | 大小 | 說明 |
|------|------|------|
| `engine/nodes/agent_models.py` | 5642 bytes | 輸出模型定義 |
| `engine/nodes/po_node.py` | 4512 bytes | PO 節點客製化 |
| `engine/nodes/pm_node.py` | 6636 bytes | PM 節點增強 |
| `engine/nodes/qa_node.py` | 4810 bytes | QA 節點客製化 |
| `engine/nodes/security_node.py` | 9568 bytes | Security 節點客製化 |
| `engine/nodes/doc_node.py` | 5197 bytes | Doc 節點客製化 |
| `engine/nodes/devops_node.py` | 5347 bytes | DevOps 節點客製化 |

### 循環終止條件

工作流循環終止條件（`FINISHED` 標記）...

### 錯誤處理機制

系統內建統一錯誤處理框架，支援錯誤分類、自動重試、恢復策略、錯誤升級機制。

#### 三層錯誤處理

| 層級 | 職責 | 實作 |
|------|------|------|
| **錯誤分類** | 根據錯誤訊息判斷類型（LLM/工具/驗驗證/權限） | `ErrorHandler._classify_error()` |
| **恢復策略** | 決定重試、跳過、升級 | `ErrorHandler.handle_error()` |
| **升級機制** | 超過重試上限路由至 PM | `ErrorHandler._escalate()` |

#### 錯誤類別

| 類別 | 說明 | 可重試 |
|------|------|--------|
| **TRANSIENT** | 暫時性錯誤（timeout, rate limit） | ✅ |
| **PERMANENT** | 永久性錯誤（file not found, syntax error） | ❌ |
| **PERMISSION** | 權限錯誤（permission denied） | ❌ |
| **VALIDATION** | 驗證失敗（invalid input） | ⚠️ 有限重試 |

#### 重試策略

```yaml
# config/agents.yaml
error_handling:
  max_retries:
    llm_timeout: 3
    llm_rate_limit: 5
    tool_execution_error: 2
    validation_error: 1
  retry_delays:
    llm_timeout: [1, 2, 5]        # 秒
    llm_rate_limit: [5, 15, 30, 60, 120]  # 指數退避
```

#### 錯誤恢復路由

```
節點錯誤 → ErrorHandler → 恢復目標節點
                            ↓
                    (retry_count < max_retries)
                            ↓
                    超過重試上限 → PM（人工介入）
```

#### 整合範例

```python
# engine/nodes/coder_node.py
from engine.core.error_handling import ErrorHandler

async def coder_node_func(state):
    handler = ErrorHandler()
    try:
        # 正常執行邏輯...
        return {"messages": [response], "sender": "Coder"}
    except Exception as e:
        return await handler.handle_error(state, e, "Coder")
```

- PM 回覆包含 `FINISHED` 字串
- 迭代次數超過 10 次（`iteration_count`）

---

## 功能特色

### 已實作功能總覽

| # | 功能 | 說明 |
|---|------|------|
| T002 | RAG 知識庫 | ChromaDB + BM25 混合檢索 + Tree-Sitter AST 切分 |
| T003 | Router Agent | 結構化輸出路由，分類 code/spec/live_log/web_search |
| T004 | LangGraph 核心 | StateGraph 多代理協作拓撲，MemorySaver/RedisSaver |
| T005 | Web Search | Tavily API 聯網檢索 |
| T006 | Telegram 基礎 | Asyncio Polling、串流輸出、併發鎖 |
| T007 | Telegram 進階 | `/set_project`、Inline Keyboard、雙管道 |
| T008 | Context 管理 | 自動訊息裁剪 + LLM 摘要壓縮 |
| T009 | 安全沙盒 | SafeShell 白名單 + 破壞性指令攔截 + git 子指令過濾 |
| T010 | Git 審查 | FastAPI `/git/review` + pre-commit hook |
| T011 | 整合測試 | `engine/tests/integration_test.py` 端到端測試 |
| T013 | LLM Factory | 統一推理接口，角色模型配置，API Key 遮罩 |
| T014 | Skill System | 可擴展技能架構，雙路徑動態載入 |
| T016 | 分散式擴展 | RedisSaver + Coder Worker 任務隊列 |
| T017 | 安全工具 | shell_tool + web_scraper 整合至 Coder |
| T019 | RAG TTL | 版本化 Collection + 30 天歸檔淬鍊 |
| T021 | 驗證框架 | `verify_all.py` + YAML 驗證清單 + 報告輸出 |
| T022 | ClawHub 整合 | 外部技能 MD 元數據解析、自動註冊 |
| T023 | Git Audit | 原子化 commit/push + rollback 容錯 |
| T024 | CI/CD | GitHub Actions 工作流 + Docker Buildx |
| T028 | 腳本補全 | `scripts/start_all.sh` + `scripts/pre-commit-review.sh` |
| T029 | Bug 修復 | qa_node_func、Supervisor import、條件邊路徑 |
| T031 | Integration Test | 全流程/多 Thread/路由/Pruning 測試 |
| T032 | Supervisor 測試 | 所有節點路由限制驗證 |
| T033 | README 命名 | 修復檔名尾隨空格 |
| T034 | 驗證修復 | verify_all.py 模組級檢查，5/5 通過 |
| T036 | /sync_rag | Telegram 手動強制 RAG 同步指令 |
| T037 | AC 驗證 | `scripts/verify_ac.py` 自動勾選確認 |
| T038 | Architect | 架構師代理，ADR 產出 |
| T039 | Security | 安全審計代理，OWASP 檢查 |
| T040 | PO | 產品負責人代理，需求結構化 |
| T041 | 節點拆分 | Graph.py 拆分為 `engine/nodes/` 12 個獨立檔案 |
| T042 | 非同步統一 | 所有節點 async def + ainvoke() |
| T043 | 路由快取 | Supervisor 1-route bypass + route_optimization 配置 |
| T044 | 測試 Mock | `mock_graph.py` + MockLLM，不依賴 Redis/LLM |
| T045 | 實質驗證 | check_db_size/verify_connection 改為實質檢查 |
| T046 | Git 子指令過濾 | SafeShell 白名單支援 git 子指令過濾 |
| T047 | API Key 安全 | LLMFactory 輸出時遮罩 API Key |
| T048 | Config 優化 | 建圖時一次讀取 config，closure 傳遞 |
| T049 | ChromaDB 優化 | 延遲清理，獨立 CLI `python -m engine.knowledge_base.prune` |
| T050 | ContextManager | 改用 LLMFactory，移除 ChatOllama 硬編碼 |
| T051 | Import 路徑 | 修復 6 處 `src.*` → `engine.*` 路徑 |
| T052 | AC stub | verify_ac.py 以 4 個實質檢查函數取代 lambda: True |

---

## 進階功能（T099-T122）

### Agent Registry + Description Routing
在 `config/agents.yaml` 中，每個 Agent 可定義 `description` 與 `mode`，Supervisor 支援三層路由優先級：**@mention → description-driven → transitions fallback**。
```yaml
agents:
  coder:
    mode: primary
    description: "開發工程師 — 代碼生成、重構、自我修正"
```

### Permission Layer
`engine/permission.py` 提供 per-agent 工具級權限控制，支援 `allow/ask/deny` 三種模式 + glob pattern 匹配。預設 `allow` 確保向後相容。

### Child Session Spawning
`engine/child_session.py` 管理子 Agent 會話（最多遞迴 3 層），Supervisor 自動追蹤 child session 生命週期與結果合併。

### OpenCode Config Integration
支援讀取 `~/.config/opencode/opencode.json` 與 `.opencode/agents/*.md`，模型選擇優先級：`model_override` > `agents.yaml` > `opencode.json` > 預設值。

### 內建工具
| 工具 | 說明 | 位置 |
|------|------|------|
| File Tools | read/write/edit/apply_patch，含路徑穿越與致敏檔案封鎖 | `engine/tools/file_tool.py` |
| Search Tools | grep（regex）+ glob（pathspec .gitignore），支援 200 行 early-exit | `engine/tools/search_tool.py` |
| Todowrite | 任務建立/更新/列表，持久化 `.opencode/todowrite.json` | `engine/tools/todowrite_tool.py` |
| Question | 互動式詢問，支援 header/question/options/multiple | `engine/tools/question_tool.py` |
| Custom Tools + MCP | `ToolRegistry` singleton，動態註冊/反註冊，MCP HTTP 連線 | `engine/tools/registry.py` |
| LSP (experimental) | 6 個 async tool（go_to_definition/find_references/hover 等），env guard | `engine/tools/lsp_tool.py` |

### 安全強化
| 修復 | 說明 |
|------|------|
| shell=True → shell=False | `subprocess.run(cmd_parts, shell=False)` 消除 RCE 攻擊面 |
| Shell injection 防護 | 攔截 `;` `|` `$()` `` ` `` `&&` `||` `${}` 共 7 種 pattern |
| Path traversal 修復 | `os.path.normpath()` + `.startswith()` 取代字串比對 |
| Git commit 注入修復 | `shlex.quote(message)` |
| 依賴版本鎖定 | `requirements-core.txt` 繼承結構，18 個 locked deps |

### Async 化 (T119)
所有 I/O 工具改為 `async def`：
- `search_tool.py`: `grep_file` / `glob_file` → `asyncio.to_thread()` 包裹 IO
- `file_tool.py`: `read_file` / `write_file` / `edit_file` / `apply_patch` → async
- `github_tool.py`: PyGithub → `httpx.AsyncClient`
- `web_scraper.py`: requests → `httpx.AsyncClient`
- Chain 快取: `base.py` / `coder_node.py` / `researcher_node.py` 以 per-role key 快取 prompt + chain

### Type Hints + pyproject.toml (T120)
- `engine/helpers.py`: `get_message_content()` 統一處理 `hasattr/isinstance` 雙分支，取代 8 檔案 12 處重複
- pyproject.toml: 含 project metadata、optional dependency groups（bot/worker/frontend/dev/all）、pytest/ruff 設定
- 刪除死程式碼: `engine/base.py`, `engine/manager.py`, `README_v1.md`

---

## LLM 工廠與多層 Fallback

### LLMFactory

所有 Agent 透過 `engine/llm_factory.py` 的 `LLMFactory.get_llm(role, temperature)` 取得 LLM 實例，與具體推理後端解耦。

**設定層級 (高 → 低)：**

```
1. get_llm(model_override=...)     → 程式碼直接指定（ContextManager 使用）
2. config/agents.yaml → agents.<role>.model  → 角色專屬模型
3. config/agents.yaml → agents.<role>.fallback → 角色專屬 fallback 鏈
4. config/agents.yaml → fallback.default     → 全域 fallback 鏈
5. 無 provider prefix → LOCAL_LLM_URL env var → 硬編碼預設 http://localhost:8000/v1
```

**模型格式：** `provider:model`，由 `config/agents.yaml` 的 `providers` 區段解析 URL，API Key 則從環境變數 `{PREFIX}_API_KEY` 讀取：

| Prefix | URL 來源 (`agents.yaml`) | API Key 來源 (`.env`) |
|--------|--------------------------|----------------------|
| `nvidia:` | `providers.nvidia.api_url` | `NVIDIA_API_KEY` |
| `hf:` | `providers.hf.api_url` | `HF_API_KEY` |

無 provider prefix 時，使用 `agent_cfg.api_url` → `LOCAL_LLM_URL` env → `http://localhost:8000/v1`。

### API Key 安全

`get_llm()` 輸出 log 時透過 `mask_api_key()` 遮罩金鑰（保留前 4 碼 + 後 4 碼），擷取例外時同樣遮罩後再寫入：

```python
# engine/llm_factory.py
logger.info(f"[LLMFactory] 嘗試 primary: {url} model={model} api_key={masked_key}")
```

### 多層 Fallback 機制

當 primary 端點連線失敗（timeout / 連線拒絕 / 401），自動嘗試下一層。fallback 鏈定義於 `config/agents.yaml`：

```yaml
# 角色專屬 fallback（優先）
agents:
  coder:
    fallback:
      - nvidia:deepseek-ai/deepseek-coder-6.7b-instruct

# 全域預設（角色未設時生效）
fallback:
  default:
    - nvidia:deepseek-ai/deepseek-coder-6.7b-instruct
    - hf:microsoft/Phi-3-mini-4k-instruct
```

**fallback 條目格式：** `provider:model`，與主模型相同語法。

### 角色模型覆蓋

支援 `model_override` 與 `url_override` 參數跳過 YAML 解析（ContextManager 使用此機制）：

```python
llm = LLMFactory.get_llm(role="pm", temperature=0, model_override="gpt-4o", url_override="https://api.openai.com/v1")
```

---

## 推薦模型組合

### 雲端 API（以純能力排序）

| 角色 | #1 | #2 | #3 |
|------|----|----|----|
| PO | GPT-4o | Claude 3.5 Sonnet | DeepSeek-V3 |
| PM | GPT-4o | Claude 3.5 Sonnet | DeepSeek-V3 |
| Architect | GPT-4o | Claude 3.5 Sonnet | DeepSeek-V3 |
| Coder | GPT-4o | Claude 3.5 Sonnet | DeepSeek-Coder-V2 |
| Security | GPT-4o | Claude 3.5 Sonnet | DeepSeek-V3 |
| QA | GPT-4o | Claude 3.5 Sonnet | DeepSeek-V3 |
| Doc | Claude 3.5 Sonnet | GPT-4o | DeepSeek-V3 |
| Researcher | GPT-4o | Claude 3.5 Sonnet | DeepSeek-V3 |
| DevOps | GPT-4o | Claude 3.5 Sonnet | DeepSeek-V3 |

### 地端 GGUF / Ollama（以純能力排序）

| 角色 | #1 | #2 | #3 |
|------|----|----|----|
| PO | Mistral-Large-123B | Qwen2.5-72B | DeepSeek-Coder-V2-Lite |
| PM | Mistral-Large-123B | Qwen2.5-72B | DeepSeek-Coder-V2-Lite |
| Architect | Mistral-Large-123B | Qwen2.5-72B | DeepSeek-Coder-V2-Lite |
| Coder | DeepSeek-Coder-V2-Lite | Qwen2.5-Coder-32B | Qwen2.5-Coder-14B |
| Security | Mistral-Large-123B | Qwen2.5-72B | DeepSeek-Coder-V2-Lite |
| QA | Mistral-Large-123B | DeepSeek-Coder-V2-Lite | Qwen2.5-Coder-32B |
| Doc | Mistral-Large-123B | Qwen2.5-72B | Qwen2.5-32B |
| Researcher | Mistral-Large-123B | Qwen2.5-72B | DeepSeek-Coder-V2-Lite |
| DevOps | DeepSeek-Coder-V2-Lite | Qwen2.5-Coder-32B | Qwen2.5-Coder-14B |

> 預設使用 NVIDIA NIM 雲端 API (`nvidia:mistralai/codestral-22b-instruct-v0.1`)
> 如需本地模型，將 `config/agents.yaml` 的 `model:` 改為 `qwen2.5-coder-7b` 即可

### 免費 API（OpenRouter / 直接 API，以純能力排序）

| 角色 | #1 | #2 | #3 |
|------|----|----|----|
| PO | `deepseek/deepseek-v4-pro-free` | `gemini-3-flash-preview` | `deepseek/deepseek-v4-flash-free` |
| PM | `deepseek/deepseek-v4-pro-free` | `gemini-3-flash-preview` | `deepseek/deepseek-v4-flash-free` |
| Architect | `deepseek/deepseek-v4-pro-free` | `gemini-3-flash-preview` | `deepseek/deepseek-v4-flash-free` |
| Coder | `deepseek/deepseek-v4-pro-free` | `deepseek/deepseek-v4-flash-free` | `gemini-3-flash-preview` |
| Security | `deepseek/deepseek-v4-pro-free` | `gemini-3-flash-preview` | `deepseek/deepseek-v4-flash-free` |
| QA | `deepseek/deepseek-v4-pro-free` | `gemini-3-flash-preview` | `deepseek/deepseek-v4-flash-free` |
| Doc | `gemini-3-flash-preview` | `z-ai/glm-4.7-flash-free` | `deepseek/deepseek-v4-flash-free` |
| Researcher | `deepseek/deepseek-v4-pro-free` | `gemini-3-flash-preview` | `deepseek/deepseek-v4-flash-free` |
| DevOps | `deepseek/deepseek-v4-pro-free` | `deepseek/deepseek-v4-flash-free` | `gemini-3-flash-preview` |

> 自訂 provider（如 OpenRouter）時，在 `config/agents.yaml` 的 `providers` 區段加入對應 URL，並在 `.env` 設 API Key。

---

## 快速啟動

### 1. 安裝依賴

```bash
# 開發/全部安裝
pip install -r requirements-bot.txt

# 或依角色安裝（較小）
pip install -r requirements-git-api.txt   # Git Review API
pip install -r requirements-frontend.txt  # 前端儀表板
```

### 2. 下載模型

```bash
# 本地 GGUF（若使用 llama-cpp-python）
./scripts/download_model.sh

# 或透過 Ollama
ollama pull qwen2.5-coder:7b
```

### 3. 配置環境變數與模型

```bash
cp .env.example .env
# 編輯 .env 填入 API Key（如 NVIDIA_API_KEY）
# 模型設定在 config/agents.yaml（providers + model + fallback）
```

### 4. 啟動服務

```bash
# 一鍵啟動（推薦）
./scripts/start_all.sh

# 或個別啟動
python3 interface/tg_bot.py              # Telegram Bot
python3 interface/git_review_api.py       # Git Review API (port 8001)
python3 -m llama_cpp.server --model models/qwen2.5-coder-7b-instruct.Q4_K_M.gguf --port 8000  # 推理伺服器
```

### 5. 安裝 Git Hook（可選）

```bash
ln -s ../../scripts/pre-commit-review.sh .git/hooks/pre-commit
```

---

## 配置指南

### `.env` 變數參考

`.env` 僅存放 secrets（API Key），其餘模型配置在 `config/agents.yaml`：

| 變數 | 用途 | 範例 |
|------|------|------|
| `NVIDIA_API_KEY` | NVIDIA NIM API Key（被 `nvidia:` 引用） | `nvapi-xxx` |
| `HF_API_KEY` | HuggingFace Inference API Key（被 `hf:` 引用） | `hf_xxx` |
| `TAVILY_API_KEY` | Tavily 搜尋 API Key | `tvly-xxx` |
| `TELEGRAM_BOT_TOKEN` | Telegram Bot Token | `123:ABC` |
| `TELEGRAM_CHAT_ID` | 允許的聊天 ID | `-100123456` |
| `TELEGRAM_REPORT_CHANNEL_ID` | 審核報告頻道 ID | `-100789012` |

### `config/agents.yaml` 結構

```yaml
providers:
  nvidia:
    api_url: https://integrate.api.nvidia.com/v1
  hf:
    api_url: https://api-inference.huggingface.co/v1

fallback:
  default:
    - nvidia:deepseek-ai/deepseek-coder-6.7b-instruct
    - hf:microsoft/Phi-3-mini-4k-instruct

agents:
  <role>:
    role: <name>
    model: nvidia:<model_name>
    fallback:                       # 選填，角色專屬優先於 fallback.default
      - nvidia:<fallback_model>
    system_prompt: >
      <prompt text>
    authorized_skills:
      - <skill_name>

route_optimization:
  enable_skip_llm_for_single_route: true
  default_to_non_pm_when_two_options: true

supervisor_workflow:
  default_next: "PO"
  transitions:
    <sender>: [<allowed_next_nodes>]

rag_config: ...
git_audit_policy: ...
memory_policy: ...
```

---

## RAG 知識庫

### 技術堆疊

- **向量資料庫**: ChromaDB
- **嵌入模型**: `BAAI/bge-large-zh-v1.5`
- **檢索策略**: Ensemble Retriever（Vector 0.7 + BM25 0.3）
- **代碼切分**: Tree-Sitter AST（支援 Python/JS/TS）
- **過濾**: `.gitignore` 規則（`pathspec`）

### 自動同步

基於 `watchdog` 的檔案監聽，具備防彈跳機制（預設 600 秒）：

```python
# engine/tools/rag_sync.py
class RAGSyncHandler(FileSystemEventHandler):
    def on_modified(self, event):
        if time.time() - self.last_sync < self.interval:
            return  # Debounce
        self.kb.ingest_code(event.src_path, content)
```

可透過 Telegram `/sync_rag` 手動強制觸發。

### TTL 與版本化

- Collection 命名格式：`project_repo_YYYYMMDD`
- 保留期限：30 天（`retention_days`）
- 過期策略：先歸檔至 `data/archives/`、觸發知識淬鍊、再刪除
- 自版本 T049 起，初始化時不自動清理（`prune_on_init=False`），需手動執行：

```bash
python -m engine.knowledge_base.prune [persist_directory]
```

---

## 安全沙盒

`engine/security.py` 的 `SafeShell` 類別提供沙盒化指令執行：

| 機制 | 說明 |
|------|------|
| 白名單 | 支援 git 子指令過濾，`Dict[str, List[str]]` 格式 |
| 路徑限制 | 禁止絕對路徑、禁止 `..` 跳脫 |
| 破壞性指令 | 攔截 `rm`, `mkfs`, `dd`, `chmod`, `chown`, `sudo`, `> /`, `mv /` |
| 超時 | 60 秒自動終止 |

白名單範例：`git status`、`git diff`、`git log`、`git add` 允許；`git push`、`git reset`、`git commit` 禁止。

```python
shell = SafeShell(allowed_dir="/path/to/project")
result = shell.run("rm -rf /")          # → "安全警告: 禁止執行破壞性指令: rm"
result = shell.run("git push")           # → "安全警告: git 子指令 'push' 不被允許"
```

---

## 介面

### Telegram Bot (`interface/tg_bot.py`)

| 指令 | 功能 |
|------|------|
| `/start` | 顯示幫助訊息 |
| `/set_project <path>` | 初始化專案 RAG 索引 |
| `/sync_rag` | 手動強制 RAG 同步 |
| `/forget` | 清除當前對話記憶 |
| `/memory_stats` | 查看記憶體 Token 用量 |

特點：
- LangGraph `astream` 串流輸出即時推送到群組
- PM 節點 `FINISHED` 時顯示 Inline Keyboard（確認/退回）
- 支援群組討論 + 頻道報告的雙管道模式
- 超長訊息自動截斷（4096 字符限制）

### Git Review API (`interface/git_review_api.py`)

```
POST /git/review
Body: { "diff": "<git diff content>", "project_name": "..." }
Response: { "status": "approved" | "rejected", "reason": "..." }
```

pre-commit hook 自動在 `git commit` 前調用此 API，若審查拒絕則中止提交。

### 任務儀表板 (`frontend_api/`)

輕量 Web 前端，用於檢視所有任務進度：

![專案總覽](docs/images/dashboard-overview.png)
![專案明細](docs/images/dashboard-project.png)
![待辦任務](docs/images/dashboard-tasks.png)

| 功能 | 說明 |
|------|------|
| 基本認證 | 密碼登入（`FRONTEND_PASSWORD` 環境變數） |
| 任務表格 | 排序、篩選（狀態/優先級）、全文搜尋 |
| 摘要卡片 | 全部/已完成/進行中/待實作/已跳過 |
| AC 進度條 | 每個任務的 Acceptance Criteria 完成率 |
| 燃盡圖 | Chart.js 繪製，實際剩餘 vs 理想線 |

```bash
# 啟動（預設 http://localhost:18080）

python3 -m uvicorn frontend_api.app:app --host 0.0.0.0 --port 18080

# 或使用腳本
./scripts/start_frontend.sh
```

API 端點：
- `POST /api/login` — 取得 Token
- `GET /api/tasks` — 任務列表 + 摘要
- `GET /api/burndown` — 燃盡圖數據

---

## 技能系統

### 架構

```
engine/skills/
  base.py           # BaseSkill 抽象類別
  manager.py        # SkillManager 動態載入器
  clawhub_adapter.py # ClawHub 外部技能轉接器
clawhub/            # 外部技能目錄（熱插拔）
  <skill_name>/
    skill.md        # YAML Header + 腳本路徑
    script.py
```

### 載入路徑

1. `engine.skills.*` — 內置技能
2. `clawhub/<name>/` — 外部 ClawHub 技能（自動掃描 `skill.md` 元數據）

### 內置技能

- `directory_standardization` — 標準化專案目錄結構
- `ideas2tasks` — Legacy 想法轉任務 pipeline

---

## 測試與驗證

### 測試腳本

| 腳本 | 位置 | 說明 |
|------|------|------|
| Integration Test | `engine/tests/integration_test.py` | 全流程/多 Thread/路由/Pruning |
| Mock Graph | `engine/tests/mock_graph.py` | Mock LLM + MemorySaver 測試圖 |
| Supervisor Routing | `tests/test_supervisor_routing.py` | 節點可達性與轉換限制 |
| Memory | `tests/test_memory.py` | Redis Checkpointer 操作 |
| ClawHub | `engine/tests/test_clawhub.py` | 外部技能載入 |
| Skill Manager | `engine/tests/test_skill_manager.py` | 技能動態載入 |

### 驗證框架 (`engine/tests/verify_all.py`)

基於 `config/verification_list.yaml` 執行系統級驗證：

```bash
python engine/tests/verify_all.py
```

支援指令檢查與 Python 模組級檢查（`verify_connection()` 實際發送測試請求、`verify_factory()` 確認角色模型、`verify_safety()`、`check_db_size()` 使用 in-memory ChromaDB、`verify_context_manager()`、`verify_router()`、`git status`）。

### AC 驗證 (`scripts/verify_ac.py`)

自動讀取 `T*.md` 的 Acceptance Criteria 並執行對應功能檢查（已移除所有 `lambda: True` stub，使用實質檢查函數）：

```bash
python scripts/verify_ac.py              # 全部任務
python scripts/verify_ac.py --task T001  # 單一任務
python scripts/verify_ac.py --dry-run    # 預覽模式
```

### CI 執行

整合測試使用 `engine/tests/mock_graph.py` 的 MockLLM + `MemorySaver`，CI 環境不需 Redis 或真實 LLM：

```python
from engine.tests.mock_graph import build_test_graph
graph = build_test_graph()
```

---

## CI/CD

GitHub Actions 工作流位於 `.github/workflows/ci.yml`（手動觸發）：

```
workflow_dispatch:
  inputs:
    bump_type: patch | minor | major

jobs:
  test:
    - pip install -r requirements.txt
    - pytest tests/ engine/tests/ -v --timeout=60
  build-and-tag:
    - Docker Buildx cross-platform build
    - Auto SemVer tag + push
    - Push: false (手動控制)
```

---

## Docker 部署

### 一鍵啟動全部

```bash
docker-compose up -d
```

### 建置

```bash
./scripts/build.sh all            # 逐一建置全部服務
./scripts/build.sh git-api        # 只建置單一服務
./scripts/build.sh list           # 列出可用服務
./scripts/build.sh check          # 檢查哪些 image 已建置
./scripts/build.sh --push all     # 建置並推送
```

每個服務只安裝所需的 Python 套件（透過 `requirements-*.txt`），大幅減少映像體積。

| 服務 | 映像 | 連接埠 | 依賴檔案 | 大小約 |
|------|------|--------|---------|--------|
| `inference-server` | `llama-cpp-python` | 8000 | - | 406 MB |
| `redis` | `redis:alpine` | 6379 | - | 34.9MB |
| `bot-service` | `mindnav/codeagent` | - | `requirements-bot.txt` | 169MB |
| `coder-worker` | `mindnav/codeagent` (x2) | - | `requirements-worker.txt` | 169MB |
| `git-api` | `mindnav/codeagent` | 8001 | `requirements-git-api.txt` | 60.3MB |
| `frontend_api` | `mindnav/codeagent` | 18080 | `requirements-frontend.txt` | 48.9MB |
| `legacy-ideas2tasks` | `mindnav/codeagent` | - | `requirements-bot.txt` | 169MB |

---

## 任務狀態

全部 52 個任務已完成。

| Task | 標題 | 狀態 |
|------|------|------|
| T001 | 環境建置與本地模型部署 (llama-cpp-python + GGUF 推理伺服器) | ✅ done |
| T002 | 本地 RAG 知識庫實作 | ✅ done |
| T003 | 路由代理開發 | ✅ done |
| T004 | LangGraph 多代理核心拓撲 | ✅ done |
| T005 | 聯網檢索工具整合 | ✅ done |
| T006 | Telegram 互動基礎建設 | ✅ done |
| T007 | Telegram 進階功能 | ✅ done |
| T008 | 對話上下文管理 | ✅ done |
| T009 | 安全沙盒與指令限制 | ✅ done |
| T010 | Git Hook 代碼自動審查整合 | ✅ done |
| T011 | 系統整合測試與壓力測試 | ✅ done |
| T012 | 部署手冊與多進程管理 | ✅ done |
| T013 | 統一推理接口與 LLM 資源池化 | ✅ done |
| T014 | 擴展性技能系統架構 | ✅ done |
| T015 | 模組化配置系統與主管代理設計 | ✅ done |
| T016 | 分散式持久化與任務隊列擴展 | ✅ done |
| T017 | 安全沙盒工具整合 | ✅ done |
| T018 | RAG 自動增量同步監聽器 | ✅ done |
| T019 | RAG 過期與版本化管理 | ✅ done |
| T020 | 記憶清理與對話重置工具 | ✅ done |
| T021 | 全系統功能驗證框架 | ✅ done |
| T022 | ClawHub 擴展性技能整合 | ✅ done |
| T023 | Git 自動審計與原子提交流水線 | ✅ done |
| T024 | GitHub CI/CD 工作流自動化 | ✅ done |
| T025 | 數據調研代理 (Research Agent) | ✅ done |
| T026 | 測試與質量保證代理 (QA Agent) | ✅ done |
| T027 | DevOps 自動化代理 | ✅ done |
| T028 | 缺失 Shell Script 與 CI/CD 補全 | ✅ done |
| T029 | Graph.py 與 Import 路徑缺陷修復 | ✅ done |
| T030 | 驗證環境建置與記憶管理 AC 完成 | ✅ done |
| T031 | 補全整合測試腳本 | ✅ done |
| T032 | Supervisor 路由與圖拓撲驗證測試 | ✅ done |
| T033 | 修復 README.md 檔名尾隨空格 | ✅ done |
| T034 | 修復驗證框架測試 | ✅ done |
| T035 | 環境變數配置與本地 LLM 端點驗證 | ✅ done |
| T036 | 實作手動強制同步指令 /sync_rag | ✅ done |
| T037 | 各 AC 未勾項目的驗收確認腳本 | ✅ done |
| T038 | 架構師代理 (Architect Agent) | ✅ done |
| T039 | 安全審計代理 (Security Agent) | ✅ done |
| T040 | 產品負責人代理 (Product Owner Agent) | ✅ done |
| T041 | Graph.py 節點拆分重構 | ✅ done |
| T042 | 統一所有節點為 Async 模式 | ✅ done |
| T043 | Supervisor 路由快取機制 | ✅ done |
| T044 | Integration Test Mock 補全 | ✅ done |
| T045 | verify_all.py 實質檢查補全 | ✅ done |
| T046 | SafeShell git 子指令過濾 | ✅ done |
| T047 | API Key 安全處理 | ✅ done |
| T048 | Config 重複讀取優化 | ✅ done |
| T049 | ChromaDB 初始化掃描優化 | ✅ done |
| T050 | ContextManager 改用 LLMFactory | ✅ done |
| T051 | 全面清查 Import 路徑 | ✅ done |
| T052 | verify_ac.py stub 檢查補全 | ✅ done |
| T054 | 跨會話記憶檢索 | ✅ done |
| T055 | 自動技能提煉 | ✅ done |
| T056 | 技能匹配與調度 | ✅ done |
| T057 | 動態 System Prompt 分層組裝 | ✅ done |
| T058 | 技能安全門禁與版本管理 | ✅ done |
| T059 | 技能自動優化迴路 | ✅ done |
| T060 | 任務結果訊號傳遞 | ✅ done |
| T061 | 跨 Agent 技能共用機制 | ✅ done |
| T062 | 技能退化偵測 | ✅ done |
| T063 | 人工 Feedback 迴路 | ✅ done |
| T064 | Nudge / Heartbeat 記憶維護 | ✅ done |
| T099 | AC Verifier | ✅ done |
| T100 | TechSpec + ADR 產出 | ✅ done |
| T101 | Easy-First Sort 任務排序 | ✅ done |
| T102 | Token Budget 管理 | ✅ done |
| T103 | Dynamic Iteration | ✅ done |
| T104 | Agent Registry + Description Routing | ✅ done |
| T105 | Permission Layer | ✅ done |
| T106 | Child Session Spawning | ✅ done |
| T107 | Mode Switching + @mention | ✅ done |
| T108 | OpenCode Config 整合 | ✅ done |
| T109 | File Tools (read/write/edit/patch) | ✅ done |
| T110 | Search Tools (grep/glob) | ✅ done |
| T111 | Todowrite 工具 | ✅ done |
| T112 | Question 工具 | ✅ done |
| T113 | Custom Tools + MCP | ✅ done |
| T114 | LSP 工具 (experimental) | ✅ done |
| T115 | 修復 shell=True RCE | ✅ done |
| T116 | 修復 NameError + DAG | ✅ done |
| T117 | 鎖定相依版本 | ✅ done |
| T118 | 安全測試 | ✅ done |
| T119 | 工具 async 化 + chain 快取 | ✅ done |
| T120 | Type hints + pyproject.toml | ✅ done |
| T121 | 修復既有測試 | ✅ done |
| T122 | 產品官網 (gh-pages) | ✅ done |

**✅ done: 69 / 69**

---

## 進階學習與治理功能 (Learning & Governance)

本系統整合了完整的學習閉環（Learning Loop），讓 Agent 能隨時間自我進化、治理與優化：

| 功能 | 說明 |
|------|------|
| **Prompt 分層** | 將系統 Prompt 分為穩定層、技能層、記憶層，降低組裝複雜度並節省 Token。 |
| **工具推薦** | 根據角色、任務類型、當前狀態智慧推薦工具，降低 LLM 選擇負擔並提升執行效率。 |
| **自動技能提煉** | 當任務完成後，系統自動提煉可重用的步驟文件 (`.md`) 並註冊。 |
| **安全門禁** | 自動掃描 auto-extracted 技能，攔截破壞性指令 (rm, curl\|sh) 與硬編碼密鑰。 |
| **版本控制** | 支援語意化版本管理，舊版本自動備份至 `_archive/`。 |
| **自我優化** | 當技能表現下滑時，自動觸發 LLM 重提煉步驟，實現自我進化。 |
| **退化偵測** | 監控技能成功率與 iteration 趨勢，自動標記 `degrading` 或隔離 `quarantined`。 |
| **人工 Feedback** | 整合 Telegram 互動，用戶直接按讚/退回，以權重 x2 修正技能表現指標。 |
| **維護心跳** | 透過 `scripts/skill_maintenance_cron.py` 定期優化、歸檔閒置技能、產出週報摘要。 |

---

## 工具推薦系統

MindNav CodeAgent 實作了智慧工具推薦系統，根據角色、任務類型、當前狀態推薦最適合的工具，並提供優先級排序。

### 推薦機制

系統採用三層推薦機制：

| 層級 | 優先級 | 說明 |
|------|--------|------|
| **角色預設** | 高 | 每個角色有預設的高頻使用工具 |
| **任務類型** | 中 | 根據任務關鍵詞動態推薦相關工具 |
| **狀態觸發** | 情境 | 根據當前狀態（如 `needs_testing`）推薦特定工具 |

### 角色預設工具

| 角色 | 預設工具 |
|------|---------|
| Coder | file_tool, search_tool, shell_tool, git_audit, apply_patch |
| Architect | file_tool, search_tool, grep_file, glob_file |
| PM | todo_create, todo_update, todo_list, file_tool, question_tool |
| QA | shell_tool, grep_file, glob_file, file_tool |
| Security | git_audit, grep_file, glob_file, shell_tool |
| Researcher | search_web_templates, scrape_web_page, github_browse_repo |
| DevOps | shell_tool, git_audit, rollback_skill, rag_sync |
| Doc | file_tool, glob_file, grep_file |
| PO | （無工具） |

### 任務分類

系統根據關鍵詞自動分類任務類型：

| 關鍵詞 | 任務類型 |
|--------|----------|
| test, 測試, pytest, unittest | testing |
| readme, doc, 文件, 文檔 | documentation |
| vulnerability, security, 安全, audit | security_audit |
| refactor, 重構, 優化 | refactoring |
| bug, fix, 修復, 錯誤 | bug_fix |
| review, 審查, 檢查, check | code_review |
| deploy, 部署, release | deployment |
| research, 調研, 研究 | research |
| 實作, 開發, create, implement | code_generation |

### 使用範例

```python
from engine.permission import PermissionChecker

checker = PermissionChecker()

# 取得推薦 + 過濾結果
result = checker.filter_and_recommend(
    "Coder",
    all_tools,
    state={"needs_testing": True},
    task="寫測試"
)

# 使用高優先級工具綁定 LLM
high_priority = result["high_priority_tools"]
coder_llm = llm.bind_tools(high_priority)

# 注入推薦上下文到 system prompt
tool_context = result["tool_context"]
```

---

## 動態並行度管理

MindNav CodeAgent 實作了動態並行度管理系統，根據任務權重、系統負載、資源競爭動態調整並行執行效率。

### 核心概念

| 概念 | 說明 |
|------|------|
| **TaskWeight** | 定義任務的 CPU、記憶體、I/O、LLM 權重 |
| **SystemLoadMonitor** | 監控系統即時負載（CPU、Memory、I/O） |
| **DynamicParallelism** | 根據負載與權重計算最佳並行度 |

### 任務權重表

| 任務類型 | CPU | Memory | I/O | LLM | 預估時間 |
|----------|-----|--------|-----|-----|----------|
| web_search | 0.1 | 0.1 | 0.8 | 0.2 | 5s |
| code_generation | 0.3 | 0.5 | 0.1 | 1.0 | 30s |
| test_execution | 0.8 | 0.4 | 0.3 | 0.1 | 15s |
| file_write | 0.1 | 0.1 | 0.5 | 0.0 | 2s |
| git_operation | 0.1 | 0.2 | 0.7 | 0.0 | 3s |
| security_scan | 0.6 | 0.5 | 0.3 | 0.3 | 25s |

### 並行度計算邏輯

```python
from engine.skills.dynamic_parallelism import create_dynamic_parallelism

parallelism = create_dynamic_parallelism({"max_parallel": 4})

# 取得執行計畫
plan = parallelism.get_execution_plan(tasks)
# plan["parallelism"] = 3 (當前建議並行度)
# plan["batches"] = [[T1, T2, T3], [T4]] (分批執行)
```

### 過載保護

- **降低並行度**：CPU/Memory > 80% → 並行度減半
- **節流延遲**：負載 > 90% → 延遲執行
- **趨勢預測**：負載持續上升 → 提前降速

---

## Agent-Container 架構設計說明

您可能注意到系統定義了 **9 個邏輯角色**，但 `docker-compose` 中的 Container 數量不一致。這是基於以下設計考量：

### 1. 邏輯角色 (Agents) vs. 執行容器 (Workers)
*   **九大邏輯角色** (PO, PM, Architect, Coder 等) 定義於 `agents.yaml`，它們共享同一套 Python 程式碼 (bot-service)，根據 Supervisor 路由動態切換執行邏輯。
*   **執行容器** 則按 **資源需求與負載特性** 分離：

### 2. 現狀設計模式：非對稱擴展
*   **bot-service (通用層)**：負責 Telegram 互動、任務路由、與非代碼類角色的推理 (PO, PM, QA, Security, Doc, Researcher, DevOps)。這些角色資源需求較均衡且重視上下文連貫性，集中處理可降低運維成本與 Context 傳遞複雜度。
*   **coder-worker (專用擴展層)**：專門負載 `Coder` 角色，因代碼生成、重構與測試是最高頻、最耗能且最需要水平擴展的環節。透過分離到 `coder-worker` 容器 (設定 `replicas: 2`)，確保 `Coder` 的高負載不會阻塞 PM/PO 的決策流程。

這種設計平衡了資源利用率與服務擴展性，避免了為每個角色建立獨立容器所造成的資源冗餘。

```
├── config/
│   ├── agents.yaml                # 代理定義與工作流規則（含 route_optimization）
│   ├── agents-example.yaml        # 完整配置範例（含 providers、fallback、自訂 provider）
│   └── verification_list.yaml     # 系統驗證清單
├── engine/
│   ├── graph.py                   # LangGraph 多代理拓撲（68 行，純組合）
│   ├── llm_factory.py             # LLM 統一工廠 + Fallback + API Key 遮罩
│   ├── config_loader.py           # YAML 配置載入器
│   ├── context_mgmt.py            # 對話上下文管理（使用 LLMFactory）
│   ├── security.py                # SafeShell 安全沙盒（含 git 子指令過濾）
│   ├── router.py                  # Router Agent（legacy）
│   ├── tool_adapter.py            # 技能轉接器
│   ├── web_search.py              # Tavily 搜尋
│   ├── nodes/                     # 【新增】各角色節點獨立檔案
│   │   ├── __init__.py            # 統一匯出所有 factory
│   │   ├── base.py                # agent_node + create_simple_node
│   │   ├── po_node.py
│   │   ├── pm_node.py
│   │   ├── architect_node.py
│   │   ├── coder_node.py
│   │   ├── security_node.py
│   │   ├── qa_node.py
│   │   ├── doc_node.py
│   │   ├── researcher_node.py
│   │   ├── devops_node.py
│   │   └── supervisor_node.py
│   ├── core/
│   │   ├── supervisor.py          # 主管路由代理（async + 1-route bypass）
│   │   └── memory_mgmt.py         # Redis 記憶管理
│   ├── knowledge_base/
│   │   ├── local_kb.py            # ChromaDB RAG 知識庫
│   │   └── prune.py               # 【新增】過期清理 CLI
│   ├── skills/                    # 技能系統
│   ├── tests/
│   │   ├── integration_test.py    # 整合測試
│   │   ├── mock_graph.py          # 【新增】MockLLM + MemorySaver 測試圖
│   │   └── verify_all.py          # 系統驗證框架
│   ├── tools/                     # Agent 工具
│   └── workers/
│       └── coder_worker.py        # 背景 Worker
├── frontend_api/
│   ├── app.py                     # FastAPI 儀表板後端（含認證 + API）
│   └── index.html                 # SPA 前端（Chart.js 燃盡圖）
├── interface/
│   ├── tg_bot.py                  # Telegram Bot
│   └── git_review_api.py          # Git 審查 API
├── requirements-git-api.txt       # Git API 依賴（輕量）
├── requirements-frontend.txt      # 前端依賴（最輕）
├── requirements-bot.txt           # Bot/Worker 完整依賴
├── requirements-worker.txt        # Worker 依賴
├── scripts/
│   ├── build.sh                   # Docker 建置腳本（支援單一服務）
│   ├── download_model.sh          # 模型下載
│   ├── pre-commit-review.sh       # Git pre-commit hook
│   ├── run_production.py          # 生產入口
│   ├── start_all.sh               # 一鍵啟動腳本
│   ├── start_frontend.sh          # 前端儀表板啟動
│   └── verify_ac.py               # AC 驗收腳本（實質檢查）
├── tests/                         # 單元測試
├── models/                        # GGUF 模型文件
├── data/                          # ChromaDB 持久化
├── clawhub/                       # 外部 ClawHub 技能
├── docker/
│   ├── Dockerfile
│   ├── Dockerfile.alpine
│   └── Dockerfile.slim            # 支援 REQUIREMENTS_FILE build arg
├── docker-compose.yml
├── .env.example
└── .github/workflows/ci.yml       # CI/CD
```

---

## Apache License 2.0 授權

本專案僅供個人量化研究與教育用途。資料來源（yfinance、FinMind、TWSE、TPEX、TDCC）之使用請遵守各平台之服務條款。

