import json
import logging
from typing import List, Optional
from pydantic import BaseModel, Field

from langchain_core.messages import SystemMessage, HumanMessage

from engine.llm_factory import LLMFactory
from engine.db.kanban_db import KanbanDB
from engine.config_loader import ConfigLoader

logger = logging.getLogger(__name__)


class DecomposeSubTask(BaseModel):
    task_id: str = Field(description="唯一識別碼，例如 sub_task_01")
    title: str = Field(description="子任務標題（簡潔明瞭）")
    worker_type: str = Field(
        description="負責的 Worker 類型：coder, researcher, qa, devops, doc, security, architect, po, pm"
    )
    objective: str = Field(description="此子任務的具體執行說明（清晰無歧義）")
    depends_on: List[str] = Field(
        default=[],
        description="依賴的其他 task_id 清單。若無依賴則為空陣列"
    )


class DecomposePlan(BaseModel):
    thought_process: str = Field(description="拆解時的思考邏輯")
    tasks: List[DecomposeSubTask] = Field(description="拆解後的子任務清單")


class TaskSpec(BaseModel):
    title: str = Field(description="任務標題")
    body: str = Field(description="詳細規格描述")
    worker_type: str = Field(description="適合的 worker 類型")
    acceptance_criteria: List[str] = Field(description="驗收標準清單")


def _load_worker_profiles() -> str:
    config = ConfigLoader.load_config("agents.yaml")
    agents = config.get("agents", {})
    lines = []
    for role, cfg in agents.items():
        params = cfg.get(f"{role}_params", {})
        params_str = json.dumps(params, ensure_ascii=False) if params else ""
        line = f"- {role}: model={cfg.get('model', '')}"
        if params_str:
            line += f" params={params_str}"
        lines.append(line)
    return "\n".join(lines)


def _build_decompose_prompt(task: dict) -> str:
    profiles = _load_worker_profiles()
    return f"""你是一個專業的專案經理。你需要將以下粗糙的任務想法拆解成可執行的工作項目。

## 原始任務
標題: {task.get('title', '')}
描述: {task.get('body', '')}

## 可用的 Worker Profiles
{profiles}

## 要求
1. 分析任務的性質，決定是否需要拆解（單一簡單任務可以不用拆）
2. 如果需要拆解，思考如何平行化以提升效率
3. 為每個子任務指派最適合的 worker_type
4. 明確設定 depends_on 來建立 DAG（空陣列代表可平行執行）
5. 每個子任務的 task_id 請用 kebab-case 格式，例如 "setup-env", "implement-auth"
6. 如果有依賴關係，確保不要產生循環依賴

請輸出完整的拆解計畫。"""


def _build_specify_prompt(task: dict) -> str:
    return f"""你是一個技術產品經理。請幫助完善以下任務的規格。

## 當前任務
標題: {task.get('title', '')}
當前描述: {task.get('body', '')}

## 要求
請輸出:
1. 一個清晰的標題
2. 詳細的規格描述（包含背景、目標、技術細節）
3. 最適合處理此任務的 worker 類型
4. 具體的驗收標準（3-5 條）

請確保描述足夠具體，讓開發者可以直接開始執行。"""


def decompose_task(task_id: str) -> dict:
    task = KanbanDB.get_task(task_id)
    if not task:
        return {"error": f"Task {task_id} not found"}

    allowed_statuses = {"triage", "pending", "draft"}
    if task.get("status") not in allowed_statuses:
        return {"error": f"Task status must be one of {allowed_statuses}, got '{task.get('status')}'"}

    llm = LLMFactory.get_llm(role="pm", temperature=0.3)
    planner_llm = llm.with_structured_output(DecomposePlan)

    try:
        result = planner_llm.invoke([
            SystemMessage(content="你是一個專業的專案經理，負責將粗糙需求拆解成可執行的子任務。"),
            HumanMessage(content=_build_decompose_prompt(task))
        ])
    except Exception as e:
        logger.error(f"Decompose LLM call failed: {e}")
        return {"error": f"Decompose failed: {e}"}

    if not result or not result.tasks:
        return {"error": "LLM returned no tasks", "thought": result.thought_process if result else ""}

    created = []
    errors = []

    for sub in result.tasks:
        sub_tid = sub.task_id.strip()
        if not sub_tid:
            continue
        try:
            child = KanbanDB.create_task(
                id=sub_tid,
                title=sub.title,
                body=sub.objective,
                status="todo",
                assignee=sub.worker_type,
            )
            created.append(sub_tid)
        except Exception as e:
            errors.append({"task_id": sub_tid, "error": str(e)})
            continue

        link_ok = KanbanDB.link_tasks(task_id, sub_tid)
        if not link_ok:
            logger.warning(f"Could not link {task_id} -> {sub_tid}")

        for dep in sub.depends_on:
            dep = dep.strip()
            if dep and dep != task_id:
                KanbanDB.link_tasks(dep, sub_tid)

    KanbanDB.update_task(task_id, status="todo")

    KanbanDB.add_event(task_id, "decomposed", "system",
                       f"Decomposed into {len(created)} subtasks: {', '.join(created)}")

    return {
        "task_id": task_id,
        "thought": result.thought_process,
        "created": created,
        "count": len(created),
        "errors": errors if errors else None,
    }


def specify_task(task_id: str) -> dict:
    task = KanbanDB.get_task(task_id)
    if not task:
        return {"error": f"Task {task_id} not found"}

    llm = LLMFactory.get_llm(role="pm", temperature=0.2)
    spec_llm = llm.with_structured_output(TaskSpec)

    try:
        result = spec_llm.invoke([
            SystemMessage(content="你是一個技術產品經理，負責完善任務規格。"),
            HumanMessage(content=_build_specify_prompt(task))
        ])
    except Exception as e:
        logger.error(f"Specify LLM call failed: {e}")
        return {"error": f"Specify failed: {e}"}

    if not result:
        return {"error": "LLM returned empty result"}

    body = result.body.strip()
    if result.acceptance_criteria:
        ac_text = "\n" + "\n".join(f"- [ ] {ac}" for ac in result.acceptance_criteria)
        body += ac_text

    KanbanDB.update_task(task_id, title=result.title, body=body, assignee=result.worker_type)
    KanbanDB.add_event(task_id, "specified", "system", "Task spec rewritten by LLM")

    return {
        "task_id": task_id,
        "title": result.title,
        "body": body,
        "worker_type": result.worker_type,
        "acceptance_criteria": result.acceptance_criteria,
    }
