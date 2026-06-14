import logging
from typing import Dict, Any
from pydantic import BaseModel, Field
from langchain_core.messages import AIMessage, SystemMessage, HumanMessage
from engine.llm_factory import LLMFactory
from engine.prompt_assembly import PromptAssembler
from engine.nodes.task_models import TechSpec
from engine.helpers import get_message_content
from engine.core.error_handling import ErrorHandler

logger = logging.getLogger(__name__)


class ArchitectOutput(BaseModel):
    tech_spec: TechSpec = Field(description="結構化技術規格書")
    message: str = Field(description="給團隊的技術決策說明，摘要重點")


ARCHITECT_SYSTEM_PROMPT = """你是一個技術架構師 (Architect)。你的職責是根據專案需求，做出清晰的技術選型決策。

請遵循以下原則：
1. 每個技術領域（frontend, backend, database, cache, deployment 等）列出可行選項
2. 根據專案規模、團隊能力、維護成本選擇最合適的技術
3. 明確記錄選擇理由與取捨
4. 識別已知限制與風險
5. 提供開發者可直接使用的技術摘要

你的輸出將被存入專案紀錄，並注入到 Coder 的 system prompt 中。"""


def create_architect_node(config, llm):
    structured_llm = llm.with_structured_output(ArchitectOutput)

    async def architect_node_func(state):
        task_description = ""
        if state.get("messages"):
            task_description = get_message_content(state["messages"][-1])

        system_messages = PromptAssembler.assemble(
            role="Architect",
            task_description=task_description[:1000],
            state=state,
            config=config,
        )

        arch_prompt = ARCHITECT_SYSTEM_PROMPT
        for msg in system_messages:
            arch_prompt += f"\n\n{msg.content}"

        try:
            result = await structured_llm.ainvoke([
                SystemMessage(content=arch_prompt),
                HumanMessage(content=f"請根據以下需求制定技術方案：\n{task_description}"),
            ])

            logger.info(f"[Architect] TechSpec produced: {len(result.tech_spec.stack)} domains")

            return {
                "messages": [AIMessage(content=result.message)],
                "sender": "Architect",
                "iteration_count": state.get("iteration_count", 0) + 1,
                "tech_spec": result.tech_spec,
            }

        except Exception as e:
            logger.error(f"[Architect] TechSpec generation failed: {e}")
            error_handler = ErrorHandler()
            return await error_handler.handle_error(state, e, "Architect")

    return architect_node_func
