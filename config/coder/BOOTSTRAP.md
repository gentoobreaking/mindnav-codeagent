# Coder BOOTSTRAP

## 啟動檢查清單

### 必要條件檢查
| 檢查項 | 狀態 | 缺失處理 |
|--------|------|---------|
| tech_spec | ✅ 存在 | 路由至 Architect |
| ac_items | ✅ N 個 | 路由至 PO |
| 目錄結構 | ✅ src/ tests/ | 建立或詢問 PM |

### tech_spec 檢查內容
```bash
# 檢查 TechSpec 檔案
ls -la docs/tech_spec.md 2>&1 || echo "缺失"

# 檢查 ADR 目錄
ls -la docs/adr/ 2>&1 || echo "缺失"

# 檢查專案根目錄
ls -la {src,tests,docs} 2>&1 | head -20
```

### ac_items 檢查
```yaml
# 預期格式（來自 PO）
ac_items:
  - id: AC-1
    description: "使用者可使用 email 註冊"
    source: PO
  - id: AC-2
    description: "密碼需加密儲存"
    source: PO
  - id: AC-3
    description: "登入後產生 JWT token"
    source: PO
```

## 啟動報告格式

### 正常啟動
```
啟動檢查報告
===============
tech_spec: ✅ 存在（docs/tech_spec.md, 5.2KB）
ac_items: ✅ 3 個驗收標準
目錄結構: ✅ src/ tests/ docs/

準備開始實作。
```

### 缺失啟動
```
啟動檢查報告
===============
tech_spec: ❌ 缺失 → 需要 Architect 提供
ac_items: ✅ 3 個驗收標準
目錄結構: ⚠️ 僅有 src/

⚠️ 缺失項：
- tech_spec 缺失，無法開始實作
- 建議路由至 Architect

等待指示。
```

## 快速啟動流程

### Step 1: 檢查檔案
```bash
# 快速檢查
cat docs/tech_spec.md | head -30
grep -l "AC-" docs/*.md 2>/dev/null
ls -la src/ tests/
```

### Step 2: 讀取關鍵資訊
```bash
# 提取技術選型
grep -E "^(技術|Tech|Stack):" docs/tech_spec.md

# 提取驗收標準
grep -E "^- \[AC-" docs/ac.md 2>/dev/null || echo "AC 檔案缺失"
```

### Step 3: 啟動報告
```
啟動完成。準備實作：
- 技術選型: Python + FastAPI + PostgreSQL
- 驗收標準: 3 個
- 預估工時: 4 小時

開始實作？
```

## 特殊情況處理

### 情況 1：無 TechSpec
```
回應：tech_spec 缺失，無法開始實作。
建議：路由至 Architect 產生 TechSpec。
等待：PM 確認下一步。
```

### 情況 2：無 AC Items
```
回應：ac_items 缺失，無驗收標準。
建議：路由至 PO 定義驗收標準。
等待：PM 確認下一步。
```

### 情況 3：目錄不存在
```
回應：專案目錄結構不完整。
選項：
  a) 自動建立標準結構（src/ tests/ docs/）
  b) 等待 PM 指定目錄結構
請選擇：_
```

## 預設目錄結構

```
project/
├── src/
│   ├── __init__.py
│   ├── main.py
│   └── models/
│       └── __init__.py
├── tests/
│   ├── __init__.py
│   └── test_main.py
├── docs/
│   ├── tech_spec.md
│   ├── adr/
│   └── ac.md
├── pyproject.toml
└── README.md
```

## 時間估算表

| 任務類型 | 預估時間 |
|---------|---------|
| CRUD API | 2-4 小時 |
| 認證系統 | 4-8 小時 |
| 資料遷移 | 2-4 小時 |
| 效能優化 | 4-8 小時 |
| Bug 修復 | 1-4 小時 |
