"""
語意感知路由器
基於 LLM 的意圖分類路由

三層路由優先級：
1. 語意分類（SemanticRouter）- 分析用戶意圖
2. 上下文感知（ContextAwareRouter）- 根據執行歷史
3. 狀態感知（StateAwareRouter）- 處理迭代、錯誤等狀態
"""

import logging
from enum import Enum
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from engine.llm_factory import LLMFactory

logger = logging.getLogger(__name__)


class IntentType(Enum):
    """用戶意圖類型"""
    NEW_TASK = "new_task"
    CONTINUE = "continue"
    FEEDBACK = "feedback"
    QUESTION = "question"
    ABORT = "abort"


class IntentClassification(BaseModel):
    """意圖分類結果"""
    intent: IntentType = Field(description="分類的意圖類型")
    confidence: float = Field(description="信心度 0.0-1.0", ge=0.0, le=1.0)
    keywords: list[str] = Field(description="觸發分類的關鍵詞", default_factory=list)


class SemanticRouter:
    """
    基於 LLM 的意圖分類路由器
    
    優化策略：
    1. 先用規則快速判斷（跳過 LLM 呼叫）
    2. 只在不明確時才呼叫 LLM
    3. 使用小型模型降低延遲
    """
    
    # 規則優先判斷的關鍵詞
    NEW_TASK_KEYWORDS = [
        "請幫我", "我想要", "建立", "新增", "實作", "開發",
        "create", "implement", "develop", "build", "new task"
    ]
    
    FEEDBACK_KEYWORDS = [
        "不對", "錯誤", "修改", "調整", "重做", "改成",
        "wrong", "error", "fix", "modify", "change", "adjust"
    ]
    
    QUESTION_KEYWORDS = [
        "？", "?", "請問", "為什麼", "如何", "什麼是",
        "what", "why", "how", "when", "where", "please explain"
    ]
    
    ABORT_KEYWORDS = [
        "FINISHED", "結束", "停止", "取消", "不用了",
        "abort", "stop", "cancel", "terminate"
    ]
    
    CONTINUE_KEYWORDS = [
        "繼續", "下一個", "接下來", "然後",
        "continue", "next", "proceed", "go ahead"
    ]
    
    def __init__(self, use_small_model: bool = True):
        """
        初始化語意路由器
        
        Args:
            use_small_model: 是否使用小型模型（預設 True，降低延遲）
        """
        if use_small_model:
            # 使用小型模型進行分類
            self.classifier = LLMFactory.get_llm(
                role="pm", 
                temperature=0,
                model_override="nvidia:deepseek-ai/deepseek-v4-flash"
            )
        else:
            self.classifier = LLMFactory.get_llm(role="pm", temperature=0)
        
        self.structured_llm = self.classifier.with_structured_output(IntentClassification)
    
    def _rule_based_classification(self, message: str) -> Optional[IntentClassification]:
        """
        基於規則的快速分類（跳過 LLM）
        
        Args:
            message: 用戶訊息
            
        Returns:
            分類結果，如果規則無法判斷則返回 None
        """
        message_lower = message.lower()
        
        # 1. ABORT - 最高優先級
        for kw in self.ABORT_KEYWORDS:
            if kw.lower() in message_lower:
                return IntentClassification(
                    intent=IntentType.ABORT,
                    confidence=0.95,
                    keywords=[kw]
                )
        
        # 2. QUESTION - 問號或疑問詞
        for kw in self.QUESTION_KEYWORDS:
            if kw.lower() in message_lower:
                return IntentClassification(
                    intent=IntentType.QUESTION,
                    confidence=0.9,
                    keywords=[kw]
                )
        
        # 3. FEEDBACK - 修正相關
        for kw in self.FEEDBACK_KEYWORDS:
            if kw.lower() in message_lower:
                return IntentClassification(
                    intent=IntentType.FEEDBACK,
                    confidence=0.85,
                    keywords=[kw]
                )
        
        # 4. NEW_TASK - 新任務
        for kw in self.NEW_TASK_KEYWORDS:
            if kw.lower() in message_lower:
                return IntentClassification(
                    intent=IntentType.NEW_TASK,
                    confidence=0.85,
                    keywords=[kw]
                )
        
        # 5. CONTINUE - 繼續
        for kw in self.CONTINUE_KEYWORDS:
            if kw.lower() in message_lower:
                return IntentClassification(
                    intent=IntentType.CONTINUE,
                    confidence=0.85,
                    keywords=[kw]
                )
        
        return None
    
    async def classify_intent(self, state: Dict[str, Any]) -> IntentClassification:
        """
        分類用戶意圖
        
        Args:
            state: 當前狀態（包含 messages）
            
        Returns:
            IntentClassification 物件
        """
        messages = state.get("messages", [])
        if not messages:
            return IntentClassification(
                intent=IntentType.NEW_TASK,
                confidence=0.5,
                keywords=[]
            )
        
        last_msg = messages[-1]
        content = getattr(last_msg, "content", str(last_msg))
        
        # Step 1: 嘗試規則判斷
        rule_result = self._rule_based_classification(content)
        if rule_result and rule_result.confidence >= 0.85:
            logger.debug(f"[SemanticRouter] 規則判斷: {rule_result.intent.value} (confidence={rule_result.confidence})")
            return rule_result
        
        # Step 2: LLM 分類
        prompt = f"""分析以下訊息的意圖類型：

訊息：{content[:500]}

意圖類型定義：
- new_task: 用戶提出新的任務請求
- continue: 用戶希望繼續當前任務
- feedback: 用戶對結果提出修正意見
- question: 用戶提出問題需要回答
- abort: 用戶要求結束或取消

請輸出 JSON 格式的分類結果。"""

        try:
            result = await self.structured_llm.ainvoke([
                {"role": "system", "content": "你是意圖分類助手，請分析用戶訊息並分類。"},
                {"role": "user", "content": prompt}
            ])
            logger.debug(f"[SemanticRouter] LLM 分類: {result.intent.value} (confidence={result.confidence})")
            return result
        except Exception as e:
            logger.warning(f"[SemanticRouter] LLM 分類失敗: {e}，使用 fallback")
            return IntentClassification(
                intent=IntentType.CONTINUE,
                confidence=0.5,
                keywords=[]
            )
