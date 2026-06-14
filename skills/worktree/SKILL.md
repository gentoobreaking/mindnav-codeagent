---
name: worktree
description: Git Worktree 管理 — 建立、清理、合併、檢視 Git worktree，支援中文名稱自動轉換為 kebab-case 分支名稱
version: 1.0.0
triggers:
  - user.command.worktree_create
  - user.command.worktree_cleanup
  - user.command.worktree_done
  - user.command.worktree_status
platform: any (requires git)
dependencies:
  - git
  - bash
---

# Worktree — Git Worktree 管理

## 概述

管理 Git Worktree 的完整生命週期：建立隔離的開發環境 → 在 worktree 中工作 → 合併回 main → 清理。支援**中文輸入自動轉換**為符合命名規範的 kebab-case 分支名稱。

---

## 指令一覽

| 指令 | 檔案 | 功能 |
|---|---|---|
| `/worktree-create [name]` | `create` | 建立新 worktree，自動判斷分支類型 |
| `/worktree-cleanup [target]` | `cleanup` | 安全清理 worktree，備份重要資料 |
| `/worktree:done` | `done` | 合併 worktree 分支到 main 並清理 |
| `/worktree-status` | `status` | 列出所有 worktree 狀態 |

---

## 架構

```
使用者指令 → SKILL.md 路由 → 對應工具檔案 → git worktree 指令 → 結果回報
```

各工具檔案位於 `skills/worktree/` 目錄，內容為 AI 可讀的指令流程定義（非可執行腳本）。

---

## 分支類型與命名規則

### 自動類型判斷

| 輸入關鍵字 | 分支類型 | 範例輸入 | 產生的分支名稱 |
|---|---|---|---|
| 修復、fix、bug | `hotfix/` | 「權限驗證修復」 | `hotfix/permission-validation-fix` |
| 實驗、experiment、測試 | `experiment/` | 「快取效能實驗」 | `experiment/cache-performance-experiment` |
| story、數字編號 | `story/` | 「story-1.5-工作流程整合」 | `story/1.5-workflow-integration` |
| 其他（預設） | `feature/` | 「使用者儀表板重設計」 | `feature/user-dashboard-redesign` |

### 中文轉換規則

1. 翻譯為語意清晰的英文
2. 轉換為 **kebab-case**（小寫 + 連字號）
3. 避免縮寫
4. 保持 4–6 個單字

---

## 各指令流程

### `/worktree-create [name]`

1. 解析 `name` 參數中的內容
2. 自動判斷分支類型（hotfix / experiment / story / feature）
3. 中文 → 英文 → kebab-case 轉換
4. 執行 `git worktree add` 建立新 worktree
5. 回報結果（原始輸入、轉換後名稱、路徑、分支名稱）

```
範例:
  輸入: /worktree-create 使用者儀表板重設計
  輸出: feature/user-dashboard-redesign
        📂 /path/to/worktree-feature-user-dashboard-redesign
```

### `/worktree-cleanup [target]`

| 參數 | 行為 |
|---|---|
| 不指定 | 掃描所有 worktree，顯示清理建議但不執行 |
| 指定名稱 | 安全移除該 worktree，自動備份至 `./worktree-backups/` |

執行 `git worktree remove` 並清理對應本地分支。

### `/worktree:done`

1. 確認在主目錄（非 worktree 內）
2. 確認 main 分支為最新 (`git pull origin main`)
3. 列出所有有提交的 worktree 分支供使用者選擇
4. 合併選定分支到 main
5. 推送至遠端
6. 自動刪除 worktree 目錄和本地分支

### `/worktree-status`

執行 `git worktree list` 並格式化輸出：

- 工作樹路徑
- 對應分支
- 目前所在 worktree（標記 \*）

---

## 注意事項

1. **必須在主目錄執行** `/worktree:done`，而非 worktree 內
2. 合併前確認 worktree 已提交且工作目錄清潔
3. 清理前會自動備份至 `./worktree-backups/`
4. 不與現有 worktree 名稱衝突
