"""
DevOps 節點 - 部署與監控
"""

import logging
import asyncio
from typing import Dict, Any
from langchain_core.messages import AIMessage
from engine.nodes.agent_models import DeploymentStage, DeploymentStatus, DeploymentResult

logger = logging.getLogger(__name__)

# 模擬的系統負載檢查
async def _check_system_load() -> Dict[str, float]:
    """檢查系統負載（模擬）"""
    await asyncio.sleep(0.1)  # 模擬檢查延遲
    return {
        "cpu": 0.45,
        "memory": 0.62,
        "disk": 0.38,
        "network": 0.25
    }


async def _execute_deployment(stage: DeploymentStage) -> Dict[str, Any]:
    """執行部署（模擬）"""
    await asyncio.sleep(0.5)  # 模擬部署時間
    
    # 模擬不同階段的結果
    results = {
        DeploymentStage.BUILD: {
            "status": DeploymentStatus.SUCCESS,
            "logs": ["Building Docker image...", "Build complete"],
            "metrics": {"build_time": 45.2}
        },
        DeploymentStage.TEST: {
            "status": DeploymentStatus.SUCCESS,
            "logs": ["Running tests...", "All tests passed"],
            "metrics": {"test_count": 42, "coverage": 0.85}
        },
        DeploymentStage.STAGING: {
            "status": DeploymentStatus.SUCCESS,
            "logs": ["Deploying to staging...", "Staging deployment complete"],
            "metrics": {"deploy_time": 12.3}
        },
        DeploymentStage.PRODUCTION: {
            "status": DeploymentStatus.SUCCESS,
            "logs": ["Deploying to production...", "Production deployment complete"],
            "metrics": {"deploy_time": 15.7, "replicas": 3}
        }
    }
    
    return results.get(stage, {
        "status": DeploymentStatus.FAILED,
        "logs": ["Unknown stage"],
        "metrics": {}
    })


def _format_deployment_result(result: DeploymentResult) -> str:
    """格式化部署結果"""
    status_emoji = {
        DeploymentStatus.SUCCESS: "✅",
        DeploymentStatus.FAILED: "❌",
        DeploymentStatus.RUNNING: "🔄",
        DeploymentStatus.PENDING: "⏳",
        DeploymentStatus.ROLLED_BACK: "↩️"
    }
    
    emoji = status_emoji.get(result.status, "❓")
    logs_text = "\n".join([f"  {log}" for log in result.logs[-5:]])  # 只顯示最後 5 條日誌
    
    metrics_text = ""
    if result.metrics:
        metrics_text = "\n".join([
            f"  - {k}: {v}" for k, v in result.metrics.items()
        ])
    
    return f"""{emoji} **部署結果 - {result.stage.value.upper()}**

狀態: {result.status.value}

**日誌：**
{logs_text}

**指標：**
{metrics_text if metrics_text else "  無"}

回滾可用: {"是" if result.rollback_available else "否"}
"""


def create_devops_node(config, llm):
    """創建 DevOps 節點"""
    
    async def devops_node_func(state: Dict[str, Any]) -> Dict[str, Any]:
        """DevOps 節點 - 部署與監控"""
        
        # 獲取部署階段（默認為 BUILD）
        stage_str = state.get("deployment_stage", DeploymentStage.BUILD.value)
        try:
            stage = DeploymentStage(stage_str) if isinstance(stage_str, str) else stage_str
        except ValueError:
            stage = DeploymentStage.BUILD
        
        try:
            # 1. 檢查系統負載
            load_status = await _check_system_load()
            
            # 如果負載過高，暫停部署
            threshold = 0.85
            if load_status["cpu"] > threshold or load_status["memory"] > threshold:
                return {
                    "messages": [AIMessage(content=f"""⚠️ 系統負載過高，暫停部署

- CPU: {load_status['cpu'] * 100:.0f}%
- Memory: {load_status['memory'] * 100:.0f}%
- 閾值: {threshold * 100:.0f}%

請稍後再試或手動確認部署。""")],
                    "sender": "DevOps"
                }
            
            # 2. 執行部署
            deployment_data = await _execute_deployment(stage)
            
            # 3. 組裝結果
            result = DeploymentResult(
                stage=stage,
                status=DeploymentStatus(deployment_data["status"]) if isinstance(deployment_data["status"], str) else deployment_data["status"],
                logs=deployment_data["logs"],
                rollback_available=stage != DeploymentStage.ROLLBACK,
                metrics=deployment_data["metrics"]
            )
            
            # 4. 格式化輸出
            output_text = _format_deployment_result(result)
            
            return {
                "messages": [AIMessage(content=output_text)],
                "sender": "DevOps",
                "deployment_status": result.model_dump()
            }
            
        except Exception as e:
            logger.error(f"[DevOps] 部署失敗: {e}")
            
            # 返回失敗結果
            result = DeploymentResult(
                stage=stage,
                status=DeploymentStatus.FAILED,
                logs=[f"部署失敗: {str(e)}"],
                rollback_available=True,
                metrics={}
            )
            
            return {
                "messages": [AIMessage(content=f"❌ 部署失敗: {str(e)}")],
                "sender": "DevOps",
                "deployment_status": result.model_dump()
            }
    
    return devops_node_func
