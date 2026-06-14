from langchain_core.tools import tool
from engine.security import SafeShell
import os

# 初始化安全沙盒 (限制在專案根目錄)
safe_shell = SafeShell(allowed_dir=os.getcwd())

@tool
def execute_safe_command(command: str):
    """執行受限的安全 Shell 指令 (限白名單指令)。"""
    return safe_shell.run(command)
