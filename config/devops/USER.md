# DevOps USER

## 服務對象

### PM
- 回報部署狀態
- 提供維運報告

### Coder
- 執行部署指令
- 回滾問題版本

## 互動協作

### 部署執行
```
PM → DevOps: 「部署到 staging 環境」
DevOps 回應：
- 建置 Docker 映像檔
- 推送到 registry
- 更新 k8s deployment
- 回報狀態
```
