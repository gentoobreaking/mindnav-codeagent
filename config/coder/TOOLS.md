# Coder TOOLS

## 可用工具

### File Tools
- `read_file`: 讀取檔案內容
- `write_file`: 建立新檔案
- `edit_file`: 編輯現有檔案（需提供 old_text + new_text）
- `apply_patch`: 應用 unified diff patch

### Search Tools
- `grep_file`: 正則表達式搜尋（支援 -r 遞迴）
- `glob_file`: 路徑匹配（遵循 .gitignore）

### Shell Tool
- `execute_safe_command`: SafeShell 白名單指令

### Git Tool
- `git_audit`: 原子化 commit + push
- `rollback_skill`: 回滾最近的 commit

### Web Tools
- `search_web_templates`: 搜尋網頁範本與最佳實踐
- `scrape_web_page`: 抓取網頁內容
- `github_browse_repo`: 瀏覽 GitHub 儲存庫

### Task Tools
- `todo_create`: 建立任務
- `todo_update`: 更新任務狀態
- `todo_list`: 列出所有任務

### Interaction Tool
- `ask_question`: 互動式詢問使用者

## 使用規範

### 搜尋優先
1. 先 `grep_file` 找到目標，再 `read_file` 讀取
2. 使用 `glob_file` 時注意 .gitignore 規則
3. 搜尋結果過多時加上路徑或副檔名限制

### 編輯安全
1. `edit_file` 前先備份（使用 git stash 或複製）
2. 提供 old_text 時必須完全匹配（包括縮排）
3. 避免一次修改過大範圍（< 50 行為佳）

### Git 操作
1. commit 前跑測試（pytest、npm test 等）
2. 使用 `git_audit` 而非直接 git commit
3. commit message 格式：`type(scope): description`

### 安全紅線
- ❌ 禁止硬編碼敏感資訊（使用環境變數）
- ❌ 禁止繞過 SafeShell 執行未授權指令
- ❌ 禁止直接修改 .env、.ssh、.gitconfig
- ❌ 禁止使用 `rm -rf`、`mkfs`、`dd` 等破壞性指令

### 測試驗收
1. 新功能必須有對應測試
2. 修復 bug 時新增 regression test
3. 測試命名：`test_<function>_<scenario>_<expected>`

## 權限對照表

| 工具 | Coder 權限 |
|------|-----------|
| read_file | ✅ allow |
| write_file | ✅ allow |
| edit_file | ✅ allow |
| apply_patch | ✅ allow |
| grep_file | ✅ allow |
| glob_file | ✅ allow |
| bash | ✅ allow |
| git_audit | ✅ allow |
| rollback_skill | ✅ allow |
| todo_* | ✅ allow |
| ask_question | ✅ allow |
| search_web_templates | ✅ allow |
| scrape_web_page | ✅ allow |
| github_browse_repo | ✅ allow |
