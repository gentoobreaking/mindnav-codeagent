"""
測試錯誤處理框架
"""

import pytest
import asyncio
from datetime import datetime
from unittest.mock import Mock, AsyncMock, patch
from engine.core.error_handling import (
    ErrorState,
    ErrorCategory,
    ErrorHandler,
    create_error_handler_node,
)


class TestErrorState:
    """測試 ErrorState 模型"""

    def test_error_state_creation(self):
        """測試錯誤狀態建立"""
        error_state = ErrorState(
            error_type="llm_timeout",
            error_message="Connection timed out after 30s",
            error_source="Coder",
        )
        
        assert error_state.error_type == "llm_timeout"
        assert error_state.error_category == ErrorCategory.TRANSIENT
        assert error_state.retry_count == 0
        assert error_state.max_retries == 3
        assert error_state.can_retry() is True

    def test_can_retry_transient(self):
        """測試暫時性錯誤可重試"""
        error_state = ErrorState(
            error_type="llm_timeout",
            error_message="Timeout",
            error_source="Coder",
            error_category=ErrorCategory.TRANSIENT,
            retry_count=2,
            max_retries=3,
        )
        assert error_state.can_retry() is True

    def test_cannot_retry_permanent(self):
        """測試永久性錯誤不可重試"""
        error_state = ErrorState(
            error_type="file_not_found",
            error_message="File not found",
            error_source="Coder",
            error_category=ErrorCategory.PERMANENT,
        )
        assert error_state.can_retry() is False

    def test_cannot_retry_permission(self):
        """測試權限錯誤不可重試"""
        error_state = ErrorState(
            error_type="permission_denied",
            error_message="Access denied",
            error_source="Coder",
            error_category=ErrorCategory.PERMISSION,
        )
        assert error_state.can_retry() is False

    def test_cannot_retry_exceeded_max(self):
        """測試超過最大重試次數"""
        error_state = ErrorState(
            error_type="llm_timeout",
            error_message="Timeout",
            error_source="Coder",
            error_category=ErrorCategory.TRANSIENT,
            retry_count=3,
            max_retries=3,
        )
        assert error_state.can_retry() is False

    def test_increment_retry(self):
        """測試增加重試計數"""
        error_state = ErrorState(
            error_type="llm_timeout",
            error_message="Timeout",
            error_source="Coder",
        )
        updated = error_state.increment_retry()
        
        assert updated.retry_count == 1
        assert updated.last_retry_at is not None
        assert error_state.retry_count == 0  # 原物件不變


class TestErrorHandler:
    """測試 ErrorHandler"""

    @pytest.fixture
    def handler(self):
        return ErrorHandler()

    def test_classify_timeout(self, handler):
        """測試分類 timeout 錯誤"""
        error = TimeoutError("Connection timed out")
        error_type = handler._classify_error(error)
        assert error_type == "llm_timeout"

    def test_classify_rate_limit(self, handler):
        """測試分類 rate limit 錯誤"""
        error = Exception("Rate limit exceeded: 429")
        error_type = handler._classify_error(error)
        assert error_type == "llm_rate_limit"

    def test_classify_permission(self, handler):
        """測試分類權限錯誤"""
        error = PermissionError("Permission denied")
        error_type = handler._classify_error(error)
        assert error_type == "permission_denied"

    def test_classify_file_not_found(self, handler):
        """測試分類檔案不存在"""
        error = FileNotFoundError("File not found: test.py")
        error_type = handler._classify_error(error)
        assert error_type == "file_not_found"

    def test_classify_unknown(self, handler):
        """測試分類未知錯誤"""
        error = RuntimeError("Some random error")
        error_type = handler._classify_error(error)
        assert error_type == "unknown"

    @pytest.mark.asyncio
    async def test_handle_error_first_occurrence(self, handler):
        """測試首次錯誤處理"""
        state = {"messages": []}
        error = TimeoutError("Connection timed out")
        
        result = await handler.handle_error(state, error, "Coder")
        
        assert result["sender"] == "ErrorHandler"
        assert result["error_state"].error_type == "llm_timeout"
        assert result["error_state"].error_source == "Coder"
        assert result["error_state"].retry_count == 0
        assert result["recovery_target"] == "Coder"

    @pytest.mark.asyncio
    async def test_handle_error_retry(self, handler):
        """測試重試錯誤處理"""
        existing_error = ErrorState(
            error_type="llm_timeout",
            error_message="Timeout",
            error_source="Coder",
            retry_count=1,
        )
        state = {"messages": [], "error_state": existing_error}
        error = TimeoutError("Connection timed out again")
        
        result = await handler.handle_error(state, error, "Coder")
        
        assert result["error_state"].retry_count == 2

    @pytest.mark.asyncio
    async def test_handle_error_escalation(self, handler):
        """測試錯誤升級"""
        existing_error = ErrorState(
            error_type="llm_timeout",
            error_message="Timeout",
            error_source="Coder",
            retry_count=3,
            max_retries=3,
        )
        state = {"messages": [], "error_state": existing_error}
        error = TimeoutError("Connection timed out again")
        
        result = await handler.handle_error(state, error, "Coder")
        
        assert result["recovery_target"] == "PM"
        assert result["error_state"].escalation_level == 1

    @pytest.mark.asyncio
    async def test_recovery_target_validation_error(self, handler):
        """測試驗證錯誤路由到 PM"""
        state = {"messages": []}
        error = ValueError("Invalid input")
        
        result = await handler.handle_error(state, error, "Coder")
        
        assert result["recovery_target"] == "PM"

    def test_get_retry_delay(self, handler):
        """測試獲取重試延遲"""
        delay0 = handler._get_retry_delay("llm_timeout", 0)
        delay1 = handler._get_retry_delay("llm_timeout", 1)
        delay2 = handler._get_retry_delay("llm_timeout", 2)
        
        assert delay0 == 1
        assert delay1 == 2
        assert delay2 == 5

    def test_get_retry_delay_rate_limit(self, handler):
        """測試 rate limit 的指數退避"""
        delays = [handler._get_retry_delay("llm_rate_limit", i) for i in range(5)]
        
        assert delays == [5, 15, 30, 60, 120]

    @pytest.mark.asyncio
    async def test_execute_with_retry_success(self, handler):
        """測試帶重試的成功執行"""
        call_count = 0
        
        async def successful_func(state, **kwargs):
            nonlocal call_count
            call_count += 1
            return {"result": "success", "sender": "Test"}
        
        state = {}
        result = await handler.execute_with_retry(successful_func, state, "Test")
        
        assert result["result"] == "success"
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_execute_with_retry_transient_failure(self, handler):
        """測試暫時性錯誤的重試"""
        call_count = 0
        
        async def failing_then_success(state, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise TimeoutError("Simulated timeout")
            return {"result": "success", "sender": "Test"}
        
        state = {}
        result = await handler.execute_with_retry(failing_then_success, state, "Test")
        
        assert result["result"] == "success"
        assert call_count == 2


class TestErrorHandlerNode:
    """測試 ErrorHandler 節點"""

    @pytest.mark.asyncio
    async def test_error_handler_node_with_error(self):
        """測試 ErrorHandler 節點處理錯誤"""
        node = create_error_handler_node()
        
        error_state = ErrorState(
            error_type="llm_timeout",
            error_message="Timeout",
            error_source="Coder",
            recovery_target="Coder",
        )
        
        state = {"error_state": error_state}
        result = await node(state)
        
        assert result["sender"] == "ErrorHandler"
        assert result["recovery_target"] == "Coder"

    @pytest.mark.asyncio
    async def test_error_handler_node_without_error(self):
        """測試 ErrorHandler 節點無錯誤狀態"""
        node = create_error_handler_node()
        
        state = {}
        result = await node(state)
        
        assert result["sender"] == "ErrorHandler"
        assert result["recovery_target"] == "PM"  # fallback


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
