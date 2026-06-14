"""
ReviewGate 節點

多類型審查門，根據 sender 選擇對應的審查器。
"""

import logging
from typing import Dict, Any
from langchain_core.messages import AIMessage
from datetime import date
import os

from engine.nodes.reviewers import ReviewType, ReviewResult
from engine.nodes.reviewers.tech_spec_reviewer import TechSpecReviewer
from engine.nodes.reviewers.code_quality_reviewer import CodeQualityReviewer
from engine.nodes.reviewers.security_reviewer import SecurityReviewer
from engine.nodes.reviewers.test_coverage_reviewer import TestCoverageReviewer
from engine.nodes.reviewers.documentation_reviewer import DocumentationReviewer
from engine.nodes.task_models import ADREntry


logger = logging.getLogger(__name__)

# ADR 持久化目錄
DOCS_ADR_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "docs", "adr"
)


def _ensure_adr_dir():
    os.makedirs(DOCS_ADR_DIR, exist_ok=True)


def _build_adr_filename(title: str) -> str:
    safe = "".join(c if c.isalnum() or c in "- " else "_" for c in title)
    safe = safe.strip().replace(" ", "-").lower()[:60]
    return f"{date.today().isoformat()}-{safe}.md"


def _persist_adr(adr: ADREntry, tech_spec) -> str:
    _ensure_adr_dir()
    filename = _build_adr_filename(adr.title)
    filepath = os.path.join(DOCS_ADR_DIR, filename)

    # 格式化技術棧
    stack = getattr(tech_spec, "stack", []) or tech_spec.get("stack", [])
    choices_lines = []
    for c in stack:
        selected = getattr(c, "selected", None) or c.get("selected", "")
        domain = getattr(c, "domain", None) or c.get("domain", "")
        reason = getattr(c, "reason", None) or c.get("reason", "")
        choices_lines.append(f"- **{domain}**: 選用 {selected}（理由: {reason}）")

    constraints = getattr(tech_spec, "constraints", None) or tech_spec.get("constraints", [])
    constraints_lines = [f"- {c}" for c in constraints] if constraints else ["- (無)"]

    risks = getattr(tech_spec, "risks", None) or tech_spec.get("risks", [])
    risks_lines = []
    for r in risks:
        severity = getattr(r, "severity", None) or r.get("severity", "medium")
        desc = getattr(r, "description", None) or r.get("description", "")
        mitigation = getattr(r, "mitigation", None) or r.get("mitigation", "")
        risks_lines.append(f"- **{severity.upper()}**: {desc} → {mitigation}")
    if not risks_lines:
        risks_lines = ["- (無)"]

    content = f"""# {adr.title}

- **狀態**: {adr.status}
- **日期**: {adr.date}

## 背景

{adr.context}

## 決策

{adr.decision}

## 技術棧

{chr(10).join(choices_lines)}

## 已知限制

{chr(10).join(constraints_lines)}

## 風險評估

{chr(10).join(risks_lines)}

## 影響

{adr.consequences}
"""
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)

    logger.info(f"[ReviewGate] ADR persisted: {filepath}")
    return filepath


# 審查器映射表
REVIEWER_MAP = {
    "Architect": TechSpecReviewer(),
    "Coder": CodeQualityReviewer(),
    "Security": SecurityReviewer(),
    "QA": TestCoverageReviewer(),
    "Doc": DocumentationReviewer(),
}


async def review_gate_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    通用審查門節點

    根據 state["sender"] 選擇對應的審查器執行審查。
    """
    sender = state.get("sender", "")

    reviewer = REVIEWER_MAP.get(sender)

    if not reviewer:
        logger.debug(f"[ReviewGate] No reviewer for sender '{sender}', skipping")
        return {
            "sender": "ReviewGate",
            "messages": [AIMessage(content="[ReviewGate] 無需審查")]
        }

    logger.info(f"[ReviewGate] Reviewing {sender} output with {reviewer.__class__.__name__}")

    # 執行審查
    result = await reviewer.review(state)

    # 處理 TechSpec 通過的特殊邏輯（ADR 持久化）
    if result.review_type == ReviewType.TECH_SPEC and result.passed:
        tech_spec_data = state.get("tech_spec")
        if tech_spec_data:
            # 嘗試創建 ADR
            try:
                stack = getattr(tech_spec_data, "stack", None) or tech_spec_data.get("stack", [])
                selected_items = []
                for c in stack[:3]:
                    selected = getattr(c, "selected", None) or c.get("selected", "")
                    selected_items.append(selected)

                adr_title = f"技術選型: {', '.join(selected_items)}"
                if len(stack) > 3:
                    adr_title += " 等"

                rationale = getattr(tech_spec_data, "rationale", None) or tech_spec_data.get("rationale", "")
                summary = getattr(tech_spec_data, "summary", None) or tech_spec_data.get("summary", "")

                # 格式化技術棧
                stack_items = []
                for c in stack:
                    domain = getattr(c, "domain", None) or c.get("domain", "")
                    selected = getattr(c, "selected", None) or c.get("selected", "")
                    stack_items.append(f"{domain}={selected}")

                adr = ADREntry(
                    title=adr_title,
                    context=f"專案技術選型決策。原則: {rationale[:200]}",
                    decision=f"選用技術棧: {', '.join(stack_items)}",
                    consequences=summary,
                )

                adr_path = _persist_adr(adr, tech_spec_data)
                logger.info(f"[ReviewGate] ADR saved: {adr_path}")

                return {
                    "sender": "ReviewGate",
                    "review_passed": True,
                    "adr_log": [{"title": adr.title, "path": adr_path, "date": adr.date}],
                    "messages": [AIMessage(
                        content=f"## ReviewGate: {result.review_type.value} 審查通過 ✅\n\nADR 已記錄: {adr_path}\n\n{result.feedback}"
                    )]
                }
            except Exception as e:
                logger.error(f"[ReviewGate] ADR persistence failed: {e}")

    # 一般審查結果處理
    if not result.passed:
        return {
            "sender": "ReviewGate",
            "review_passed": False,
            "review_issues": result.issues,
            "messages": [AIMessage(
                content=f"## ReviewGate: {result.review_type.value} 審查未通過\n\n{result.feedback}\n\n問題清單:\n{reviewer._format_issues(result.issues)}"
            )]
        }

    return {
        "sender": "ReviewGate",
        "review_passed": True,
        "messages": [AIMessage(
            content=f"## ReviewGate: {result.review_type.value} 審查通過 ✅\n\n{result.feedback}"
        )]
    }


def create_review_gate_node(config: Dict[str, Any] = None):
    """創建 ReviewGate 節點函數"""
    return review_gate_node
