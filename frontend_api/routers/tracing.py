"""
工作流追蹤 API Endpoints

提供追蹤記錄查詢、Mermaid 匯出等功能。
"""

from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from datetime import datetime
from engine.debug.workflow_tracer import get_tracer
from engine.debug.mermaid_exporter import MermaidExporter
from engine.debug.trace_models import TraceFilter

router = APIRouter(prefix="/api/tracing", tags=["tracing"])


@router.get("/recent")
async def get_recent_traces(limit: int = Query(10, ge=1, le=100)):
    """
    取得最近的追蹤記錄
    
    Args:
        limit: 返回記錄數量上限
    
    Returns:
        追蹤記錄列表（摘要形式）
    """
    tracer = get_tracer()
    traces = tracer.get_recent_traces(limit)
    
    return {
        "count": len(traces),
        "traces": [t.get_summary() for t in traces]
    }


@router.get("/{thread_id}")
async def get_trace(thread_id: str):
    """
    取得特定追蹤記錄
    
    Args:
        thread_id: 執行緒 ID
    
    Returns:
        完整追蹤記錄
    """
    tracer = get_tracer()
    trace = tracer.get_trace(thread_id)
    
    if not trace:
        raise HTTPException(status_code=404, detail=f"Trace not found: {thread_id}")
    
    return trace.to_dict()


@router.get("/{thread_id}/mermaid")
async def get_mermaid(thread_id: str, include_timing: bool = False):
    """
    取得 Mermaid 流程圖
    
    Args:
        thread_id: 執行緒 ID
        include_timing: 是否包含時間資訊
    
    Returns:
        Mermaid 格式的流程圖代碼
    """
    tracer = get_tracer()
    trace = tracer.get_trace(thread_id)
    
    if not trace:
        raise HTTPException(status_code=404, detail=f"Trace not found: {thread_id}")
    
    if include_timing:
        mermaid_code = MermaidExporter.export_trace_with_timing(trace)
    else:
        mermaid_code = MermaidExporter.export_trace(trace)
    
    return {
        "thread_id": thread_id,
        "mermaid": mermaid_code,
        "node_count": trace.total_nodes,
        "duration_ms": round(trace.total_duration_ms, 2)
    }


@router.get("/{thread_id}/sequence")
async def get_sequence_diagram(thread_id: str):
    """
    取得時序圖
    
    Args:
        thread_id: 執行緒 ID
    
    Returns:
        Mermaid 時序圖代碼
    """
    tracer = get_tracer()
    trace = tracer.get_trace(thread_id)
    
    if not trace:
        raise HTTPException(status_code=404, detail=f"Trace not found: {thread_id}")
    
    mermaid_code = MermaidExporter.export_sequence_diagram(trace)
    
    return {
        "thread_id": thread_id,
        "sequence_diagram": mermaid_code
    }


@router.get("/{thread_id}/statistics")
async def get_trace_statistics(thread_id: str):
    """
    取得追蹤統計
    
    Args:
        thread_id: 執行緒 ID
    
    Returns:
        統計資訊與圖表
    """
    tracer = get_tracer()
    trace = tracer.get_trace(thread_id)
    
    if not trace:
        raise HTTPException(status_code=404, detail=f"Trace not found: {thread_id}")
    
    pie_chart = MermaidExporter.export_statistics_chart(trace)
    
    return {
        "thread_id": thread_id,
        "total_nodes": trace.total_nodes,
        "total_duration_ms": round(trace.total_duration_ms, 2),
        "node_visits": trace.node_visits,
        "final_status": trace.final_status,
        "pie_chart": pie_chart
    }


@router.get("/workflow/full")
async def get_full_workflow():
    """
    取得完整工作流圖
    
    Returns:
        完整工作流的 Mermaid 流程圖
    """
    mermaid_code = MermaidExporter.export_full_workflow()
    
    return {
        "mermaid": mermaid_code,
        "description": "MindNav CodeAgent 完整工作流程圖"
    }


@router.get("/statistics")
async def get_global_statistics():
    """
    取得全域統計
    
    Returns:
        所有追蹤記錄的統計摘要
    """
    tracer = get_tracer()
    stats = tracer.get_statistics()
    
    return stats


@router.delete("/{thread_id}")
async def delete_trace(thread_id: str):
    """
    刪除追蹤記錄
    
    Args:
        thread_id: 執行緒 ID
    
    Returns:
        刪除結果
    """
    tracer = get_tracer()
    
    if tracer.delete_trace(thread_id):
        return {"message": f"Trace deleted: {thread_id}"}
    else:
        raise HTTPException(status_code=404, detail=f"Trace not found: {thread_id}")


@router.post("/clear")
async def clear_all_traces():
    """
    清除所有追蹤記錄
    
    Returns:
        清除結果
    """
    tracer = get_tracer()
    tracer.clear_all()
    
    return {"message": "All traces cleared"}


@router.get("/query")
async def query_traces(
    node_name: Optional[str] = None,
    status: Optional[str] = None,
    min_duration_ms: Optional[float] = None,
    max_duration_ms: Optional[float] = None,
    limit: int = Query(10, ge=1, le=100)
):
    """
    查詢追蹤記錄
    
    Args:
        node_name: 節點名稱過濾
        status: 狀態過濾（running/completed/failed）
        min_duration_ms: 最小時長（毫秒）
        max_duration_ms: 最大時長（毫秒）
        limit: 返回數量上限
    
    Returns:
        符合條件的追蹤記錄
    """
    tracer = get_tracer()
    
    filter_obj = TraceFilter(
        node_name=node_name,
        status=status,
        min_duration_ms=min_duration_ms,
        max_duration_ms=max_duration_ms,
        limit=limit
    )
    
    traces = tracer.query_traces(filter_obj)
    
    return {
        "count": len(traces),
        "filter": {
            "node_name": node_name,
            "status": status,
            "min_duration_ms": min_duration_ms,
            "max_duration_ms": max_duration_ms,
            "limit": limit
        },
        "traces": [t.get_summary() for t in traces]
    }
