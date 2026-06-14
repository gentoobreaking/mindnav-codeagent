"""
Mermaid 流程圖匯出器

將工作流追蹤記錄匯出為 Mermaid 格式的流程圖。
"""

import logging
from typing import Optional, Set, Tuple, List
from engine.debug.trace_models import WorkflowTrace, TraceEntry

logger = logging.getLogger(__name__)


# 節點顏色樣式
NODE_STYLES = {
    "PO": "fill:#f9f,stroke:#333,stroke-width:2px",
    "PM": "fill:#9ff,stroke:#333",
    "Architect": "fill:#ff9,stroke:#333",
    "Coder": "fill:#9f9,stroke:#333",
    "Security": "fill:#f99,stroke:#333,stroke-width:2px",
    "QA": "fill:#99f,stroke:#333",
    "Doc": "fill:#ccc,stroke:#333",
    "Researcher": "fill:#9cf,stroke:#333",
    "DevOps": "fill:#fc9,stroke:#333",
    "ReviewGate": "fill:#ff9,stroke:#333,stroke-width:3px",
    "Supervisor": "fill:#fff,stroke:#000,stroke-width:3px",
    "ErrorHandler": "fill:#f00,stroke:#333,color:#fff",
    "User": "fill:#e0e0e0,stroke:#333",
    "END": "fill:#000,stroke:#333,color:#fff,stroke-width:2px",
    "default": "fill:#eee,stroke:#333"
}

# 節點形狀
NODE_SHAPES = {
    "Supervisor": ("(", ")"),           # 圓角矩形
    "END": ("([", "])",),                # 體育場形
    "ErrorHandler": ("{", "}"),          # 菱形
    "default": ("[", "]")               # 矩形
}


class MermaidExporter:
    """Mermaid 流程圖匯出器"""
    
    @staticmethod
    def export_trace(trace: WorkflowTrace, max_label_length: int = 30) -> str:
        """
        匯出追蹤記錄為 Mermaid 流程圖
        
        Args:
            trace: 工作流追蹤記錄
            max_label_length: 標籤最大長度
        
        Returns:
            Mermaid 格式的流程圖代碼
        """
        lines = ["graph LR"]
        lines.append("")
        
        # 收集所有節點
        nodes = set()
        for entry in trace.entries:
            nodes.add(entry.from_node)
            nodes.add(entry.to_node)
        
        # 定義節點樣式
        for node in sorted(nodes):
            style = NODE_STYLES.get(node, NODE_STYLES["default"])
            lines.append(f"    style {node} {style}")
        
        lines.append("")
        
        # 添加轉換邊（去重）
        seen_edges: Set[Tuple[str, str]] = set()
        edge_counts: dict = {}
        
        for entry in trace.entries:
            edge_key = (entry.from_node, entry.to_node)
            edge_counts[edge_key] = edge_counts.get(edge_key, 0) + 1
            
            if edge_key not in seen_edges:
                # 截斷原因
                reason = MermaidExporter._truncate_label(entry.reason, max_label_length)
                lines.append(f"    {entry.from_node} -->|{reason}| {entry.to_node}")
                seen_edges.add(edge_key)
        
        # 添加統計資訊（作為註釋）
        lines.append("")
        lines.append("%% === Statistics ===")
        lines.append(f"%% Total nodes: {trace.total_nodes}")
        lines.append(f"%% Total duration: {trace.total_duration_ms:.0f}ms")
        lines.append(f"%% Node visits: {dict(sorted(trace.node_visits.items(), key=lambda x: x[1], reverse=True))}")
        lines.append(f"%% Status: {trace.final_status}")
        
        # 添加邊計數
        if edge_counts:
            lines.append("%% Edge counts:")
            for (src, dst), count in sorted(edge_counts.items(), key=lambda x: x[1], reverse=True):
                if count > 1:
                    lines.append(f"%%   {src} → {dst}: {count}x")
        
        return "\n".join(lines)
    
    @staticmethod
    def export_trace_with_timing(trace: WorkflowTrace) -> str:
        """匯出帶時間資訊的流程圖"""
        lines = ["graph LR"]
        lines.append("")
        
        # 添加節點樣式
        nodes = set()
        for entry in trace.entries:
            nodes.add(entry.from_node)
            nodes.add(entry.to_node)
        
        for node in sorted(nodes):
            style = NODE_STYLES.get(node, NODE_STYLES["default"])
            lines.append(f"    style {node} {style}")
        
        lines.append("")
        
        # 添加帶時間的轉換
        seen_edges: Set[Tuple[str, str]] = set()
        
        for entry in trace.entries:
            edge_key = (entry.from_node, entry.to_node)
            if edge_key not in seen_edges:
                # 標籤包含時間
                timing = f"{entry.duration_ms:.0f}ms" if entry.duration_ms else "-"
                reason = MermaidExporter._truncate_label(entry.reason, 20)
                label = f"{reason} ({timing})"
                lines.append(f"    {entry.from_node} -->|{label}| {entry.to_node}")
                seen_edges.add(edge_key)
        
        return "\n".join(lines)
    
    @staticmethod
    def export_full_workflow() -> str:
        """匯出完整工作流圖（靜態模板）"""
        return """graph TB
    User[用戶輸入] --> PO[PO\\n需求分析]
    PO -->|需求結構化| PM[PM\\n任務拆解]
    
    PM -->|技術決策| Architect[Architect\\n架構設計]
    PM -->|直接實作| Coder[Coder\\n代碼實作]
    PM -->|需研究| Researcher[Researcher\\n技術調研]
    PM -->|需文件| Doc[Doc\\n文檔撰寫]
    
    Architect -->|TechSpec| ReviewGate{ReviewGate\\n審查門}
    ReviewGate -->|審查通過| Coder
    ReviewGate -->|審查失敗| Architect
    
    Coder -->|代碼產出| Security[Security\\n安全掃描]
    Security -->|安全通過| QA[QA\\n測試執行]
    Security -->|發現漏洞| Coder
    
    QA -->|測試通過| PM
    QA -->|測試失敗| Coder
    
    Researcher -->|研究報告| PM
    Doc -->|文檔產出| PM
    DevOps[DevOps\\n部署] -->|部署結果| PM
    
    PM -->|FINISHED| END([結束])
    PM -->|迭代| Supervisor
    
    style PO fill:#f9f,stroke:#333,stroke-width:2px
    style PM fill:#9ff,stroke:#333
    style Architect fill:#ff9,stroke:#333
    style Coder fill:#9f9,stroke:#333
    style Security fill:#f99,stroke:#333,stroke-width:2px
    style QA fill:#99f,stroke:#333
    style Doc fill:#ccc,stroke:#333
    style Researcher fill:#9cf,stroke:#333
    style DevOps fill:#fc9,stroke:#333
    style ReviewGate fill:#ff9,stroke:#333,stroke-width:3px
    style END fill:#000,stroke:#333,color:#fff
"""
    
    @staticmethod
    def export_sequence_diagram(trace: WorkflowTrace) -> str:
        """匯出時序圖"""
        lines = ["sequenceDiagram"]
        lines.append("    participant U as User")
        lines.append("    participant S as Supervisor")
        
        # 收集參與節點
        participants = set()
        for entry in trace.entries:
            if entry.to_node not in ("Supervisor", "END", "User"):
                participants.add(entry.to_node)
        
        for p in sorted(participants):
            lines.append(f"    participant {p[:3]} as {p}")
        
        lines.append("")
        
        # 添加訊息
        for entry in trace.entries:
            reason_short = MermaidExporter._truncate_label(entry.reason, 40)
            
            if entry.from_node == "Supervisor":
                lines.append(f"    S->>{entry.to_node[:3]}: {reason_short}")
            elif entry.to_node == "Supervisor":
                lines.append(f"    {entry.from_node[:3]}-->>S: 執行結果")
            else:
                lines.append(f"    {entry.from_node[:3]}->>{entry.to_node[:3]}: {reason_short}")
        
        return "\n".join(lines)
    
    @staticmethod
    def export_statistics_chart(trace: WorkflowTrace) -> str:
        """匯出統計圖表"""
        if not trace.node_visits:
            return "pie title 無節點訪問資料\n    空資料: 1"
        
        lines = ["pie title 節點訪問統計"]
        
        sorted_visits = sorted(trace.node_visits.items(), key=lambda x: x[1], reverse=True)
        
        for node, count in sorted_visits[:10]:  # 最多顯示 10 個
            lines.append(f'    "{node}": {count}')
        
        return "\n".join(lines)
    
    @staticmethod
    def _truncate_label(text: str, max_length: int) -> str:
        """截斷標籤文字"""
        if not text:
            return ""
        
        text = text.replace('"', "'").replace("\n", " ")
        
        if len(text) <= max_length:
            return text
        
        return text[:max_length - 3] + "..."


def get_mermaid_exporter() -> type:
    """取得匯出器類別"""
    return MermaidExporter
