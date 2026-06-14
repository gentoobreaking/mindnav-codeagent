import os
import re
import subprocess
import logging
import datetime
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Body, Depends
from pydantic import BaseModel
from frontend_api.api_response import ApiResponse

logger = logging.getLogger(__name__)

git_router = APIRouter(prefix="/api/v1/git", tags=["Git"])

from fastapi.security import HTTPBearer
from fastapi.security.http import HTTPAuthorizationCredentials

_security = HTTPBearer(auto_error=False)

TASKS_DIR = os.path.expanduser("~/Tasks")
PROJECTS_DIR = os.path.expanduser("~/projects")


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


def _resolve_target(target: str) -> str:
    if target == "tasks":
        path = TASKS_DIR
    else:
        path = os.path.join(PROJECTS_DIR, target)
    if not os.path.isdir(path):
        raise HTTPException(status_code=404, detail=f"目標路徑不存在: {path}")
    return path


def _ensure_git(path: str):
    git_dir = os.path.join(path, ".git")
    if not os.path.isdir(git_dir):
        raise HTTPException(status_code=400, detail=f"目標尚未初始化 git: {path}")


def _run_git(path: str, args: list[str], timeout: int = 15) -> str:
    try:
        result = subprocess.run(
            ["git"] + args,
            cwd=path,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if result.returncode != 0:
            error_msg = result.stderr.strip() or result.stdout.strip() or "git 指令失敗"
            raise HTTPException(status_code=400, detail=error_msg)
        return result.stdout
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=408, detail="git 操作逾時")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@git_router.get("/{target}/log", response_model=ApiResponse)
def get_git_log(
    target: str,
    limit: int = Query(50, ge=1, le=200),
    _=Depends(_verify_token),
):
    """列出 commit history"""
    path = _resolve_target(target)
    _ensure_git(path)
    try:
        stdout = _run_git(path, [
            "log", f"--max-count={limit}",
            "--format=---%ncommit: %H%nauthor: %an%ndate: %ai%nsubject: %s%nrefs: %D",
        ])
    except HTTPException:
        return ApiResponse.ok({"commits": [], "count": 0})
    commits = []
    for block in stdout.strip().split("\n---\n"):
        block = block.strip()
        if not block:
            continue
        entry = {}
        for line in block.split("\n"):
            if ": " in line:
                k, v = line.split(": ", 1)
                entry[k.strip()] = v.strip()
        if "commit" in entry:
            commits.append(entry)
    return ApiResponse.ok({"commits": commits, "count": len(commits)})


@git_router.get("/{target}/diff/{commit_hash}", response_model=ApiResponse)
def get_git_diff(
    target: str,
    commit_hash: str,
    _=Depends(_verify_token),
):
    """取得某個 commit 的 diff"""
    path = _resolve_target(target)
    _ensure_git(path)
    try:
        # Try parent-based diff first, fall back to root commit
        stdout = _run_git(path, ["diff", f"{commit_hash}^..{commit_hash}"])
    except HTTPException:
        stdout = _run_git(path, ["show", commit_hash, "--format="])
    return ApiResponse.ok({
        "commit": commit_hash,
        "diff": stdout,
        "files": _parse_diff_files(stdout),
    })


@git_router.get("/{target}/status", response_model=ApiResponse)
def get_git_status(
    target: str,
    _=Depends(_verify_token),
):
    """檢查 git status"""
    path = _resolve_target(target)
    _ensure_git(path)
    porcelain = _run_git(path, ["status", "--porcelain"])
    summary = _run_git(path, ["status", "--short"])
    branch = _run_git(path, ["rev-parse", "--abbrev-ref", "HEAD"]).strip()
    lines = [l for l in porcelain.strip().split("\n") if l.strip()] if porcelain.strip() else []
    staged = []
    unstaged = []
    untracked = []
    for l in lines:
        status = l[:2]
        filepath = l[3:]
        if status[0] != " ":
            staged.append({"file": filepath, "status": status})
        elif status[1] != " ":
            unstaged.append({"file": filepath, "status": status})
        if status == "??":
            untracked.append({"file": filepath, "status": "untracked"})
    return ApiResponse.ok({
        "branch": branch,
        "clean": len(lines) == 0,
        "staged": staged,
        "unstaged": unstaged,
        "untracked": untracked,
        "summary": summary,
    })


@git_router.post("/{target}/init", response_model=ApiResponse)
def init_git(
    target: str,
    _=Depends(_verify_token),
):
    """自動 git init + add + commit"""
    path = _resolve_target(target)
    git_dir = os.path.join(path, ".git")
    if not os.path.isdir(git_dir):
        _run_git(path, ["init"])
    
    _run_git(path, ["add", "-A"])
    result = _run_git(path, ["commit", "-m", "Auto init by Dashboard"], timeout=30)
    
    return ApiResponse.ok({"message": "git init + initial commit 完成", "output": result})


@git_router.get("/{target}/remote", response_model=ApiResponse)
def get_git_remote(
    target: str,
    _=Depends(_verify_token),
):
    """查詢 remote URL"""
    path = _resolve_target(target)
    _ensure_git(path)
    stdout = _run_git(path, ["remote", "-v"])
    remotes = []
    for line in stdout.strip().split("\n"):
        if not line.strip():
            continue
        parts = line.strip().split("\t")
        if len(parts) >= 2:
            name = parts[0]
            rest = parts[1].rsplit(" ", 1)
            url = rest[0]
            direction = rest[1] if len(rest) > 1 else "(push)"
            remotes.append({"name": name, "url": url, "direction": direction})
    return ApiResponse.ok({"remotes": remotes})


class SetRemoteRequest(BaseModel):
    url: str
    name: str = "origin"


@git_router.put("/{target}/remote", response_model=ApiResponse)
def set_git_remote(
    target: str,
    req: SetRemoteRequest = Body(...),
    _=Depends(_verify_token),
):
    """設定 remote URL"""
    path = _resolve_target(target)
    _ensure_git(path)
    # Check if remote already exists
    existing = _run_git(path, ["remote"]).strip().split("\n")
    if req.name in existing:
        _run_git(path, ["remote", "set-url", req.name, req.url])
    else:
        _run_git(path, ["remote", "add", req.name, req.url])
    return ApiResponse.ok({"name": req.name, "url": req.url, "message": "remote 設定完成"})


def _parse_diff_files(diff: str) -> list:
    files = []
    for line in diff.split("\n"):
        m = re.match(r"^\+\+\+ b/(.*)", line)
        if m:
            files.append({"path": m.group(1)})
    return files
