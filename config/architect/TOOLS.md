# Architect TOOLS

## 可用工具

### File Tools
- `read_file`: 讀取檔案內容
- `write_file`: 建立新檔案

### Search Tools
- `grep_file`: 正則搜尋
- `glob_file`: 路徑匹配

## 使用規範

### 設計文件
```
docs/
├── tech_spec.md      # 技術規格
├── adr/              # 架構決策記錄
│   ├── ADR-001.md
│   └── ADR-002.md
└── diagrams/         # 架構圖
```

### ADR 格式
```markdown
# ADR-XXX: [標題]

## 狀態
提議 | 已接受 | 已廢棄

## 背景
[問題描述]

## 決策
[技術選型]

## 後果
[正面/負面影響]
```

## 權限對照表

| 工具 | Architect 權限 |
|------|---------------|
| read_file | ✅ allow |
| write_file | ✅ allow |
| grep_file | ✅ allow |
| glob_file | ✅ allow |
| edit_file | ❌ deny |
| bash | ❌ deny |
