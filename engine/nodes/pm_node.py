"""
PM 節點 - 任務管理與進度追蹤（增強版）
"""

import logging
import re
from typing import Dict, Any
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from engine.llm_factory import LLMFactory
from engine.context_mgmt import ContextManager
from engine.core.memory_mgmt import MemoryManager
from engine.prompt_assembly import PromptAssembler
from engine.nodes.agent_models import Task, TaskStatus, TaskPlan
from engine.tools.git_audit import git_audit, rollback_skill

logger = logging.getLogger(__name__)

PM_SYSTEM_PROMPT = """你是專案經理（PM），負責任務拆解、進度管理、風險評估。

你的職責：
1. 將用戶故事拆解為具體任務
2. 定義任務依賴關係（DAG）
3. 評估工時和風險
4. 追蹤進度並標記完成（FINISHED）

任務拆解原則：
- 每個任務應可在 2-4 小時內完成
- 任務描述具體可執行
- 明確標註依賴關係
- 指派負責角色（Coder/QA/Doc/DevOps）

進度管理：
- 使用 T001, T002... 編號任務
- 記錄已完成任務
- 當所有任務完成時輸出 FINISHED

風險評估：
- 技術風險
- 時程風險
- 依賴風險"""

_PROJECT_KEYWORDS = re.compile(
    r"專案|開發|實作|寫一個|建置|程式|代碼|code|project|build|implement|feature",
    re.I
)


def _is_simple_query(state) -> bool:
    """檢測是否為簡單問答"""
    for m in state.get("messages", []):
        if getattr(m, "type", None) == "human":
            return not bool(_PROJECT_KEYWORDS.search(m.content or ""))
    return False


def _compute_max_iterations(plan: TaskPlan) -> int:
    """根據任務數計算最大迭代次數"""
    base = len(plan.tasks) * 3  # 每個任務 3 次迭代
    return min(base, 20)  # 最多 20 次


def _check_completion(state: Dict[str, Any], plan: TaskPlan) -> bool:
    """檢查是否所有任務完成"""
    completed = state.get("completed_task_ids", [])
    return all(t.task_id in completed for t in plan.tasks)


def _format_task(task: Task, index: int) -> str:
    """格式化單個任務"""
    status_emoji = {
        TaskStatus.TODO: "⬜",
        TaskStatus.IN_PROGRESS: "🔄",
        TaskStatus.DONE: "✅",
        TaskStatus.BLOCKED: "❌"
    }
    emoji = status_emoji.get(task.status, "⬜")
    deps = ", ".join(task.depends_on) if task.depends_on else "無"
    
    return f"""{index + 1}. {emoji} [{task.task_id}] {task.title}
   - 負責: {task.assignee}
   - 狀態: {task.status.value}
   - 依賴: {deps}
   - 預估: {task.estimated_hours}h"""


def _format_task_plan(plan: TaskPlan, is_finished: bool) -> str:
    """格式化任務計畫"""
    tasks_text = "\n".join([
        _format_task(t, i) for i, t in enumerate(plan.tasks)
    ])
    
    risks_text = ""
    if plan.risks:
        risks_text = "\n\n**風險評估：**\n" + "\n".join([
            f"- {r}" for r in plan.risks
        ])
    
    finished_marker = "\n\n**FINISHED**" if is_finished else ""
    
    return f"""# 任務計畫

## 摘要
- 任務數: {len(plan.tasks)}
- 總工時: {plan.total_estimated_hours}h
- 依賴關係: {len(plan.dependencies)} 條

## 任務列表

{tasks_text}
{risks_text}
{finished_marker}"""


async def run_git_audit(state, policy):
    """執行 Git 審計"""
    result = git_audit.invoke({
        "action": "commit",
        "message": f"Task iteration {state.get('iteration_count')}"
    })
    
    if "失敗" in result or "Commit 失敗" in result:
        if policy.get("alert_before_rollback"):
            logger.warning(f"⚠️ 致命錯誤: {result}，等待人工確認回滾...")
        elif policy.get("auto_rollback"):
            rollback_skill.invoke({})
            logger.info("🔄 已自動回滾至上一版本")
    
    return state


def create_pm_node(config, llm, git_audit_policy=None):
    """創建 PM 節點（增強版）"""
    context_manager = ContextManager()
    memory_manager = MemoryManager()
    policy = git_audit_policy or {}
    structured_llm = llm.with_structured_output(TaskPlan)
    
    async def pm_node_func(state: Dict[str, Any]) -> Dict[str, Any]:
        """PM 節點 - 任務拆解與進度管理"""
        
        # 檢查記憶負載
        if memory_manager.is_session_overloaded(state["messages"]):
            state["messages"] = await context_manager.prune_context(state["messages"])
        
        # 獲取用戶故事
        user_stories = state.get("user_stories", [])
        
        if not user_stories:
            # 沒有用戶故事，使用簡單封裝
            from engine.nodes.base import agent_node
            result = await agent_node(state, config, llm, "PM")
        else:
            try:
                # 組裝輸入
                stories_text = "\n".join([
                    f"- {s.get('title', 'US')}: {s.get('i_want', '')}"
                    for s in user_stories
                ])
                
                # 調用 LLM 結構化輸出
                result_plan = await structured_llm.ainvoke([
                    SystemMessage(content=PM_SYSTEM_PROMPT),
                    HumanMessage(content=f"請將以下用戶故事拆解為任務：\n\n{stories_text}")
                ])
                
                # 計算最大迭代次數
                max_iter = _compute_max_iterations(result_plan)
                
                # 檢查是否完成
                is_finished = _check_completion(state, result_plan)
                
                # 格式化輸出
                output_text = _format_task_plan(result_plan, is_finished)
                
                result = {
                    "messages": [AIMessage(content=output_text)],
                    "sender": "PM",
                    "task_plan": result_plan.model_dump(),
                    "max_iterations": max_iter
                }
                
            except Exception as e:
                logger.error(f"[PM] 結構化失敗: {e}")
                
                # Fallback
                from engine.nodes.base import agent_node
                result = await agent_node(state, config, llm, "PM")
        
        # 簡單問答自動結案
        max_iter = state.get("max_iterations", 8)
        if result.get("messages"):
            if state.get("iteration_count", 0) >= max_iter or _is_simple_query(state):
                last = result["messages"][-1]
                if "FINISHED" not in last.content:
                    last.content += "\n\nFINISHED"
        
        # 執行 Git 審計
        await run_git_audit(state, policy)
        
        return result
    
    return pm_node_func
