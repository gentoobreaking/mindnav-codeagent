"""
PO 節點 - 需求分析與結構化
"""

import logging
from typing import Dict, Any
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from engine.llm_factory import LLMFactory
from engine.prompt_assembly import PromptAssembler
from engine.nodes.agent_models import UserStory, POOutput

logger = logging.getLogger(__name__)

PO_SYSTEM_PROMPT = """你是產品負責人（PO），負責將用戶需求轉化為結構化的用戶故事。

你的職責：
1. 分析用戶輸入，提取核心需求
2. 撰寫標準格式的用戶故事（As a... I want... So that...）
3. 定義明確可驗證的驗收標準（AC）
4. 評估優先級（P0-P3）和故事點數（1-13）

輸出規範：
- 每個用戶故事必須包含至少 2 條 AC
- AC 必須具體可測試（避免模糊描述）
- 優先級基於業務價值和依賴關係
- 故事點數基於複雜度評估

注意事項：
- 如需求不明確，列出需要釐清的問題
- 如有假設，明確列出
- 避免技術術語，使用用戶視角描述"""


def _format_user_story(story: UserStory, index: int) -> str:
    """格式化單個用戶故事"""
    ac_list = "\n".join([f"  - {ac}" for ac in story.ac_items])
    return f"""### US-{index + 1}: {story.title}

**作為** {story.as_a}
**我想要** {story.i_want}
**以便** {story.so_that}

**驗收標準：**
{ac_list}

**優先級**: {story.priority.value} | **故事點**: {story.story_points}"""


def _format_po_output(output: POOutput) -> str:
    """格式化 PO 輸出"""
    stories_text = "\n\n".join([
        _format_user_story(s, i) for i, s in enumerate(output.user_stories)
    ])
    
    clarification_text = ""
    if output.clarifications_needed:
        clarification_text = "\n\n**需要釐清的問題：**\n" + "\n".join([
            f"- {q}" for q in output.clarifications_needed
        ])
    
    assumptions_text = ""
    if output.assumptions:
        assumptions_text = "\n\n**假設：**\n" + "\n".join([
            f"- {a}" for a in output.assumptions
        ])
    
    return f"""# 需求分析結果

{stories_text}
{clarification_text}
{assumptions_text}"""


def create_po_node(config, llm):
    """創建 PO 節點"""
    structured_llm = llm.with_structured_output(POOutput)
    
    async def po_node_func(state: Dict[str, Any]) -> Dict[str, Any]:
        """PO 節點 - 需求分析與結構化"""
        
        # 提取用戶輸入
        messages = state.get("messages", [])
        if not messages:
            return {
                "messages": [AIMessage(content="⚠️ 缺少輸入訊息")],
                "sender": "PO"
            }
        
        user_input = messages[-1].content if hasattr(messages[-1], "content") else str(messages[-1])
        
        # 組裝系統提示
        system_messages = PromptAssembler.assemble(
            role="PO",
            task_description=user_input[:500],
            state=state,
            config=config
        )
        
        try:
            # 調用 LLM 結構化輸出
            result = await structured_llm.ainvoke([
                SystemMessage(content=PO_SYSTEM_PROMPT),
                *system_messages,
                HumanMessage(content=f"請分析以下需求並產出結構化用戶故事：\n\n{user_input}")
            ])
            
            # 轉換 ac_items 為標準格式
            ac_items = []
            for i, story in enumerate(result.user_stories):
                story_id = f"US-{i + 1}"
                for j, ac in enumerate(story.ac_items):
                    ac_items.append({
                        "id": f"AC-{len(ac_items) + 1}",
                        "description": ac,
                        "source": "PO",
                        "priority": story.priority.value,
                        "story_id": story_id
                    })
            
            # 格式化輸出
            output_text = _format_po_output(result)
            
            return {
                "messages": [AIMessage(content=output_text)],
                "sender": "PO",
                "user_stories": [s.model_dump() for s in result.user_stories],
                "ac_items": ac_items
            }
            
        except Exception as e:
            logger.error(f"[PO] 結構化失敗: {e}")
            
            # Fallback: 回退到簡單封裝
            from engine.nodes.base import agent_node
            return await agent_node(state, config, llm, "PO")
    
    return po_node_func
