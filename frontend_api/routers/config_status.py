"""
配置檔載入狀態 API

提供各角色的配置檔讀取狀態查詢。
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import os
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/config", tags=["config"])

# 配置目錄路徑
CONFIG_DIR = os.path.expanduser("~/Projects/mindnav-codeagent/config")

# 預設角色列表
DEFAULT_ROLES = [
    "po", "pm", "architect", "coder", "security", 
    "qa", "doc", "researcher", "devops"
]

# 每個角色應有的配置檔
ROLE_FILES = [
    "SOUL.md", "TOOLS.md", "USER.md", "BOOTSTRAP.md", 
    "AGENTS.md", "IDENTITY.md", "MEMORY.md", "HEARTBEAT.md"
]

# Global 配置檔
GLOBAL_FILES = ["global-policy.md", "permissions.yaml", "models.yaml"]


class ConfigFile(BaseModel):
    name: str
    loaded: bool
    size: int
    path: str
    last_modified: Optional[str] = None


class RoleStatus(BaseModel):
    role: str
    global_policy_loaded: bool
    files: List[ConfigFile]
    total_files: int
    loaded_files: int


class ConfigStatusResponse(BaseModel):
    roles: List[RoleStatus]
    global_config_status: List[ConfigFile]
    timestamp: str


def _check_file(path: str) -> tuple[bool, int, Optional[str]]:
    """檢查檔案是否存在且有內容"""
    if os.path.exists(path):
        size = os.path.getsize(path)
        if size > 0:
            mtime = datetime.fromtimestamp(os.path.getmtime(path)).isoformat()
            return True, size, mtime
    return False, 0, None


@router.get("/status", response_model=ConfigStatusResponse)
async def get_config_status():
    """取得所有角色的配置檔讀取狀態"""
    
    # 1. Global 配置檔狀態
    global_config = []
    global_dir = os.path.join(CONFIG_DIR, "global")
    for fname in GLOBAL_FILES:
        fpath = os.path.join(global_dir, fname.replace(".yaml", ".yaml"))
        loaded, size, mtime = _check_file(fpath)
        global_config.append(ConfigFile(
            name=fname,
            loaded=loaded,
            size=size,
            path=fpath,
            last_modified=mtime
        ))
    
    # 2. 各角色配置檔狀態
    roles_status = []
    global_policy_path = os.path.join(global_dir, "global-policy.md")
    gp_loaded, _, _ = _check_file(global_policy_path)
    
    for role in DEFAULT_ROLES:
        role_dir = os.path.join(CONFIG_DIR, role)
        if not os.path.isdir(role_dir):
            # 如果目錄不存在，跳過
            roles_status.append(RoleStatus(
                role=role,
                global_policy_loaded=False,
                files=[],
                total_files=len(ROLE_FILES),
                loaded_files=0
            ))
            continue
        
        files = []
        loaded_count = 0
        
        for fname in ROLE_FILES:
            fpath = os.path.join(role_dir, fname)
            loaded, size, mtime = _check_file(fpath)
            if loaded:
                loaded_count += 1
            files.append(ConfigFile(
                name=fname,
                loaded=loaded,
                size=size,
                path=fpath,
                last_modified=mtime
            ))
        
        roles_status.append(RoleStatus(
            role=role,
            global_policy_loaded=gp_loaded,
            files=files,
            total_files=len(ROLE_FILES),
            loaded_files=loaded_count
        ))
    
    return ConfigStatusResponse(
        roles=roles_status,
        global_config_status=global_config,
        timestamp=datetime.now().isoformat()
    )


@router.get("/status/{role}", response_model=RoleStatus)
async def get_role_config_status(role: str):
    """取得特定角色的配置檔讀取狀態"""
    
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=404, detail=f"Role '{role}' not found")
    
    global_dir = os.path.join(CONFIG_DIR, "global")
    global_policy_path = os.path.join(global_dir, "global-policy.md")
    gp_loaded, _, _ = _check_file(global_policy_path)
    
    role_dir = os.path.join(CONFIG_DIR, role)
    if not os.path.isdir(role_dir):
        raise HTTPException(status_code=404, detail=f"Role config dir '{role}' not found")
    
    files = []
    loaded_count = 0
    
    for fname in ROLE_FILES:
        fpath = os.path.join(role_dir, fname)
        loaded, size, mtime = _check_file(fpath)
        if loaded:
            loaded_count += 1
        files.append(ConfigFile(
            name=fname,
            loaded=loaded,
            size=size,
            path=fpath,
            last_modified=mtime
        ))
    
    return RoleStatus(
        role=role,
        global_policy_loaded=gp_loaded,
        files=files,
        total_files=len(ROLE_FILES),
        loaded_files=loaded_count
    )