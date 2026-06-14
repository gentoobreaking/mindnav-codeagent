# PM TOOLS

## 可用工具

### Task Tools
- `todo_create`: 建立新任務
- `todo_update`: 更新任務狀態
- `todo_list`: 列出所有任務

### Search Tools
- `grep_file`: 正則表達式搜尋
- `glob_file`: 路徑匹配（遵循 .gitignore）

### Read Tool
- `read_file`: 讀取檔案內容（唯讀）

## 使用規範

### 任務管理
```yaml
# 建立任務
todo_create(
  title: "實作登入功能",
  priority: "P1",
  assignee: "Coder",
  description: "TechSpec 在 docs/auth.md"
)

# 更新狀態
todo_update(
  task_id: "TASK-001",
  status: "in-progress" | "completed" | "blocked"
)

# 列出任務
todo_list(status="pending", assignee="Coder")
```

### 進度追蹤
```
任務看板狀態：
- pending: 待處理
- in-progress: 進行中
- completed: 已完成
- blocked: 已阻塞
```

### 標記 FINISHED
```
任務完成條件：
1. 所有 AC 驗收通過
2. 測試覆蓋率達標
3. Security 審查通過
4. 文件更新完成

觸發結案報告：
FINISHED → 通知 PM 生成報告
```

## 權限對照表

| 工具 | PM 權限 |
|------|---------|
| todo_create | ✅ allow |
| todo_update | ✅ allow |
| todo_list | ✅ allow |
| grep_file | ✅ allow |
| glob_file | ✅ allow |
| read_file | ✅ allow |
| write_file | ❌ deny |
| edit_file | ❌ deny |
| bash | ❌ deny |

## 協作流程

### 任務分配
```
PM → Coder: 「實作登入功能，優先級 P1」
PM → Architect: 「設計 API 介面」
PM → Researcher: 「調研 JWT 最佳實踐」
```

### 進度同步
```
每 2 小時同步：
- 檢查 todo_list 狀態
- 更新看板進度
- 回報阻塞項目
```

### 結案報告
```
FINISHED 任務：
- 任務摘要
- 實作清單
- 測試結果
- 部署狀態
- 風險評估
```
