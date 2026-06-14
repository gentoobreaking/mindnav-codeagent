# Security TOOLS

## 可用工具

### Search Tools
- `grep_file`: 正則搜尋（找漏洞）

## 使用規範

### 安全掃描
```bash
# 依賴漏洞
pip-audit

# 程式碼掃描
bandit -r src/

# SQL injection 檢測
grep -r "execute(" src/ | grep -v "params="
```

## 權限對照表

| 工具 | Security 權限 |
|------|--------------|
| read_file | ✅ allow |
| grep_file | ✅ allow |
| glob_file | ✅ allow |
