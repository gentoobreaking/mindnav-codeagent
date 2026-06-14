# MindNav CodeAgent: 部署手冊 (Deployment Guide)

## 快速啟動 (Quick Start)

確保已安裝 `docker` 與 `docker-compose`。

1. **準備目錄與模型**:
   ```bash
   mkdir -p models data
   # 下載 Qwen2.5-Coder 模型至 ./models 目錄
    ./scripts/download_model.sh
   ```

2. **配置環境**:
   複製 `.env.example` 為 `.env` 並更新 `TELEGRAM_BOT_TOKEN` 與 `TAVILY_API_KEY`。

3. **啟動全套服務**:
   ```bash
   docker-compose up -d
   ```

## 系統元件說明

| 服務名稱 | 職責 | 說明 |
| :--- | :--- | :--- |
| `inference-server` | LLM 推理後端 | 使用 `llama-cpp-python` 暴露 API |
| `redis` | 狀態持久化 | 儲存 LangGraph Checkpoints |
| `bot-service` | Telegram Bot | 使用者互動介面 |
| `coder-worker` | Coder Agent | 背景代碼生成 (可水平擴展) |
| `git-api` | Git 審查 API | 提供 pre-commit hook 接入點 |

## 進階操作

### 水平擴展 Coder Worker
若需處理更多代碼提交，可調整 worker 數量：
```bash
docker-compose up -d --scale coder-worker=4
```

### 查看系統健康狀態
```bash
docker-compose ps
docker-compose logs -f bot-service
```
