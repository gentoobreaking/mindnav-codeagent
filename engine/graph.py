import logging
from typing import Annotated, List, TypedDict, Dict, Any, Literal
from langchain_core.messages import BaseMessage
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import ToolNode
from langgraph.types import Send, Command
import operator
import os
from dotenv import load_dotenv

from engine.web_search import search_web_templates
from engine.tools.web_scraper import scrape_web_page
from engine.tools.shell_tool import execute_safe_command
from engine.tools.github_tool import github_browse_repo
from engine.tools.git_audit import git_audit, rollback_skill
from engine.tool_adapter import trigger_skill
from engine.tools.todowrite_tool import todo_create, todo_update, todo_list
from engine.tools.question_tool import ask_question
from engine.tools.search_tool import grep_file, glob_file
from engine.tools.file_tool import read_file, write_file, edit_file, apply_patch
from engine.tools.child_session_tool import spawn_subagent, list_child_sessions
from engine.tools.lsp_tool import (
    lsp_go_to_definition, lsp_find_references, lsp_hover,
    lsp_document_symbols, lsp_workspace_symbols, lsp_go_to_implementation,
)
from engine.tools.kanban import KANBAN_TOOLS as kanban_tools
from engine.llm_factory import LLMFactory
from engine.config_loader import ConfigLoader
from engine.permission import PermissionChecker
from engine.tools.registry import ToolRegistry
from engine.nodes import (
    create_po_node,
    create_pm_node,
    create_architect_node,
    create_coder_node,
    create_security_node,
    create_qa_node,
    create_doc_node,
    create_researcher_node,
    create_devops_node,
    create_supervisor_node,
    create_planner_node,
    create_verifier_node,
    create_review_gate_node,
)
from engine.core.error_handling import ErrorState, create_error_handler_node
from engine.skills.task_executor import (
    create_task_executor,
    validate_dag,
    build_pending_dependencies,
    should_parallel_execute as create_fanout_router,
)

load_dotenv(os.path.expanduser("~/.env"))
load_dotenv()
logger = logging.getLogger(__name__)


class ProjectState(TypedDict):
    messages: Annotated[List[BaseMessage], operator.add]
    tasks: List[str]
    current_code: str
    docs: str
    iteration_count: int
    sender: str
    thread_id: str
    skills_used: List[str]
    _outcome_signal: object

    task_results: dict
    completed_task_ids: list
    pending_dependencies: dict
    route: str
    task_plan: object

    ac_items: list
    verified_acs: dict

    tech_spec: object
    adr_log: list

    token_usage: dict

    max_iterations: int

    agent_mode: str
    child_session_id: str
    parent_session_id: str

    # 錯誤處理欄位
    error_state: ErrorState
    recovery_target: str


def _route_after_planner(state: ProjectState) -> Literal["Supervisor", "execute_dag"]:
    if state.get("route") == "linear":
        return "Supervisor"
    return "execute_dag"


def _dag_router(state: ProjectState) -> Literal[str, list, "END"]:
    task_plan = state.get("task_plan")
    if not task_plan:
        logger.warning("[DAG] No task_plan in state, ending")
        return END

    valid, msg = validate_dag(task_plan)
    if not valid:
        logger.error(f"[DAG] Invalid task plan: {msg}")
        return END

    completed = set(state.get("completed_task_ids", []))
    pending = [
        t for t in task_plan.tasks
        if t.task_id not in completed
        and all(dep in completed for dep in t.depends_on)
    ]

    if not pending:
        return END

    if len(pending) > 1:
        return [Send("task_executor", {"task": t}) for t in pending]
    return "task_executor"


def build_project_graph(use_redis: bool = False, for_worker: bool = False, use_dynamic_tasks: bool = True):
    full_config = ConfigLoader.load_config()
    po_cfg = full_config.get("agents", {}).get("po", {})
    pm_cfg = full_config.get("agents", {}).get("pm", {})
    architect_cfg = full_config.get("agents", {}).get("architect", {})
    coder_cfg = full_config.get("agents", {}).get("coder", {})
    security_cfg = full_config.get("agents", {}).get("security", {})
    doc_cfg = full_config.get("agents", {}).get("doc", {})
    researcher_cfg = full_config.get("agents", {}).get("researcher", {})
    devops_cfg = full_config.get("agents", {}).get("devops", {})
    qa_cfg = full_config.get("agents", {}).get("qa", {})
    git_audit_policy = full_config.get("git_audit_policy", {})
    workflow_config = full_config.get("supervisor_workflow", {})
    route_opt = full_config.get("route_optimization", {})

    po_llm = LLMFactory.get_llm(role="po", temperature=0)
    pm_llm = LLMFactory.get_llm(role="pm", temperature=0)
    architect_llm = LLMFactory.get_llm(role="architect", temperature=0)
    coder_llm = LLMFactory.get_llm(role="coder", temperature=0)
    security_llm = LLMFactory.get_llm(role="security", temperature=0)
    doc_llm = LLMFactory.get_llm(role="doc", temperature=0)
    researcher_llm = LLMFactory.get_llm(role="researcher", temperature=0)
    devops_llm = LLMFactory.get_llm(role="devops", temperature=0)
    qa_llm = LLMFactory.get_llm(role="qa", temperature=0)

    registry = ToolRegistry()
    for fn in [
        search_web_templates, scrape_web_page, execute_safe_command,
        github_browse_repo, git_audit, rollback_skill, trigger_skill,
        todo_create, todo_update, todo_list,
        ask_question,
        grep_file, glob_file,
        read_file, write_file, edit_file, apply_patch,
        spawn_subagent, list_child_sessions,
    ]:
        registry.register(fn)
    if os.environ.get("KANBAN_TOOLS_ENABLED", "").lower() in ("1", "true", "yes"):
        for fn in kanban_tools:
            registry.register(fn)
    if os.environ.get("OPENCODE_EXPERIMENTAL_LSP_TOOL", "").lower() in ("true", "1", "yes"):
        for fn in [
            lsp_go_to_definition, lsp_find_references, lsp_hover,
            lsp_document_symbols, lsp_workspace_symbols, lsp_go_to_implementation,
        ]:
            registry.register(fn)

    tools = list(registry.list().values())

    perm_checker = PermissionChecker()

    async def permission_wrapped_tool_node(state: ProjectState):
        sender = state.get("sender", "")
        all_tools = list(registry.list().values())
        filtered = perm_checker.filter_tools(sender, all_tools)
        node = ToolNode(filtered)
        return await node.ainvoke(state)

    tool_node = ToolNode(tools)

    builder = StateGraph(ProjectState)

    builder.add_node("Supervisor", create_supervisor_node(workflow_config, route_opt))
    builder.add_node("PO", create_po_node(po_cfg, po_llm))
    builder.add_node("PM", create_pm_node(pm_cfg, pm_llm, git_audit_policy))
    builder.add_node("Architect", create_architect_node(architect_cfg, architect_llm))
    builder.add_node("Coder", create_coder_node(coder_cfg, coder_llm, perm_checker.filter_tools("Coder", tools)))
    builder.add_node("Security", create_security_node(security_cfg, security_llm))
    builder.add_node("Doc", create_doc_node(doc_cfg, doc_llm))
    builder.add_node("Researcher", create_researcher_node(researcher_cfg, researcher_llm))
    builder.add_node("QA", create_qa_node(qa_cfg, qa_llm))
    builder.add_node("DevOps", create_devops_node(devops_cfg, devops_llm))
    builder.add_node("Verifier", create_verifier_node())
    builder.add_node("ReviewGate", create_review_gate_node())
    builder.add_node("ErrorHandler", create_error_handler_node())
    builder.add_node("tools", permission_wrapped_tool_node)

    if use_dynamic_tasks:
        builder.add_node("planner", create_planner_node())
        builder.add_node("task_executor", create_task_executor())
        builder.set_entry_point("planner")
    else:
        builder.set_entry_point("Supervisor")

    all_nodes = {"PO", "PM", "Architect", "Coder", "Security", "Doc", "Researcher", "QA", "DevOps", "Verifier", "ReviewGate", "ErrorHandler", END}

    def supervisor_router(state: ProjectState):
        return state.get("sender", "PO")

    if use_dynamic_tasks:
        builder.add_conditional_edges(
            "planner",
            _route_after_planner,
            {"Supervisor": "Supervisor", "execute_dag": "execute_dag"}
        )

        builder.add_node("execute_dag", lambda state: state)

        def dag_router(state: ProjectState):
            return _dag_router(state)

        builder.add_conditional_edges(
            "execute_dag",
            dag_router,
            {"task_executor": "task_executor", END: END}
        )

        def after_executor_router(state: ProjectState):
            return "execute_dag"

        builder.add_edge("task_executor", "execute_dag")

    builder.add_conditional_edges("Supervisor", supervisor_router, {n: n for n in all_nodes})
    
    # ErrorHandler 路由到恢復目標
    def error_recovery_router(state: ProjectState):
        return state.get("recovery_target", "PM")
    
    builder.add_conditional_edges(
        "ErrorHandler",
        error_recovery_router,
        {n: n for n in all_nodes if n != "ErrorHandler"}
    )
    
    for node in ["PO", "PM", "Architect", "Coder", "Security", "Doc", "Researcher", "QA", "DevOps", "Verifier", "ReviewGate"]:
        builder.add_edge(node, "Supervisor")
    builder.add_edge("tools", "Coder")

    if use_redis:
        import asyncio
        import redis
        from redisvl.exceptions import RedisSearchError
        from langgraph.checkpoint.redis import RedisSaver

        class AsyncRedisCheckpointer(RedisSaver):
            _instances = 0

            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                AsyncRedisCheckpointer._instances += 1

            async def aget_tuple(self, config):
                return await asyncio.get_running_loop().run_in_executor(
                    None, self.get_tuple, config
                )

            async def aput(self, config, checkpoint, metadata=None, new_versions=None):
                return await asyncio.get_running_loop().run_in_executor(
                    None, lambda: self.put(config, checkpoint, metadata, new_versions)
                )

            async def aput_writes(self, config, writes, task_id=None):
                return await asyncio.get_running_loop().run_in_executor(
                    None, lambda: self.put_writes(config, writes, task_id)
                )

            async def aget(self, config):
                return await asyncio.get_running_loop().run_in_executor(
                    None, self.get, config
                )

            async def alist(self, config, filter=None, limit=None):
                return await asyncio.get_running_loop().run_in_executor(
                    None, lambda: self.list(config, filter, limit)
                )

            async def adelete_thread(self, thread_id):
                return await asyncio.get_running_loop().run_in_executor(
                    None, self.delete_thread, thread_id
                )

        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
        try:
            saver = AsyncRedisCheckpointer(redis_url=redis_url)
            try:
                saver.setup()
            except (redis.exceptions.ResponseError, RedisSearchError) as e:
                if "Index already exists" in str(e):
                    logger.info("[Graph] Redis index already exists, skipping setup.")
                else:
                    raise e
            logger.info(f"[Graph] 使用 RedisSaver ({redis_url}) 建圖")
        except Exception as e:
            logger.warning(f"[Graph] Redis 不可用 ({e}), fallback 到 MemorySaver")
            if for_worker:
                return builder.compile(checkpointer=MemorySaver(), interrupt_after=["Coder"])
            return builder.compile(checkpointer=MemorySaver(), interrupt_before=["Coder"])
        if for_worker:
            return builder.compile(checkpointer=saver, interrupt_after=["Coder"])
        return builder.compile(checkpointer=saver, interrupt_before=["Coder"])

    memory = MemorySaver()
    return builder.compile(checkpointer=memory)