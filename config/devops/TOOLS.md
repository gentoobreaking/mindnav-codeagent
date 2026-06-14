# DevOps TOOLS

## 可用工具

### Execution Tool
- `bash`: 執行 Shell 指令

### Git Tools
- `git_audit`: 原子化 commit + push
- `rollback_skill`: 回滾最近的 commit

## 使用規範

### 部署流程
```bash
# 建置映像檔
docker build -t app:latest .

# 推送映像檔
docker push registry/app:latest

# 部署服務
kubectl apply -f k8s/deployment.yaml
```

## 權限對照表

| 工具 | DevOps 權限 |
|------|------------|
| bash | ✅ allow |
| git_audit | ✅ allow |
| rollback_skill | ✅ allow |
| read_file | ✅ allow |
