from typing import List, Optional
from langchain_core.tools import tool


@tool
def ask_question(
    header: str,
    question: str,
    options: Optional[List[str]] = None,
    multiple: bool = False,
) -> str:
    """向使用者提問以收集偏好、釐清需求或取得決策。
    header: 短標籤（最多30字）
    question: 完整的問題
    options: 可選的選項列表
    multiple: 是否允許多選
    """
    lines = [f"## {header}", "", question]
    if options:
        lines.append("")
        for i, opt in enumerate(options, 1):
            lines.append(f"{i}. {opt}")
    if multiple:
        lines.append("")
        lines.append("（可多選）")
    lines.append("")
    lines.append("請在對話中回覆你的選擇或答案。")
    return "\n".join(lines)
