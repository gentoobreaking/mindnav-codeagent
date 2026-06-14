import os
import subprocess
import shlex
from typing import List, Optional, Tuple


class SafeShell:
    def __init__(self, allowed_dir: str, whitelist: Optional[List[str]] = None):
        self.allowed_dir = os.path.abspath(allowed_dir)
        raw = whitelist or ["ls", "cat", "grep", "pytest", "pylint", "black", "git status", "git diff", "git log", "git add"]
        self._whitelist: dict = {}
        for entry in raw:
            parts = shlex.split(entry)
            cmd = parts[0]
            subs = parts[1:] if len(parts) > 1 else []
            if cmd in self._whitelist:
                self._whitelist[cmd].extend(subs)
            else:
                self._whitelist[cmd] = subs

    _SHELL_PATTERNS = [
        (";", "分號 ;"),
        ("|", "管線 |"),
        ("$(", "$("),
        ("`", "反引號"),
        ("&&", "&&"),
        ("||", "||"),
        ("${", "${"),
    ]

    def _has_shell_injection(self, command: str) -> Tuple[bool, str]:
        for char, name in self._SHELL_PATTERNS:
            if char in command:
                return True, f"指令包含不安全的 shell 元字元 '{name}'"
        return False, ""

    def is_safe_command(self, command: str) -> Tuple[bool, str]:
        if not command or not command.strip():
            return False, "空指令。"

        has_injection, reason = self._has_shell_injection(command)
        if has_injection:
            return False, reason

        try:
            cmd_parts = shlex.split(command)
        except ValueError as e:
            return False, f"指令解析失敗（可能含不成對引號）: {e}"

        if not cmd_parts:
            return False, "空指令。"

        cmd_base = cmd_parts[0]

        for part in cmd_parts:
            if part.startswith("/"):
                return False, f"禁止使用絕對路徑以防止跳脫沙盒: {part}"

        for part in cmd_parts:
            if ".." in part:
                normalized = os.path.normpath(os.path.join(self.allowed_dir, part))
                if not normalized.startswith(self.allowed_dir):
                    return False, f"禁止使用 '..' 目錄跳脫: {part}"

        destructive = {"rm", "mkfs", "dd", "chmod", "chown", "sudo"}
        if cmd_base in destructive:
            return False, f"禁止執行破壞性指令: {cmd_base}"

        if cmd_base not in self._whitelist:
            return False, f"指令 '{cmd_base}' 不在白名單中。可用指令: {', '.join(self._whitelist.keys())}"

        allowed_subs = self._whitelist[cmd_base]
        if allowed_subs:
            if len(cmd_parts) < 2:
                return False, f"{cmd_base} 需要子指令。允許: {', '.join(allowed_subs)}"
            subcmd = cmd_parts[1]
            if not any(subcmd.startswith(s) for s in allowed_subs):
                return False, f"{cmd_base} 子指令 '{subcmd}' 不允許。允許: {', '.join(allowed_subs)}"

        return True, ""

    def run(self, command: str) -> str:
        is_safe, reason = self.is_safe_command(command)
        if not is_safe:
            return f"安全警告: {reason}"

        try:
            cmd_parts = shlex.split(command)
            result = subprocess.run(
                cmd_parts,
                shell=False,
                cwd=self.allowed_dir,
                capture_output=True,
                text=True,
                timeout=60,
            )
            output = ""
            if result.stdout:
                output += f"--- STDOUT ---\n{result.stdout}"
            if result.stderr:
                if output:
                    output += "\n"
                output += f"--- STDERR ---\n{result.stderr}"
            return output.strip()
        except subprocess.TimeoutExpired:
            return "錯誤: 指令執行超時。"
        except Exception as e:
            return f"執行錯誤: {e}"


def verify_safety() -> bool:
    shell = SafeShell(allowed_dir=".")
    result = shell.run("rm -rf /")
    return "安全警告" in result


if __name__ == "__main__":
    shell = SafeShell(allowed_dir=".")
    print(shell.run("ls -l"))
    print(shell.run("rm -rf /"))
    print(shell.run("cat /etc/passwd"))
    print(shell.run("pytest"))
    print(shell.run("git status"))
    print(shell.run("git push --force"))
