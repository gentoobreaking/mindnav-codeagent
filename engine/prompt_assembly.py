import os
import logging
import functools
from typing import List, Dict, Any, Optional
from langchain_core.messages import SystemMessage
from engine.config_loader import ConfigLoader
from engine.helpers import get_message_content

logger = logging.getLogger(__name__)

_cross_session_memory = None
_skill_matcher_cache = {}


def _get_cross_session_memory():
    global _cross_session_memory
    if _cross_session_memory is None:
        try:
            from engine.core.cross_session_memory import CrossSessionMemory
            _cross_session_memory = CrossSessionMemory()
        except Exception as e:
            logger.warning(f"CrossSessionMemory unavailable: {e}")
            _cross_session_memory = False
    return _cross_session_memory if _cross_session_memory else None


def _get_skill_matcher(role: str):
    global _skill_matcher_cache
    if role not in _skill_matcher_cache:
        try:
            from engine.skills.skill_matcher import SkillMatcher
            _skill_matcher_cache[role] = SkillMatcher(role=role)
        except Exception as e:
            logger.warning(f"SkillMatcher unavailable for {role}: {e}")
            _skill_matcher_cache[role] = False
    return _skill_matcher_cache[role] if _skill_matcher_cache[role] else None


@functools.lru_cache(maxsize=32)
def load_convention_file(path: str) -> Optional[str]:
    """Load a convention file with process-level caching."""
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                logger.debug(f"Loaded convention file: {path}")
                return f.read()
        except Exception as e:
            logger.error(f"Failed to read convention file {path}: {e}")
    else:
        logger.debug(f"Convention file not found: {path}")
    return None


class PromptAssembler:
    @staticmethod
    def assemble(role: str, task_description: str, state: Dict[str, Any], config: Dict[str, Any], cross_memory: Optional[object] = None) -> List[SystemMessage]:
        """
        Assemble system messages from different layers.
        
        Args:
            role: The role of the agent (e.g., 'coder', 'pm').
            task_description: Description of the current task/query for skill/memory matching.
            state: The current state of the agent node.
            config: The specific agent configuration from agents.yaml.
            cross_memory: Optional pre-initialized cross-session memory instance.
        """
        layer_config = ConfigLoader.load_config().get("prompt_layering", {})
        if not layer_config.get("enabled", False):
            # Backward compatibility: only return the system prompt from config
            return [SystemMessage(content=config.get("system_prompt", ""))]

        messages = []
        
        # 1. Stable Layer
        stable_content = PromptAssembler._assemble_stable_layer(role, config)
        if stable_content:
            messages.append(SystemMessage(content=stable_content))
            
        # 2. Skill Layer
        skill_content = PromptAssembler._assemble_skill_layer(role, task_description, state)
        if skill_content:
            messages.append(SystemMessage(content=skill_content))
            
        # 3. Memory Layer
        memory_content = PromptAssembler._assemble_memory_layer(state, cross_memory)
        if memory_content:
            messages.append(SystemMessage(content=memory_content))
            
        return messages

    @staticmethod
    def _assemble_stable_layer(role: str, agent_config: Dict[str, Any]) -> str:
        """Stable Layer: Personality/Rules/Identity (Cached, Role-Specific from config/)"""
        # __file__ = engine/prompt_assembly.py
        # os.path.dirname(__file__) = engine/
        # os.path.dirname(os.path.dirname(__file__)) = mindnav-codeagent/
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        # base_dir is already mindnav-codeagent/, config is directly under it
        config_dir = os.path.join(base_dir, "config")
        
        files_to_inject = [
            "AGENTS.md", "SOUL.md", "USER.md", "TOOLS.md", 
            "IDENTITY.md", "HEARTBEAT.md", "MEMORY.md", "BOOTSTRAP.md"
        ]
        
        injected_content = []
        # Inject global-policy.md first as the foundation
        policy_path = os.path.join(config_dir, "global", "global-policy.md")
        policy_content = load_convention_file(policy_path)
        if policy_content:
            injected_content.append(f"--- global-policy.md ---\n{policy_content}")

        for filename in files_to_inject:
            content = None
            # 1. Try role-specific directory: config/{role}/{filename}
            role_path = os.path.join(config_dir, role, filename)
            content = load_convention_file(role_path)
            
            # 2. Try global directory if role-specific not found: config/global/{filename}
            if not content:
                global_path = os.path.join(config_dir, "global", filename)
                content = load_convention_file(global_path)
            
            if content:
                injected_content.append(f"--- {filename} ({role}) ---\n{content}")
        
        if injected_content:
            return "\n\n".join(injected_content)
        
        # Fallback to agents.yaml system_prompt
        fallback = agent_config.get("system_prompt", "")
        if not fallback:
            logger.warning(f"No prompt content found for role '{role}' - all convention files missing and no system_prompt fallback")
        return fallback

    @staticmethod
    def _assemble_skill_layer(role: str, task_description: str, state: Dict[str, Any]) -> Optional[str]:
        """Skill Layer: Matched skills based on task description."""
        matcher = _get_skill_matcher(role)
        if matcher and task_description:
            try:
                matched = matcher.match(task_description)
                if matched:
                    # Use matcher's format_context if available
                    if hasattr(matcher, "format_context"):
                        skill_context = matcher.format_context(matched)
                    else:
                        skill_context = "\n".join([m.get("body", "") for m in matched])
                    
                    # Update skills_used in state
                    used = state.get("skills_used", [])
                    for m in matched:
                        if m.get("name") and m["name"] not in used:
                            used.append(m["name"])
                    state["skills_used"] = used
                    
                    return skill_context
            except Exception as e:
                logger.debug(f"Skill matching failed in PromptAssembler: {e}")
        return None

    @staticmethod
    def _assemble_memory_layer(state: Dict[str, Any], cross_memory: Optional[object] = None) -> Optional[str]:
        """Memory Layer: Cross-session summaries based on current context."""
        memory = cross_memory or _get_cross_session_memory()
        if memory and state.get("messages"):
            try:
                # last_msg could be a BaseMessage or a dict
                query = get_message_content(state["messages"][-1])
                
                if query:
                    query_snippet = query[:500]
                    results = memory.search(query_snippet)
                    if results:
                        if hasattr(memory, "format_context"):
                            return memory.format_context(results)
                        else:
                            return "\n".join([r.get("full_text", "") for r in results])
            except Exception as e:
                logger.debug(f"Memory search failed in PromptAssembler: {e}")
        return None
