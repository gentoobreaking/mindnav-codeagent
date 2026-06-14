import re
import logging
import os
from typing import Dict, Any, List, Tuple
from engine.security import SafeShell
from engine.config_loader import ConfigLoader

logger = logging.getLogger(__name__)

class SkillsGuard:
    # Patterns for sensitive information
    SECRET_PATTERNS = [
        r"(?i)api_key[:=]\s*['\"]?[a-zA-Z0-9\-_]{20,}['\"]?",
        r"(?i)token[:=]\s*['\"]?[a-zA-Z0-9\-_]{20,}['\"]?",
        r"(?i)password[:=]\s*['\"]?[a-zA-Z0-9\-_]{8,}['\"]?",
        r"(?i)secret[:=]\s*['\"]?[a-zA-Z0-9\-_]{20,}['\"]?",
    ]

    # Patterns for high-risk operations not already covered by SafeShell base commands
    DANGEROUS_PATTERNS = [
        r"curl\s+.*\|\s*sh",
        r"wget\s+.*-O\s+.*\|\s*sh",
        r"chmod\s+777",
        r"chown\s+root:root",
        r"> /etc/",
        r"rm\s+-rf\s+/",
    ]

    @classmethod
    def scan_content(cls, content: str) -> Tuple[str, List[str]]:
        """
        Scans skill content for security risks.
        Returns (status, reasons) where status is 'pass', 'warn', or 'block'.
        """
        reasons = []
        status = "pass"

        # 1. Check for hardcoded secrets
        for pattern in cls.SECRET_PATTERNS:
            if re.search(pattern, content):
                reasons.append(f"可能包含硬編碼的密鑰或密碼 (模式: {pattern})")
                status = "block"

        # 2. Check for dangerous patterns
        for pattern in cls.DANGEROUS_PATTERNS:
            if re.search(pattern, content):
                reasons.append(f"包含危險的操作模式 (模式: {pattern})")
                status = "block"

        # 3. Use SafeShell logic for command checking
        # We simulate a SafeShell environment to reuse its is_safe_command logic
        shell = SafeShell(allowed_dir=".")
        
        # Extract potential commands from markdown code blocks or steps
        # This is a heuristic approach
        potential_commands = re.findall(r"`{1,3}(.*?)`{1,3}", content, re.DOTALL)
        for cmd_block in potential_commands:
            for line in cmd_block.split("\n"):
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                
                # Check base destructive patterns from SafeShell (rm, mkfs, dd, sudo, etc.)
                is_safe, reason = shell.is_safe_command(line)
                if not is_safe:
                    reasons.append(f"不安全的指令: {line} ({reason})")
                    status = "block"

        return status, reasons

    @classmethod
    def scan_file(cls, path: str) -> Tuple[str, List[str]]:
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            return cls.scan_content(content)
        except Exception as e:
            logger.error(f"Failed to scan file {path}: {e}")
            return "block", [f"文件讀取失敗: {e}"]
