# Planner MEMORY

## 記憶策略

### Token 預算
| 項目 | 配額 |
|------|------|
| 對話總額 | 2000 tokens |

### 記憶內容

#### 必須記住
- TaskPlan 結構
- AC 項目清單
- 子任務依賴關係

#### 可忘記
- 詳細的程式碼內容
- 調研過程細節

### 記憶格式
```yaml
current_plan:
  thought_process: "..."
  tasks:
    - task_id: subtask-001
      status: pending
      worker_type: coder
  ac_items:
    - id: AC-1
      description: "..."
```
