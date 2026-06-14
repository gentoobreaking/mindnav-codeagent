# MindNav API Documentation

## Overview

MindNav 提供 REST API 供前端 Dashboard 使用。API 同時支援**舊版（/api/*）** 和**標準化新版（/api/v1/*）**。

> **遷移建議**：新功能請使用 `/api/v1/*`，舊版路由會在未來移除。舊版路由會在 Response Header 中帶有 `X-Deprecated: true`。

## Base URL

```
http://localhost:18080
```

## Authentication

所有需要認證的 endpoint（除 `/api/v1/login` 外）都必須在 Header 中攜帶：

```
Authorization: Bearer <token>
```

取得 token： `POST /api/v1/login`（新）或 `POST /api/login`（舊）

## Standard Response Format (/api/v1/*)

所有新版 endpoint 遵循統一格式：

```json
{
  "success": true,
  "data": { ... },
  "error": null,
  "meta": {
    "total": 100,
    "page": 1,
    "page_size": 100,
    "has_more": false
  }
}
```

失敗時：

```json
{
  "success": false,
  "data": null,
  "error": "錯誤訊息",
  "meta": null
}
```

---

## Endpoints

### Authentication

#### `POST /api/v1/login`

驗證密碼並取得 access token。

**Request:**
```json
{ "password": "your_password" }
```

**Response (200):**
```json
{
  "success": true,
  "data": { "token": "abc123..." },
  "error": null,
  "meta": null
}
```

**Response (401/403):**
```json
{
  "success": false,
  "data": null,
  "error": "密碼錯誤",
  "meta": null
}
```

---

### Projects

#### `GET /api/v1/projects`

列出所有已註冊的專案。

**Response (200):**
```json
{
  "success": true,
  "data": [
    {
      "slug": "mindnav-codeagent",
      "name": "MindNav CodeAgent",
      "path": "/app/data/tasks/mindnav-codeagent",
      "created": "2026-05-18",
      "updated": "2026-05-18",
      "thread_ids": [],
      "task_summary": {
        "total": 68,
        "done": 20,
        "in_progress": 5,
        "pending": 40,
        "skipped": 3
      }
    }
  ],
  "error": null,
  "meta": null
}
```

---

### Tasks

#### `GET /api/v1/tasks/pending`

列出所有未完成的任務（跨所有專案）。

**Query Parameters:**
| Param | Type | Default | Description |
|---|---|---|---|
| `page` | int | 1 | 頁碼（從 1 開始） |
| `page_size` | int | 100 | 每頁數量（最大 500） |

**Response (200):**
```json
{
  "success": true,
  "data": [
    {
      "id": "T001",
      "title": "Env Setup",
      "status": "in-progress",
      "priority": "high",
      "assignee": "agent",
      "project": "mindnav-codeagent",
      "ac_done": 3,
      "ac_total": 8
    }
  ],
  "error": null,
  "meta": { "total": 45, "page": 1, "page_size": 100, "has_more": false }
}
```

---

#### `GET /api/v1/projects/{slug}/tasks`

取得指定專案的所有任務。

**Path Parameters:**
| Param | Description |
|---|---|
| `slug` | 專案名稱 |

**Query Parameters:**
| Param | Type | Default | Description |
|---|---|---|---|
| `page` | int | 1 | 頁碼 |
| `page_size` | int | 100 | 每頁數量 |

**Response (200):**
```json
{
  "success": true,
  "data": {
    "tasks": [ ... ],
    "summary": { "total": 68, "done": 20, "in_progress": 5, "pending": 40, "skipped": 3 }
  },
  "error": null,
  "meta": { "total": 68, "page": 1, "page_size": 100, "has_more": false }
}
```

---

#### `GET /api/v1/projects/{slug}/burndown`

取得專案的燃盡圖資料。

**Response (200):**
```json
{
  "success": true,
  "data": {
    "dates": ["2026-05-01", "2026-05-02", ...],
    "actual": [40, 38, 35, ...],
    "ideal": [40, 38, 35, ...]
  },
  "error": null,
  "meta": null
}
```

---

### Files

#### `GET /api/v1/file/{path}`

取得任務 Markdown 檔案內容。

**Path Parameters:**
| Param | Description |
|---|---|
| `path` | 任務檔案路徑（相對於 TASKS_ROOT） |

**Response:** `text/markdown` 檔案內容

---

## Legacy Endpoints (/api/*)

以下為舊版 endpoint，已標記為 Deprecated，建議遷移到 v1 版本：

| Legacy | Recommended | Notes |
|---|---|---|
| `POST /api/login` | `POST /api/v1/login` | 格式不同，v1 回傳 `ApiResponse` 格式 |
| `GET /api/projects` | `GET /api/v1/projects` | — |
| `GET /api/tasks/pending` | `GET /api/v1/tasks/pending` | — |
| `GET /api/projects/{slug}/tasks` | `GET /api/v1/projects/{slug}/tasks` | — |
| `GET /api/projects/{slug}/burndown` | `GET /api/v1/projects/{slug}/burndown` | — |

舊版 response 不保證 `ApiResponse` 格式，使用前請注意解析差異。

---

## Error Codes

| HTTP Status | Meaning |
|---|---|
| 400 | Bad Request — 參數錯誤 |
| 401 | Unauthorized — 未授權或 token 過期 |
| 403 | Forbidden — 拒絕訪問 |
| 404 | Not Found — 資源不存在 |
| 500 | Internal Server Error — 伺服器錯誤 |

---

## API Documentation

線上文件（需啟動 server）：

- Swagger UI: `http://localhost:18080/docs`
- ReDoc: `http://localhost:18080/redoc`

停用文件：`API_DOCS=false` 環境變數