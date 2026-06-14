"""
TechSpec 審查器

審查 Architect 產出的技術規格。
"""

from typing import List
from engine.nodes.reviewers import Reviewer, ReviewResult, ReviewType
from engine.nodes.task_models import TechSpec


class TechSpecReviewer(Reviewer):
    """TechSpec 審查器"""

    async def review(self, state: dict) -> ReviewResult:
        tech_spec_data = state.get("tech_spec")

        if not tech_spec_data:
            return ReviewResult(
                review_type=ReviewType.TECH_SPEC,
                passed=False,
                issues=["TechSpec 不存在"],
                feedback="請先提交 TechSpec"
            )

        # 如果是 dict，嘗試轉換
        if isinstance(tech_spec_data, dict):
            try:
                tech_spec = TechSpec(**tech_spec_data)
            except Exception:
                tech_spec = tech_spec_data
        else:
            tech_spec = tech_spec_data

        issues = self._validate_tech_spec(tech_spec)

        passed = len(issues) == 0

        return ReviewResult(
            review_type=ReviewType.TECH_SPEC,
            passed=passed,
            issues=issues,
            feedback=self._generate_feedback(tech_spec, passed, issues)
        )

    def _validate_tech_spec(self, tech_spec) -> List[str]:
        """驗證 TechSpec 完整性"""
        issues = []

        # 檢查技術棧
        stack = getattr(tech_spec, "stack", None) or tech_spec.get("stack", [])
        if not stack:
            issues.append("🔴 技術棧 (stack) 為空，至少需要一個技術決策")
        else:
            for i, choice in enumerate(stack):
                selected = getattr(choice, "selected", None) or choice.get("selected", "")
                reason = getattr(choice, "reason", None) or choice.get("reason", "")
                if not selected.strip():
                    issues.append(f"🔴 技術領域 {i+1} 未選擇最終方案")
                if not reason.strip():
                    issues.append(f"🟡 技術領域 {i+1} 缺少選擇理由")

        # 檢查 rationale
        rationale = getattr(tech_spec, "rationale", None) or tech_spec.get("rationale", "")
        if not rationale.strip():
            issues.append("🔴 技術選型原則 (rationale) 為空")

        # 檢查 summary
        summary = getattr(tech_spec, "summary", None) or tech_spec.get("summary", "")
        if not summary.strip():
            issues.append("🔴 開發摘要 (summary) 為空")

        # 檢查風險緩解措施
        risks = getattr(tech_spec, "risks", None) or tech_spec.get("risks", [])
        for i, risk in enumerate(risks):
            mitigation = getattr(risk, "mitigation", None) or risk.get("mitigation", "")
            if not mitigation.strip():
                desc = getattr(risk, "description", None) or risk.get("description", "")
                issues.append(f"🟡 風險 '{desc[:50]}...' 缺少緩解措施")

        return issues

    def _generate_feedback(self, tech_spec, passed: bool, issues: List[str]) -> str:
        """生成反饋訊息"""
        if passed:
            stack = getattr(tech_spec, "stack", None) or tech_spec.get("stack", [])
            selected_items = []
            for c in stack:
                selected = getattr(c, "selected", None) or c.get("selected", "")
                selected_items.append(selected)
            return f"✅ TechSpec 審查通過\n技術棧: {', '.join(selected_items[:3])}"

        return f"❌ TechSpec 審查未通過\n發現問題:\n{self._format_issues(issues)}"
