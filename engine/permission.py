"""
權限檢查 + 工具推薦系統

結合權限過濾與智慧工具推薦。
"""

import fnmatch
from typing import Dict, Optional, List, Callable, Any
from engine.agent_registry import AgentRegistry
from engine.tools.tool_recommendation import ToolRecommender


class PermissionChecker:
    """權限檢查 + 工具推薦"""
    
    def __init__(self):
        self.registry = AgentRegistry()
        self.recommender = ToolRecommender()
    
    def check(self, agent_name: str, tool_name: str) -> str:
        """Check if an agent is allowed to use a tool. Returns 'allow', 'ask', or 'deny'."""
        agent = self.registry.get(agent_name)
        if not agent:
            return "allow"
        permissions = agent.permissions
        if not permissions:
            return "allow"

        # Check tool-level permission first (e.g., "edit": "deny")
        if tool_name in permissions:
            return permissions[tool_name]

        # Check glob patterns (e.g., "bash": { "git *": "ask" })
        for key, value in permissions.items():
            if isinstance(value, dict):
                sub_perms = value
                for sub_key, sub_val in sub_perms.items():
                    if fnmatch.fnmatch(tool_name, sub_key):
                        return sub_val
            elif isinstance(value, str) and fnmatch.fnmatch(tool_name, key):
                return value

        return "allow"
    
    def filter_tools(self, agent_name: str, tools: List[Callable]) -> List[Callable]:
        """Filter tools list for an agent - remove denied tools."""
        allowed = []
        for tool_fn in tools:
            name = getattr(tool_fn, "name", None) or tool_fn.__name__
            result = self.check(agent_name, name)
            if result != "deny":
                allowed.append(tool_fn)
        return allowed
    
    def filter_and_recommend(
        self, 
        agent_name: str, 
        all_tools: List[Callable],
        state: Optional[Dict[str, Any]] = None,
        task: str = ""
    ) -> Dict[str, Any]:
        """
        過濾 + 推薦工具
        
        Args:
            agent_name: Agent 名稱
            all_tools: 所有可用工具清單
            state: 當前狀態
            task: 任務描述
        
        Returns:
            包含 allowed, recommended, prioritized, reasons 的字典
        """
        state = state or {}
        
        # 1. 過濾（現有邏輯）
        allowed = self.filter_tools(agent_name, all_tools)
        
        # 2. 取得 agent 定義（取得 role）
        agent = self.registry.get(agent_name)
        role = agent.role if agent else agent_name
        
        # 3. 推薦
        recommendations = self.recommender.recommend_tools(role, task, state)
        
        # 4. 建立工具映射
        tool_map = {}
        for tool_fn in all_tools:
            name = getattr(tool_fn, "name", None) or tool_fn.__name__
            tool_map[name] = tool_fn
        
        # 5. 標註優先級並排序
        prioritized = []
        allowed_set = {getattr(t, "name", None) or t.__name__ for t in allowed}
        
        for tool_name in recommendations["priority_order"]:
            if tool_name in tool_map and tool_name in allowed_set:
                priority = self.recommender.get_tool_priority(tool_name, recommendations)
                prioritized.append({
                    "tool": tool_map[tool_name],
                    "name": tool_name,
                    "priority": priority
                })
        
        # 6. 其餘允許的工具（低優先級）
        prioritized_names = {p["name"] for p in prioritized}
        for tool_fn in allowed:
            name = getattr(tool_fn, "name", None) or tool_fn.__name__
            if name not in prioritized_names:
                prioritized.append({
                    "tool": tool_fn,
                    "name": name,
                    "priority": "low"
                })
        
        # 7. 建構工具上下文
        tool_context = self.recommender.build_tool_context(recommendations)
        
        return {
            "allowed": allowed,
            "recommended": recommendations["priority_order"],
            "prioritized": prioritized,
            "reasons": recommendations["reasons"],
            "tool_context": tool_context,
            # 方便節點使用的字段
            "high_priority_tools": [p["tool"] for p in prioritized if p["priority"] == "high"],
            "medium_priority_tools": [p["tool"] for p in prioritized if p["priority"] == "medium"],
        }
    
    def get_permission_description(self, agent_name: str, tool_name: str) -> str:
        """取得權限說明"""
        result = self.check(agent_name, tool_name)
        descriptions = {
            "allow": f"Agent '{agent_name}' 可以使用工具 '{tool_name}'",
            "ask": f"Agent '{agent_name}' 使用工具 '{tool_name}' 需要確認",
            "deny": f"Agent '{agent_name}' 禁止使用工具 '{tool_name}'"
        }
        return descriptions.get(result, f"未知權限狀態: {result}")
