"""
工作流追蹤器

記錄節點轉換、執行狀態、錯誤資訊。
"""

import logging
from datetime import datetime
from typing import Optional, Dict, Any, List
from engine.debug.trace_models import TraceEntry, WorkflowTrace, TraceFilter
from engine.helpers import get_message_content

logger = logging.getLogger(__name__)


class WorkflowTracer:
    """工作流追蹤器（單例模式）"""
    
    _instance = None
    _traces: Dict[str, WorkflowTrace] = {}
    _max_traces: int = 100  # 最多保留的追蹤記錄數
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    @classmethod
    def reset(cls):
        """重置單例（用於測試）"""
        cls._instance = None
        cls._traces = {}
    
    def start_trace(self, thread_id: str, metadata: Optional[Dict[str, Any]] = None) -> str:
        """
        開始新的追蹤
        
        Args:
            thread_id: 執行緒 ID
            metadata: 額外元資料
        
        Returns:
            追蹤 ID（與 thread_id 相同）
        """
        trace = WorkflowTrace(
            thread_id=thread_id,
            start_time=datetime.now()
        )
        
        self._traces[thread_id] = trace
        
        # 清理舊記錄（保持上限）
        self._cleanup_old_traces()
        
        logger.info(f"[Tracer] Started trace: {thread_id}")
        return thread_id
    
    def log_transition(
        self,
        thread_id: str,
        from_node: str,
        to_node: str,
        reason: str,
        state: Optional[Dict[str, Any]] = None,
        intent: Optional[str] = None,
        duration_ms: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        記錄節點轉換
        
        Args:
            thread_id: 執行緒 ID
            from_node: 來源節點
            to_node: 目標節點
            reason: 路由原因
            state: 狀態快照
            intent: 用戶意圖
            duration_ms: 執行時間（毫秒）
            metadata: 額外資訊
        """
        trace = self._traces.get(thread_id)
        if not trace:
            logger.warning(f"[Tracer] No trace found for thread: {thread_id}, creating new")
            self.start_trace(thread_id)
            trace = self._traces.get(thread_id)
        
        if not trace:
            return
        
        state = state or {}
        
        entry = TraceEntry(
            from_node=from_node,
            to_node=to_node,
            reason=reason,
            intent=intent,
            state_keys=list(state.keys()),
            iteration=state.get("iteration_count", 0),
            message_preview=self._preview_message(state),
            duration_ms=duration_ms,
            metadata=metadata or {}
        )
        
        trace.add_entry(entry)
        logger.debug(f"[Tracer] {from_node} → {to_node}: {reason[:50]}...")
    
    def log_node_start(
        self,
        thread_id: str,
        node_name: str,
        state: Optional[Dict[str, Any]] = None,
        reason: str = "開始執行"
    ):
        """記錄節點開始執行"""
        self.log_transition(
            thread_id=thread_id,
            from_node="Supervisor",
            to_node=node_name,
            reason=reason,
            state=state
        )
    
    def log_node_end(
        self,
        thread_id: str,
        node_name: str,
        state: Optional[Dict[str, Any]] = None,
        success: bool = True,
        error_message: Optional[str] = None,
        duration_ms: Optional[float] = None
    ):
        """記錄節點執行結束"""
        state = state or {}
        
        entry = TraceEntry(
            from_node=node_name,
            to_node="Supervisor",
            reason=f"執行{'成功' if success else '失敗'}",
            state_keys=list(state.keys()),
            iteration=state.get("iteration_count", 0),
            message_preview=self._preview_message(state),
            duration_ms=duration_ms,
            success=success,
            error_message=error_message
        )
        
        trace = self._traces.get(thread_id)
        if trace:
            trace.add_entry(entry)
    
    def log_error(
        self,
        thread_id: str,
        node_name: str,
        error_message: str,
        state: Optional[Dict[str, Any]] = None
    ):
        """記錄錯誤"""
        self.log_transition(
            thread_id=thread_id,
            from_node=node_name,
            to_node="ErrorHandler",
            reason=f"錯誤: {error_message[:50]}",
            state=state,
            metadata={"error": error_message, "success": False}
        )
    
    def end_trace(self, thread_id: str, status: str = "completed"):
        """
        結束追蹤
        
        Args:
            thread_id: 執行緒 ID
            status: 最終狀態（completed / failed）
        """
        trace = self._traces.get(thread_id)
        if trace:
            trace.end(status)
            logger.info(f"[Tracer] Ended trace: {thread_id}, "
                       f"nodes={trace.total_nodes}, "
                       f"duration={trace.total_duration_ms:.0f}ms")
    
    def get_trace(self, thread_id: str) -> Optional[WorkflowTrace]:
        """取得追蹤記錄"""
        return self._traces.get(thread_id)
    
    def get_recent_traces(self, limit: int = 10) -> List[WorkflowTrace]:
        """取得最近的追蹤記錄"""
        sorted_traces = sorted(
            self._traces.values(),
            key=lambda t: t.start_time,
            reverse=True
        )
        return sorted_traces[:limit]
    
    def query_traces(self, filter_obj: TraceFilter) -> List[WorkflowTrace]:
        """根據過濾器查詢追蹤記錄"""
        matches = []
        for trace in self._traces.values():
            if filter_obj.matches(trace):
                matches.append(trace)
        
        # 按開始時間排序
        matches.sort(key=lambda t: t.start_time, reverse=True)
        
        # 限制數量
        return matches[:filter_obj.limit]
    
    def delete_trace(self, thread_id: str) -> bool:
        """刪除追蹤記錄"""
        if thread_id in self._traces:
            del self._traces[thread_id]
            logger.info(f"[Tracer] Deleted trace: {thread_id}")
            return True
        return False
    
    def clear_all(self):
        """清除所有追蹤記錄"""
        self._traces.clear()
        logger.info("[Tracer] Cleared all traces")
    
    def get_statistics(self) -> Dict[str, Any]:
        """取得追蹤統計"""
        if not self._traces:
            return {"total": 0, "running": 0, "completed": 0, "failed": 0}
        
        running = sum(1 for t in self._traces.values() if t.final_status == "running")
        completed = sum(1 for t in self._traces.values() if t.final_status == "completed")
        failed = sum(1 for t in self._traces.values() if t.final_status == "failed")
        
        # 節點訪問統計
        all_visits: Dict[str, int] = {}
        for trace in self._traces.values():
            for node, count in trace.node_visits.items():
                all_visits[node] = all_visits.get(node, 0) + count
        
        return {
            "total": len(self._traces),
            "running": running,
            "completed": completed,
            "failed": failed,
            "node_visits": dict(sorted(all_visits.items(), key=lambda x: x[1], reverse=True))
        }
    
    def _preview_message(self, state: Dict[str, Any]) -> str:
        """取得訊息預覽"""
        if not state.get("messages"):
            return ""
        
        try:
            content = get_message_content(state["messages"][-1])
            if len(content) > 200:
                return content[:200] + "..."
            return content
        except Exception:
            return ""
    
    def _cleanup_old_traces(self):
        """清理舊追蹤記錄"""
        if len(self._traces) <= self._max_traces:
            return
        
        # 按開始時間排序，保留最新的
        sorted_traces = sorted(
            self._traces.items(),
            key=lambda x: x[1].start_time,
            reverse=True
        )
        
        # 只保留最新的 N 筆
        self._traces = dict(sorted_traces[:self._max_traces])
        
        removed = len(sorted_traces) - self._max_traces
        if removed > 0:
            logger.debug(f"[Tracer] Cleaned up {removed} old traces")


def get_tracer() -> WorkflowTracer:
    """取得追蹤器實例"""
    return WorkflowTracer()
