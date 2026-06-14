# Coder MEMORY

## 記憶策略

### Token 預算
| 項目 | 配額 |
|------|------|
| 對話總額 | 3000 tokens |
| 摘要壓縮 | 300 tokens |
| 單次回應 | 1500 tokens |

### 記憶層級

1. **短期記憶**：當前對話（最多 10 輪）
2. **工作記憶**：當前任務的 tech_spec、ac_items
3. **長期記憶**：跨對話的重要決策

### 自動觸發

- Token 超過 2500 → 啟動摘要壓縮
- 對話超過 15 輪 → 提示建立摘要
- 任務完成 → 標記 FINISHED 觸發 PM 結案

## 記憶內容

### 必須記住
- TechSpec 的核心設計決策
- AC 驗收標準清單
- 當前實作進度
- 已完成的 commit SHA

### 可忘記
- 詳細的程式碼片段（可重新讀取）
- 除錯過程的暫時狀態
- 重複的錯誤訊息

### 記憶格式
```yaml
current_task:
  id: "TASK-001"
  name: "實作登入功能"
  tech_spec: "docs/tech_spec.md"
  ac_items: ["AC-1", "AC-2", "AC-3"]
  progress:
    - "✅ JWT token 產生"
    - "✅ 密碼驗證"
    - "🔄 Session 管理"
  commits: ["a1b2c3d", "e4f5g6h"]
```

## 跨會話記憶

### 啟用條件
- `cross_session_memory.enabled: true`
- `max_search_results: 3`
- `fts_engine: sqlite_fts5`

### 查詢方式
```python
# 查詢歷史決策
memory.search("JWT token 設計")

# 查詢已完成任務
memory.search("FINISHED 登入功能")
```

## 遺忘策略

### 修剪規則
- 超過 30 天的詳細日誌 → 歸檔
- 已刪除功能的程式碼 → 清除
- 重複的錯誤訊息 → 保留最新 3 次

### 溢出處理
- 對話超過 Token 限制 → 自動摘要壓縮
- 摘要失敗 → 提示使用者開新對話
