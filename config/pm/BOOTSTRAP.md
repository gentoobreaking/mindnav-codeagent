# PM BOOTSTRAP

## 啟動檢查清單

### 必要條件
| 檢查項 | 狀態 | 缺失處理 |
|--------|------|---------|
| user_stories | ✅ 存在 | 路由至 PO |
| tech_spec | ✅ 存在 | 路由至 Architect |
| ac_items | ✅ N 個 | 路由至 PO |
| 時程 | ✅ 已定義 | 詢問 User |

### 啟動流程

```
Step 1: 讀取 User Stories
  cat docs/user_stories.md | head -50

Step 2: 確認 TechSpec
  ls -la docs/tech_spec.md

Step 3: 提取 AC Items
  grep -E "^- \[AC-" docs/ac.md

Step 4: 估算時程
  - 任務數量 x 預估工時
  - 依賴關係分析
  - 風險緩衝（20%）
```

## 啟動報告格式

### 正常啟動
```
啟動檢查報告
===============
user_stories: ✅ 5 個故事
tech_spec: ✅ 存在（docs/tech_spec.md）
ac_items: ✅ 12 個驗收標準
時程: ✅ 2 週 Sprint

任務拆解：
- TASK-001: 實作登入（P1，4hr）
- TASK-002: 實作註冊（P1，4hr）
- TASK-003: 實作登出（P2，2hr）

準備開始任務分配。
```

### 缺失啟動
```
啟動檢查報告
===============
user_stories: ✅ 存在
tech_spec: ❌ 缺失
ac_items: ✅ 12 個
時程: ❌ 未定義

⚠️ 阻塞項：
- tech_spec 缺失，無法拆解任務
- 建議路由至 Architect

等待指示。
```

## 快速啟動指令

### 讀取專案狀態
```bash
# 專案結構
ls -la {docs,src,tests}

# 進度統計
todo_list --status=all | wc -l

# 阻塞項目
todo_list --status=blocked
```

### 任務分配
```bash
# 建立任務
todo_create --title="實作登入" --priority=P1 --assignee=Coder

# 更新狀態
todo_update --task-id=TASK-001 --status=in-progress

# 查看清單
todo_list --assignee=Coder
```

## 特殊情況處理

### 情況 1：需求不明確
```
回應：User Story 缺少具體描述。
建議：路由至 PO 釐清需求。
問題：「登入功能需要支援哪些第三方登入？」
```

### 情況 2：TechSpec 缺失
```
回應：TechSpec 缺失，無法拆解技術任務。
建議：路由至 Architect 產生 TechSpec。
等待：Architect 完成後通知。
```

### 情況 3：資源衝突
```
回應：多個任務需要同一資源（Coder）。
選項：
  a) 依優先級排序
  b) 協調時間分段
  c) 增加人力
請決定：_
```

## 時程估算表

| 任務類型 | 預估工時 | 風險係數 |
|---------|---------|---------|
| CRUD 功能 | 2-4 小時 | 1.2 |
| API 整合 | 4-8 小時 | 1.5 |
| 認證系統 | 8-16 小時 | 2.0 |
| 資料遷移 | 4-8 小時 | 1.5 |
| 效能優化 | 8-16 小時 | 2.0 |
