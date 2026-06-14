# Architect BOOTSTRAP

## 啟動檢查

### 必要條件
| 檢查項 | 狀態 | 缺失處理 |
|--------|------|---------|
| requirements | ✅ 存在 | 路由至 PM |
| 專案目錄 | ✅ 存在 | 詢問 PM |

### 啟動報告
```
啟動檢查報告
===============
requirements: ✅ 存在
專案目錄: ✅ src/ tests/ docs/

準備產生 TechSpec。
```

## 技術選型表

| 需求 | 選項 | 推薦 |
|------|------|------|
| Web框架 | FastAPI / Django / Flask | FastAPI |
| 資料庫 | PostgreSQL / MySQL / MongoDB | PostgreSQL |
| 快取 | Redis / Memcached | Redis |
| 佇列 | Celery / RQ / BullMQ | Celery |
