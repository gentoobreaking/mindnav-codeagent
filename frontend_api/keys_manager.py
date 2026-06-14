import os
import re
import logging

logger = logging.getLogger(__name__)

ENV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")

CATEGORIES = [
    {"id": "llm",     "label": "LLM Providers"},
    {"id": "tools",   "label": "Tool API Keys"},
    {"id": "messaging", "label": "Messaging Platforms"},
    {"id": "settings", "label": "Agent Settings"},
]

KEY_METADATA: dict[str, dict] = {
    "NVIDIA_API_KEY": {
        "category": "llm",
        "description": "NVIDIA NIM API 金鑰 — 主要推理提供者",
        "provider_url": "https://build.nvidia.com",
        "sensitive": True,
    },
    "NVIDIA_API_URL": {
        "category": "llm",
        "description": "NVIDIA NIM API 端點 URL",
        "provider_url": "https://build.nvidia.com",
        "sensitive": False,
    },
    "HF_API_KEY": {
        "category": "llm",
        "description": "HuggingFace Inference API 金鑰（免費方案）",
        "provider_url": "https://huggingface.co/settings/tokens",
        "sensitive": True,
    },
    "HF_API_URL": {
        "category": "llm",
        "description": "HuggingFace Inference API 端點 URL",
        "provider_url": "https://api-inference.huggingface.co",
        "sensitive": False,
    },
    "LOCAL_LLM_URL": {
        "category": "llm",
        "description": "本地 LLM 端點（Ollama / llama-cpp-python / vLLM）",
        "provider_url": "",
        "sensitive": False,
    },
    "CODER_MODEL": {
        "category": "llm",
        "description": "Coder 角色使用的模型",
        "provider_url": "",
        "sensitive": False,
    },
    "PM_MODEL": {
        "category": "llm",
        "description": "PM 角色使用的模型",
        "provider_url": "",
        "sensitive": False,
    },
    "DOC_MODEL": {
        "category": "llm",
        "description": "Doc 角色使用的模型",
        "provider_url": "",
        "sensitive": False,
    },
    "LLM_FALLBACK_URLS": {
        "category": "llm",
        "description": "全域 Fallback 模型鏈（逗號分隔）",
        "provider_url": "",
        "sensitive": False,
    },
    "TAVILY_API_KEY": {
        "category": "tools",
        "description": "Tavily Search API 金鑰（網路搜索工具）",
        "provider_url": "https://tavily.com",
        "sensitive": True,
    },
    "REDIS_URL": {
        "category": "tools",
        "description": "Redis 連線字串（session 儲存 / 任務佇列）",
        "provider_url": "",
        "sensitive": False,
    },
    "TELEGRAM_BOT_TOKEN": {
        "category": "messaging",
        "description": "Telegram Bot Token（透過 @BotFather 取得）",
        "provider_url": "https://t.me/BotFather",
        "sensitive": True,
    },
    "TELEGRAM_CHAT_ID": {
        "category": "messaging",
        "description": "Telegram 允許使用的 Chat ID",
        "provider_url": "",
        "sensitive": False,
    },
    "TELEGRAM_REPORT_CHANNEL_ID": {
        "category": "messaging",
        "description": "Telegram 回報頻道 ID（選填）",
        "provider_url": "",
        "sensitive": False,
    },
    "FRONTEND_PASSWORD": {
        "category": "settings",
        "description": "Dashboard 登入密碼",
        "provider_url": "",
        "sensitive": True,
    },
    "FRONTEND_PORT": {
        "category": "settings",
        "description": "Dashboard 後端監聽埠號",
        "provider_url": "",
        "sensitive": False,
    },
    "TASKS_ROOT": {
        "category": "settings",
        "description": "任務檔案目錄路徑",
        "provider_url": "",
        "sensitive": False,
    },
}

SENSITIVE_SUFFIXES = ["_KEY", "_TOKEN", "_PASSWORD", "_SECRET", "_API_KEY"]


def _is_sensitive(name: str) -> bool:
    meta = KEY_METADATA.get(name, {})
    if meta.get("sensitive"):
        return True
    for suffix in SENSITIVE_SUFFIXES:
        if name.upper().endswith(suffix):
            return True
    return False


def _redact(value: str, name: str = "") -> str:
    if not value:
        return ""
    if not _is_sensitive(name):
        return value
    if len(value) <= 8:
        return value[:2] + "****" + value[-2:] if len(value) > 4 else "****"
    return value[:4] + "*" * (len(value) - 8) + value[-4:]


def _parse_env_file() -> dict[str, str]:
    if not os.path.isfile(ENV_FILE):
        return {}
    env: dict[str, str] = {}
    with open(ENV_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", line)
            if m:
                key, val = m.group(1), m.group(2)
                val = re.sub(r'^["\']|["\']$', "", val)
                env[key] = val
    return env


def _write_env_file(env: dict[str, str]) -> None:
    lines: list[str] = []
    if os.path.isfile(ENV_FILE):
        with open(ENV_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()
    new_lines: list[str] = []
    written_keys: set[str] = set()
    for line in lines:
        stripped = line.strip()
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=.*$", stripped)
        if m:
            key = m.group(1)
            if key in env:
                new_lines.append(f"{key}={env[key]}\n")
                written_keys.add(key)
        else:
            new_lines.append(line)
    for key, val in env.items():
        if key not in written_keys:
            new_lines.append(f"{key}={val}\n")
    os.makedirs(os.path.dirname(ENV_FILE) or ".", exist_ok=True)
    with open(ENV_FILE, "w", encoding="utf-8") as f:
        f.writelines(new_lines)


def get_all_keys() -> list[dict]:
    file_env = _parse_env_file()
    all_keys: list[dict] = []
    seen: set[str] = set()

    for name, meta in KEY_METADATA.items():
        seen.add(name)
        runtime_val = os.environ.get(name, "")
        file_val = file_env.get(name, "")
        is_set = bool(runtime_val) or bool(file_val)
        display_val = runtime_val or file_val or ""
        is_sensitive = _is_sensitive(name)
        all_keys.append({
            "name": name,
            "value": _redact(display_val, name),
            "value_preview": _redact(display_val, name),
            "is_set": is_set,
            "is_sensitive": is_sensitive,
            "category": meta["category"],
            "description": meta["description"],
            "provider_url": meta.get("provider_url", ""),
            "has_runtime_value": bool(runtime_val),
            "has_file_value": bool(file_val),
        })

    for name, val in sorted(file_env.items()):
        if name not in seen:
            is_set = bool(val)
            is_sensitive = _is_sensitive(name)
            all_keys.append({
                "name": name,
                "value": _redact(val, name),
                "value_preview": _redact(val, name),
                "is_set": is_set,
                "is_sensitive": is_sensitive,
                "category": "settings",
                "description": "",
                "provider_url": "",
                "has_runtime_value": bool(os.environ.get(name)),
                "has_file_value": True,
            })

    for name in os.environ:
        if name not in seen and not name.startswith("_") and not name.startswith("docker_"):
            seen.add(name)

    return all_keys


def set_key(name: str, value: str) -> dict:
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name):
        raise ValueError(f"Invalid key name: {name}")
    env = _parse_env_file()
    env[name] = value
    _write_env_file(env)
    return {
        "name": name,
        "value": _redact(value, name),
        "is_set": True,
        "is_sensitive": _is_sensitive(name),
        "category": KEY_METADATA.get(name, {}).get("category", "settings"),
        "description": KEY_METADATA.get(name, {}).get("description", ""),
        "provider_url": KEY_METADATA.get(name, {}).get("provider_url", ""),
    }


def delete_key(name: str) -> bool:
    env = _parse_env_file()
    if name not in env:
        return False
    del env[name]
    _write_env_file(env)
    return True
