"""
角色檔案管理 API

提供角色配置檔案的讀取、更新、重置功能。
"""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import List, Optional
import os
import shutil
import yaml
import re
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/roles", tags=["roles"])

# 配置目錄路徑
CONFIG_DIR = os.path.expanduser("~/Projects/mindnav-codeagent/config")

# 支援的檔案類型
SUPPORTED_FILES = [
    "SOUL.md",
    "TOOLS.md",
    "USER.md",
    "BOOTSTRAP.md",
    "AGENTS.md",
    "IDENTITY.md",
    "MEMORY.md",
    "HEARTBEAT.md"
]

# 預設角色列表
DEFAULT_ROLES = [
    "po",
    "pm",
    "architect",
    "coder",
    "security",
    "qa",
    "doc",
    "researcher",
    "devops"
]


class FileContent(BaseModel):
    """檔案內容模型"""
    content: str


class FileInfo(BaseModel):
    """檔案資訊模型"""
    name: str
    size: int
    modified: str
    exists: bool


class RoleInfo(BaseModel):
    """角色資訊模型"""
    name: str
    display_name: str
    file_count: int


class FileUpdateResult(BaseModel):
    """檔案更新結果"""
    role: str
    filename: str
    size: int
    message: str
    backup_created: bool


@router.get("")
async def list_roles():
    """
    列出所有角色
    
    Returns:
        角色列表及其檔案數量
    """
    roles = []
    
    for role in DEFAULT_ROLES:
        role_dir = os.path.join(CONFIG_DIR, role)
        if os.path.isdir(role_dir):
            file_count = sum(
                1 for f in os.listdir(role_dir)
                if f.endswith(".md")
            )
            roles.append({
                "name": role,
                "display_name": role.upper(),
                "file_count": file_count,
                "path": role_dir
            })
    
    return {
        "roles": roles,
        "total": len(roles)
    }


@router.get("/{role}/files")
async def list_role_files(role: str):
    """
    列出角色的所有檔案
    
    Args:
        role: 角色名稱
    
    Returns:
        檔案列表
    """
    role = role.lower()
    
    if role not in DEFAULT_ROLES:
        raise HTTPException(
            status_code=404,
            detail=f"Role '{role}' not found. Valid roles: {DEFAULT_ROLES}"
        )
    
    role_dir = os.path.join(CONFIG_DIR, role)
    if not os.path.isdir(role_dir):
        raise HTTPException(
            status_code=404,
            detail=f"Role directory not found: {role_dir}"
        )
    
    files = []
    for filename in os.listdir(role_dir):
        if filename.endswith(".md"):
            filepath = os.path.join(role_dir, filename)
            stat = os.stat(filepath)
            files.append({
                "name": filename,
                "size": stat.st_size,
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                "exists": True,
                "has_backup": os.path.exists(filepath + ".bak")
            })
    
    # 檢查支援但不存在的新檔案
    for filename in SUPPORTED_FILES:
        if filename not in [f["name"] for f in files]:
            files.append({
                "name": filename,
                "size": 0,
                "modified": "",
                "exists": False,
                "has_backup": False
            })
    
    # 按檔案名排序
    files.sort(key=lambda x: x["name"])
    
    return {
        "role": role,
        "role_dir": role_dir,
        "files": files,
        "total": len(files)
    }


@router.get("/{role}/files/{filename}")
async def get_role_file(role: str, filename: str):
    """
    取得角色檔案內容
    
    Args:
        role: 角色名稱
        filename: 檔案名稱
    
    Returns:
        檔案內容
    """
    role = role.lower()
    
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=404, detail=f"Role '{role}' not found")
    
    if not filename.endswith(".md"):
        raise HTTPException(status_code=400, detail="Only .md files allowed")
    
    filepath = os.path.join(CONFIG_DIR, role, filename)
    
    if not os.path.exists(filepath):
        # 檢查是否有預設模板
        default_content = get_default_template(filename, role)
        if default_content:
            return {
                "role": role,
                "filename": filename,
                "content": default_content,
                "path": filepath,
                "exists": False,
                "is_default": True
            }
        raise HTTPException(status_code=404, detail=f"File not found: {filename}")
    
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        logger.error(f"Failed to read file {filepath}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to read file: {str(e)}")
    
    stat = os.stat(filepath)
    
    return {
        "role": role,
        "filename": filename,
        "content": content,
        "path": filepath,
        "size": stat.st_size,
        "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
        "exists": True,
        "has_backup": os.path.exists(filepath + ".bak")
    }


@router.put("/{role}/files/{filename}")
async def update_role_file(role: str, filename: str, data: FileContent):
    """
    更新角色檔案內容
    
    Args:
        role: 角色名稱
        filename: 檔案名稱
        data: 檔案內容
    
    Returns:
        更新結果
    """
    role = role.lower()
    
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=404, detail=f"Role '{role}' not found")
    
    if not filename.endswith(".md"):
        raise HTTPException(status_code=400, detail="Only .md files allowed")
    
    role_dir = os.path.join(CONFIG_DIR, role)
    filepath = os.path.join(role_dir, filename)
    
    # 確保目錄存在
    os.makedirs(role_dir, exist_ok=True)
    
    backup_created = False
    
    # 如果檔案已存在，先備份
    if os.path.exists(filepath):
        backup_path = filepath + ".bak"
        try:
            shutil.copy(filepath, backup_path)
            backup_created = True
            logger.info(f"Backup created: {backup_path}")
        except Exception as e:
            logger.warning(f"Failed to create backup: {e}")
    
    # 寫入新內容
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(data.content)
    except Exception as e:
        logger.error(f"Failed to write file {filepath}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to write file: {str(e)}")
    
    # 清除 PromptAssembler 快取
    try:
        from engine.prompt_assembly import PromptAssembler
        # 清除所有相關快取
        if hasattr(PromptAssembler, '_cache'):
            PromptAssembler._cache.clear()
        logger.info("PromptAssembler cache cleared")
    except ImportError:
        logger.warning("PromptAssembler not found, skip cache clearing")
    except Exception as e:
        logger.warning(f"Failed to clear cache: {e}")
    
    return {
        "role": role,
        "filename": filename,
        "size": len(data.content),
        "message": "File updated successfully",
        "backup_created": backup_created,
        "path": filepath
    }


@router.post("/{role}/files/{filename}/reset")
async def reset_role_file(role: str, filename: str):
    """
    重置角色檔案為備份版本
    
    Args:
        role: 角色名稱
        filename: 檔案名稱
    
    Returns:
        重置結果
    """
    role = role.lower()
    
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=404, detail=f"Role '{role}' not found")
    
    filepath = os.path.join(CONFIG_DIR, role, filename)
    backup_path = filepath + ".bak"
    
    if not os.path.exists(backup_path):
        raise HTTPException(
            status_code=404,
            detail="No backup found. Cannot reset."
        )
    
    try:
        shutil.copy(backup_path, filepath)
        logger.info(f"File reset from backup: {filepath}")
    except Exception as e:
        logger.error(f"Failed to reset file: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to reset file: {str(e)}")
    
    return {
        "role": role,
        "filename": filename,
        "message": "File reset to backup successfully",
        "backup_path": backup_path
    }


@router.delete("/{role}/files/{filename}")
async def delete_role_file(role: str, filename: str):
    """
    刪除角色檔案（會先建立備份）
    
    Args:
        role: 角色名稱
        filename: 檔案名稱
    
    Returns:
        刪除結果
    """
    role = role.lower()
    
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=404, detail=f"Role '{role}' not found")
    
    filepath = os.path.join(CONFIG_DIR, role, filename)
    
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail=f"File not found: {filename}")
    
    # 備份
    backup_path = filepath + f".deleted.{datetime.now().strftime('%Y%m%d%H%M%S')}"
    try:
        shutil.copy(filepath, backup_path)
    except Exception as e:
        logger.warning(f"Failed to create deletion backup: {e}")
    
    # 刪除
    try:
        os.remove(filepath)
        logger.info(f"File deleted: {filepath}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete file: {str(e)}")
    
    return {
        "role": role,
        "filename": filename,
        "message": "File deleted successfully",
        "backup_path": backup_path
    }


@router.get("/{role}/files/{filename}/backup")
async def get_role_file_backup(role: str, filename: str):
    """
    取得備份檔案內容
    
    Args:
        role: 角色名稱
        filename: 檔案名稱
    
    Returns:
        備份檔案內容
    """
    role = role.lower()
    
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=404, detail=f"Role '{role}' not found")
    
    backup_path = os.path.join(CONFIG_DIR, role, filename + ".bak")
    
    if not os.path.exists(backup_path):
        raise HTTPException(status_code=404, detail="No backup found")
    
    try:
        with open(backup_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read backup: {str(e)}")
    
    return {
        "role": role,
        "filename": filename,
        "content": content,
        "backup_path": backup_path
    }


@router.get("/{role}/files/{filename}/diff")
async def get_file_diff(role: str, filename: str):
    """
    比較當前檔案與備份的差異
    
    Args:
        role: 角色名稱
        filename: 檔案名稱
    
    Returns:
        差異報告
    """
    role = role.lower()
    
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=404, detail=f"Role '{role}' not found")
    
    filepath = os.path.join(CONFIG_DIR, role, filename)
    backup_path = filepath + ".bak"
    
    if not os.path.exists(backup_path):
        raise HTTPException(status_code=404, detail="No backup found")
    
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            current_content = f.read()
        with open(backup_path, "r", encoding="utf-8") as f:
            backup_content = f.read()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read files: {str(e)}")
    
    # 簡單的差異計算
    current_lines = current_content.splitlines()
    backup_lines = backup_content.splitlines()
    
    return {
        "role": role,
        "filename": filename,
        "current_lines": len(current_lines),
        "backup_lines": len(backup_lines),
        "current_size": len(current_content),
        "backup_size": len(backup_content),
        "changed": current_content != backup_content
    }


def get_default_template(filename: str, role: str) -> Optional[str]:
    """
    取得預設檔案模板
    
    Args:
        filename: 檔案名稱
        role: 角色名稱
    
    Returns:
        預設內容或 None
    """
    templates = {
        "SOUL.md": f"""# SOUL.md - {role.upper()} 角色性格

## 基本資訊
- **Name:** {role.upper()}
- **Role:** [角色描述]
- **Version:** 1.0

## 經歷
[填寫角色背景與經驗]

## 擅長領域
- [列出擅長的領域]

## 已知限制
- [列出限制與注意事項]

## 風格
[描述互動風格]
""",
        "TOOLS.md": f"""# TOOLS.md - {role.upper()} 可用工具

## 核心工具
- `gh` - GitHub CLI
- `pytest` - 測試執行
- `black` - 代碼格式化

## 使用規範
1. [工具使用規範]
2. [注意事項]
""",
        "USER.md": f"""# USER.md - {role.upper()} 服務對象

## 用戶畫像
- **主要服務對象:** [描述]
- **溝通方式:** [偏好]

## 用戶偏好
- [列出已知偏好]
""",
        "BOOTSTRAP.md": f"""# BOOTSTRAP.md - {role.upper()} 啟動檢查清單

## 啟動流程
1. [ ] 載入配置
2. [ ] 驗證環境
3. [ ] 準備工具

## 注意事項
- [列出啟動時的注意事項]
"""
    }
    
    return templates.get(filename) or ""


# ========================================
# T140 配置驗證與健康檢查
# ========================================

class ValidationError(BaseModel):
    """驗證錯誤"""
    line: int
    message: str
    severity: str  # error, warning

class ValidationResult(BaseModel):
    """驗證結果"""
    valid: bool
    errors: List[ValidationError] = []
    warnings: List[ValidationError] = []

class HealthCheckResult(BaseModel):
    """健康檢查結果"""
    role: str
    status: str  # healthy, warning, error
    issues: List[ValidationError] = []

class FactoryResetResult(BaseModel):
    """工廠重置結果"""
    content: str
    message: str

def validate_soul_md(content: str) -> List[ValidationError]:
    """驗證 SOUL.md"""
    errors = []
    
    if len(content.strip()) < 30:
        errors.append(ValidationError(
            line=1, 
            message="SOUL.md must be at least 100 characters",
            severity="error"
        ))
    
    if not re.search(r'#\s*(Who Am I|SOUL)', content, re.IGNORECASE):
        errors.append(ValidationError(
            line=1,
            message="Must contain a title like \'# Who Am I\' or \'# SOUL\'",
            severity="error"
        ))
    
    return errors

def validate_tools_md(content: str) -> List[ValidationError]:
    """驗證 TOOLS.md"""
    errors = []
    
    if len(content.strip()) < 10:
        errors.append(ValidationError(
            line=1,
            message="TOOLS.md cannot be empty (min 10 bytes)",
            severity="error"
        ))
    
    lines = content.split('\n')
    for i, line in enumerate(lines, 1):
        if line.strip().startswith('- ') or line.strip().startswith('* '):
            match = re.match(r'^[-*]\s*\[([^\]]+)\]', line.strip())
            if match:
                tool_name = match.group(1)
                if not re.match(r'^[a-z][a-z0-9-]*$', tool_name):
                    errors.append(ValidationError(
                        line=i,
                        message=f"Tool name \'{tool_name}\' should be lowercase with hyphens",
                        severity="warning"
                    ))
    
    return errors

def validate_generic_md(filename: str, content: str) -> List[ValidationError]:
    """通用 Markdown 驗證"""
    errors = []
    
    if len(content.strip()) < 10:
        errors.append(ValidationError(
            line=1,
            message=f"{filename} is too small (min 10 bytes)",
            severity="error"
        ))
    
    try:
        content.encode('utf-8')
    except UnicodeEncodeError:
        errors.append(ValidationError(
            line=1,
            message="Invalid encoding - must be UTF-8",
            severity="error"
        ))
    
    if re.search(r'[\x00-\x08\x0b-\x0e-]', content):
        errors.append(ValidationError(
            line=1,
            message="Contains invisible control characters",
            severity="warning"
        ))
    
    return errors

def validate_content(filename: str, content: str) -> ValidationResult:
    """綜合驗證"""
    errors = []
    warnings = []
    
    generic_errors = validate_generic_md(filename, content)
    errors.extend(generic_errors)
    
    if filename == "SOUL.md":
        errors.extend(validate_soul_md(content))
    elif filename == "TOOLS.md":
        warnings.extend(validate_tools_md(content))
    
    valid = all(e.severity != "error" for e in errors)
    
    return ValidationResult(
        valid=valid,
        errors=[e for e in errors if e.severity == "error"],
        warnings=warnings + [e for e in errors if e.severity == "warning"]
    )

@router.post("/{role}/files/{filename}/validate", response_model=ValidationResult)
async def validate_role_file(role: str, filename: str, body: FileContent):
    """驗證角色檔案內容"""
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=400, detail=f"Unknown role: {role}")
    if filename not in SUPPORTED_FILES:
        raise HTTPException(status_code=400, detail=f"Unknown file: {filename}")
    
    result = validate_content(filename, body.content)
    return result

@router.post("/{role}/files/{filename}/factory-reset", response_model=FactoryResetResult)
async def factory_reset(role: str, filename: str):
    """恢復到出廠預設"""
    if role not in DEFAULT_ROLES:
        raise HTTPException(status_code=400, detail=f"Unknown role: {role}")
    if filename not in SUPPORTED_FILES:
        raise HTTPException(status_code=400, detail=f"Unknown file: {filename}")
    
    default_content = get_default_template(filename, role)
    
    return FactoryResetResult(
        content=default_content,
        message=f"{filename} reset to factory default for {role}"
    )

@router.get("/health-check", response_model=List[HealthCheckResult])
async def health_check():
    """配置健康檢查"""
    results = []
    
    for role in DEFAULT_ROLES:
        role_issues = []
        role_status = "healthy"
        
        for filename in SUPPORTED_FILES:
            filepath = os.path.join(CONFIG_DIR, role, filename)
            try:
                if os.path.exists(filepath):
                    with open(filepath, 'r') as f:
                        content = f.read()
                    
                    result = validate_content(filename, content)
                    if not result.valid:
                        role_issues.extend([
                            ValidationError(
                                line=0,
                                message=f"{filename}: {e.message}",
                                severity=e.severity
                            )
                            for e in result.errors
                        ])
                else:
                    role_issues.append(ValidationError(
                        line=0,
                        message=f"{filename} not found",
                        severity="warning"
                    ))
            except Exception as e:
                role_issues.append(ValidationError(
                    line=0,
                    message=f"Error checking {filename}: {str(e)}",
                    severity="error"
                ))
        
        if any(i.severity == "error" for i in role_issues):
            role_status = "error"
        elif role_issues:
            role_status = "warning"
        
        results.append(HealthCheckResult(
            role=role,
            status=role_status,
            issues=role_issues
        ))
    
    return results
