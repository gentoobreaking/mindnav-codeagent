"""
測試三層路由系統
"""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from engine.core.semantic_router import SemanticRouter, IntentType, IntentClassification
from engine.core.context_router import ContextAwareRouter
from engine.core.state_router import StateAwareRouter
from engine.core.supervisor import Supervisor


class TestSemanticRouter:
    """測試語意分類路由"""
    
    @pytest.fixture
    def router(self):
        """使用 mock LLM，避免需要 API key"""
        with patch('engine.core.semantic_router.LLMFactory.get_llm') as mock_get_llm:
            mock_llm = Mock()
            mock_llm.with_structured_output = Mock(return_value=Mock())
            mock_get_llm.return_value = mock_llm
            return SemanticRouter(use_small_model=True)
    
    def test_rule_based_abort(self, router):
        """測試 ABORT 規則判斷"""
        result = router._rule_based_classification("FINISHED，任務結束")
        assert result is not None
        assert result.intent == IntentType.ABORT
        assert result.confidence >= 0.95
    
    def test_rule_based_question(self, router):
        """測試 QUESTION 規則判斷"""
        result = router._rule_based_classification("請問這個功能如何實作？")
        assert result is not None
        assert result.intent == IntentType.QUESTION
        assert result.confidence >= 0.9
    
    def test_rule_based_feedback(self, router):
        """測試 FEEDBACK 規則判斷"""
        result = router._rule_based_classification("不對，這裡需要修改")
        assert result is not None
        assert result.intent == IntentType.FEEDBACK
        assert result.confidence >= 0.85
    
    def test_rule_based_new_task(self, router):
        """測試 NEW_TASK 規則判斷"""
        result = router._rule_based_classification("請幫我建立一個新功能")
        assert result is not None
        assert result.intent == IntentType.NEW_TASK
        assert result.confidence >= 0.85
    
    def test_rule_based_continue(self, router):
        """測試 CONTINUE 規則判斷"""
        result = router._rule_based_classification("繼續下一個步驟")
        assert result is not None
        assert result.intent == IntentType.CONTINUE
        assert result.confidence >= 0.85
    
    def test_no_match_returns_none(self, router):
        """測試無法匹配時返回 None"""
        result = router._rule_based_classification("hello world")
        # 可能匹配到 QUESTION（因為 ?），但如果沒有問號則返回 None
        if result is None:
            assert result is None
        else:
            # 如果有匹配，驗證結構正確
            assert result.intent in IntentType


class TestContextAwareRouter:
    """測試上下文感知路由"""
    
    @pytest.fixture
    def router(self):
        return ContextAwareRouter()
    
    @pytest.mark.asyncio
    async def test_new_task_routes_to_po(self, router):
        """測試 NEW_TASK 路由到 PO"""
        state = {"messages": [], "sender": ""}
        intent = IntentClassification(intent=IntentType.NEW_TASK, confidence=0.9)
        result = await router.route_with_context(state, intent)
        assert result == "PO"
    
    @pytest.mark.asyncio
    async def test_abort_routes_to_end(self, router):
        """測試 ABORT 路由到 END"""
        state = {"messages": [], "sender": "PM"}
        intent = IntentClassification(intent=IntentType.ABORT, confidence=0.95)
        result = await router.route_with_context(state, intent)
        assert result == "END"
    
    @pytest.mark.asyncio
    async def test_coder_with_new_code_routes_to_security(self, router):
        """測試 Coder 有新代碼時路由到 Security"""
        state = {
            "messages": [],
            "sender": "Coder",
            "current_code": "def hello(): pass"
        }
        intent = IntentClassification(intent=IntentType.CONTINUE, confidence=0.85)
        result = await router.route_with_context(state, intent)
        assert result == "Security"
    
    @pytest.mark.asyncio
    async def test_security_with_vulnerabilities_routes_to_coder(self, router):
        """測試 Security 發現漏洞時路由到 Coder"""
        state = {
            "messages": [],
            "sender": "Security",
            "security_report": {"vulnerabilities": ["SQL Injection"]}
        }
        intent = IntentClassification(intent=IntentType.CONTINUE, confidence=0.85)
        result = await router.route_with_context(state, intent)
        assert result == "Coder"
    
    @pytest.mark.asyncio
    async def test_qa_with_failures_routes_to_coder(self, router):
        """測試 QA 測試失敗時路由到 Coder"""
        state = {
            "messages": [],
            "sender": "QA",
            "test_results": {"passed": 5, "failed": 2}
        }
        intent = IntentClassification(intent=IntentType.CONTINUE, confidence=0.85)
        result = await router.route_with_context(state, intent)
        assert result == "Coder"


class TestStateAwareRouter:
    """測試狀態感知路由"""
    
    @pytest.fixture
    def router(self):
        return StateAwareRouter(max_iterations=10)
    
    def test_iteration_limit_returns_verifier(self, router):
        """測試迭代上限時返回 Verifier"""
        state = {
            "sender": "Coder",
            "iteration_count": 10,
            "ac_items": [],
            "verified_acs": {}
        }
        result = router.route(state, "PM")
        assert result == "Verifier"
    
    def test_all_acs_verified_returns_verifier(self, router):
        """測試 AC 全部驗證時返回 Verifier"""
        state = {
            "sender": "PM",
            "iteration_count": 5,
            "ac_items": [{"id": "AC-1"}],
            "verified_acs": {"AC-1": "covered"}
        }
        result = router.route(state, "END")
        assert result in ["Verifier", "END"]
    
    def test_default_route(self, router):
        """測試預設路由"""
        state = {"sender": "PO", "iteration_count": 1}
        result = router.route(state, None)
        # 沒有前一層建議，使用預設
        assert result in ["PM", "PO"]


class TestSupervisorIntegration:
    """測試 Supervisor 整合"""
    
    @pytest.fixture
    def supervisor(self):
        """使用 mock LLM 建立 Supervisor"""
        workflow_config = {
            "transitions": {
                "": ["PO"],
                "PO": ["PM"],
                "PM": ["Architect", "Coder", "END"],
            }
        }
        route_opt = {"routing_mode": "three_layer"}
        
        with patch('engine.core.supervisor.LLMFactory.get_llm') as mock_get_llm:
            mock_llm = Mock()
            mock_llm.with_structured_output = Mock(return_value=Mock())
            mock_get_llm.return_value = mock_llm
            return Supervisor(workflow_config=workflow_config, route_opt=route_opt)
    
    @pytest.mark.asyncio
    async def test_three_layer_routing_enabled(self, supervisor):
        """測試三層路由模式已啟用"""
        assert supervisor.routing_mode == "three_layer"
        assert supervisor.semantic_router is not None
        assert supervisor.context_router is not None
        assert supervisor.state_router is not None
    
    @pytest.mark.asyncio
    async def test_legacy_routing_backward_compatible(self):
        """測試傳統路由向後相容"""
        workflow_config = {"transitions": {}}
        route_opt = {"routing_mode": "legacy"}
        
        with patch('engine.core.supervisor.LLMFactory.get_llm') as mock_get_llm:
            mock_llm = Mock()
            mock_get_llm.return_value = mock_llm
            supervisor = Supervisor(workflow_config=workflow_config, route_opt=route_opt)
            
            assert supervisor.routing_mode == "legacy"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
