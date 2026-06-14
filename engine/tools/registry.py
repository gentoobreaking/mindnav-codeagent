import logging
from typing import Dict, Any, Callable, List, Optional
from langchain_core.tools import tool as langchain_tool

logger = logging.getLogger(__name__)


class ToolRegistry:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._tools: Dict[str, Callable] = {}
        self._tool_meta: Dict[str, dict] = {}

    def register(self, fn: Callable, metadata: Optional[dict] = None) -> Callable:
        name = getattr(fn, "name", None) or fn.__name__
        self._tools[name] = fn
        if metadata:
            self._tool_meta[name] = metadata
        logger.info(f"Tool registered: {name}")
        return fn

    def unregister(self, name: str) -> bool:
        if name in self._tools:
            del self._tools[name]
            self._tool_meta.pop(name, None)
            logger.info(f"Tool unregistered: {name}")
            return True
        return False

    def get(self, name: str) -> Optional[Callable]:
        return self._tools.get(name)

    def get_metadata(self, name: str) -> dict:
        return self._tool_meta.get(name, {})

    def list(self, agent_name: Optional[str] = None) -> Dict[str, Callable]:
        if agent_name is None:
            return dict(self._tools)
        from engine.permission import PermissionChecker
        checker = PermissionChecker()
        return {
            name: fn for name, fn in self._tools.items()
            if checker.check(agent_name, name) != "deny"
        }

    def list_all(self) -> List[str]:
        return list(self._tools.keys())

    def register_mcp(self, name: str, fn: Callable, server: str, metadata: Optional[dict] = None) -> Callable:
        meta = {"source": "mcp", "server": server}
        if metadata:
            meta.update(metadata)
        return self.register(fn, meta)

    def reset(self):
        self._tools.clear()
        self._tool_meta.clear()
