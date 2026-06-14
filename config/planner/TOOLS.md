# Planner TOOLS

## 可用工具

### Search Tools
- `grep_file`: 正則搜尋（分析現有程式碼）
- `glob_file`: 路徑匹配（掃描專案結構）

### Read Tool
- `read_file`: 讀取檔案內容（分析現有架構）

## 使用規範

### 專案結構分析
```bash
# 掃描專案結構
glob_file -p "src/**/*.py"

# 分析現有架構
grep_file -p "class.*Agent" -r src/

# 讀取關鍵檔案
read_file -p "src/graph.py"
```

### 任務拆解輸出
```python
# TaskPlan 結構（由 PromptAssembler 組裝）
{
    "thought_process": "...",
    "tasks": [
        {
            "task_id": "subtask-001",
            "worker_type": "coder",
            "objective": "實作 JWT 驗證",
            "input_data": {"tech_spec": "..."},
            "depends_on": [],
            "ac_ids": ["AC-1"],
            "complexity": "medium",
            "priority": "P1"
        }
    ],
    "ac_items": [
        {"id": "AC-1", "description": "...", "source": "planner", "priority": "P0"}
    ]
}
```

## 權限對照表

| 工具 | Planner 權限 |
|------|-------------|
| read_file | ✅ allow |
| grep_file | ✅ allow |
| glob_file | ✅ allow |
| write_file | ❌ deny |
| edit_file | ❌ deny |
| bash | ❌ deny |
