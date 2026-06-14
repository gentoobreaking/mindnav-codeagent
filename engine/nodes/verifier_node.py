import logging
from typing import Callable, Dict, Any, Literal
from pydantic import BaseModel, Field
from langchain_core.messages import AIMessage, SystemMessage, HumanMessage
from engine.llm_factory import LLMFactory


logger = logging.getLogger(__name__)


class VerificationReport(BaseModel):
    ac_statuses: Dict[str, Literal["covered", "missing", "partial"]] = Field(
        description="每個 AC 項目的驗證狀態，key 為 ac_id，value 為 covered/missing/partial"
    )
    summary: str = Field(description="驗證總結，說明哪些 AC 通過、哪些未通過及其原因")


VERIFIER_SYSTEM_PROMPT = """你是一個 AC (Acceptance Criteria) 驗證專家。

你的職責是根據已完成的任務執行結果，判斷每個 AC 項目是否已被充分覆蓋。

驗證原則：
1. covered: 任務結果中有明確的證據證明該 AC 已被實作
2. partial: 有部分實作但不完整，或僅有計畫但未完成
3. missing: 完全沒有找到該 AC 的相關實作證據

對於標記為 missing 或 partial 的 AC，請在 summary 中說明原因。"""


async def verifier_node(state: Dict[str, Any]) -> Dict[str, Any]:
    ac_items = state.get("ac_items", [])
    if not ac_items:
        logger.info("[Verifier] No AC items to verify, skipping")
        return {
            "verified_acs": {},
            "sender": "Verifier",
            "messages": [AIMessage(content="[Verifier] 無需驗證的 AC 項目")],
        }

    task_results = state.get("task_results", {})
    completed_task_ids = state.get("completed_task_ids", [])

    verification_context = "## AC 項目清單\n"
    for ac in ac_items:
        source = getattr(ac, "source", "unknown")
        priority = getattr(ac, "priority", "P2")
        description = getattr(ac, "description", str(ac))
        ac_id = getattr(ac, "id", str(id(ac)))
        verification_context += f"- {ac_id}: {description} (來源: {source}, 優先級: {priority})\n"

    verification_context += "\n## 已完成任務結果\n"
    if completed_task_ids:
        for task_id in completed_task_ids:
            result = task_results.get(task_id, {})
            if isinstance(result, dict):
                error = result.get("error")
                if error:
                    verification_context += f"\n### {task_id} ❌ 失敗: {error}\n"
                else:
                    result_str = str(result.get("result", result))[:800]
                    verification_context += f"\n### {task_id}\n{result_str}\n"
            else:
                verification_context += f"\n### {task_id}\n{str(result)[:800]}\n"
    else:
        verification_context += "\n(尚無已完成任務)\n"

    verification_context += "\n## 最近對話上下文\n"
    messages = state.get("messages", [])
    if messages:
        recent = messages[-3:]
        for msg in recent:
            role = getattr(msg, "type", "unknown")
            content = getattr(msg, "content", str(msg))[:500]
            verification_context += f"\n[{role}]: {content}\n"

    try:
        llm = LLMFactory.get_llm(role="pm", temperature=0)
        structured_llm = llm.with_structured_output(VerificationReport)

        result = await structured_llm.ainvoke([
            SystemMessage(content=VERIFIER_SYSTEM_PROMPT),
            HumanMessage(content=verification_context)
        ])

        logger.info(f"[Verifier] AC verification complete: {result.ac_statuses}")

        report_lines = ["## AC 驗證報告\n"]
        covered_count = 0
        for ac in ac_items:
            ac_id = getattr(ac, "id", str(id(ac)))
            status = result.ac_statuses.get(ac_id, "missing")
            icon = {"covered": "✅", "partial": "⚠️", "missing": "❌"}.get(status, "❓")
            desc = getattr(ac, "description", str(ac))
            report_lines.append(f"{icon} **{ac_id}**: {desc} → **{status}**")
            if status == "covered":
                covered_count += 1

        report_lines.append(f"\n### 總結: {covered_count}/{len(ac_items)} AC 項目已覆蓋")
        report_lines.append(f"\n{result.summary}")

        return {
            "verified_acs": result.ac_statuses,
            "sender": "Verifier",
            "messages": [AIMessage(content="\n".join(report_lines))],
        }

    except Exception as e:
        logger.error(f"[Verifier] AC verification failed: {e}")
        error_statuses = {}
        for ac in ac_items:
            ac_id = getattr(ac, "id", str(id(ac)))
            error_statuses[ac_id] = "missing"

        return {
            "verified_acs": error_statuses,
            "sender": "Verifier",
            "messages": [AIMessage(content=f"[Verifier] AC 驗證失敗: {e}")],
        }


def create_verifier_node(config: Dict[str, Any] = None) -> Callable:
    return verifier_node
