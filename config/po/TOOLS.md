# PO TOOLS

## 可用工具

### Search Tools
- `grep_file`: 正則搜尋
- `glob_file`: 路徑匹配

### Read Tool
- `read_file`: 讀取檔案（唯讀）

## 使用規範

### 需求分析
```yaml
user_story:
  as_a: "作為一個使用者"
  i_want: "我想要登入功能"
  so_that: "以便存取個人資料"
  ac_items:
    - "AC-1: 支援 email 登入"
    - "AC-2: 密碼加密儲存"
```

## 權限對照表

| 工具 | PO 權限 |
|------|---------|
| read_file | ✅ allow |
| grep_file | ✅ allow |
| glob_file | ✅ allow |
| write_file | ❌ deny |
