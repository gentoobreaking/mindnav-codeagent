import subprocess
import os
import shlex
from langchain_core.tools import tool
from engine.security import SafeShell

# 初始化安全執行環境
safe_shell = SafeShell(allowed_dir=os.getcwd())

@tool
def git_audit(action: str, message: str = "Agent action"):
    """
    執行自動化 Git 操作並審計。
    action: 'commit' 或 'push'
    message: 提交訊息
    """
    if action == "commit":
        # 先 add 再 commit
        add_res = safe_shell.run("git add .")
        commit_res = safe_shell.run(f"git commit -m {shlex.quote(message)}")
        if "error" in commit_res.lower() or "fatal" in commit_res.lower():
            return f"Commit 失敗: {commit_res}"
        return f"Commit 成功: {commit_res}"
        
    elif action == "push":
        push_res = safe_shell.run("git push origin dev")
        return f"Push 結果: {push_res}"
        
    return "不支援的操作"

@tool
def rollback_skill():
    """回滾最後一次提交，恢復代碼狀態。"""
    return safe_shell.run("git reset --hard HEAD~1")
