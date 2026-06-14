"""
代碼品質審查器

審查 Coder 產出的代碼品質。
"""

import re
from typing import List, Callable
from engine.nodes.reviewers import Reviewer, ReviewResult, ReviewType


class CodeQualityReviewer(Reviewer):
    """代碼品質審查器"""

    def __init__(self):
        self.checks: List[Callable[[str], List[str]]] = [
            self._check_hardcoded_secrets,
            self._check_error_handling,
            self._check_type_hints,
            self._check_docstrings,
            self._check_complexity,
            self._check_naming_conventions,
        ]

    async def review(self, state: dict) -> ReviewResult:
        code = state.get("current_code", "")

        if not code or not code.strip():
            return ReviewResult(
                review_type=ReviewType.CODE_QUALITY,
                passed=True,
                feedback="無代碼需審查"
            )

        issues = []
        for check in self.checks:
            try:
                check_issues = check(code)
                issues.extend(check_issues)
            except Exception:
                continue

        # Critical issues 導致不通過
        critical_count = self._count_severity(issues, "critical")
        passed = critical_count == 0

        return ReviewResult(
            review_type=ReviewType.CODE_QUALITY,
            passed=passed,
            issues=issues,
            feedback=self._format_result(issues, passed)
        )

    def _check_hardcoded_secrets(self, code: str) -> List[str]:
        """檢查硬編碼密鑰"""
        issues = []
        patterns = [
            (r'password\s*=\s*["\'][^"\']+(["\'])', '硬編碼密碼', 'critical'),
            (r'api_key\s*=\s*["\'][^"\']+(["\'])', '硬編碼 API Key', 'critical'),
            (r'secret\s*=\s*["\'][^"\']+(["\'])', '硬編碼 Secret', 'critical'),
            (r'token\s*=\s*["\'][^"\']+(["\'])', '硬編碼 Token', 'critical'),
            (r'sk-[a-zA-Z0-9]{20,}', '疑似 OpenAI API Key', 'critical'),
        ]

        for pattern, desc, severity in patterns:
            if re.search(pattern, code, re.I):
                icon = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}[severity]
                issues.append(f"{icon} {desc}")

        return issues

    def _check_error_handling(self, code: str) -> List[str]:
        """檢查錯誤處理"""
        issues = []

        # 檢查是否有 try-except
        has_function = bool(re.search(r'def\s+\w+\s*\(', code))
        has_try = 'try:' in code

        if has_function and not has_try:
            issues.append("🟡 缺少錯誤處理 (try-except)")

        # 檢查 bare except
        if re.search(r'except\s*:', code):
            issues.append("🔴 使用 bare except（應指定異常類型）")

        # 檢查 pass in except
        if re.search(r'except.*:\s*pass', code):
            issues.append("🟠 靜默忽略異常")

        return issues

    def _check_type_hints(self, code: str) -> List[str]:
        """檢查類型註解"""
        issues = []

        # 計算有無 type hints 的函數
        func_defs = re.findall(r'def\s+(\w+)\s*\([^)]*\):', code)
        typed_funcs = re.findall(r'def\s+\w+\s*\([^)]*\)\s*->\s*\w+', code)

        if len(func_defs) > 0:
            missing_hints = len(func_defs) - len(typed_funcs)
            if missing_hints > 0:
                issues.append(f"🟡 {missing_hints} 個函數缺少返回值類型註解")

        return issues

    def _check_docstrings(self, code: str) -> List[str]:
        """檢查文檔字串"""
        issues = []

        # 計算有無 docstring 的函數
        func_count = len(re.findall(r'def\s+\w+\s*\(', code))
        docstring_count = len(re.findall(r'"""[\s\S]*?"""', code))

        if func_count > 2 and docstring_count < func_count // 2:
            issues.append(f"🟡 僅 {docstring_count}/{func_count} 函數有 docstring")

        return issues

    def _check_complexity(self, code: str) -> List[str]:
        """檢查代碼複雜度"""
        issues = []
        lines = code.split('\n')

        # 檢查過長函數
        in_function = False
        func_start = 0
        func_name = ""
        indent_level = 0

        for i, line in enumerate(lines):
            # 檢測函數開始
            match = re.match(r'^(def\s+(\w+))', line)
            if match:
                if in_function and i - func_start > 50:
                    issues.append(f"🟡 函數 '{func_name}' 過長 ({i - func_start} 行)")
                in_function = True
                func_start = i
                func_name = match.group(2)
                indent_level = len(line) - len(line.lstrip())

            # 檢測函數結束
            elif in_function and line.strip() and not line.startswith(' ' * (indent_level + 1)):
                if i - func_start > 50:
                    issues.append(f"🟡 函數 '{func_name}' 過長 ({i - func_start} 行)")
                in_function = False

        # 檢查過長行
        long_lines = [(i + 1, line) for i, line in enumerate(lines) if len(line) > 100]
        if len(long_lines) > 3:
            issues.append(f"🟡 {len(long_lines)} 行超過 100 字符")

        return issues

    def _check_naming_conventions(self, code: str) -> List[str]:
        """檢查命名規範"""
        issues = []

        # 檢查單字符變量（除迴圈變量外）
        single_char_vars = re.findall(r'\b([a-z])\s*=', code)
        common_loop_vars = {'i', 'j', 'k', 'x', 'y', 'z', 'n'}
        suspicious_vars = [v for v in single_char_vars if v not in common_loop_vars]

        if len(suspicious_vars) > 2:
            issues.append(f"🟡 發現 {len(suspicious_vars)} 個非慣用單字符變量")

        return issues

    def _format_result(self, issues: List[str], passed: bool) -> str:
        """格式化審查結果"""
        if passed and not issues:
            return "✅ 代碼品質審查通過"

        critical = self._count_severity(issues, "critical")
        high = self._count_severity(issues, "high")
        medium = self._count_severity(issues, "medium")

        status = "✅ 通過" if passed else "❌ 未通過"
        return f"{status} 發現 {len(issues)} 個問題（{critical} critical, {high} high, {medium} medium）"
