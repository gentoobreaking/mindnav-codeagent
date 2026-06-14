"""
工作流追蹤與 Mermaid 匯出測試
"""

import pytest
from datetime import datetime
from unittest.mock import patch
from engine.debug.trace_models import TraceEntry, WorkflowTrace, TraceFilter
from engine.debug.workflow_tracer import WorkflowTracer, get_tracer
from engine.debug.mermaid_exporter import MermaidExporter


class TestTraceEntry:
    """測試 TraceEntry 模型"""
    
    def test_create_entry(self):
        """測試創建追蹤項"""
        entry = TraceEntry(
            from_node="Supervisor",
            to_node="Coder",
            reason="需要實作功能"
        )
        assert entry.from_node == "Supervisor"
        assert entry.to_node == "Coder"
        assert entry.reason == "需要實作功能"
        assert entry.success is True
        assert entry.entry_id != ""
    
    def test_entry_to_dict(self):
        """測試轉換為字典"""
        entry = TraceEntry(
            entry_id="test001",
            from_node="PO",
            to_node="PM",
            reason="需求確認",
            intent="實作登入功能"
        )
        d = entry.to_dict()
        assert d["entry_id"] == "test001"
        assert d["from_node"] == "PO"
        assert d["intent"] == "實作登入功能"
    
    def test_entry_with_metadata(self):
        """測試帶元資料的項"""
        entry = TraceEntry(
            from_node="QA",
            to_node="Coder",
            reason="測試失敗",
            metadata={"test_count": 5, "fail_count": 2}
        )
        assert entry.metadata["test_count"] == 5


class TestWorkflowTrace:
    """測試 WorkflowTrace 模型"""
    
    @pytest.fixture
    def trace(self):
        """創建測試用追蹤記錄"""
        return WorkflowTrace(thread_id="test-thread-001")
    
    def test_create_trace(self, trace):
        """測試創建追蹤記錄"""
        assert trace.thread_id == "test-thread-001"
        assert trace.total_nodes == 0
        assert trace.final_status == "running"
    
    def test_add_entry(self, trace):
        """測試添加追蹤項"""
        entry = TraceEntry(
            from_node="Supervisor",
            to_node="Coder",
            reason="開始實作"
        )
        trace.add_entry(entry)
        
        assert trace.total_nodes == 1
        assert "Coder" in trace.node_visits
        assert trace.node_visits["Coder"] == 1
    
    def test_multiple_entries(self, trace):
        """測試多個追蹤項"""
        entries = [
            TraceEntry(from_node="Supervisor", to_node="Coder", reason="實作"),
            TraceEntry(from_node="Coder", to_node="Supervisor", reason="完成"),
            TraceEntry(from_node="Supervisor", to_node="QA", reason="測試"),
        ]
        
        for e in entries:
            trace.add_entry(e)
        
        assert trace.total_nodes == 3
        assert trace.node_visits["Coder"] == 1
        assert trace.node_visits["QA"] == 1
        assert trace.node_visits["Supervisor"] == 1
    
    def test_get_node_sequence(self, trace):
        """測試取得節點序列"""
        trace.add_entry(TraceEntry(from_node="A", to_node="B", reason="1"))
        trace.add_entry(TraceEntry(from_node="B", to_node="C", reason="2"))
        
        sequence = trace.get_node_sequence()
        assert sequence == ["B", "C"]
    
    def test_end_trace(self, trace):
        """測試結束追蹤"""
        trace.end("completed")
        
        assert trace.end_time is not None
        assert trace.final_status == "completed"
        assert trace.total_duration_ms >= 0
    
    def test_trace_summary(self, trace):
        """測試追蹤摘要"""
        trace.add_entry(TraceEntry(from_node="A", to_node="B", reason="test"))
        trace.end("completed")
        
        summary = trace.get_summary()
        assert "thread_id" in summary
        assert "total_nodes" in summary
        assert summary["total_nodes"] == 1


class TestWorkflowTracer:
    """測試 WorkflowTracer 類別"""
    
    @pytest.fixture(autouse=True)
    def reset_tracer(self):
        """每個測試前重置追蹤器"""
        WorkflowTracer.reset()
        yield
    
    def test_singleton(self):
        """測試單例模式"""
        tracer1 = WorkflowTracer()
        tracer2 = WorkflowTracer()
        assert tracer1 is tracer2
    
    def test_start_trace(self):
        """測試開始追蹤"""
        tracer = get_tracer()
        thread_id = tracer.start_trace("test-001")
        
        assert thread_id == "test-001"
        assert tracer.get_trace("test-001") is not None
    
    def test_log_transition(self):
        """測試記錄轉換"""
        tracer = get_tracer()
        tracer.start_trace("test-002")
        
        tracer.log_transition(
            thread_id="test-002",
            from_node="Supervisor",
            to_node="Coder",
            reason="實作功能",
            state={"iteration_count": 1}
        )
        
        trace = tracer.get_trace("test-002")
        assert trace is not None
        assert trace.total_nodes == 1
        assert trace.entries[0].from_node == "Supervisor"
        assert trace.entries[0].to_node == "Coder"
    
    def test_log_node_start_end(self):
        """測試記錄節點開始與結束"""
        tracer = get_tracer()
        tracer.start_trace("test-003")
        
        tracer.log_node_start("test-003", "Coder", {})
        tracer.log_node_end("test-003", "Coder", {}, success=True, duration_ms=1500)
        
        trace = tracer.get_trace("test-003")
        assert trace.total_nodes == 2
    
    def test_end_trace(self):
        """測試結束追蹤"""
        tracer = get_tracer()
        tracer.start_trace("test-004")
        tracer.log_transition("test-004", "A", "B", "test")
        tracer.end_trace("test-004")
        
        trace = tracer.get_trace("test-004")
        assert trace.final_status == "completed"
        assert trace.end_time is not None
    
    def test_get_recent_traces(self):
        """測試取得最近追蹤"""
        tracer = get_tracer()
        
        tracer.start_trace("test-005")
        tracer.end_trace("test-005")
        
        tracer.start_trace("test-006")
        tracer.end_trace("test-006")
        
        recent = tracer.get_recent_traces(limit=10)
        assert len(recent) == 2
    
    def test_delete_trace(self):
        """測試刪除追蹤"""
        tracer = get_tracer()
        tracer.start_trace("test-007")
        
        assert tracer.delete_trace("test-007") is True
        assert tracer.get_trace("test-007") is None
    
    def test_statistics(self):
        """測試統計資訊"""
        tracer = get_tracer()
        tracer.start_trace("test-008")
        tracer.log_transition("test-008", "A", "Coder", "test")
        tracer.log_transition("test-008", "Coder", "Supervisor", "done")
        tracer.end_trace("test-008")
        
        stats = tracer.get_statistics()
        assert stats["total"] == 1
        assert stats["completed"] == 1
        assert "node_visits" in stats
    
    def test_max_traces_limit(self):
        """測試追蹤記錄上限"""
        tracer = get_tracer()
        tracer._max_traces = 5
        
        for i in range(10):
            tracer.start_trace(f"test-{i:03d}")
        
        # 應該只保留最新的 5 筆
        assert len(tracer._traces) <= 5


class TestMermaidExporter:
    """測試 Mermaid 匯出器"""
    
    @pytest.fixture
    def sample_trace(self):
        """創建範例追蹤記錄"""
        trace = WorkflowTrace(thread_id="mermaid-test")
        trace.add_entry(TraceEntry(from_node="Supervisor", to_node="Coder", reason="開始實作"))
        trace.add_entry(TraceEntry(from_node="Coder", to_node="Supervisor", reason="實作完成"))
        trace.add_entry(TraceEntry(from_node="Supervisor", to_node="QA", reason="執行測試"))
        trace.end("completed")
        return trace
    
    def test_export_trace(self, sample_trace):
        """測試匯出流程圖"""
        mermaid = MermaidExporter.export_trace(sample_trace)
        
        assert "graph LR" in mermaid
        assert "Supervisor" in mermaid
        assert "Coder" in mermaid
        assert "QA" in mermaid
        assert "開始實作" in mermaid
    
    def test_export_with_timing(self, sample_trace):
        """測試匯出帶時間的流程圖"""
        mermaid = MermaidExporter.export_trace_with_timing(sample_trace)
        
        assert "graph LR" in mermaid
        assert "Supervisor" in mermaid
    
    def test_export_full_workflow(self):
        """測試匯出完整工作流"""
        mermaid = MermaidExporter.export_full_workflow()
        
        assert "graph TB" in mermaid
        assert "User" in mermaid
        assert "PO" in mermaid
        assert "PM" in mermaid
        assert "Coder" in mermaid
    
    def test_export_sequence_diagram(self, sample_trace):
        """測試匯出時序圖"""
        mermaid = MermaidExporter.export_sequence_diagram(sample_trace)
        
        assert "sequenceDiagram" in mermaid
        assert "participant" in mermaid
    
    def test_export_statistics_chart(self, sample_trace):
        """測試匯出統計圖表"""
        mermaid = MermaidExporter.export_statistics_chart(sample_trace)
        
        assert "pie title" in mermaid
        assert "Coder" in mermaid
    
    def test_truncate_label(self):
        """測試標籤截斷"""
        long_text = "這是一個非常非常非常非常非常非常非常非常非常長的描述文字"
        truncated = MermaidExporter._truncate_label(long_text, 20)
        
        assert len(truncated) <= 20
        assert truncated.endswith("...")
    
    def test_empty_trace(self):
        """測試空追蹤記錄"""
        trace = WorkflowTrace(thread_id="empty")
        mermaid = MermaidExporter.export_trace(trace)
        
        assert "graph LR" in mermaid


class TestTraceFilter:
    """測試追蹤過濾器"""
    
    def test_filter_by_thread_id(self):
        """測試按 thread_id 過濾"""
        trace = WorkflowTrace(thread_id="filter-test")
        
        filter1 = TraceFilter(thread_id="filter-test")
        filter2 = TraceFilter(thread_id="other-id")
        
        assert filter1.matches(trace) is True
        assert filter2.matches(trace) is False
    
    def test_filter_by_status(self):
        """測試按狀態過濾"""
        trace = WorkflowTrace(thread_id="status-test", final_status="completed")
        
        filter1 = TraceFilter(status="completed")
        filter2 = TraceFilter(status="running")
        
        assert filter1.matches(trace) is True
        assert filter2.matches(trace) is False
    
    def test_filter_by_node_name(self):
        """測試按節點名稱過濾"""
        trace = WorkflowTrace(thread_id="node-test")
        trace.add_entry(TraceEntry(from_node="A", to_node="Coder", reason="test"))
        
        filter1 = TraceFilter(node_name="Coder")
        filter2 = TraceFilter(node_name="QA")
        
        assert filter1.matches(trace) is True
        assert filter2.matches(trace) is False
    
    def test_filter_by_duration(self):
        """測試按時長過濾"""
        trace = WorkflowTrace(thread_id="duration-test")
        trace.total_duration_ms = 5000
        
        filter1 = TraceFilter(min_duration_ms=3000)
        filter2 = TraceFilter(min_duration_ms=6000)
        filter3 = TraceFilter(max_duration_ms=10000)
        
        assert filter1.matches(trace) is True
        assert filter2.matches(trace) is False
        assert filter3.matches(trace) is True


class TestIntegration:
    """整合測試"""
    
    @pytest.fixture(autouse=True)
    def reset_tracer(self):
        """每個測試前重置追蹤器"""
        WorkflowTracer.reset()
        yield
    
    def test_full_workflow(self):
        """測試完整追蹤流程"""
        tracer = get_tracer()
        
        # 開始追蹤
        thread_id = tracer.start_trace("integration-test")
        
        # 記錄轉換
        tracer.log_transition(thread_id, "Supervisor", "Coder", "實作功能", state={"iteration_count": 1})
        tracer.log_node_start(thread_id, "Coder", {})
        tracer.log_node_end(thread_id, "Coder", {}, success=True, duration_ms=1500)
        tracer.log_transition(thread_id, "Coder", "Supervisor", "完成")
        tracer.log_transition(thread_id, "Supervisor", "QA", "測試")
        tracer.log_node_start(thread_id, "QA", {})
        tracer.log_node_end(thread_id, "QA", {}, success=True, duration_ms=800)
        
        # 結束追蹤
        tracer.end_trace(thread_id, "completed")
        
        # 取得記錄
        trace = tracer.get_trace(thread_id)
        assert trace is not None
        assert trace.total_nodes >= 4
        
        # 匯出 Mermaid
        mermaid = MermaidExporter.export_trace(trace)
        assert "Coder" in mermaid
        assert "QA" in mermaid
        
        # 取得統計
        stats = tracer.get_statistics()
        assert stats["completed"] == 1
    
    def test_query_traces(self):
        """測試查詢追蹤"""
        tracer = get_tracer()
        
        # 創建多個追蹤
        tracer.start_trace("query-1")
        tracer.end_trace("query-1", "completed")
        
        tracer.start_trace("query-2")
        tracer.end_trace("query-2", "failed")
        
        tracer.start_trace("query-3")
        tracer.end_trace("query-3", "completed")
        
        # 查詢完成的追蹤
        filter_obj = TraceFilter(status="completed", limit=10)
        results = tracer.query_traces(filter_obj)
        
        assert len(results) == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
