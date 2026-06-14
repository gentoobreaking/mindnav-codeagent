import os
import re
import logging
import httpx
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv
from engine.config_loader import ConfigLoader

load_dotenv(os.path.expanduser("~/.env"))
load_dotenv()

logger = logging.getLogger(__name__)

_API_KEY_MASK_FMT = re.compile(r'(api_key[=:]["\' ]?sk-[a-zA-Z0-9]{4})[a-zA-Z0-9-]+([a-zA-Z0-9]{4}["\' ]?)')
_PROVIDER_RE = re.compile(r'^(\w+):(.+)')


def mask_api_key(value: str) -> str:
    if not value:
        return value
    return _API_KEY_MASK_FMT.sub(r'\1****\2', value)


def _resolve_provider(entry: str, config: dict):
    """Parse 'provider:model' → (url, model, api_key) using YAML providers section + env for keys."""
    m = _PROVIDER_RE.match(entry)
    if not m:
        return None
    prefix, model = m.group(1), m.group(2)
    providers_cfg = config.get("providers", {})
    url = providers_cfg.get(prefix, {}).get("api_url", "") or os.getenv(f"{prefix.upper()}_API_URL", "")
    api_key = os.getenv(f"{prefix.upper()}_API_KEY", "")
    return url, model, api_key


class LLMFactory:
    @staticmethod
    def get_llm(role: str = "coder", temperature: float = 0, model_override: str = None, url_override: str = None) -> ChatOpenAI:
        config = ConfigLoader.load_config("agents.yaml")
        agent_cfg = config.get("agents", {}).get(role, {})
        global_fallback = config.get("fallback", {}).get("default", [])

        # Priority: model_override > agents.yaml > opencode.json > default
        if not model_override:
            model_override = ConfigLoader.get_opencode_model_override(role)

        # Priority: temperature arg > agents.yaml > opencode.json > 0
        if temperature == 0:
            opencode_temp = ConfigLoader.get_opencode_temperature_override(role)
            if opencode_temp is not None:
                temperature = opencode_temp
            else:
                temperature = agent_cfg.get("temperature", 0)

        model_raw = model_override or agent_cfg.get("model", "qwen2.5-coder-7b")

        provider_result = _resolve_provider(model_raw, config)
        if provider_result is not None:
            base_url, model_name, api_key = provider_result
        else:
            model_name = model_raw
            base_url = url_override or agent_cfg.get("api_url", "") or os.getenv("LOCAL_LLM_URL", "http://localhost:8000/v1")
            api_key = os.getenv(f"{role.upper()}_API_KEY", "not-needed")

        if url_override:
            base_url = url_override

        candidates = [(base_url, model_name, api_key)]

        fallback_models = agent_cfg.get("fallback") or global_fallback
        for entry in fallback_models:
            result = _resolve_provider(entry, config)
            if result is not None:
                candidates.append(result)
            else:
                candidates.append((base_url, entry, api_key))

        chain_summary = " → ".join(m for _, m, _ in candidates)
        logger.info(f"[LLMFactory] {role} 模型鏈: {chain_summary}  ({len(candidates)} 層)")

        last_exc = None
        for i, (url, model, key) in enumerate(candidates):
            label = "primary" if i == 0 else f"fallback #{i}"
            masked_key = mask_api_key(key) if key != "not-needed" else key
            try:
                logger.info(f"[LLMFactory] 嘗試 {label}: {url} model={model} api_key={masked_key}")
                nvidia_timeout = httpx.Timeout(connect=5.0, read=120.0, write=10.0, pool=2.0)
                llm = ChatOpenAI(model=model, base_url=url, api_key=key,
                                 temperature=temperature, timeout=nvidia_timeout,
                                 max_retries=10)
                return llm
            except Exception as e:
                sanitized = str(e)
                if "sk-" in sanitized:
                    sanitized = mask_api_key(sanitized)
                logger.warning(f"[LLMFactory] {label} 失敗 ({url}): {sanitized}")
                last_exc = e
                continue

        raise RuntimeError(f"所有推理端點均無法連接 ({len(candidates)} 個候選全部失敗)") from last_exc


def verify_connection() -> bool:
    try:
        llm = LLMFactory.get_llm(role="coder", temperature=0)
        response = llm.invoke("test")
        return bool(response and response.content)
    except Exception:
        return False
