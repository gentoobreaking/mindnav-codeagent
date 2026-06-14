import os
import re
import json
import yaml
import logging
import datetime
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Query, Body, Depends, BackgroundTasks
from pydantic import BaseModel
from frontend_api.api_response import ApiResponse
from engine.config_loader import ConfigLoader

logger = logging.getLogger(__name__)

skills_router = APIRouter(prefix="/api/v1/skills", tags=["Skills"])

from fastapi.security import HTTPBearer
from fastapi.security.http import HTTPAuthorizationCredentials

_security = HTTPBearer(auto_error=False)

AUTO_SKILL_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "engine", "skills", "auto"
)

QUARANTINE_DIR = os.path.join(AUTO_SKILL_DIR, "_quarantine")


def _verify_token(credentials: HTTPAuthorizationCredentials = Depends(_security)):
    from app import TOKEN_STORE, TOKEN_EXPIRY
    if not credentials or credentials.credentials not in TOKEN_STORE:
        raise HTTPException(status_code=401, detail="未授權")
    now = datetime.datetime.now()
    if credentials.credentials in TOKEN_EXPIRY and TOKEN_EXPIRY[credentials.credentials] < now:
        TOKEN_STORE.discard(credentials.credentials)
        del TOKEN_EXPIRY[credentials.credentials]
        raise HTTPException(status_code=401, detail="Token 已過期")
    return credentials.credentials


def _parse_skill_file(path: str) -> Optional[dict]:
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", content, re.DOTALL)
        if not m:
            return None
        fp = yaml.safe_load(m.group(1)) or {}
        return {
            "name": fp.get("name", os.path.splitext(os.path.basename(path))[0]),
            "frontmatter": fp,
            "body_preview": m.group(2).strip()[:300],
            "path": path,
        }
    except Exception as e:
        logger.warning(f"Failed to parse skill {path}: {e}")
        return None


def _scan_skill_files(directory: str) -> List[dict]:
    results = []
    if not os.path.isdir(directory):
        return results
    for fname in sorted(os.listdir(directory)):
        if not fname.endswith(".md") or fname.startswith("_"):
            continue
        path = os.path.join(directory, fname)
        parsed = _parse_skill_file(path)
        if parsed:
            results.append(parsed)
    return results


# ── In-memory task status store ──────────────────────────────────────────

_TASK_STATUS: dict = {}


def _run_extract(context: str, thread_id: str, source_task: str, source_role: str):
    import asyncio
    from engine.skills.auto_skill_extractor import AutoSkillExtractor
    from langchain_core.messages import HumanMessage
    try:
        extractor = AutoSkillExtractor()
        messages = [HumanMessage(content=context)] if context else []
        asyncio.run(extractor.extract(
            messages=messages,
            outcome={"status": "success", "summary": context[:500]},
            thread_id=thread_id,
            source_task=source_task,
            source_role=source_role,
        ))
        _TASK_STATUS["extract"] = {"status": "completed", "updated": datetime.datetime.now().isoformat()}
    except Exception as e:
        _TASK_STATUS["extract"] = {"status": "failed", "error": str(e), "updated": datetime.datetime.now().isoformat()}


def _run_optimize(target: str = ""):
    import asyncio
    from engine.skills.skill_optimizer import SkillOptimizer
    try:
        optimizer = SkillOptimizer()
        if target:
            target_path = os.path.join(AUTO_SKILL_DIR, f"{target}.md")
            if os.path.exists(target_path):
                asyncio.run(optimizer.check_and_optimize_file(target_path))
            else:
                quarantine_path = os.path.join(QUARANTINE_DIR, f"{target}.md")
                if os.path.exists(quarantine_path):
                    asyncio.run(optimizer.check_and_optimize_file(quarantine_path))
        else:
            asyncio.run(optimizer.check_and_optimize_all())
        _TASK_STATUS["optimize"] = {"status": "completed", "updated": datetime.datetime.now().isoformat()}
    except Exception as e:
        _TASK_STATUS["optimize"] = {"status": "failed", "error": str(e), "updated": datetime.datetime.now().isoformat()}


# ── Auto-Extract ──────────────────────────────────────────────────────────

class AutoExtractRequest(BaseModel):
    context: str = ""
    thread_id: str = ""
    source_task: str = ""
    source_role: str = "pm"


@skills_router.post("/auto-extract", response_model=ApiResponse)
def trigger_auto_extract(req: AutoExtractRequest, _=Depends(_verify_token), tasks: BackgroundTasks = BackgroundTasks()):
    """從 context 自動抽取 skill（背景執行）。"""
    tasks.add_task(_run_extract, req.context, req.thread_id, req.source_task, req.source_role)
    _TASK_STATUS["extract"] = {"status": "running", "started": datetime.datetime.now().isoformat()}
    return ApiResponse.ok({"status": "started", "task": "auto-extract"})


@skills_router.get("/auto-extract/status", response_model=ApiResponse)
def get_auto_extract_status(_=Depends(_verify_token)):
    """查看抽取狀態。"""
    status = _TASK_STATUS.get("extract", {"status": "idle"})
    return ApiResponse.ok(status)


# ── Optimize ──────────────────────────────────────────────────────────────

class OptimizeRequest(BaseModel):
    skill_name: str = ""


@skills_router.post("/optimize", response_model=ApiResponse)
def trigger_optimize(req: OptimizeRequest = Body(default={}), _=Depends(_verify_token), tasks: BackgroundTasks = BackgroundTasks()):
    """觸發技能優化（可指定 skill_name 優化單個，留空優化全部）。"""
    tasks.add_task(_run_optimize, req.skill_name or "")
    _TASK_STATUS["optimize"] = {"status": "running", "started": datetime.datetime.now().isoformat()}
    return ApiResponse.ok({"status": "started", "task": "optimize", "target": req.skill_name or "all"})


@skills_router.get("/optimize/status", response_model=ApiResponse)
def get_optimize_status(_=Depends(_verify_token)):
    """查看優化狀態。"""
    status = _TASK_STATUS.get("optimize", {"status": "idle"})
    return ApiResponse.ok(status)


# ── Regression ────────────────────────────────────────────────────────────

@skills_router.get("/regression", response_model=ApiResponse)
def get_regression_report(_=Depends(_verify_token)):
    """獲取回歸檢測結果。"""
    degraded = []
    for skill in _scan_skill_files(AUTO_SKILL_DIR):
        fm = skill["frontmatter"]
        status = fm.get("status", "active")
        recent_sr = fm.get("recent_success_rate")
        overall_sr = fm.get("success_rate", 1.0)
        if status in ("degrading", "quarantined") or (recent_sr is not None and recent_sr < overall_sr * 0.7):
            degraded.append({
                "name": skill["name"],
                "status": status,
                "usage_count": fm.get("usage_count", 0),
                "success_rate": overall_sr,
                "recent_success_rate": recent_sr,
                "avg_iterations_saved": fm.get("avg_iterations_saved", 0),
                "degradation_reasons": fm.get("degradation_reasons", []),
                "degradation_log": fm.get("degradation_log", []),
            })
    for skill in _scan_skill_files(QUARANTINE_DIR):
        fm = skill["frontmatter"]
        degraded.append({
            "name": skill["name"],
            "status": "quarantined",
            "usage_count": fm.get("usage_count", 0),
            "success_rate": fm.get("success_rate", 1.0),
            "recent_success_rate": fm.get("recent_success_rate"),
            "avg_iterations_saved": fm.get("avg_iterations_saved", 0),
            "degradation_reasons": fm.get("degradation_reasons", []),
            "degradation_log": fm.get("degradation_log", []),
        })
    return ApiResponse.ok({"skills": degraded, "count": len(degraded)})


@skills_router.post("/regression/trigger", response_model=ApiResponse)
def trigger_regression_check(_=Depends(_verify_token), tasks: BackgroundTasks = BackgroundTasks()):
    """手動觸發所有技能的回歸檢測。"""
    from engine.skills.skill_tracker import SkillTracker

    async def _check_all():
        for fname in os.listdir(AUTO_SKILL_DIR):
            if not fname.endswith(".md") or fname.startswith("_"):
                continue
            path = os.path.join(AUTO_SKILL_DIR, fname)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", content, re.DOTALL)
                if not m:
                    continue
                fp = yaml.safe_load(m.group(1)) or {}
                body = m.group(2)
                SkillTracker._check_degradation(
                    fp.get("name", os.path.splitext(fname)[0]), fp, path, body
                )
            except Exception as e:
                logger.warning(f"Regression check failed for {fname}: {e}")

    import asyncio
    try:
        asyncio.run(_check_all())
    except Exception as e:
        logger.error(f"Regression check error: {e}")

    return ApiResponse.ok({"status": "completed"})


# ── Usage / Feedback ──────────────────────────────────────────────────────

@skills_router.get("/usage", response_model=ApiResponse)
def get_skill_usage(_=Depends(_verify_token)):
    """獲取所有技能的使用統計。"""
    skills = []
    for skill in _scan_skill_files(AUTO_SKILL_DIR):
        fm = skill["frontmatter"]
        skills.append({
            "name": skill["name"],
            "usage_count": fm.get("usage_count", 0),
            "success_rate": fm.get("success_rate", 1.0),
            "recent_success_rate": fm.get("recent_success_rate"),
            "avg_iterations_saved": fm.get("avg_iterations_saved", 0),
            "version": fm.get("version", "1.0.0"),
            "status": fm.get("status", "active"),
            "last_used": fm.get("last_used", ""),
            "source_role": fm.get("source_role", ""),
            "trigger_pattern": fm.get("trigger_pattern", ""),
        })
    return ApiResponse.ok({"skills": skills, "count": len(skills)})


class FeedbackRequest(BaseModel):
    thread_id: str
    action: str  # "approve" | "reject" | "revise"
    task_id: str = ""
    comment: str = ""
    related_skills: List[str] = []


@skills_router.post("/feedback", response_model=ApiResponse)
def record_feedback(req: FeedbackRequest, _=Depends(_verify_token)):
    """記錄用戶對技能的反饋。"""
    from engine.skills.skill_tracker import SkillTracker, UserFeedback
    if req.action not in ("approve", "reject", "revise"):
        return ApiResponse.err(f"Invalid action: {req.action}, must be approve/reject/revise")
    feedback = UserFeedback(
        thread_id=req.thread_id,
        action=req.action,
        task_id=req.task_id,
        comment=req.comment,
        related_skills=req.related_skills,
    )
    SkillTracker.record_feedback(feedback)
    return ApiResponse.ok({"status": "recorded", "action": req.action})


# ── Skill Browser ──────────────────────────────────────────────────────────

_EMOJI_CATEGORY = {
    "🧠": "Core", "🤖": "MCP", "📊": "Analytics", "🔧": "Utility",
    "🛠": "Utility", "🎯": "Core", "📝": "Writing", "⚡": "Infra",
}


def _get_opencode_skills_dir() -> str:
    return os.path.expanduser("~/.opencode/skills")


def _parse_metadata_emoji(fm: dict) -> str:
    raw = fm.get("metadata", {})
    if isinstance(raw, str):
        try: raw = json.loads(raw)
        except: raw = {}
    clawdbot = raw.get("clawdbot", {}) if isinstance(raw, dict) else {}
    return clawdbot.get("emoji", "") if isinstance(clawdbot, dict) else ""


def _scan_opencode_skills() -> List[dict]:
    results = []
    skills_dir = _get_opencode_skills_dir()
    if not os.path.isdir(skills_dir):
        return results
    for entry in sorted(os.listdir(skills_dir)):
        path = os.path.join(skills_dir, entry, "SKILL.md")
        if not os.path.isfile(path):
            continue
        parsed = _parse_skill_file(path)
        if parsed:
            parsed["type"] = "opencode"
            results.append(parsed)
    return results


def _scan_auto_skills() -> List[dict]:
    results = []
    for skill in _scan_skill_files(AUTO_SKILL_DIR):
        fm = skill["frontmatter"]
        skill["type"] = "auto"
        skill["source_role"] = fm.get("source_role", "")
        skill["trigger_pattern"] = fm.get("trigger_pattern", "")
        skill["usage_count"] = fm.get("usage_count", 0)
        skill["success_rate"] = fm.get("success_rate", 1.0)
        skill["applicable_roles"] = fm.get("applicable_roles", [])
        results.append(skill)
    return results


def _enrich_skill(skill: dict, full_body: str = "") -> dict:
    fm = skill["frontmatter"]
    emoji = skill.get("emoji", _parse_metadata_emoji(fm))
    cat = fm.get("category", _EMOJI_CATEGORY.get(emoji, "Core"))
    status = fm.get("status", "active")
    base = {
        "name": skill["name"],
        "description": fm.get("description", ""),
        "category": cat,
        "version": fm.get("version", "1.0.0"),
        "enabled": status != "disabled",
        "status": status,
        "body_preview": skill.get("body_preview", ""),
        "emoji": emoji or "📦",
        "triggers": fm.get("triggers", fm.get("trigger_pattern", "")),
        "type": skill.get("type", "opencode"),
    }
    if full_body:
        base["body"] = full_body
    if skill.get("type") == "auto":
        base.update({
            "source_role": fm.get("source_role", ""),
            "trigger_pattern": fm.get("trigger_pattern", ""),
            "usage_count": fm.get("usage_count", 0),
            "success_rate": fm.get("success_rate", 1.0),
            "applicable_roles": fm.get("applicable_roles", []),
        })
    return base


def _read_full_body(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    m = re.match(r"^---\s*\n.*?\n---\s*\n(.*)", content, re.DOTALL)
    return m.group(1).strip() if m else content.strip()


def _load_agents_yaml() -> dict:
    path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "config", "agents.yaml"
    )
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="agents.yaml not found")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _save_agents_yaml(config: dict):
    path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "config", "agents.yaml"
    )
    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(config, f, allow_unicode=True, default_flow_style=False, sort_keys=False)


# ── Browser Endpoints ──────────────────────────────────────────────────────

@skills_router.get("/categories", response_model=ApiResponse)
def list_categories(_=Depends(_verify_token)):
    """列出所有技能類別。"""
    cats = set()
    for s in _scan_opencode_skills():
        emoji = _parse_metadata_emoji(s["frontmatter"])
        cats.add(s["frontmatter"].get("category", _EMOJI_CATEGORY.get(emoji, "Core")))
    for s in _scan_skill_files(AUTO_SKILL_DIR):
        cats.add(s["frontmatter"].get("category", s["frontmatter"].get("source_role", "auto")))
    return ApiResponse.ok({"categories": sorted(cats)})


@skills_router.get("/profiles", response_model=ApiResponse)
def list_profiles(_=Depends(_verify_token)):
    """列出 agents.yaml 中所有角色的 authorized_skills。"""
    config = _load_agents_yaml()
    agents = config.get("agents", {})
    profiles = [{
        "role": role,
        "model": a.get("model", ""),
        "authorized_skills": a.get("authorized_skills", []),
    } for role, a in agents.items()]
    return ApiResponse.ok({"profiles": profiles, "count": len(profiles)})


class UpdateAuthorizedSkillsRequest(BaseModel):
    authorized_skills: List[str]


@skills_router.put("/profiles/{role}/authorized-skills", response_model=ApiResponse)
def update_authorized_skills(role: str, req: UpdateAuthorizedSkillsRequest, _=Depends(_verify_token)):
    """更新指定角色的 authorized_skills。"""
    config = _load_agents_yaml()
    agents = config.get("agents", {})
    if role not in agents:
        raise HTTPException(status_code=404, detail=f"角色 '{role}' 不存在")
    agents[role]["authorized_skills"] = req.authorized_skills
    _save_agents_yaml(config)
    return ApiResponse.ok({"role": role, "authorized_skills": req.authorized_skills})


class PromoteRequest(BaseModel):
    role: str


@skills_router.post("/{name}/promote", response_model=ApiResponse)
def promote_skill(name: str, req: PromoteRequest, _=Depends(_verify_token)):
    """將技能 promote 到指定角色的 authorized_skills。"""
    config = _load_agents_yaml()
    agents = config.get("agents", {})
    if req.role not in agents:
        raise HTTPException(status_code=404, detail=f"角色 '{req.role}' 不存在")
    skills = agents[req.role].get("authorized_skills", [])
    if name not in skills:
        skills.append(name)
        agents[req.role]["authorized_skills"] = skills
        _save_agents_yaml(config)
    return ApiResponse.ok({"role": req.role, "skill": name, "authorized_skills": skills})


@skills_router.post("/{name}/toggle", response_model=ApiResponse)
def toggle_skill(name: str, _=Depends(_verify_token)):
    """切換技能啟用/停用狀態。"""
    target_path = None
    skills_dir = _get_opencode_skills_dir()
    for entry in os.listdir(skills_dir):
        p = os.path.join(skills_dir, entry, "SKILL.md")
        if not os.path.isfile(p):
            continue
        if entry == name or os.path.splitext(os.path.basename(p))[0] == name:
            target_path = p
            break
    if not target_path:
        p = os.path.join(AUTO_SKILL_DIR, f"{name}.md")
        if os.path.exists(p):
            target_path = p
    if not target_path:
        raise HTTPException(status_code=404, detail="技能不存在")

    with open(target_path, "r", encoding="utf-8") as f:
        content = f.read()
    m = re.match(r"^(---\s*\n.*?\n---)\s*\n(.*)", content, re.DOTALL)
    if not m:
        raise HTTPException(status_code=400, detail="無效的 frontmatter")
    fm_data = yaml.safe_load(m.group(1)[3:-3].strip()) or {}
    current = fm_data.get("status", "active")
    fm_data["status"] = "disabled" if current != "disabled" else "active"
    new_fm = "---\n" + yaml.dump(fm_data, allow_unicode=True, default_flow_style=False, sort_keys=False).strip() + "\n---"
    with open(target_path, "w", encoding="utf-8") as f:
        f.write(new_fm + "\n" + m.group(2))
    return ApiResponse.ok({"name": name, "enabled": fm_data["status"] != "disabled", "status": fm_data["status"]})


@skills_router.get("/detail", response_model=ApiResponse)
def get_skill_detail(name: str, _=Depends(_verify_token)):
    """取得單個技能完整資訊。"""
    skills_dir = _get_opencode_skills_dir()
    for entry in os.listdir(skills_dir):
        p = os.path.join(skills_dir, entry, "SKILL.md")
        if not os.path.isfile(p):
            continue
        if entry == name or os.path.splitext(os.path.basename(p))[0] == name:
            parsed = _parse_skill_file(p)
            if parsed:
                body = _read_full_body(p)
                s = {**parsed, "emoji": _parse_metadata_emoji(parsed["frontmatter"]), "type": "opencode"}
                return ApiResponse.ok(_enrich_skill(s, body))
    for skill in _scan_skill_files(AUTO_SKILL_DIR):
        if skill["name"] == name:
            body = _read_full_body(skill["path"])
            s = {**skill, "emoji": "⚙️", "type": "auto"}
            return ApiResponse.ok(_enrich_skill(s, body))
    raise HTTPException(status_code=404, detail="技能不存在")


@skills_router.get("", response_model=ApiResponse)
def list_skills(category: str = "", search: str = "", _=Depends(_verify_token)):
    """列出所有技能，支援分類與關鍵字過濾。"""
    results = []
    for s in _scan_opencode_skills():
        results.append(_enrich_skill(s))
    for s in _scan_auto_skills():
        results.append(_enrich_skill(s))

    if category:
        results = [r for r in results if r["category"].lower() == category.lower()]
    if search:
        q = search.lower()
        results = [r for r in results if q in r["name"].lower() or q in r["description"].lower()]

    return ApiResponse.ok({"skills": results, "count": len(results)})
