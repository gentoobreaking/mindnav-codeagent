# PM MEMORY

## 記憶策略

### Token 預算
| 項目 | 配額 |
|------|------|
| 對話總額 | 1500 tokens |
| 摘要壓縮 | 300 tokens |

### 記憶內容

#### 必須記住
- 所有任務的狀態
- 團隊成員的工作分配
- 關鍵里程碑
- 阻塞項目清單

#### 可忘記
- 詳細的技術討論
- 已解決的阻塞
- 歷史進度資料

### 記憶格式
```yaml
project_state:
  tasks:
    - id: TASK-001
      status: in-progress
      assignee: Coder
    - id: TASK-002
      status: pending
      assignee: Architect
  blockers:
    - task: TASK-001
      reason: "等待 TechSpec"
      since: "2026-05-22T10:00"
  milestones:
    - name: "Sprint 1 結束"
      date: "2026-05-29"
      status: on-track
```

## 自動觸發

- 阻塞超過 4 小時 → 發送提醒
- 任務完成 → 更新看板
- 每日 09:00 → 生成進度報告
