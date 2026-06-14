"""
安全審查器

審查 Security 節點產出的安全報告。
"""

from typing import List
from engine.nodes.reviewers import Reviewer, ReviewResult, ReviewType


class SecurityReviewer(Reviewer):
    """安全審查器"""

    def __init__(self, fail_on_high: bool = True):
        """
        Args:
            fail_on_high: 若為 True，high severity 也會導致不通過
        """
        self.fail_on_high = fail_on_high

    async def review(self, state: dict) -> ReviewResult:
        security_report = state.get("security_report", {})

        if not security_report:
            return ReviewResult(
                review_type=ReviewType.SECURITY,
                passed=True,
                feedback="無安全報告需審查"
            )

        vulnerabilities = security_report.get("vulnerabilities", [])

        if not vulnerabilities:
            return ReviewResult(
                review_type=ReviewType.SECURITY,
                passed=True,
                feedback="✅ 安全掃描通過，未發現漏洞"
            )

        issues = []
        critical_count = 0
        high_count = 0

        severity_icons = {
            "critical": "🔴",
            "high": "🟠",
            "medium": "🟡",
            "low": "🟢"
        }

        for v in vulnerabilities:
            severity = v.get("severity", "low").lower()
            icon = severity_icons.get(severity, "⚪")

            vuln_type = v.get("type", "Unknown")
            location = v.get("location", "unknown")
            desc = v.get("description", "")[:50]

            issues.append(f"{icon} {vuln_type} @ {location}: {desc}")

            if severity == "critical":
                critical_count += 1
            elif severity == "high":
                high_count += 1

        # 判定是否通過
        passed = critical_count == 0 and (not self.fail_on_high or high_count == 0)

        # 生成建議
        suggestions = self._generate_suggestions(vulnerabilities)

        return ReviewResult(
            review_type=ReviewType.SECURITY,
            passed=passed,
            issues=issues,
            feedback=self._generate_feedback(vulnerabilities, passed, critical_count, high_count),
            suggestions=suggestions
        )

    def _generate_feedback(self, vulnerabilities: List[dict], passed: bool,
                          critical: int, high: int) -> str:
        """生成反饋訊息"""
        total = len(vulnerabilities)

        if passed:
            return f"✅ 安全審查通過（發現 {total} 個中低風險漏洞）"

        return f"❌ 安全審查未通過\n發現 {total} 個漏洞（{critical} critical, {high} high）\n請返回 Coder 修復"

    def _generate_suggestions(self, vulnerabilities: List[dict]) -> List[str]:
        """生成修復建議"""
        suggestions = []

        for v in vulnerabilities:
            severity = v.get("severity", "low").lower()
            if severity in ("critical", "high"):
                vuln_type = v.get("type", "")
                recommendation = v.get("recommendation", "")

                if recommendation:
                    suggestions.append(f"[{vuln_type}] {recommendation}")

        # 去重
        return list(set(suggestions))[:5]  # 最多 5 條建議
