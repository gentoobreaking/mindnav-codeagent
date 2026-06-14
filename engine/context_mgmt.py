from typing import List
from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage, AIMessage
from engine.llm_factory import LLMFactory


class ContextManager:
    def __init__(self, model: str = None, base_url: str = None):
        self.llm = LLMFactory.get_llm(role="pm", temperature=0, model_override=model, url_override=base_url)

    async def summarize_messages(self, messages: List[BaseMessage]) -> str:
        if not messages:
            return ""

        content = "\n".join([f"{m.type}: {m.content}" for m in messages])
        prompt = f"請簡要總結以下對話內容，保留關鍵的開發決策與代碼變更資訊：\n\n{content}"

        response = await self.llm.ainvoke(prompt)
        return response.content

    async def prune_context(self, messages: List[BaseMessage], max_messages: int = 10) -> List[BaseMessage]:
        if len(messages) <= max_messages:
            return messages

        system_msg = None
        if isinstance(messages[0], SystemMessage):
            system_msg = messages[0]
            start_index = 1
        else:
            start_index = 0

        to_keep = messages[-max_messages:]
        to_summarize = messages[start_index:-max_messages]

        if not to_summarize:
            return messages

        summary_content = await self.summarize_messages(to_summarize)
        summary_msg = AIMessage(content=f"[對話摘要]: {summary_content}")

        new_messages = []
        if system_msg:
            new_messages.append(system_msg)
        new_messages.append(summary_msg)
        new_messages.extend(to_keep)

        return new_messages


def verify_context_manager() -> bool:
    try:
        from engine.llm_factory import LLMFactory
        from unittest.mock import patch, AsyncMock
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = AIMessage(content="test")
        with patch.object(LLMFactory, "get_llm", return_value=mock_llm):
            cm = ContextManager()
            return cm is not None
    except Exception:
        return False
