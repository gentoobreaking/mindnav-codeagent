"""
角色檔案版本歷史 API

提供版本歷史、對比與回滾功能。
"""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import List, Optional
import os
import shutil
import difflib
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/roles", tags=["version-history"])

# 配置目錄路徑
CONFIG_DIR = os.path.expanduser("~/Projects/mindnav-codeagent/config")
HISTORY_DIR = os.path.expanduser("~/Projects/mindnav-codeagent/config/.history")
MAX_VERSIONS = int(os.environ.get("MAX_VERSION_BACKUPS", "10"))

# 預設角色列表
DEFAULT_ROLES = [
    "po", "pm", "architect", "coder", "security",
    "qa", "doc", "researcher", "devops"
]

# 支援的檔案類型
SUPPORTED_FILES = [
    "SOUL.md", "TOOLS.md", "USER.md", "BOOTSTRAP.md",
    "AGENTS.md", "IDENTITY.md", "MEMORY.md", "HEARTBEAT.md"
]


class VersionInfo(BaseModel):
    """版本資訊模型"""
    version_id: str
    timestamp: str
    author: str = "system"
    size: int
    preview: str


class VersionList(BaseModel):
    """版本列表模型"""
    versions: List[VersionInfo]


class DiffResult(BaseModel):
    """diff結果模型"""
    diff_text: str
    additions: int
    deletions: int


def get_history_dir(role: str, filename: str) -> str:
    """取得版本歷史目錄"""
    return os.path.join(HISTORY_DIR, role, filename)


def get_version_path(role: str, filename: str, version_id: str) -> str:
    """取得版本檔案路徑"""
    return os.path.join(get_history_dir(role, filename), f"{version_id}.bak")


def ensure_history_dir(role: str, filename: str) -> str:
    """確保歷史目錄存在"""
    hist_dir = get_history_dir(role, filename)
    os.makedirs(hist_dir, exist_ok=True)
    return hist_dir


def save_version(role: str, filename: str, content: str) -> str:
    """儲存版本"""
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=404, detail="Role not found")
    if filename not in SUPPORTED_FILES:
        raise HTTPException(status_code=404, detail="File not supported")
    
    role_dir = os.path.join(CONFIG_DIR, role)
    file_path = os.path.join(role_dir, filename)
    
    # 確保目錄存在
    os.makedirs(role_dir, exist_ok=True)
    
    # 建立版本 ID
    version_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    hist_dir = ensure_history_dir(role, filename)
    
    # 如果原檔案存在，先複製到歷史
    if os.path.exists(file_path):
        version_path = os.path.join(hist_dir, f"{version_id}.bak")
        shutil.copy2(file_path, version_path)
        
        # 清理超過上限的舊版本
        _cleanup_old_versions(hist_dir)
    
    # 儲存新內容
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)
    
    return version_id


def _cleanup_old_versions(hist_dir: str):
    """清理舊版本"""
    versions = sorted([
        f.replace(".bak", "") for f in os.listdir(hist_dir)
        if f.endswith(".bak")
    ], reverse=True)
    
    for old_ver in versions[MAX_VERSIONS:]:
        old_path = os.path.join(hist_dir, f"{old_ver}.bak")
        if os.path.exists(old_path):
            os.remove(old_path)


# API Endpoints

@router.get("/{role}/files/{filename}/history", response_model=VersionList)
async def list_versions(role: str, filename: str):
    """取得版本列表"""
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=404, detail="Role not found")
    if filename not in SUPPORTED_FILES:
        raise HTTPException(status_code=404, detail="File not supported")
    
    hist_dir = get_history_dir(role, filename)
    if not os.path.exists(hist_dir):
        return VersionList(versions=[])
    
    versions = []
    for f in sorted(os.listdir(hist_dir), reverse=True):
        if not f.endswith(".bak"):
            continue
        version_id = f.replace(".bak", "")
        version_path = os.path.join(hist_dir, f)
        
        # 讀取預覽（前 100 字）
        try:
            with open(version_path, "r", encoding="utf-8") as fp:
                preview = fp.read()[:100]
        except:
            preview = ""
        
        stat = os.stat(version_path)
        versions.append(VersionInfo(
            version_id=version_id,
            timestamp=version_id.replace("_", " "),
            author="system",
            size=stat.st_size,
            preview=preview
        ))
    
    return VersionList(versions=versions[:MAX_VERSIONS])


@router.get("/{role}/files/{filename}/history/{version_id}")
async def get_version(role: str, filename: str, version_id: str):
    """取得版本內容"""
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=404, detail="Role not found")
    if filename not in SUPPORTED_FILES:
        raise HTTPException(status_code=404, detail="File not supported")
    
    version_path = get_version_path(role, filename, version_id)
    if not os.path.exists(version_path):
        raise HTTPException(status_code=404, detail="Version not found")
    
    with open(version_path, "r", encoding="utf-8") as f:
        content = f.read()
    
    stat = os.stat(version_path)
    return {
        "content": content,
        "metadata": {
            "version_id": version_id,
            "timestamp": version_id.replace("_", " "),
            "size": stat.st_size,
            "modified": datetime.fromtimestamp(stat.st_mtime).isoformat()
        }
    }


@router.get("/{role}/files/{filename}/diff", response_model=DiffResult)
async def compare_versions(
    role: str,
    filename: str,
    v1: str = Query(..., description="第一個版本ID"),
    v2: str = Query(..., description="第二個版本ID")
):
    """對比兩個版本"""
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=404, detail="Role not found")
    if filename not in SUPPORTED_FILES:
        raise HTTPException(status_code=404, detail="File not supported")
    
    path1 = get_version_path(role, filename, v1)
    path2 = get_version_path(role, filename, v2)
    
    if not os.path.exists(path1):
        raise HTTPException(status_code=404, detail=f"Version {v1} not found")
    if not os.path.exists(path2):
        raise HTTPException(status_code=404, detail=f"Version {v2} not found")
    
    with open(path1, "r", encoding="utf-8") as f:
        content1 = f.readlines()
    with open(path2, "r", encoding="utf-8") as f:
        content2 = f.readlines()
    
    diff = list(difflib.unified_diff(
        content1, content2,
        fromfile=f"v1 ({v1})",
        tofile=f"v2 ({v2})",
        lineterm=""
    ))
    
    diff_text = "\n".join(diff)
    additions = sum(1 for line in diff if line.startswith("+"))
    deletions = sum(1 for line in diff if line.startswith("-"))
    
    return DiffResult(
        diff_text=diff_text,
        additions=additions,
        deletions=deletions
    )


@router.post("/{role}/files/{filename}/rollback/{version_id}")
async def rollback_version(role: str, filename: str, version_id: str):
    """回滾到指定版本"""
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=404, detail="Role not found")
    if filename not in SUPPORTED_FILES:
        raise HTTPException(status_code=404, detail="File not supported")
    
    version_path = get_version_path(role, filename, version_id)
    if not os.path.exists(version_path):
        raise HTTPException(status_code=404, detail="Version not found")
    
    role_dir = os.path.join(CONFIG_DIR, role)
    file_path = os.path.join(role_dir, filename)
    
    # 先儲存目前版本（備份）
    if os.path.exists(file_path):
        save_version(role, filename, open(file_path, "r", encoding="utf-8").read())
    
    # 回滾
    shutil.copy2(version_path, file_path)
    
    return {"message": "Rollback successful", "version_id": version_id}


@router.put("/{role}/files/{filename}/save-with-version")
async def save_with_version(role: str, filename: str, content: dict):
    """儲存檔案並自動建立版本"""
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=404, detail="Role not found")
    if filename not in SUPPORTED_FILES:
        raise HTTPException(status_code=404, detail="File not supported")
    
    text = content.get("content", "")
    version_id = save_version(role, filename, text)
    
    return {"message": "Saved", "version_id": version_id}
