"""
語意分類器配置 API
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional

router = APIRouter(prefix="/api/config/semantic-classifier", tags=["config"])


class ModelOption(BaseModel):
    """模型選項"""
    id: str
    name: str
    provider: str
    latency_ms: int
    accuracy: float
    cost_per_1k: float
    context_window: int


# 可用的小型模型清單
AVAILABLE_MODELS = [
    ModelOption(
        id="nvidia:deepseek-ai/deepseek-v4-flash",
        name="DeepSeek V4 Flash",
        provider="NVIDIA",
        latency_ms=150,
        accuracy=0.92,
        cost_per_1k=0.0001,
        context_window=4096
    ),
    ModelOption(
        id="nvidia:google/gemma-3n-e4b-it",
        name="Gemma 3N E4B",
        provider="NVIDIA",
        latency_ms=80,
        accuracy=0.85,
        cost_per_1k=0.00005,
        context_window=4096
    ),
    ModelOption(
        id="nvidia:google/gemma-2-2b-it",
        name="Gemma 2 2B",
        provider="NVIDIA",
        latency_ms=60,
        accuracy=0.83,
        cost_per_1k=0.00003,
        context_window=2048
    ),
    ModelOption(
        id="hf:microsoft/Phi-3-mini-4k-instruct",
        name="Phi-3 Mini 4K",
        provider="HuggingFace",
        latency_ms=40,
        accuracy=0.78,
        cost_per_1k=0.00002,
        context_window=4096
    ),
    ModelOption(
        id="hf:Qwen/Qwen2.5-Coder-1.5B-Instruct",
        name="Qwen 2.5 Coder 1.5B",
        provider="HuggingFace",
        latency_ms=60,
        accuracy=0.82,
        cost_per_1k=0.00001,
        context_window=4096
    ),
]


@router.get("/models")
async def list_available_models():
    """列出可用的小型模型"""
    return {"models": [m.model_dump() for m in AVAILABLE_MODELS]}


@router.get("/current")
async def get_current_config():
    """取得當前配置"""
    try:
        from engine.config_loader import ConfigLoader
        config = ConfigLoader.load_config("agents.yaml")
        
        semantic_config = config.get("semantic_classifier", {})
        current_model = semantic_config.get("model", "nvidia:deepseek-ai/deepseek-v4-flash")
        
        # 找到對應的模型資訊
        model_info = next(
            (m for m in AVAILABLE_MODELS if m.id == current_model),
            AVAILABLE_MODELS[0]
        )
        
        return {
            "current_model": model_info.model_dump(),
            "fallback_enabled": semantic_config.get("fallback_enabled", True),
            "cache_enabled": semantic_config.get("cache_enabled", True),
            "cache_ttl_seconds": semantic_config.get("cache_ttl_seconds", 3600)
        }
    except Exception as e:
        # 如果配置文件不存在，返回預設值
        return {
            "current_model": AVAILABLE_MODELS[0].model_dump(),
            "fallback_enabled": True,
            "cache_enabled": True,
            "cache_ttl_seconds": 3600
        }


class ClassifierConfig(BaseModel):
    """分類器配置"""
    model_id: str
    fallback_enabled: bool = True
    cache_enabled: bool = True
    cache_ttl_seconds: int = 3600


@router.put("")
async def update_classifier_config(config: ClassifierConfig):
    """更新語意分類器配置"""
    try:
        from engine.config_loader import ConfigLoader
        import yaml
        import os
        
        # 載入現有配置
        config_path = os.path.join(os.path.dirname(__file__), "..", "config", "agents.yaml")
        full_config = ConfigLoader.load_config("agents.yaml")
        
        # 更新 semantic_classifier 區塊
        full_config["semantic_classifier"] = {
            "model": config.model_id,
            "fallback_enabled": config.fallback_enabled,
            "cache_enabled": config.cache_enabled,
            "cache_ttl_seconds": config.cache_ttl_seconds
        }
        
        # 寫回配置檔
        with open(config_path, "w", encoding="utf-8") as f:
            yaml.dump(full_config, f, allow_unicode=True, sort_keys=False)
        
        return {"success": True, "message": "配置已更新"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class TestRequest(BaseModel):
    """測試請求"""
    text: str


class TestResult(BaseModel):
    """測試結果"""
    intent: str
    confidence: float
    keywords: List[str]
    model_used: str


@router.post("/test", response_model=TestResult)
async def test_classifier(request: TestRequest):
    """測試語意分類"""
    try:
        from engine.core.semantic_router import SemanticRouter
        
        router_instance = SemanticRouter(use_small_model=True)
        result = router_instance.classify(request.text)
        
        return TestResult(
            intent=result.intent.value,
            confidence=result.confidence,
            keywords=result.keywords,
            model_used="nvidia:deepseek-ai/deepseek-v4-flash"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))