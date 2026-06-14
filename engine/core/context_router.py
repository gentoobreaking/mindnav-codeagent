"""
上下文感知路由器
根據執行歷史和當前狀態決定下一步路由

核心邏輯：
- 分析前一個節點的輸出
- 檢查是否有新產生的資料（代碼、報告等）
- 根據上下文決定是否需要重複某些步驟
"""

import logging
from typing import Dict, Any, Optional, Set
from engine.core.semantic_router import IntentType, IntentClassification

logger = logging.getLogger(__name__)


class ContextAwareRouter:
    """
    基於執行歷史的上下文路由
    
    設計原則：
    1. 避免重複工作（已測試過的不再測試）
    2. 優先處理高風險項（有漏洞先修復）
    3. 遞交給適合的角色處理
    """
    
    # 各節點執行後的預設下一步
    DEFAULT_TRANSITIONS = {
        "": "PO",  # 初始 → PO
        "PO": "PM",  # PO → PM
        "PM": "Architect",  # PM → Architect
        "Architect": "Coder",  # Architect → Coder
        "Coder": "Security",  # Coder → Security
        "Security": "QA",  # Security → QA
        "QA": "PM",  # QA → PM
        "Doc": "PM",  # Doc → PM
        "Researcher": "PM",  # Researcher → PM
        "DevOps": "PM",  # DevOps → PM
        "Verifier": "PM",  # Verifier → PM
        "ReviewGate": "PM",  # ReviewGate → PM
    }
    
    # 哪些節點執行後需要 Security 檢查
    SECURITY_REQUIRED_AFTER = {"Coder", "Architect"}
    
    # 哪些節點執行後需要 QA 測試
    QA_REQUIRED_AFTER = {"Coder", "Security"}
    
    def __init__(self):
        """初始化上下文路由器"""
        self.visited_nodes: Set[str] = set()
    
    def _has_new_code(self, state: Dict[str, Any]) -> bool:
        """檢查是否有新產生的代碼"""
        return bool(state.get("current_code"))
    
    def _has_security_issues(self, state: Dict[str, Any]) -> bool:
        """檢查是否有安全問題"""
        report = state.get("security_report")
        if not report:
            return False
        return bool(report.get("vulnerabilities"))
    
    def _has_test_failures(self, state: Dict[str, Any]) -> bool:
        """檢查是否有測試失敗"""
        results = state.get("test_results")
        if not results:
            return False
        return results.get("failed", 0) > 0
    
    def _extract_feedback_target(self, message: str) -> str:
        """
        從反饋訊息中提取目標角色
        
        Args:
            message: 反饋訊息
            
        Returns:
            目標角色名稱
        """
        message_lower = message.lower()
        
        # 代碼相關
        if any(kw in message_lower for kw in ["代碼", "code", "實作", "bug", "bug"]):
            return "Coder"
        
        # 安全相關
        if any(kw in message_lower for kw in ["安全", "security", "漏洞", "vulnerability"]):
            return "Security"
        
        # 測試相關
        if any(kw in message_lower for kw in ["測試", "test", "qa", "覆蓋率", "coverage"]):
            return "QA"
        
        # 架構相關
        if any(kw in message_lower for kw in ["架構", "architecture", "設計", "design"]):
            return "Architect"
        
        # 文件相關
        if any(kw in message_lower for kw in ["文件", "document", "doc", "說明"]):
            return "Doc"
        
        # 部署相關
        if any(kw in message_lower for kw in ["部署", "deploy", "devops", "ci"]):
            return "DevOps"
        
        return "PM"
    
    async def route_with_context(
        self,
        state: Dict[str, Any],
        intent: IntentClassification
    ) -> str:
        """
        根據上下文決定下一步
        
        Args:
            state: 當前狀態
            intent: 語意分類結果
            
        Returns:
            下一個節點名稱
        """
        sender = state.get("sender", "")
        
        # 記錄訪問過的節點
        self.visited_nodes.add(sender)
        
        # 1. NEW_TASK - 新任務從 PO 開始
        if intent.intent == IntentType.NEW_TASK:
            logger.info("[ContextRouter] NEW_TASK → PO")
            return "PO"
        
        # 2. ABORT - 結束流程
        if intent.intent == IntentType.ABORT:
            logger.info("[ContextRouter] ABORT → END")
            return "END"
        
        # 3. QUESTION - 根據問題類型路由
        if intent.intent == IntentType.QUESTION:
            messages = state.get("messages", [])
            if messages:
                last_msg = messages[-1]
                content = getattr(last_msg, "content", str(last_msg))
                target = self._extract_feedback_target(content)
                logger.info(f"[ContextRouter] QUESTION → {target}")
                return target
            return "PM"
        
        # 4. FEEDBACK - 反饋給相關角色
        if intent.intent == IntentType.FEEDBACK:
            messages = state.get("messages", [])
            if messages:
                last_msg = messages[-1]
                content = getattr(last_msg, "content", str(last_msg))
                target = self._extract_feedback_target(content)
                logger.info(f"[ContextRouter] FEEDBACK → {target}")
                return target
            return "PM"
        
        # 5. CONTINUE - 根據當前狀態決定
        if intent.intent == IntentType.CONTINUE:
            # Coder 完成後
            if sender == "Coder":
                # 有新代碼 → Security 檢查
                if self._has_new_code(state):
                    logger.info("[ContextRouter] Coder 有新代碼 → Security")
                    return "Security"
                # 只是回答問題 → PM
                logger.info("[ContextRouter] Coder 無新代碼 → PM")
                return "PM"
            
            # Security 完成後
            if sender == "Security":
                # 有漏洞 → 回 Coder 修復
                if self._has_security_issues(state):
                    logger.info("[ContextRouter] Security 發現漏洞 → Coder")
                    return "Coder"
                # 安全通過 → QA 測試
                logger.info("[ContextRouter] Security 通過 → QA")
                return "QA"
            
            # QA 完成後
            if sender == "QA":
                # 測試失敗 → 回 Coder 修復
                if self._has_test_failures(state):
                    logger.info("[ContextRouter] QA 測試失敗 → Coder")
                    return "Coder"
                # 測試通過 → PM 結案
                logger.info("[ContextRouter] QA 測試通過 → PM")
                return "PM"
            
            # 其他節點 → 使用預設轉換
            default_next = self.DEFAULT_TRANSITIONS.get(sender, "PM")
            logger.info(f"[ContextRouter] {sender} → {default_next}（預設）")
            return default_next
        
        # Fallback
        logger.warning(f"[ContextRouter] 未知意圖 {intent.intent}，fallback → PM")
        return "PM"
    
    def reset(self):
        """重置訪問記錄"""
        self.visited_nodes.clear()
