from typing import Dict, Any, List, Optional
from engine.config_loader import ConfigLoader


class AgentDef:
    def __init__(self, name: str, cfg: dict):
        self.name = name
        self.role = cfg.get("role", name)
        self.model = cfg.get("model", "")
        self.description = cfg.get("description", "")
        self.mode = cfg.get("mode", "primary")
        self.authorized_skills: List[str] = cfg.get("authorized_skills", [])
        self.permissions: Dict[str, str] = cfg.get("permissions", {})
        self.temperature: Optional[float] = cfg.get("temperature")
        self.extra: dict = {k: v for k, v in cfg.items() if k not in (
            "role", "model", "description", "mode", "authorized_skills", "permissions", "temperature"
        )}

    @property
    def is_primary(self) -> bool:
        return self.mode == "primary"

    def __repr__(self):
        return f"AgentDef({self.name}, mode={self.mode})"


class AgentRegistry:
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
        self._agents: Dict[str, AgentDef] = {}
        self._load()

    def _load(self):
        full_config = ConfigLoader.load_config()
        agents_cfg = full_config.get("agents", {})
        for name, cfg in agents_cfg.items():
            if isinstance(cfg, dict):
                self._agents[name] = AgentDef(name, cfg)

    def get(self, name: str) -> Optional[AgentDef]:
        return self._agents.get(name)

    def list(self) -> Dict[str, AgentDef]:
        return dict(self._agents)

    def list_primary(self) -> Dict[str, AgentDef]:
        return {n: a for n, a in self._agents.items() if a.is_primary}

    def list_subagents(self) -> Dict[str, AgentDef]:
        return {n: a for n, a in self._agents.items() if not a.is_primary}

    def reload(self):
        self._agents.clear()
        self._load()

    def get_description_context(self, agent_names: List[str]) -> str:
        lines = []
        for name in agent_names:
            agent = self.get(name)
            if agent and agent.description:
                lines.append(f"- **{name}** ({agent.mode}): {agent.description}")
        return "\n".join(lines)
