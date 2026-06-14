from typing import Any, Optional


def get_message_content(msg: Any) -> str:
    """從 BaseMessage 或 dict 中提取 content 字串。"""
    if hasattr(msg, "content"):
        return (msg.content or "") if msg.content is not None else ""
    if isinstance(msg, dict):
        content = msg.get("content")
        return content if content is not None else ""
    return str(msg)
