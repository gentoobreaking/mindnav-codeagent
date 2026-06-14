"""
文件完整性審查器

審查 Doc 節點產出的文件。
"""

from typing import List
from engine.nodes.reviewers import Reviewer, ReviewResult, ReviewType


class DocumentationReviewer(Reviewer):
    """文件完整性審查器"""

    def __init__(self, required_docs: List[str] = None):
        """
        Args:
            required_docs: 必備文件清單（如 ["README", "API", "CHANGELOG"]）
        """
        self.required_docs = required_docs or ["README", "API", "CHANGELOG"]
        self.required_readme_sections = ["安裝", "使用", "API"]

    async def review(self, state: dict) -> ReviewResult:
        docs = state.get("docs", "")
        tech_spec = state.get("tech_spec", "")

        issues = []

        # 檢查必備文件
        for doc_name in self.required_docs:
            if doc_name not in docs:
                issues.append(f"🟡 缺少 {doc_name} 文件")

        # 檢查 README 段落
        issues.extend(self._check_readme_sections(docs))

        # 檢查 API 文件完整性
        issues.extend(self._check_api_docs(docs, state))

        # 檢查 CHANGELOG 格式
        issues.extend(self._check_changelog(docs))

        # 檢查技術規格對應
        if tech_spec and "Architecture" not in docs:
            issues.append("🟡 缺少 Architecture 文件（技術規格已存在）")

        # 判定是否通過
        passed = len([i for i in issues if i.startswith("🔴")]) == 0

        # 生成建議
        suggestions = self._generate_suggestions(issues)

        return ReviewResult(
            review_type=ReviewType.DOCUMENTATION,
            passed=passed,
            issues=issues,
            feedback=f"{'✅' if passed else '⚠️'} 文件審查完成，發現 {len(issues)} 個建議",
            suggestions=suggestions
        )

    def _check_readme_sections(self, docs: str) -> List[str]:
        """檢查 README 必備段落"""
        issues = []

        if "README" not in docs:
            return issues

        # 提取 README 部分
        readme_start = docs.find("README")
        readme_end = docs.find("\n\n# ", readme_start + 1)
        if readme_end == -1:
            readme_end = len(docs)
        readme_content = docs[readme_start:readme_end]

        # 檢查必備段落
        for section in self.required_readme_sections:
            if section not in readme_content and section.lower() not in readme_content:
                issues.append(f"🟡 README 缺少 '{section}' 段落")

        return issues

    def _check_api_docs(self, docs: str, state: dict) -> List[str]:
        """檢查 API 文件完整性"""
        issues = []

        if "API" not in docs:
            return issues

        # 提取 API 部分
        api_start = docs.find("API")
        api_end = docs.find("\n\n# ", api_start + 1)
        if api_end == -1:
            api_end = len(docs)
        api_content = docs[api_start:api_end]

        # 檢查是否有端點描述
        if state.get("current_code"):
            # 如果有代碼，檢查是否記錄了函數
            import re
            functions = re.findall(r'def\s+(\w+)\s*\(', state.get("current_code", ""))
            if functions and "端點" not in api_content and "Endpoint" not in api_content:
                issues.append(f"🟡 API 文件缺少端點描述（代碼中有 {len(functions)} 個函數）")

        return issues

    def _check_changelog(self, docs: str) -> List[str]:
        """檢查 CHANGELOG 格式"""
        issues = []

        if "CHANGELOG" not in docs:
            return issues

        # 提取 CHANGELOG 部分
        changelog_start = docs.find("CHANGELOG")
        changelog_end = docs.find("\n\n# ", changelog_start + 1)
        if changelog_end == -1:
            changelog_end = len(docs)
        changelog_content = docs[changelog_start:changelog_end]

        # 檢查是否有版本號
        import re
        version_pattern = r'\d+\.\d+\.\d+'
        if not re.search(version_pattern, changelog_content):
            issues.append("🟡 CHANGELOG 缺少版本號（如 1.0.0）")

        # 檢查是否有日期
        date_pattern = r'\d{4}-\d{2}-\d{2}'
        if not re.search(date_pattern, changelog_content):
            issues.append("🟡 CHANGELOG 缺少日期標記")

        return issues

    def _generate_suggestions(self, issues: List[str]) -> List[str]:
        """生成改進建議"""
        suggestions = []

        for issue in issues:
            if "缺少 README" in issue:
                suggestions.append("添加 README.md，包含安裝、使用、API 段落")
            elif "缺少 API" in issue:
                suggestions.append("添加 API.md，記錄所有端點")
            elif "缺少 CHANGELOG" in issue:
                suggestions.append("添加 CHANGELOG.md，記錄版本變更")
            elif "README 缺少" in issue:
                suggestions.append("補充 README 缺失段落")

        return suggestions[:5]  # 最多 5 條建議
