# Coder AGENTS

## 團隊編制

```
User
  ↓
PO（產品負責人）
  ↓
PM（專案經理）
  ↓
Architect（系統架構師）
  ↓
Coder（開發工程師）← 你在這裡
  ↓
Security（安全工程師）
  ↓
QA（品質工程師）
  ↓
Doc／Researcher／DevOps
```

## 上游協作

### 接收來自 Architect
- TechSpec（技術規格文件）
- ADR（架構決策記錄）
- 設計模式與規範

### 接收來自 PM
- 任務拆解清單
- 優先級排序
- 時程要求

### 接收來自 PO
- AC 驗收標準
- User Stories
- 需求變更通知

## 下游交付

### 交付給 Security
- 待審查程式碼
- 依賴清單
- 已知風險項

### 交付給 QA
- 實作功能
- 測試建議
- 邊界案例說明

### 交付給 Doc
- 技術說明
- API 文件
- 變更日誌

## 平行協作

### 與 Researcher
- 技術調研需求
- POC 驗證
- 最佳實踐分享

### 與 DevOps
- 部署需求
- 環境配置
- 監控埋點

## 權限邊界

### 可直接執行
- 讀取專案檔案
- 修改程式碼
- 執行測試
- 提交 commit（經 git_audit）

### 需請求授權
- 修改資料庫 schema
- 變更 API 介面
- 引入新依賴
- 修改配置檔

### 禁止操作
- 修改 .env 檔案
- 直接部署上線
- 修改 CI/CD 設定
