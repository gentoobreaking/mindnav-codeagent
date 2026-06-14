"""
狀態感知路由器
基於全局狀態的路由決策

核心邏輯：
- 迭代上限檢查
- AC 驗證狀態檢查
- 錯誤狀態處理
- 可覆蓋前一層路由結果
"""

import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class StateAwareRouter:
    """
    基於狀態的路由決策
    
    優先級：
    1. 迭代上限 → 強制結束或回 PM
    2. AC 驗證 → 檢查是否全部通過
    3. 錯誤狀態 → 升級或重試
    4. 正常流程 → 使用前一層路由結果
    """
    
    # 預設迭代上限
    DEFAULT_MAX_ITERATIONS = 10
    
    # 各節點的預設下一步
    DEFAULT_ROUTES = {
        "": "PO",
        "PO": "PM",
        "PM": "Architect",
        "Architect": "Coder",
        "Coder": "Security",
        "Security": "QA",
        "QA": "PM",
        "Doc": "PM",
        "Researcher": "PM",
        "DevOps": "PM",
        "Verifier": "PM",
        "ReviewGate": "PM",
    }
    
    def __init__(self, max_iterations: Optional[int] = None):
        """
        初始化狀態路由器
        
        Args:
            max_iterations: 最大迭代次數（None 則從 state 讀取）
        """
        self.max_iterations = max_iterations or self.DEFAULT_MAX_ITERATIONS
    
    def _get_max_iterations(self, state: Dict[str, Any]) -> int:
        """取得當前迭代上限（支援動態調整）"""
        return state.get("max_iterations", self.max_iterations)
    
    def _all_acs_verified(self, state: Dict[str, Any]) -> bool:
        """
        檢查是否所有 AC 都已驗證
        
        Args:
            state: 當前狀態
            
        Returns:
            True 如果所有 AC 都已覆蓋
        """
        ac_items = state.get("ac_items", [])
        if not ac_items:
            return True
        
        verified_acs = state.get("verified_acs", {})
        
        for ac in ac_items:
            if isinstance(ac, dict):
                ac_id = ac.get("id", str(ac))
            else:
                ac_id = getattr(ac, "id", str(ac))
            
            if verified_acs.get(ac_id) != "covered":
                return False
        
        return True
    
    def _handle_error_state(self, state: Dict[str, Any]) -> Optional[str]:
        """
        處理錯誤狀態
        
        Args:
            state: 當前狀態
            
        Returns:
            錯誤處理路由，無錯誤則返回 None
        """
        error_state = state.get("error_state")
        
        if not error_state:
            return None
        
        # 如果是 ErrorState 物件
        if isinstance(error_state, ErrorState):
            retry_count = error_state.retry_count
            max_retries = error_state.max_retries
            recovery_target = error_state.recovery_target
        # 如果是字典
        elif isinstance(error_state, dict):
            retry_count = error_state.get("retry_count", 0)
            max_retries = error_state.get("max_retries", 3)
            recovery_target = error_state.get("recovery_target")
        else:
            return None
        
        # 檢查重試上限
        if retry_count >= max_retries:
            logger.warning(f"[StateRouter] 錯誤重試上限 ({max_retries})，升級至 PM")
            return "PM"
        
        # 返回恢復目標
        if recovery_target:
            logger.info(f"[StateRouter] 錯誤恢復 → {recovery_target} (retry={retry_count+1}/{max_retries})")
            return recovery_target
        
        return None
    
    def route(
        self,
        state: Dict[str, Any],
        proposed_next: Optional[str] = None
    ) -> str:
        """
        根據狀態決定路由（可覆蓋前一層結果）
        
        Args:
            state: 當前狀態
            proposed_next: 前一層路由建議（可被覆蓋）
            
        Returns:
            最終的下一個節點名稱
        """
        sender = state.get("sender", "")
        iteration = state.get("iteration_count", 0)
        max_iter = self._get_max_iterations(state)
        
        # ========== 1. 迭代上限檢查（最高優先級）==========
        if iteration >= max_iter:
            if self._all_acs_verified(state):
                logger.info(f"[StateRouter] 迭代上限 {iteration}/{max_iter}，AC 全部通過 → Verifier")
                return "Verifier"
            
            if sender == "Verifier":
                logger.info(f"[StateRouter] 迭代上限且 Verifier 已檢查 → PM")
                return "PM"
            
            logger.info(f"[StateRouter] 迭代上限 {iteration}/{max_iter}，AC 未通過 → Verifier")
            return "Verifier"
        
        # ========== 2. 錯誤狀態處理 ==========
        error_route = self._handle_error_state(state)
        if error_route:
            return error_route
        
        # ========== 3. AC 驗證狀態檢查 ==========
        # 如果所有 AC 都已驗證，且前一層建議 END，則路由到 Verifier
        if proposed_next == "END" and not self._all_acs_verified(state):
            verified_acs = state.get("verified_acs", {})
            if verified_acs:
                # 部分驗證 → PM 安排補救
                logger.info("[StateRouter] END 但 AC 未全部通過 → PM")
                return "PM"
            
            # 完全未驗證 → Verifier
            logger.info("[StateRouter] END 但 AC 未驗證 → Verifier")
            return "Verifier"
        
        # ========== 4. 使用前一層路由結果 ==========
        if proposed_next:
            logger.debug(f"[StateRouter] 使用前一層路由 → {proposed_next}")
            return proposed_next
        
        # ========== 5. 預設路由 ==========
        default_next = self.DEFAULT_ROUTES.get(sender, "PM")
        logger.debug(f"[StateRouter] 使用預設路由 {sender} → {default_next}")
        return default_next
    
    def default_route(self, sender: str) -> str:
        """
        取得節點的預設下一步
        
        Args:
            sender: 當前節點名稱
            
        Returns:
            預設的下一個節點
        """
        return self.DEFAULT_ROUTES.get(sender, "PM")
