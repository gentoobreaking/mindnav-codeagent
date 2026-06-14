import json
import yaml
import os
import re
from typing import Any, Dict, Optional

_OPCODE_MODEL_RE = re.compile(r'^(\w+)/(.+)')


class ConfigLoader:
    _config: Dict[str, Any] = {}
    _config_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config") + "/"
    _opencode_config: Optional[Dict[str, Any]] = None

    @classmethod
    def load_config(cls, config_name: str = "agents.yaml"):
        if config_name not in cls._config:
            path = os.path.join(cls._config_path, config_name)
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    cls._config[config_name] = yaml.safe_load(f)
            else:
                cls._config[config_name] = {}
        return cls._config[config_name]

    @classmethod
    def load_opencode_config(cls) -> Dict[str, Any]:
        """Load OpenCode config from ~/.config/opencode/opencode.json and .opencode/agents/*.md"""
        if cls._opencode_config is not None:
            return cls._opencode_config

        result = {"agents": {}, "permissions": {}, "models": {}}

        # 1. Load ~/.config/opencode/opencode.json
        opencode_json = os.path.expanduser("~/.config/opencode/opencode.json")
        if os.path.exists(opencode_json):
            try:
                with open(opencode_json) as f:
                    data = json.load(f)
                # Extract agent configs
                for key, val in data.items():
                    if key == "agent" and isinstance(val, dict):
                        for agent_name, agent_cfg in val.items():
                            result["agents"][agent_name] = agent_cfg
                    elif key == "permission" and isinstance(val, dict):
                        result["permissions"] = val
                    elif key == "providers" and isinstance(val, dict):
                        result["models"] = val
            except (json.JSONDecodeError, OSError) as e:
                pass

        # 2. Load .opencode/agents/*.md (project-level agent defs)
        project_root = os.getcwd()
        agents_dir = os.path.join(project_root, ".opencode", "agents")
        if os.path.isdir(agents_dir):
            for fname in os.listdir(agents_dir):
                if fname.endswith(".md"):
                    fpath = os.path.join(agents_dir, fname)
                    try:
                        with open(fpath) as f:
                            content = f.read()
                        agent_def = cls._parse_agent_md(content)
                        if agent_def and agent_def.get("name"):
                            result["agents"][agent_def["name"]] = agent_def
                    except OSError:
                        continue

        cls._opencode_config = result
        return result

    @classmethod
    def _parse_agent_md(cls, content: str) -> Optional[Dict[str, Any]]:
        """Parse .opencode/agents/*.md frontmatter into agent config."""
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 3:
                try:
                    return yaml.safe_load(parts[1])
                except yaml.YAMLError:
                    pass
        return None

    @classmethod
    def map_opencode_model(cls, opencode_model: str) -> str:
        """Map OpenCode model notation (e.g. 'anthropic/claude-sonnet-4') to mindnav notation (e.g. 'nvidia:anthropic/claude-sonnet-4')."""
        m = _OPCODE_MODEL_RE.match(opencode_model)
        if not m:
            return opencode_model
        provider = m.group(1)
        model = m.group(2)

        # Map OpenCode provider names to mindnav provider names
        provider_map = {
            "anthropic": "nvidia",
            "openai": "nvidia",
            "google": "nvidia",
            "meta": "nvidia",
            "mistral": "nvidia",
            "deepseek": "nvidia",
            "qwen": "nvidia",
            "z": "nvidia",
            "moonshot": "nvidia",
        }
        mapped_provider = provider_map.get(provider, provider)
        return f"{mapped_provider}:{model}"

    @classmethod
    def get_agent_config(cls, role: str):
        config = cls.load_config("agents.yaml")
        return config.get('agents', {}).get(role, {})

    @classmethod
    def get_workflow_config(cls):
        config = cls.load_config("agents.yaml")
        return config.get('supervisor_workflow', {})

    @classmethod
    def get_opencode_model_override(cls, role: str) -> Optional[str]:
        """Get model override from OpenCode config (lower priority than agents.yaml)."""
        oc = cls.load_opencode_config()
        agent_cfg = oc.get("agents", {}).get(role, {})
        model = agent_cfg.get("model")
        if model:
            return cls.map_opencode_model(model)
        return None

    @classmethod
    def get_opencode_temperature_override(cls, role: str) -> Optional[float]:
        """Get temperature override from OpenCode config."""
        oc = cls.load_opencode_config()
        agent_cfg = oc.get("agents", {}).get(role, {})
        temp = agent_cfg.get("temperature")
        if temp is not None:
            return float(temp)
        return None
