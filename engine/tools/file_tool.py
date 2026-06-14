import asyncio
import os
import re
from typing import Optional
from langchain_core.tools import tool

BLOCKED_DIRS = {".git", ".env", ".env.local", ".env.production", ".opencode", "node_modules", "__pycache__", ".venv"}
SENSITIVE_FILES = {".env", ".env.local", ".env.production", "credentials.json", "config.yml", "config.yaml"}
MAX_FILE_SIZE = 10 * 1024 * 1024


def _safe_path(path: str) -> str:
    """Resolve and validate path, prevent path traversal and blocked dirs."""
    resolved = os.path.abspath(os.path.normpath(os.path.join(os.getcwd(), path)))
    cwd = os.path.abspath(os.getcwd())
    if not resolved.startswith(cwd):
        raise PermissionError(f"路徑穿越被封鎖: {path}")
    rel = os.path.relpath(resolved, cwd)
    parts = rel.split(os.sep)
    for part in parts:
        if part in BLOCKED_DIRS:
            raise PermissionError(f"禁止操作目錄: {part}")
    return resolved


def _is_sensitive(path: str) -> bool:
    return os.path.basename(path) in SENSITIVE_FILES


@tool
async def read_file(path: str, offset: Optional[int] = None, limit: Optional[int] = None) -> str:
    """讀取檔案內容。支援 offset（行號，從1開始）和 limit（最大行數）分頁。"""
    fpath = _safe_path(path)
    if not os.path.exists(fpath):
        return f"錯誤: 檔案不存在 {path}"
    size = os.path.getsize(fpath)
    if size > MAX_FILE_SIZE:
        return f"錯誤: 檔案過大 ({size} bytes > {MAX_FILE_SIZE})"

    def _read():
        try:
            with open(fpath, "r") as f:
                return f.readlines()
        except UnicodeDecodeError:
            return None

    lines = await asyncio.to_thread(_read)
    if lines is None:
        return f"錯誤: 無法讀取非文字檔案 {path}"

    start = (offset - 1) if offset else 0
    end = start + limit if limit else len(lines)
    selected = lines[start:end]
    result = "".join(selected)
    meta = f"({len(lines)} 行總計"
    if offset or limit:
        meta += f", 顯示 {start+1}-{min(end, len(lines))}"
    meta += ")"
    return f"{result}\n{meta}"


@tool
async def write_file(path: str, content: str) -> str:
    """建立新檔案或覆蓋現有檔案。不可寫入 .git/、.env 及致敏檔案。"""
    fpath = _safe_path(path)
    if _is_sensitive(fpath):
        return f"錯誤: 禁止寫入致敏檔案 {path}"

    def _write():
        os.makedirs(os.path.dirname(fpath), exist_ok=True)
        with open(fpath, "w") as f:
            f.write(content)

    await asyncio.to_thread(_write)
    return f"已寫入 {path} ({len(content)} 字元)"


@tool
async def edit_file(path: str, old_string: str, new_string: str, replace_all: bool = False) -> str:
    """透過精確字串替換修改現有檔案。
    old_string: 要替換的原文（必須完全匹配）
    new_string: 替換成的新文字
    replace_all: 若 true 則替換所有匹配，否則只替換第一個
    """
    fpath = _safe_path(path)
    if not os.path.exists(fpath):
        return f"錯誤: 檔案不存在 {path}"
    if _is_sensitive(fpath):
        return f"錯誤: 禁止編輯致敏檔案 {path}"

    def _edit():
        with open(fpath, "r") as f:
            return f.read()

    content = await asyncio.to_thread(_edit)

    if old_string not in content:
        return f"錯誤: 找不到匹配文字在 {path} 中"

    if replace_all:
        new_content = content.replace(old_string, new_string)
        count = content.count(old_string)
    else:
        new_content = content.replace(old_string, new_string, 1)
        count = 1

    def _write():
        with open(fpath, "w") as f:
            f.write(new_content)

    await asyncio.to_thread(_write)
    return f"已編輯 {path}（{count} 處替換）"


@tool
async def apply_patch(path: str, patch_content: str) -> str:
    """對檔案套用 diff/patch。patch_content 為標準 unified diff 格式。"""
    fpath = _safe_path(path)
    if not os.path.exists(fpath):
        return f"錯誤: 檔案不存在 {path}"
    if _is_sensitive(fpath):
        return f"錯誤: 禁止修改致敏檔案 {path}"

    def _read():
        with open(fpath, "r") as f:
            return f.read()

    original = await asyncio.to_thread(_read)

    lines = original.splitlines(keepends=True)
    patch_lines = patch_content.splitlines(keepends=True)

    hunks = []
    current_hunk = []
    in_hunk = False
    for pl in patch_lines:
        if pl.startswith("@@"):
            if current_hunk:
                hunks.append(current_hunk)
            current_hunk = [pl]
            in_hunk = True
        elif in_hunk:
            if pl.startswith(" ") or pl.startswith("+") or pl.startswith("-"):
                current_hunk.append(pl)
            else:
                if current_hunk:
                    hunks.append(current_hunk)
                current_hunk = []
                in_hunk = False
    if current_hunk:
        hunks.append(current_hunk)

    if not hunks:
        return "錯誤: 無效的 patch 格式（找不到 @@ hunk）"

    result = lines[:]
    offset = 0
    total_added = 0
    total_removed = 0

    for hunk in hunks:
        header = hunk[0]
        m = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", header)
        if not m:
            continue
        old_start = int(m.group(1))
        old_count = int(m.group(2)) if m.group(2) else 1
        new_start = int(m.group(3))

        idx = old_start - 1 + offset
        removed = 0
        added = []
        for line in hunk[1:]:
            if line.startswith("-"):
                removed += 1
            elif line.startswith("+"):
                added.append(line[1:])

        actual_removed = 0
        for i in range(min(removed, len(result) - idx)):
            if idx < len(result):
                result.pop(idx)
                actual_removed += 1

        for i, ad in enumerate(added):
            result.insert(idx + i, ad)

        net_change = len(added) - actual_removed
        offset += net_change
        total_added += len(added)
        total_removed += actual_removed

    def _write():
        with open(fpath, "w") as f:
            f.writelines(result)

    await asyncio.to_thread(_write)
    return f"已套用 patch 到 {path}（+{total_added} -{total_removed} 行）"
