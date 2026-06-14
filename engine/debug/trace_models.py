"""
追蹤模型定義

定義 TraceEntry、WorkflowTrace 等核心資料結構。
"""

from pydantic import BaseModel, Field, ConfigDict
from datetime import datetime
from typing import Optional, Dict, Any, List
import uuid


class TraceEntry(BaseModel):
    """追蹤記錄項"""
    
    model_config = ConfigDict(use_enum_values=True)
    
    entry_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    timestamp: datetime = Field(default_factory=datetime.now)
    from_node: str = Field(description="來源節點")
    to_node: str = Field(description="目標節點")
    reason: str = Field(description="路由原因")
    
    # 意圖資訊
    intent: Optional[str] = Field(default=None, description="用戶意圖")
    
    # 狀態快照（精簡版）
    state_keys: List[str] = Field(default_factory=list)
    iteration: int = Field(default=0)
    message_preview: str = Field(default="", max_length=200)
    
    # 執行資訊
    duration_ms: Optional[float] = Field(default=None)
    success: bool = Field(default=True)
    error_message: Optional[str] = Field(default=None)
    
    # 擴展資訊
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """轉換為字典"""
        return {
            "entry_id": self.entry_id,
            "timestamp": self.timestamp.isoformat(),
            "from_node": self.from_node,
            "to_node": self.to_node,
            "reason": self.reason,
            "intent": self.intent,
            "state_keys": self.state_keys,
            "iteration": self.iteration,
            "message_preview": self.message_preview[:100] + "..." if len(self.message_preview) > 100 else self.message_preview,
            "duration_ms": self.duration_ms,
            "success": self.success,
            "error_message": self.error_message,
            "metadata": self.metadata
        }


class WorkflowTrace(BaseModel):
    """完整工作流追蹤"""
    
    model_config = ConfigDict(arbitrary_types_allowed=True)
    
    thread_id: str = Field(description="執行緒 ID")
    start_time: datetime = Field(default_factory=datetime.now)
    end_time: Optional[datetime] = Field(default=None)
    entries: List[TraceEntry] = Field(default_factory=list)
    
    # 統計資訊
    total_nodes: int = Field(default=0)
    total_duration_ms: float = Field(default=0)
    node_visits: Dict[str, int] = Field(default_factory=dict)
    
    # 執行結果
    final_status: str = Field(default="running")  # running, completed, failed
    
    def add_entry(self, entry: TraceEntry):
        """添加追蹤項"""
        self.entries.append(entry)
        self.total_nodes += 1
        self.node_visits[entry.to_node] = self.node_visits.get(entry.to_node, 0) + 1
    
    def end(self, status: str = "completed"):
        """結束追蹤"""
        self.end_time = datetime.now()
        self.final_status = status
        if self.start_time:
            self.total_duration_ms = (self.end_time - self.start_time).total_seconds() * 1000
    
    def get_node_sequence(self) -> List[str]:
        """取得節點序列"""
        return [e.to_node for e in self.entries]
    
    def get_transitions(self) -> List[tuple]:
        """取得轉換序列"""
        return [(e.from_node, e.to_node) for e in self.entries]
    
    def get_entry_by_node(self, node_name: str) -> Optional[TraceEntry]:
        """取得特定節點的最後一次記錄"""
        for entry in reversed(self.entries):
            if entry.to_node == node_name:
                return entry
        return None
    
    def to_dict(self) -> Dict[str, Any]:
        """轉換為字典"""
        return {
            "thread_id": self.thread_id,
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "total_nodes": self.total_nodes,
            "total_duration_ms": round(self.total_duration_ms, 2),
            "node_visits": self.node_visits,
            "final_status": self.final_status,
            "entries": [e.to_dict() for e in self.entries]
        }
    
    def get_summary(self) -> Dict[str, Any]:
        """取得摘要（不含詳細 entries）"""
        return {
            "thread_id": self.thread_id,
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "total_nodes": self.total_nodes,
            "total_duration_ms": round(self.total_duration_ms, 2),
            "node_visits": self.node_visits,
            "final_status": self.final_status,
            "node_sequence": self.get_node_sequence()
        }


class TraceFilter(BaseModel):
    """追蹤查詢過濾器"""
    
    thread_id: Optional[str] = None
    node_name: Optional[str] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    status: Optional[str] = None  # running, completed, failed
    min_duration_ms: Optional[float] = None
    max_duration_ms: Optional[float] = None
    limit: int = Field(default=10, ge=1, le=100)
    
    def matches(self, trace: WorkflowTrace) -> bool:
        """檢查是否符合過濾條件"""
        if self.thread_id and trace.thread_id != self.thread_id:
            return False
        if self.node_name and self.node_name not in trace.node_visits:
            return False
        if self.start_time and trace.start_time < self.start_time:
            return False
        if self.end_time and trace.start_time > self.end_time:
            return False
        if self.status and trace.final_status != self.status:
            return False
        if self.min_duration_ms and trace.total_duration_ms < self.min_duration_ms:
            return False
        if self.max_duration_ms and trace.total_duration_ms > self.max_duration_ms:
            return False
        return True
