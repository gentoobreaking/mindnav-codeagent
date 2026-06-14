"""
智慧工具推薦系統

根據角色、任務類型、當前狀態推薦最適合的工具，並提供優先級排序。
"""

from typing import List, Dict, Any, Callable, Optional
from engine.agent_registry import AgentRegistry


class ToolRecommender:
    """智慧工具推薦系統"""
    
    def __init__(self):
        self.registry = AgentRegistry()
        
        # 基於角色的預設工具（高頻使用，高優先級）
        self.role_defaults = {
            "Coder": ["file_tool", "search_tool", "shell_tool", "git_audit", "apply_patch"],
            "Architect": ["file_tool", "search_tool", "grep_file", "glob_file"],
            "PM": ["todo_create", "todo_update", "todo_list", "file_tool", "question_tool"],
            "QA": ["shell_tool", "grep_file", "glob_file", "file_tool"],
            "Security": ["git_audit", "grep_file", "glob_file", "shell_tool"],
            "Researcher": ["search_web_templates", "scrape_web_page", "github_browse_repo", "search_tool"],
            "DevOps": ["shell_tool", "git_audit", "rollback_skill", "rag_sync"],
            "Doc": ["file_tool", "glob_file", "grep_file"],
            "PO": [],  # PO 不需要工具
        }
        
        # 基於任務類型的推薦（中優先級）
        self.task_recommendations = {
            "code_generation": ["file_tool", "apply_patch", "shell_tool"],
            "code_review": ["grep_file", "glob_file", "file_tool"],
            "testing": ["shell_tool", "grep_file", "file_tool"],
            "deployment": ["shell_tool", "git_audit", "rollback_skill"],
            "documentation": ["file_tool", "glob_file"],
            "research": ["search_web_templates", "scrape_web_page", "github_browse_repo"],
            "security_audit": ["grep_file", "git_audit", "glob_file"],
            "refactoring": ["file_tool", "grep_file", "glob_file"],
            "bug_fix": ["file_tool", "grep_file", "shell_tool"],
        }
        
        # 基於狀態的情境推薦（情境觸發）
        self.state_triggers = {
            "needs_rag_sync": ["rag_sync"],
            "needs_rollback": ["rollback_skill"],
            "needs_testing": ["shell_tool"],
            "needs_documentation": ["file_tool"],
            "needs_security_audit": ["grep_file", "git_audit"],
            "has_errors": ["shell_tool", "file_tool"],
            "needs_review": ["grep_file", "glob_file"],
        }
        
        # 工具使用頻率（可基於統計動態調整）
        self.tool_frequency = {
            "file_tool": 100,
            "shell_tool": 80,
            "grep_file": 60,
            "glob_file": 50,
            "search_tool": 70,
            "git_audit": 40,
            "apply_patch": 30,
            "todo_create": 20,
            "todo_update": 20,
            "todo_list": 15,
        }
    
    def recommend_tools(
        self, 
        role: str, 
        task: str = "", 
        state: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        推薦工具清單
        
        Args:
            role: 角色名稱（如 "Coder", "Architect"）
            task: 任務描述（用於分類）
            state: 當前狀態（用於情境推薦）
        
        Returns:
            包含 defaults, task_specific, context_specific, priority_order 的字典
        """
        state = state or {}
        
        result = {
            "defaults": [],
            "task_specific": [],
            "context_specific": [],
            "priority_order": [],
            "reasons": {}
        }
        
        # 1. 角色預設工具（高優先級）
        result["defaults"] = self.role_defaults.get(role, [])
        result["reasons"]["defaults"] = f"角色 {role} 的預設工具"
        
        # 2. 任務類型推薦（中優先級）
        task_type = self._classify_task(task)
        result["task_specific"] = self.task_recommendations.get(task_type, [])
        result["reasons"]["task_specific"] = f"任務類型: {task_type}"
        
        # 3. 狀態情境推薦（情境觸發）
        context_tools = []
        for trigger, tools in self.state_triggers.items():
            if state.get(trigger):
                context_tools.extend(tools)
                result["reasons"][f"trigger_{trigger}"] = f"狀態觸發: {trigger}"
        result["context_specific"] = list(set(context_tools))
        
        # 4. 合併並排序（defaults > task_specific > context_specific > frequency）
        all_tools = []
        seen = set()
        
        # 高優先級：defaults
        for tool in result["defaults"]:
            if tool not in seen:
                all_tools.append((tool, 3))  # 優先級 3 = 高
                seen.add(tool)
        
        # 中優先級：task_specific
        for tool in result["task_specific"]:
            if tool not in seen:
                all_tools.append((tool, 2))  # 優先級 2 = 中
                seen.add(tool)
        
        # 情境優先級：context_specific
        for tool in result["context_specific"]:
            if tool not in seen:
                all_tools.append((tool, 2))  # 優先級 2 = 中
                seen.add(tool)
        
        # 按優先級和頻率排序
        all_tools.sort(key=lambda x: (x[1], self.tool_frequency.get(x[0], 0)), reverse=True)
        
        result["priority_order"] = [t[0] for t in all_tools]
        
        return result
    
    def _classify_task(self, task: str) -> str:
        """
        分類任務類型
        
        Args:
            task: 任務描述
        
        Returns:
            任務類型字符串
        """
        if not task:
            return "code_generation"  # 預設
        
        task_lower = task.lower()
        
        # 測試（需在代碼生成之前判斷，避免 "寫" 關鍵詞衝突）
        if any(kw in task_lower for kw in ["test", "測試", "pytest", "unittest"]):
            return "testing"
        
        # 文件（需在代碼生成之前判斷，避免 "寫" 關鍵詞衝突）
        if any(kw in task_lower for kw in ["readme", "doc", "文件", "文檔", "說明"]):
            return "documentation"
        
        # 安全審計（需在 check 之前判斷）
        if any(kw in task_lower for kw in ["vulnerability", "security", "安全", "audit", "漏洞"]):
            return "security_audit"
        
        # 重構
        if any(kw in task_lower for kw in ["refactor", "重構", "優化", "optimize"]):
            return "refactoring"
        
        # Bug 修復
        if any(kw in task_lower for kw in ["bug", "fix", "修復", "錯誤", "error"]):
            return "bug_fix"
        
        # 代碼審查
        if any(kw in task_lower for kw in ["review", "審查", "檢查", "check", "inspect"]):
            return "code_review"
        
        # 部署
        if any(kw in task_lower for kw in ["deploy", "部署", "release", "上線"]):
            return "deployment"
        
        # 研究
        if any(kw in task_lower for kw in ["research", "調研", "研究", "search", "查詢", "search_web"]):
            return "research"
        
        # 代碼生成（放最後）
        if any(kw in task_lower for kw in ["實作", "開發", "create", "implement", "code", "新增", "添加", "寫"]):
            return "code_generation"
        
        return "code_generation"  # 預設
    
    def get_tool_priority(self, tool_name: str, recommendations: Dict[str, Any]) -> str:
        """
        取得工具的優先級標籤
        
        Args:
            tool_name: 工具名稱
            recommendations: 推薦結果
        
        Returns:
            優先級字符串: "high", "medium", "low"
        """
        if tool_name in recommendations["defaults"]:
            return "high"
        elif tool_name in recommendations["task_specific"] or tool_name in recommendations["context_specific"]:
            return "medium"
        else:
            return "low"
    
    def build_tool_context(self, recommendations: Dict[str, Any]) -> str:
        """
        建構工具推薦上下文（用於注入 system prompt）
        
        Args:
            recommendations: 推薦結果
        
        Returns:
            格式化的工具推薦說明
        """
        lines = ["## 推薦工具"]
        
        if recommendations["defaults"]:
            lines.append(f"**預設工具**: {', '.join(recommendations['defaults'])}")
        
        if recommendations["task_specific"]:
            lines.append(f"**任務相關**: {', '.join(recommendations['task_specific'])}")
        
        if recommendations["context_specific"]:
            lines.append(f"**情境工具**: {', '.join(recommendations['context_specific'])}")
        
        if recommendations["priority_order"]:
            lines.append(f"\n**推薦順序**: {' > '.join(recommendations['priority_order'][:5])}")
        
        lines.append("\n建議優先使用推薦工具，以提高執行效率。")
        
        return "\n".join(lines)


def create_tool_recommender() -> ToolRecommender:
    """工廠函數：創建 ToolRecommender 實例"""
    return ToolRecommender()
