"""
Security 節點 - 安全掃描與漏洞檢測
"""

import re
import logging
from datetime import datetime
from typing import Dict, Any, List
from langchain_core.messages import AIMessage
from engine.nodes.agent_models import (
    Vulnerability,
    SecurityReport,
    Severity
)

logger = logging.getLogger(__name__)

# OWASP Top 10 相關的檢測規則
SECURITY_PATTERNS = {
    # SQL Injection (CWE-89)
    "sql_injection": {
        "patterns": [
            (r'execute\s*\(\s*["\'][^"\']*\+', "可能的 SQL 注入：字串拼接"),
            (r'cursor\.execute\s*\(\s*["\']', "可能的 SQL 注入：直接傳入查詢"),
            (r'SELECT\s+.*\s+FROM\s+\w+\s+WHERE.*\+', "可能的 SQL 注入：查詢拼接"),
            (r'\.raw\s*\(\s*["\'][^"\']*\+', "可能的 SQL 注入：raw query"),
        ],
        "cwe": "CWE-89",
        "severity": Severity.CRITICAL,
        "recommendation": "使用參數化查詢，避免字串拼接"
    },
    
    # XSS (CWE-79)
    "xss": {
        "patterns": [
            (r'innerHTML\s*=', "可能的 XSS：innerHTML"),
            (r'dangerouslySetInnerHTML', "可能的 XSS：React dangerouslySetInnerHTML"),
            (r'document\.write\s*\(', "可能的 XSS：document.write"),
            (r'\.html\s*\(', "可能的 XSS：jQuery .html()"),
        ],
        "cwe": "CWE-79",
        "severity": Severity.HIGH,
        "recommendation": "使用 textContent 或 sanitize 函數"
    },
    
    # Command Injection (CWE-78)
    "command_injection": {
        "patterns": [
            (r'subprocess\..*\([^)]*shell\s*=\s*True', "可能的命令注入：shell=True"),
            (r'os\.system\s*\(', "可能的命令注入：os.system"),
            (r'os\.popen\s*\(', "可能的命令注入：os.popen"),
            (r'eval\s*\(', "可能的代碼注入：eval()"),
            (r'exec\s*\(', "可能的代碼注入：exec()"),
        ],
        "cwe": "CWE-78",
        "severity": Severity.CRITICAL,
        "recommendation": "使用 shell=False 並傳遞列表"
    },
    
    # Path Traversal (CWE-22)
    "path_traversal": {
        "patterns": [
            (r'open\s*\([^)]*\+', "可能的路徑遍歷：open() 字串拼接"),
            (r'\.\.\/', "可能的路徑遍歷：../"),
            (r'sendfile\s*\([^)]*\+', "可能的路徑遍歷：sendfile"),
        ],
        "cwe": "CWE-22",
        "severity": Severity.HIGH,
        "recommendation": "驗證路徑，使用白名單"
    },
    
    # Hardcoded Secrets (CWE-798)
    "hardcoded_secrets": {
        "patterns": [
            (r'password\s*=\s*["\'][^"\']+["\']', "可能的硬編碼密碼"),
            (r'api_key\s*=\s*["\'][^"\']+["\']', "可能的硬編碼 API Key"),
            (r'secret\s*=\s*["\'][^"\']+["\']', "可能的硬編碼 Secret"),
            (r'token\s*=\s*["\'][^"\']+["\']', "可能的硬編碼 Token"),
        ],
        "cwe": "CWE-798",
        "severity": Severity.HIGH,
        "recommendation": "使用環境變數或密鑰管理服務"
    },
    
    # Insecure Deserialization (CWE-502)
    "insecure_deserialization": {
        "patterns": [
            (r'pickle\.loads?\s*\(', "不安全的反序列化：pickle"),
            (r'yaml\.load\s*\([^)]*\)', "不安全的反序列化：yaml.load"),
            (r'marshal\.loads?\s*\(', "不安全的反序列化：marshal"),
        ],
        "cwe": "CWE-502",
        "severity": Severity.HIGH,
        "recommendation": "使用 JSON 或安全的序列化方式"
    },
    
    # SSRF (CWE-918)
    "ssrf": {
        "patterns": [
            (r'requests\.(get|post)\s*\([^)]*\+', "可能的 SSRF：字串拼接"),
            (r'urllib\.request\.urlopen\s*\([^)]*\+', "可能的 SSRF：字串拼接"),
            (r'curl\s+', "可能的 SSRF：curl 調用"),
        ],
        "cwe": "CWE-918",
        "severity": Severity.HIGH,
        "recommendation": "驗證 URL，使用白名單"
    },
    
    # Weak Cryptography (CWE-327)
    "weak_crypto": {
        "patterns": [
            (r'MD5\s*\(', "弱加密：MD5"),
            (r'SHA1\s*\(', "弱加密：SHA1"),
            (r'DES\s*\(', "弱加密：DES"),
            (r'RC4\s*\(', "弱加密：RC4"),
        ],
        "cwe": "CWE-327",
        "severity": Severity.MEDIUM,
        "recommendation": "使用 SHA-256+ 或 AES-256"
    },
    
    # Debug Mode (CWE-215)
    "debug_mode": {
        "patterns": [
            (r'DEBUG\s*=\s*True', "生產環境開啟 Debug 模式"),
            (r'app\.run\s*\([^)]*debug\s*=\s*True', "Flask Debug 模式"),
        ],
        "cwe": "CWE-215",
        "severity": Severity.MEDIUM,
        "recommendation": "生產環境關閉 Debug 模式"
    },
    
    # Log Injection (CWE-93)
    "log_injection": {
        "patterns": [
            (r'logger\.\w+\s*\([^)]*\+', "可能的日誌注入：字串拼接"),
            (r'print\s*\([^)]*\+', "可能的日誌注入：print"),
        ],
        "cwe": "CWE-93",
        "severity": Severity.LOW,
        "recommendation": "使用參數化日誌"
    }
}


def _scan_code(code: str) -> List[Vulnerability]:
    """掃描代碼中的安全漏洞"""
    vulnerabilities = []
    lines = code.split('\n')
    
    for vuln_type, vuln_info in SECURITY_PATTERNS.items():
        for pattern_info in vuln_info["patterns"]:
            # 處理 tuple 或 compiled pattern
            if isinstance(pattern_info, tuple):
                pattern, description = pattern_info
                flags = re.IGNORECASE
            else:
                pattern = pattern_info
                description = f"匹配規則: {pattern}"
                flags = re.IGNORECASE
            
            # 全代碼掃描（多行模式）
            try:
                matches = list(re.finditer(pattern, code, flags | re.MULTILINE))
                for match in matches:
                    # 找到行號
                    start_pos = match.start()
                    line_num = code[:start_pos].count('\n') + 1
                    
                    vulnerabilities.append(Vulnerability(
                        type=vuln_type.replace("_", " ").title(),
                        severity=vuln_info["severity"],
                        location=f"line {line_num}",
                        description=description,
                        recommendation=vuln_info["recommendation"],
                        cwe_id=vuln_info["cwe"]
                    ))
            except Exception as e:
                logger.debug(f"[Security] Pattern match error: {e}")
    
    return vulnerabilities


def _format_vulnerability(v: Vulnerability, index: int) -> str:
    """格式化單個漏洞"""
    severity_emoji = {
        Severity.CRITICAL: "🔴",
        Severity.HIGH: "🟠",
        Severity.MEDIUM: "🟡",
        Severity.LOW: "🔵",
        Severity.INFO: "⚪"
    }
    emoji = severity_emoji.get(v.severity, "⚪")
    return f"""{index + 1}. {emoji} **{v.type}** ({v.severity.value.upper()})
   - 位置: {v.location}
   - 描述: {v.description}
   - CWE: {v.cwe_id or 'N/A'}
   - 修復: {v.recommendation}"""


def _format_security_report(report: SecurityReport) -> str:
    """格式化安全報告"""
    if not report.vulnerabilities:
        return """# 安全掃描報告

✅ **未發現安全漏洞**

掃描時間: {timestamp}
""".format(timestamp=report.scan_timestamp.strftime("%Y-%m-%d %H:%M:%S"))
    
    # 按嚴重程度排序
    severity_order = {
        Severity.CRITICAL: 0,
        Severity.HIGH: 1,
        Severity.MEDIUM: 2,
        Severity.LOW: 3,
        Severity.INFO: 4
    }
    
    sorted_vulns = sorted(
        report.vulnerabilities,
        key=lambda v: severity_order.get(v.severity, 999)
    )
    
    # 統計
    critical = sum(1 for v in sorted_vulns if v.severity == Severity.CRITICAL)
    high = sum(1 for v in sorted_vulns if v.severity == Severity.HIGH)
    medium = sum(1 for v in sorted_vulns if v.severity == Severity.MEDIUM)
    low = sum(1 for v in sorted_vulns if v.severity == Severity.LOW)
    
    vuln_list = "\n".join([
        _format_vulnerability(v, i) for i, v in enumerate(sorted_vulns)
    ])
    
    return f"""# 安全掃描報告

## 摘要
- 總計: {len(sorted_vulns)} 個漏洞
- 🔴 Critical: {critical}
- 🟠 High: {high}
- 🟡 Medium: {medium}
- 🔵 Low: {low}

## 詳細列表

{vuln_list}

掃描時間: {report.scan_timestamp.strftime("%Y-%m-%d %H:%M:%S")}
"""


def create_security_node(config, llm):
    """創建 Security 節點"""
    
    async def security_node_func(state: Dict[str, Any]) -> Dict[str, Any]:
        """Security 節點 - 安全掃描"""
        
        # 獲取待掃描的代碼
        current_code = state.get("current_code", "")
        
        if not current_code:
            return {
                "messages": [AIMessage(content="⚠️ 缺少待掃描的代碼")],
                "sender": "Security"
            }
        
        try:
            # 執行安全掃描
            vulnerabilities = _scan_code(current_code)
            
            # 判斷是否通過
            passed = len([v for v in vulnerabilities if v.severity in (Severity.CRITICAL, Severity.HIGH)]) == 0
            
            # 生成報告
            report = SecurityReport(
                vulnerabilities=vulnerabilities,
                scan_timestamp=datetime.now(),
                passed=passed,
                summary=f"發現 {len(vulnerabilities)} 個潛在問題"
            )
            
            # 格式化輸出
            output_text = _format_security_report(report)
            
            return {
                "messages": [AIMessage(content=output_text)],
                "sender": "Security",
                "security_report": report.model_dump()
            }
            
        except Exception as e:
            logger.error(f"[Security] 掃描失敗: {e}")
            return {
                "messages": [AIMessage(content=f"❌ 安全掃描失敗: {str(e)}")],
                "sender": "Security"
            }
    
    return security_node_func
