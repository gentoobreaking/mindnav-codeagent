import re
import os
from typing import Callable, Dict, Any
from langchain_core.messages import SystemMessage, HumanMessage
from engine.llm_factory import LLMFactory
from engine.nodes.task_models import TaskPlan
from engine.helpers import get_message_content


_PROJECT_KEYWORDS = re.compile(
    r"同時|平行|分散|併發|多個|多工|concurrent|parallel|simultaneous|"
    r"爬蟲?|爬取|多個網站|research|study|investigate|研究|分析|analyze|compare|"
    r"整合|integration|不同來源|不同的|together|實作|開發|建置",
    re.I
)

_SIMPLE_KEYWORDS = re.compile(
    r"^問|what|how|why|解釋|說明|什麼是|請問|help me understand|"
    r"幫我查|幫我找|幫我看|帮我查|帮我找|帮我看|"
    r"解釋一下|說一下|告訴我|给我看看",
    re.I
)

LONG_TASK_THRESHOLD = 150


_COMPLEXITY_WEIGHT = {"low": 1, "medium": 2, "high": 3}
_DEFAULT_MAX_ITERATIONS = 8


def compute_max_iterations(task_plan) -> int:
    if not task_plan or not task_plan.tasks:
        return _DEFAULT_MAX_ITERATIONS
    num_tasks = len(task_plan.tasks)
    complexity_sum = 0
    for t in task_plan.tasks:
        c = getattr(t, "complexity", "medium")
        complexity_sum += _COMPLEXITY_WEIGHT.get(c, 2)
    return max(_DEFAULT_MAX_ITERATIONS, num_tasks * 2, complexity_sum)


def _load_soul_md(role: str) -> str:
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    soul_path = os.path.join(base_dir, "config", role, "SOUL.md")
    if os.path.exists(soul_path):
        try:
            with open(soul_path, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if content:
                    return content
        except Exception:
            pass
    return None


def _get_planner_prompt() -> str:
    prompt = _load_soul_md("planner")
    if prompt:
        return prompt
    return """你是一個高階架構師兼專案經理。請將複雜任務拆解成可平行執行的子任務。"""


PLANNER_SYSTEM_PROMPT = _get_planner_prompt()


def needs_decomposition(user_task: str) -> bool:
    if not user_task or len(user_task.strip()) < 10:
        return False
    if _PROJECT_KEYWORDS.search(user_task):
        return True
    if _SIMPLE_KEYWORDS.search(user_task):
        return False
    if len(user_task) > LONG_TASK_THRESHOLD:
        return True
    return False


async def planner_node(state: Dict[str, Any]) -> Dict[str, Any]:
    if not state.get("messages"):
        return {"route": "linear"}

    user_task = get_message_content(state["messages"][-1])

    if not needs_decomposition(user_task):
        return {"route": "linear", "task_plan": None}

    try:
        llm = LLMFactory.get_llm(role="pm", temperature=0)
        planner_llm = llm.with_structured_output(TaskPlan)

        result = await planner_llm.ainvoke([
            SystemMessage(content=PLANNER_SYSTEM_PROMPT),
            HumanMessage(content=f"請拆解以下任務：\n{user_task}")
        ])

        if not result.tasks:
            return {"route": "linear", "task_plan": None}

        ac_items = getattr(result, "ac_items", [])
        max_iterations = compute_max_iterations(result)
        return {
            "route": "dynamic",
            "task_plan": result,
            "ac_items": ac_items,
            "max_iterations": max_iterations,
        }

    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"Planner 拆解失敗: {e}，降級為線性流程")
        return {"route": "linear", "task_plan": None}


def create_planner_node(config: Dict[str, Any] = None) -> Callable:
    return planner_node