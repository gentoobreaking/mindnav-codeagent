"""
統一錯誤處理框架

功能：
- 錯誤分類（LLM、工具、驗、驗證、權限等）
- 自動重試策略
- 恢復策略選擇
- 錯誤升級機制
"""

import logging
import asyncio
from datetime import datetime
from enum import Enum
from typing import Dict, Any, Optional, Callable
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class ErrorCategory(Enum):
    """錯誤類別"""
    TRANSIENT = "transient"      # 暫時性，可重試
    PERMANENT = "permanent"      # 永久性，需人工介入
    PERMISSION = "permission"     # 權限問題，需請求授權
    VALIDATION = "validation"    # 驗證失敗，需重新規劃


class ErrorState(BaseModel):
    """錯誤狀態模型"""
    error_type: str = Field(description="錯誤類型")
    error_message: str = Field(description="錯誤訊息")
    error_source: str = Field(description="錯誤來源節點")
    error_category: ErrorCategory = Field(
        default=ErrorCategory.TRANSIENT,
        description="錯誤類別"
    )
    retry_count: int = Field(default=0, description="已重試次數")
    max_retries: int = Field(default=3, description="最大重試次數")
    last_retry_at: Optional[datetime] = Field(default=None, description="最後重試時間")
    recovery_strategy: Optional[str] = Field(default=None, description="恢復策略")
    recovery_target: Optional[str] = Field(default=None, description="恢復目標節點")
    escalation_level: int = Field(default=0, description="升級級別")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="額外元數據")

    class Config:
        use_enum_values = True

    def can_retry(self) -> bool:
        """檢查是否可以重試"""
        # Pydantic v2 use_enum_values 會存儲字串值
        category = self.error_category
        if category == ErrorCategory.PERMANENT.value:
            return False
        if category == ErrorCategory.PERMISSION.value:
            return False
        if isinstance(category, ErrorCategory):
            if category == ErrorCategory.PERMANENT:
                return False
            if category == ErrorCategory.PERMISSION:
                return False
        return self.retry_count < self.max_retries

    def increment_retry(self) -> 'ErrorState':
        """增加重試計數"""
        return ErrorState(
            error_type=self.error_type,
            error_message=self.error_message,
            error_source=self.error_source,
            error_category=self.error_category,
            retry_count=self.retry_count + 1,
            max_retries=self.max_retries,
            last_retry_at=datetime.now(),
            recovery_strategy=self.recovery_strategy,
            recovery_target=self.recovery_target,
            escalation_level=self.escalation_level,
            metadata=self.metadata,
        )


class ErrorHandler:
    """統一錯誤處理器"""

    # 錯誤類型到類別的映射
    ERROR_CATEGORY_MAP = {
        "llm_timeout": ErrorCategory.TRANSIENT,
        "llm_rate_limit": ErrorCategory.TRANSIENT,
        "llm_context_length": ErrorCategory.TRANSIENT,
        "llm_service_unavailable": ErrorCategory.TRANSIENT,
        "tool_execution_error": ErrorCategory.TRANSIENT,
        "validation_error": ErrorCategory.VALIDATION,
        "permission_denied": ErrorCategory.PERMISSION,
        "file_not_found": ErrorCategory.PERMANENT,
        "syntax_error": ErrorCategory.PERMANENT,
        "dependency_error": ErrorCategory.PERMANENT,
        "unknown": ErrorCategory.TRANSIENT,
    }

    # 恢復策略定義
    RECOVERY_STRATEGIES = {
        "llm_timeout": "retry_with_smaller_model",
        "llm_rate_limit": "exponential_backoff_retry",
        "llm_context_length": "truncate_and_retry",
        "llm_service_unavailable": "failover_to_fallback",
        "tool_execution_error": "retry_with_alternative_tool",
        "validation_error": "replan_task",
        "permission_denied": "request_permission",
        "file_not_found": "create_file_or_skip",
        "syntax_error": "fix_and_retry",
        "dependency_error": "install_and_retry",
        "unknown": "simple_retry",
    }

    # 各錯誤類型的最大重試次數
    MAX_RETRIES_MAP = {
        "llm_timeout": 3,
        "llm_rate_limit": 5,
        "llm_context_length": 2,
        "tool_execution_error": 2,
        "validation_error": 1,
        "permission_denied": 0,
        "file_not_found": 1,
        "syntax_error": 2,
        "dependency_error": 2,
        "unknown": 1,
    }

    # 重試延遲（秒）
    RETRY_DELAYS = {
        "llm_timeout": [1, 2, 5],
        "llm_rate_limit": [5, 15, 30, 60, 120],
        "llm_context_length": [0, 1],
        "tool_execution_error": [1, 2],
        "default": [0, 1, 2],
    }

    def __init__(self, max_retries_override: Optional[Dict[str, int]] = None):
        """
        初始化錯誤處理器
        
        Args:
            max_retries_override: 自定義重試次數映射
        """
        self.max_retries_map = {**self.MAX_RETRIES_MAP}
        if max_retries_override:
            self.max_retries_map.update(max_retries_override)

    def _classify_error(self, error: Exception) -> str:
        """
        分類錯誤類型
        
        Args:
            error: 異常物件
            
        Returns:
            錯誤類型字串
        """
        error_str = str(error).lower()
        error_type = type(error).__name__.lower()

        # LLM 相關錯誤
        if "timeout" in error_str or "timed out" in error_str:
            return "llm_timeout"

        if "rate limit" in error_str or "429" in error_str or "too many requests" in error_str:
            return "llm_rate_limit"

        if "context" in error_str and "length" in error_str:
            return "llm_context_length"

        if "service unavailable" in error_str or "503" in error_str:
            return "llm_service_unavailable"

        # 權限錯誤
        if "permission" in error_str or "denied" in error_str or "forbidden" in error_str or "403" in error_str:
            return "permission_denied"

        # 檔案錯誤
        if "not found" in error_str or "enoent" in error_str:
            return "file_not_found"

        # 驗證錯誤
        if "validation" in error_str or "invalid" in error_str:
            return "validation_error"

        # 語法錯誤
        if "syntax" in error_str or "parse" in error_str:
            return "syntax_error"

        # 依賴錯誤
        if "import" in error_str or "module" in error_str or "dependency" in error_str:
            return "dependency_error"

        # 工具執行錯誤（根據異常類型）
        if "tool" in error_type or "execution" in error_str:
            return "tool_execution_error"

        return "unknown"

    def _get_retry_delay(self, error_type: str, retry_count: int) -> float:
        """
        獲取重試延遲時間
        
        Args:
            error_type: 錯誤類型
            retry_count: 當前重試次數
            
        Returns:
            延遲秒數
        """
        delays = self.RETRY_DELAYS.get(error_type, self.RETRY_DELAYS["default"])
        if retry_count < len(delays):
            return delays[retry_count]
        return delays[-1] * 2  # 指數退避

    async def handle_error(
        self,
        state: Dict[str, Any],
        error: Exception,
        source_node: str,
    ) -> Dict[str, Any]:
        """
        處理錯誤並返回更新後的狀態
        
        Args:
            state: 當前狀態
            error: 異常物件
            source_node: 錯誤來源節點
            
        Returns:
            更新後的狀態
        """
        error_type = self._classify_error(error)
        error_category = self.ERROR_CATEGORY_MAP.get(error_type, ErrorCategory.TRANSIENT)
        max_retries = self.max_retries_map.get(error_type, 3)
        recovery_strategy = self.RECOVERY_STRATEGIES.get(error_type, "simple_retry")

        # 檢查是否有現有的錯誤狀態
        existing = state.get("error_state")
        if existing and isinstance(existing, ErrorState):
            if existing.error_type == error_type:
                # 同類錯誤，增加計數
                error_state = existing.increment_retry()
            else:
                # 不同類型的錯誤，建立新狀態
                error_state = ErrorState(
                    error_type=error_type,
                    error_message=str(error)[:500],
                    error_source=source_node,
                    error_category=error_category,
                    max_retries=max_retries,
                    recovery_strategy=recovery_strategy,
                    last_retry_at=datetime.now(),
                )
        else:
            # 建立新的錯誤狀態
            error_state = ErrorState(
                error_type=error_type,
                error_message=str(error)[:500],
                error_source=source_node,
                error_category=error_category,
                max_retries=max_retries,
                recovery_strategy=recovery_strategy,
                last_retry_at=datetime.now(),
            )

        # 決定恢復目標
        recovery_target = self._get_recovery_target(error_type, source_node)

        # 檢查是否需要升級
        if not error_state.can_retry():
            return await self._escalate(state, error_state)

        # 記錄日誌
        logger.warning(
            f"[ErrorHandler] {source_node} 發生 {error_type} 錯誤 "
            f"(retry {error_state.retry_count}/{error_state.max_retries}): {str(error)[:100]}"
        )

        return {
            "error_state": error_state,
            "recovery_target": recovery_target,
            "sender": "ErrorHandler",
        }

    async def _escalate(
        self,
        state: Dict[str, Any],
        error_state: ErrorState,
    ) -> Dict[str, Any]:
        """
        錯誤升級
        
        Args:
            state: 當前狀態
            error_state: 錯誤狀態
            
        Returns:
            更新後的狀態
        """
        escalation_level = error_state.escalation_level + 1

        logger.error(
            f"[ErrorHandler] 錯誤升級: {error_state.error_type} "
            f"from {error_state.error_source} (level {escalation_level})"
        )

        # 更新錯誤狀態
        updated_state = ErrorState(
            error_type=error_state.error_type,
            error_message=error_state.error_message,
            error_source=error_state.error_source,
            error_category=error_state.error_category,
            retry_count=error_state.retry_count,
            max_retries=error_state.max_retries,
            last_retry_at=error_state.last_retry_at,
            recovery_strategy=error_state.recovery_strategy,
            recovery_target="PM",  # 升級至 PM
            escalation_level=escalation_level,
            metadata=error_state.metadata,
        )

        return {
            "error_state": updated_state,
            "recovery_target": "PM",
            "sender": "ErrorHandler",
        }

    def _get_recovery_target(self, error_type: str, source_node: str) -> str:
        """
        決定恢復目標節點
        
        Args:
            error_type: 錯誤類型
            source_node: 錯誤來源節點
            
        Returns:
            恢復目標節點名稱
        """
        # LLM 相關錯誤：重試同一節點
        if error_type.startswith("llm_"):
            return source_node

        # 工具執行錯誤：重試同一節點
        if error_type == "tool_execution_error":
            return source_node

        # 驗證錯誤：回到 PM 重新規劃
        if error_type == "validation_error":
            return "PM"

        # 權限問題：回到 PM 請求授權
        if error_type == "permission_denied":
            return "PM"

        # 檔案不存在：回到 Coder 建立檔案
        if error_type == "file_not_found":
            return "Coder"

        # 語法錯誤：回到 Coder 修復
        if error_type == "syntax_error":
            return "Coder"

        # 依賴錯誤：回到 DevOps 安裝
        if error_type == "dependency_error":
            return "DevOps"

        return source_node

    async def execute_with_retry(
        self,
        func: Callable,
        state: Dict[str, Any],
        source_node: str,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        帶重試機制的執行函數
        
        Args:
            func: 要執行的異步函數
            state: 當前狀態
            source_node: 來源節點
            **kwargs: 函數參數
            
        Returns:
            執行結果或錯誤狀態
        """
        max_attempts = 3
        last_error = None

        for attempt in range(max_attempts):
            try:
                if asyncio.iscoroutinefunction(func):
                    result = await func(state, **kwargs)
                else:
                    result = func(state, **kwargs)
                return result
            except Exception as e:
                last_error = e
                error_type = self._classify_error(e)

                # 如果不是暫時性錯誤，直接拋出
                if self.ERROR_CATEGORY_MAP.get(error_type) != ErrorCategory.TRANSIENT:
                    break

                # 計算延遲並等待
                delay = self._get_retry_delay(error_type, attempt)
                logger.info(f"[ErrorHandler] {source_node} 第 {attempt+1} 次重試，等待 {delay} 秒...")
                await asyncio.sleep(delay)

        # 所有重試都失敗
        return await self.handle_error(state, last_error, source_node)


def create_error_handler_node():
    """建立 ErrorHandler 節點"""

    async def error_handler_node(state: Dict[str, Any]) -> Dict[str, Any]:
        """ErrorHandler 節點執行函數"""
        handler = ErrorHandler()
        error_state = state.get("error_state")

        if not error_state:
            logger.warning("[ErrorHandler] 收到空的錯誤狀態")
            return {
                "sender": "ErrorHandler",
                "recovery_target": "PM",
            }

        logger.info(
            f"[ErrorHandler] 處理 {error_state.error_type} 錯誤 "
            f"from {error_state.error_source}"
        )

        # 根據恢復策略執行對應邏輯
        recovery_target = error_state.recovery_target or "PM"

        return {
            "sender": "ErrorHandler",
            "recovery_target": recovery_target,
            "error_state": error_state,
        }

    return error_handler_node
