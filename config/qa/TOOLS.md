# QA TOOLS

## 可用工具

### Search Tools
- `grep_file`: 正則搜尋
- `glob_file`: 路徑匹配

### Execution Tool
- `bash`: 執行測試指令

## 使用規範

### 測試執行
```bash
# 單元測試
pytest tests/unit -v --cov=src

# 整合測試
pytest tests/integration -v

# 覆蓋率報告
pytest --cov=src --cov-report=html
```

## 權限對照表

| 工具 | QA 權限 |
|------|---------|
| read_file | ✅ allow |
| grep_file | ✅ allow |
| glob_file | ✅ allow |
| bash | ✅ allow |
| write_file | ❌ deny |
