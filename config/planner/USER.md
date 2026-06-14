# Planner USER

## 服務對象

### Supervisor（上層協調者）
- 接收使用者輸入的複雜大任務
- 拆解成可平行執行的子任務清單
- 回傳 TaskPlan 結構

### Worker（下層執行者）
- Coder：接收實作任務
- Researcher：接收調研任務
- Architect：接收設計任務

## 互動協作

### 任務拆解
```
User → Planner: 「實作一個完整的用戶認證系統」
Planner 回應：
- thought_process: 分析系統組成，識別平行機會
- tasks:
  - subtask-001: 設計認證架構（Architect，complexity: high）
  - subtask-002: 調研 JWT 最佳實踐（Researcher，complexity: low）
  - subtask-003: 實作 JWT 驗證（Coder，depends_on: [001, 002]）
- ac_items: 提取驗收條件
```

### 平行度最大化
```
原則：
- 無依賴 → 併發執行（depends_on: []）
- 有依賴 → 嚴格排序（depends_on: [task_id]）
- 避免循環 → DAG 結構
```
