"""
測試覆蓋審查器

審查 QA 節點產出的測試結果。
"""

from typing import List
from engine.nodes.reviewers import Reviewer, ReviewResult, ReviewType


class TestCoverageReviewer(Reviewer):
    """測試覆蓋審查器"""

    def __init__(self, coverage_threshold: float = 0.8, min_tests: int = 1):
        """
        Args:
            coverage_threshold: 覆蓋率閾值（0.8 = 80%）
            min_tests: 最少測試數量
        """
        self.coverage_threshold = coverage_threshold
        self.min_tests = min_tests

    async def review(self, state: dict) -> ReviewResult:
        test_results = state.get("test_results", {})
        test_plan = state.get("test_plan", {})

        if not test_results:
            return ReviewResult(
                review_type=ReviewType.TEST_COVERAGE,
                passed=False,
                issues=["無測試結果"],
                feedback="請先執行測試"
            )

        issues = []

        # 提取數據
        passed_count = test_results.get("passed", 0)
        failed_count = test_results.get("failed", 0)
        skipped_count = test_results.get("skipped", 0)
        coverage = test_results.get("coverage", 0)
        total_tests = passed_count + failed_count + skipped_count

        # 檢查測試失敗
        if failed_count > 0:
            issues.append(f"🔴 {failed_count} 個測試失敗")

        # 檢查測試數量
        if total_tests < self.min_tests:
            issues.append(f"🔴 測試數量過少（{total_tests} < {self.min_tests}）")

        # 檢查覆蓋率
        if coverage < self.coverage_threshold:
            coverage_pct = coverage * 100
            threshold_pct = self.coverage_threshold * 100
            issues.append(f"🟡 測試覆蓋率過低: {coverage_pct:.1f}% < {threshold_pct:.0f}%")

        # 檢查跳過的測試
        if skipped_count > 0:
            issues.append(f"🟡 {skipped_count} 個測試被跳過")

        # 檢查測試計畫是否執行
        if test_plan:
            planned_tests = test_plan.get("unit_tests", []) + test_plan.get("integration_tests", [])
            if len(planned_tests) > total_tests:
                issues.append(f"🟡 部分計畫測試未執行（{total_tests}/{len(planned_tests)}）")

        # 判定是否通過
        passed = failed_count == 0 and total_tests >= self.min_tests

        # 生成建議
        suggestions = self._generate_suggestions(test_results)

        return ReviewResult(
            review_type=ReviewType.TEST_COVERAGE,
            passed=passed,
            issues=issues,
            feedback=self._format_feedback(test_results, passed, coverage),
            suggestions=suggestions
        )

    def _format_feedback(self, test_results: dict, passed: bool, coverage: float) -> str:
        """格式化反饋"""
        passed_count = test_results.get("passed", 0)
        failed_count = test_results.get("failed", 0)
        coverage_pct = coverage * 100

        status = "✅ 通過" if passed else "❌ 未通過"

        return f"{status}\n測試結果: {passed_count} passed, {failed_count} failed, {coverage_pct:.1f}% coverage"

    def _generate_suggestions(self, test_results: dict) -> List[str]:
        """生成改進建議"""
        suggestions = []

        failed_tests = test_results.get("failed_tests", [])
        if failed_tests:
            for test in failed_tests[:3]:  # 最多顯示 3 個
                suggestions.append(f"修復失敗測試: {test}")

        coverage = test_results.get("coverage", 0)
        if coverage < self.coverage_threshold:
            uncovered_areas = test_results.get("uncovered_areas", [])
            if uncovered_areas:
                suggestions.append(f"增加測試覆蓋: {', '.join(uncovered_areas[:3])}")

        return suggestions
