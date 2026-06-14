import logging
import re
from pydantic import BaseModel, Field
from typing import Literal, List, Optional
from engine.llm_factory import LLMFactory
from langchain_core.prompts import ChatPromptTemplate
from engine.config_loader import ConfigLoader
from engine.agent_registry import AgentRegistry
from engine.helpers import get_message_content
from engine.core.semantic_router import SemanticRouter, IntentType
from engine.core.context_router import ContextAwareRouter
from engine.core.state_router import StateAwareRouter

logger = logging.getLogger(__name__)

_MENTION_PATTERN = re.compile(r"@([a-zA-Z][a-zA-Z0-9_-]*)")


class RouteDecision(BaseModel):
    next_node: Literal["PO", "PM", "Architect", "Coder", "Security", "Doc", "Researcher", "QA", "DevOps", "Verifier", "ReviewGate", "END"] = Field(description="下一個執行的代理節點，END 表示結束")
    reason: str = Field(description="路由決策理由")


class Supervisor:
    def __init__(self, workflow_config=None, route_opt=None):
        if workflow_config is None:
            config = ConfigLoader.load_config("agents.yaml")
            self.workflow_config = config.get("supervisor_workflow", {})
            self.route_opt = config.get("route_optimization", {})
        else:
            self.workflow_config = workflow_config
            self.route_opt = route_opt or {}
        self.llm = LLMFactory.get_llm(role="pm", temperature=0)
        self.structured_llm = self.llm.with_structured_output(RouteDecision)
        self.registry = AgentRegistry()
        
        # 三層路由器
        self.semantic_router = SemanticRouter(use_small_model=True)
        self.context_router = ContextAwareRouter()
        self.state_router = StateAwareRouter()
        
        # 路由模式：legacy（舊版）、three_layer（三層路由）
        self.routing_mode = self.route_opt.get("routing_mode", "three_layer")

    def _default_fallback(self, allowed_next: list, last_sender: str) -> str:
        if self.route_opt.get("default_to_non_pm_when_two_options") and len(allowed_next) == 2:
            non_pm = [n for n in allowed_next if n != "PM"]
            if len(non_pm) == 1:
                return non_pm[0]
        return allowed_next[0] if allowed_next else "PM"

    def _all_acs_verified(self, state: dict) -> bool:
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

    def _get_verifier_decision(self, reason: str) -> RouteDecision:
        return RouteDecision(next_node="Verifier", reason=reason)

    def _get_max_iterations(self, state: dict) -> int:
        return state.get("max_iterations", 8)

    def _check_extend_iteration(self, state: dict) -> int:
        messages = state.get("messages", [])
        if not messages:
            return 0
        last = messages[-1]
        content = get_message_content(last)
        if "EXTEND_ITERATION" in content:
            current_max = self._get_max_iterations(state)
            extended = int(current_max * 1.5)
            logger.info(f"[Supervisor] PM requested EXTEND_ITERATION: {current_max} \u2192 {extended}")
            return extended
        return 0

    def _build_description_prompt(self, allowed_next: list, last_sender: str) -> str:
        desc_lines = self.registry.get_description_context(allowed_next)
        has_descriptions = bool(desc_lines)
        if has_descriptions:
            return (
                f"當前流程節點為 {last_sender}，以下是可用的下一步代理：\n"
                f"{desc_lines}\n\n"
                f"根據對話內容選擇最適合的代理。如果任務已完成請選擇 END。"
            )
        return (
            f"當前流程節點為 {last_sender}，允許的下一步為 {allowed_next}。"
            f"如果任務已完成、或當前節點已回答完用戶問題，請選擇 END。"
            f"否則從允許列表中選擇下一步。"
        )

    def _detect_mention(self, messages: list, allowed_next: list) -> Optional[str]:
        if not messages:
            return None
        last = messages[-1]
        content = get_message_content(last)
        # Only check user messages for @mention
        is_user = False
        if hasattr(last, "type"):
            is_user = last.type == "human"
        elif isinstance(last, dict):
            is_user = last.get("type") == "human"
        if not is_user:
            return None
        match = _MENTION_PATTERN.search(content)
        if not match:
            return None
        mentioned = match.group(1)
        # Normalize first letter uppercase for agent names
        agent_name = mentioned[0].upper() + mentioned[1:] if mentioned else ""
        if agent_name in allowed_next:
            return agent_name
        return None

    async def route(self, state: dict) -> RouteDecision:
        # 三層路由模式
        if self.routing_mode == "three_layer":
            return await self._three_layer_route(state)
        
        # 傳統路由模式（保留向後相容）
        return await self._legacy_route(state)
    
    async def _three_layer_route(self, state: dict) -> RouteDecision:
        """三層路由：語意分類 → 上下文感知 → 狀態感知"""
        last_sender = state.get("sender", "PO")
        
        # === 第一層：語意分類 ===
        intent = await self.semantic_router.classify_intent(state)
        logger.info(f"[三層路由] 語意分類: {intent.intent.value} (confidence={intent.confidence})")
        
        # === 第二層：上下文感知 ===
        proposed_next = await self.context_router.route_with_context(state, intent)
        logger.info(f"[三層路由] 上下文建議: {proposed_next}")
        
        # === 第三層：狀態感知（可覆蓋）===
        final_next = self.state_router.route(state, proposed_next)
        logger.info(f"[三層路由] 最終路由: {last_sender} → {final_next}")
        
        # 轉換為 RouteDecision 格式
        if final_next == "END":
            return RouteDecision(next_node="END", reason=f"三層路由決定結束（intent={intent.intent.value}）")
        
        return RouteDecision(
            next_node=final_next,
            reason=f"三層路由: {intent.intent.value} → {final_next}"
        )
    
    async def _legacy_route(self, state: dict) -> RouteDecision:
        """傳統路由邏輯（向後相容）"""
        last_sender = state.get("sender", "PO")
        agent_mode = state.get("agent_mode", "primary")
        allowed_next = self.workflow_config.get("transitions", {}).get(last_sender, [])

        messages = state.get("messages", [])

        max_iterations = self._get_max_iterations(state)

        # Check PM EXTEND_ITERATION request first
        extended = self._check_extend_iteration(state)
        if extended > 0:
            return RouteDecision(
                next_node="PM",
                reason=f"PM 請求延長迭代上限: {max_iterations} \u2192 {extended}，已核准"
            )

        # 防止無限循環：使用動態迭代上限
        if state.get("iteration_count", 0) >= max_iterations:
            if not self._all_acs_verified(state):
                if last_sender == "Verifier":
                    return RouteDecision(
                        next_node="PM",
                        reason=f"迭代上限且 Verifier 已檢查但 AC 未全部通過，強制回 PM 處理"
                    )
                return self._get_verifier_decision(
                    f"迭代次數 {state.get('iteration_count')} 已達上限，但 AC 尚未全部驗證，"
                    f"先路由至 Verifier 進行覆蓋率檢查"
                )
            return RouteDecision(
                next_node="PM",
                reason=f"迭代次數 {state.get('iteration_count')} 已達上限，強制回 PM 結案"
            )

        # 如果最後一條訊息包含 FINISHED，先檢查 AC 驗證狀態
        if messages and "FINISHED" in (messages[-1].content or ""):
            if not self._all_acs_verified(state):
                if last_sender == "Verifier":
                    return RouteDecision(
                        next_node="PM",
                        reason="Verifier 已檢查但 AC 未全部通過，路由至 PM 安排補救任務"
                    )
                return self._get_verifier_decision(
                    "PM 標記 FINISHED 但 AC 項目尚未全部驗證，路由至 Verifier 進行覆蓋率檢查"
                )
            return RouteDecision(next_node="END", reason="PM 已標記 FINISHED，且 AC 全部驗證通過")

        # @mention routing: 用戶訊息中 @agent_name 優先路由
        mention_target = self._detect_mention(messages, allowed_next)
        if mention_target:
            return RouteDecision(
                next_node=mention_target,
                reason=f"用戶 @mention 指定路由至 {mention_target}"
            )

        # Mode constraint: subagent 不可 spawn 其他 agent（只能回 supervisor）
        if agent_mode == "subagent" and last_sender != "user":
            if len(allowed_next) == 1:
                return RouteDecision(
                    next_node=allowed_next[0],
                    reason=f"Subagent {last_sender} 只能路由至 {allowed_next[0]}"
                )

        # Description-driven routing: 如果有描述資訊，LLM 根據描述選擇
        has_descriptions = any(
            self.registry.get(n) and self.registry.get(n).description
            for n in allowed_next
        )

        if self.route_opt.get("enable_skip_llm_for_single_route", True) and len(allowed_next) == 1 and not has_descriptions:
            return RouteDecision(next_node=allowed_next[0], reason=f"唯一路徑，直接返回 {allowed_next[0]}")

        prompt_text = self._build_description_prompt(allowed_next, last_sender)

        prompt = ChatPromptTemplate.from_messages([
            ("system", prompt_text),
            ("placeholder", "{messages}")
        ])
        chain = prompt | self.structured_llm
        decision = await chain.ainvoke({"messages": state["messages"]})

        # AC gate: 如果 LLM 決定 END 但 AC 未全部驗證，改路由至 Verifier
        if decision.next_node == "END" and not self._all_acs_verified(state):
            verified_acs = state.get("verified_acs", {})
            if verified_acs:
                decision.next_node = "PM"
                decision.reason = f"AC 驗證未全部通過，路由至 PM 安排補救"
            else:
                return self._get_verifier_decision(
                    "LLM 路由至 END 但 AC 項目尚未全部驗證，先進行 Verifier 檢查"
                )

        if decision.next_node not in allowed_next:
            fallback = self._default_fallback(allowed_next, last_sender)
            decision.next_node = fallback
            decision.reason = f"LLM 決策 {decision.next_node} 不在允許清單，強制重定向至 {fallback}"

        return decision
