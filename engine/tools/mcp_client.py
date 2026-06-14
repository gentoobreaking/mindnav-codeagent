import json
import logging
import asyncio
from typing import Dict, Any, List, Optional, Callable
from engine.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)


class MCPTool:
    def __init__(self, name: str, description: str, parameters: dict, server_name: str):
        self.name = name
        self.description = description
        self.parameters = parameters
        self.server_name = server_name

    def to_json(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "server": self.server_name,
        }


class MCPClient:
    def __init__(self, server_name: str, base_url: str, api_key: Optional[str] = None):
        self.server_name = server_name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._tools: Dict[str, MCPTool] = {}
        self._registry = ToolRegistry()
        self._connected = False

    async def connect(self) -> bool:
        try:
            import aiohttp
            headers = {"Content-Type": "application/json"}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"

            async with aiohttp.ClientSession(headers=headers) as session:
                async with session.get(f"{self.base_url}/tools") as resp:
                    if resp.status != 200:
                        logger.warning(f"MCP {self.server_name}: HTTP {resp.status}")
                        return False
                    data = await resp.json()

            tool_list = data if isinstance(data, list) else data.get("tools", data.get("functions", []))
            for tdef in tool_list:
                mt = MCPTool(
                    name=tdef.get("name", tdef.get("function", {}).get("name", "unknown")),
                    description=tdef.get("description", tdef.get("function", {}).get("description", "")),
                    parameters=tdef.get("parameters", tdef.get("function", {}).get("parameters", {})),
                    server_name=self.server_name,
                )
                self._tools[mt.name] = mt

            if self._tools:
                await self._register_tools()
                self._connected = True
                logger.info(f"MCP connected: {self.server_name} ({len(self._tools)} tools)")
                return True

            logger.warning(f"MCP {self.server_name}: no tools found")
            return False

        except ImportError:
            logger.error("aiohttp required for MCP client: pip install aiohttp")
            return False
        except Exception as e:
            logger.error(f"MCP connect failed {self.server_name}: {e}")
            return False

    async def _register_tools(self):
        for name, mt in self._tools.items():
            async def make_handler(tool_name: str = name):
                async def handler(**kwargs):
                    return await self._call_tool(tool_name, kwargs)
                handler.__name__ = tool_name
                handler.__doc__ = mt.description
                return handler

            fn = await make_handler()
            from langchain_core.tools import tool
            wrapped = tool(fn)
            self._registry.register_mcp(wrapped, server=self.server_name)

    async def _call_tool(self, tool_name: str, arguments: dict) -> str:
        import aiohttp
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload = {
            "tool": tool_name,
            "arguments": arguments,
        }

        try:
            async with aiohttp.ClientSession(headers=headers) as session:
                async with session.post(f"{self.base_url}/call", json=payload) as resp:
                    if resp.status != 200:
                        return f"MCP error: HTTP {resp.status}"
                    result = await resp.json()
                    return json.dumps(result, ensure_ascii=False, indent=2)
        except Exception as e:
            return f"MCP call failed: {e}"

    def list_tools(self) -> List[MCPTool]:
        return list(self._tools.values())

    def is_connected(self) -> bool:
        return self._connected

    async def disconnect(self):
        for name in list(self._tools.keys()):
            self._registry.unregister(name)
        self._tools.clear()
        self._connected = False
