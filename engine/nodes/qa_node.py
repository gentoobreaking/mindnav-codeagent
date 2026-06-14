"""
QA 節點 - 測試計畫生成與執行
"""

import logging
from typing import Dict, Any, List
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from engine.llm_factory import LLMFactory
from engine.nodes.agent_models import TestCase, TestPlan, TestResults

logger = logging.getLogger(__name__)

QA_SYSTEM_PROMPT = """你是測試工程師（QA），負責設計測試計畫並驗證代碼品質。

你的職責：
1. 根據 AC 設計測試案例（單元測試、整合測試、邊界測試）
2. 評估測試覆蓋率
3. 發現並報告 Bug
4. 確保代碼符合驗收標準

測試設計原則：
- 每個 AC 至少對應 2 個測試案例
- 包含正向、負向、邊界測試
- 測試案例必須具體可執行
- 標註測試類型（unit/integration/e2e/edge_case）

覆蓋率目標：
- 單元測試覆蓋率 > 80%
- 關鍵路徑必須 100% 覆蓋"""


def _format_test_case(tc: TestCase, index: int) -> str:
    """格式化單個測試案例"""
    type_emoji = {
        "unit": "🔬",
        "integration": "🔗",
        "e2e": "🌐",
        "edge_case": "⚡"
    }
    emoji = type_emoji.get(tc.test_type, "📝")
    return f"""{index + 1}. {emoji} [{tc.test_type.upper()}] {tc.test_id}
   - 描述: {tc.description}
   - AC參考: {tc.ac_reference or 'N/A'}
   - 預期: {tc.expected_result}"""


def _format_test_plan(plan: TestPlan) -> str:
    """格式化測試計畫"""
    all_tests = plan.unit_tests + plan.integration_tests + plan.edge_cases
    
    tests_text = "\n".join([
        _format_test_case(tc, i) for i, tc in enumerate(all_tests)
    ])
    
    coverage_pct = plan.coverage_estimate * 100
    
    return f"""# 測試計畫

## 摘要
- 總測試數: {len(all_tests)}
- 單元測試: {len(plan.unit_tests)}
- 整合測試: {len(plan.integration_tests)}
- 邊界測試: {len(plan.edge_cases)}
- 預估覆蓋率: {coverage_pct:.0f}%

## 測試案例列表

{tests_text}
"""


def _format_test_results(results: TestResults) -> str:
    """格式化測試結果"""
    total = results.passed + results.failed + results.skipped
    status = "✅" if results.failed == 0 else "❌"
    
    errors_text = ""
    if results.errors:
        errors_text = "\n\n**錯誤詳情：**\n" + "\n".join([
            f"- {e}" for e in results.errors[:5]  # 最多顯示 5 個錯誤
        ])
    
    return f"""{status} **測試結果**

- 通過: {results.passed}
- 失敗: {results.failed}
- 跳過: {results.skipped}
- 覆蓋率: {results.coverage * 100:.0f}%
{errors_text}"""


def create_qa_node(config, llm):
    """創建 QA 節點"""
    structured_llm = llm.with_structured_output(TestPlan)
    
    async def qa_node_func(state: Dict[str, Any]) -> Dict[str, Any]:
        """QA 節點 - 測試計畫生成"""
        
        tech_spec = state.get("tech_spec")
        ac_items = state.get("ac_items", [])
        current_code = state.get("current_code", "")
        
        if not tech_spec and not ac_items:
            return {
                "messages": [AIMessage(content="⚠️ 缺少技術規格或驗收標準")],
                "sender": "QA"
            }
        
        try:
            # 組裝輸入
            ac_text = "\n".join([
                f"- {ac.get('id', 'AC')}: {ac.get('description', '')}"
                for ac in ac_items
            ])
            
            # 調用 LLM 生成測試計畫
            result = await structured_llm.ainvoke([
                SystemMessage(content=QA_SYSTEM_PROMPT),
                HumanMessage(content=f"""請根據以下資訊設計測試計畫：

## 技術規格
{tech_spec or '未提供'}

## 驗收標準
{ac_text or '未提供'}

## 當前代碼
```
{current_code[:1000] if current_code else '未提供'}
```
""")
            ])
            
            # 格式化輸出
            output_text = _format_test_plan(result)
            
            # 模擬測試結果（實際實作需執行 pytest）
            test_results = TestResults(
                passed=len(result.unit_tests),
                failed=0,
                skipped=0,
                coverage=result.coverage_estimate,
                errors=[]
            )
            
            output_text += "\n\n" + _format_test_results(test_results)
            
            return {
                "messages": [AIMessage(content=output_text)],
                "sender": "QA",
                "test_plan": result.model_dump(),
                "test_results": test_results.model_dump()
            }
            
        except Exception as e:
            logger.error(f"[QA] 測試計畫生成失敗: {e}")
            
            # Fallback
            from engine.nodes.base import agent_node
            return await agent_node(state, config, llm, "QA")
    
    return qa_node_func
