import logging
from engine.core.supervisor import Supervisor
from engine.core.session_summarizer import SessionSummarizer
from engine.core.cross_session_memory import CrossSessionMemory
from engine.core.outcome_signal import OutcomeSignal
from engine.skills.auto_skill_extractor import AutoSkillExtractor
from engine.skills.skill_tracker import SkillTracker
from engine.notification import dispatch as notify
from engine.agent_registry import AgentRegistry
from engine.child_session import ChildSessionManager
from langgraph.graph import END
from engine.helpers import get_message_content
from engine.debug.workflow_tracer import get_tracer
import time

logger = logging.getLogger(__name__)


def _determine_finished_by(decision) -> str:
    reason = getattr(decision, "reason", "") or ""
    if "iteration" in reason and "上限" in reason:
        return "iteration_limit"
    return decision.next_node if decision.next_node != "END" else "Supervisor"


def create_supervisor_node(workflow_config=None, route_opt=None):
    supervisor = Supervisor(workflow_config=workflow_config, route_opt=route_opt)
    summarizer = SessionSummarizer()
    cross_memory = CrossSessionMemory()
    skill_extractor = AutoSkillExtractor()
    registry = AgentRegistry()

    async def supervisor_node(state, config=None):
        # 取得追蹤器
        tracer = get_tracer()
        thread_id = (config or {}).get("configurable", {}).get("thread_id", "unknown")
        
        # 確保追蹤已啟動
        if not tracer.get_trace(thread_id):
            tracer.start_trace(thread_id)
        
        # 記錄開始時間
        start_time = time.time()
        
        decision = await supervisor.route(state)
        next_sender = END if decision.next_node == "END" else decision.next_node
        signal = None
        
        # 記錄路由決策
        tracer.log_transition(
            thread_id=thread_id,
            from_node=state.get("sender", "User"),
            to_node=decision.next_node,
            reason=decision.reason,
            state=state,
            intent=state.get("intent")
        )

        # Set agent_mode based on target agent
        target_agent = registry.get(decision.next_node) if decision.next_node != "END" else None
        agent_mode = target_agent.mode if target_agent else "primary"

        # Child session management
        child_mgr = ChildSessionManager()
        child_session_id = state.get("child_session_id", "")
        parent_session_id = state.get("parent_session_id", "")

        # If current state is a child session completing, merge result
        if child_session_id and child_mgr.get(child_session_id):
            if decision.next_node == "END" or decision.next_node in ("Supervisor", "PM"):
                child_mgr.update_status(child_session_id, "completed",
                                        result={"messages": state.get("messages", [])})
                # Merge back to parent state (handled by caller)

        # If routing to a subagent, track as child session
        if target_agent and target_agent.mode == "subagent" and not child_session_id:
            parent_csid = state.get("child_session_id", "")
            new_csid = child_mgr.create(parent_id=parent_csid, agent_name=decision.next_node)
            if new_csid:
                child_mgr.update_status(new_csid, "running")
                child_session_id = new_csid
                logger.info(f"Auto-created child session {new_csid} for {decision.next_node}")

        if next_sender is END and state.get("messages"):
            thread_id = (config or {}).get("configurable", {}).get("thread_id", "unknown")

            finished_by = _determine_finished_by(decision)
            has_finished = state.get("messages") and "FINISHED" in get_message_content(state["messages"][-1])
            if has_finished:
                finished_by = "PM"

            signal = OutcomeSignal.from_state(
                state, finished_by=finished_by,
                summary=decision.reason
            )
            signal.thread_id = thread_id
            signal.persist()

            try:
                summary = await summarizer.summarize(state["messages"])
                if summary:
                    summary["outcome"] = signal.status
                    summarizer.persist(summary, thread_id)
                    cross_memory.index(summary, thread_id)
                    logger.info(f"Session summarized & indexed (thread={thread_id}, status={signal.status})")
            except Exception as e:
                logger.warning(f"Session summarization failed: {e}")

            try:
                skill_name = await skill_extractor.extract(
                    state["messages"], outcome=signal.to_dict(),
                    thread_id=thread_id, source_task=state.get("thread_id", ""),
                    source_role=finished_by
                )
                if skill_name:
                    logger.info(f"Auto skill created: {skill_name} (thread={thread_id})")
            except Exception as e:
                logger.warning(f"Skill extraction failed: {e}")

            # Skill self-improvement loop: Track usage and iterations
            try:
                skills_used = state.get("skills_used", [])
                iterations = state.get("iteration_count", 0)
                SkillTracker.track_usage(
                    skill_names=skills_used,
                    outcome=signal.status,
                    iterations=iterations
                )
            except Exception as e:
                logger.warning(f"Skill tracking failed: {e}")

            try:
                level_map = {"success": "success", "failure": "error", "partial": "warning"}
                await notify("session_complete", "Session 完成",
                             f"狀態: {signal.status} | 總結: {signal.summary[:300]}",
                             level=level_map.get(signal.status, "info"),
                             thread_id=thread_id)
            except Exception as e:
                logger.warning(f"Session notification failed: {e}")
            
            # 結束追蹤
            tracer.end_trace(thread_id, status="completed" if signal.status == "success" else "failed")
        
        # 計算執行時間
        duration_ms = (time.time() - start_time) * 1000
        
        result = {
            "sender": next_sender, "messages": [],
            "agent_mode": agent_mode,
            "child_session_id": child_session_id,
            "parent_session_id": parent_session_id,
        }
        if next_sender is END and signal:
            result["_outcome_signal"] = signal.to_dict()
        return result

    return supervisor_node
