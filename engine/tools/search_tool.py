import asyncio
import glob as pyglob
import os
import re
from typing import Optional
from langchain_core.tools import tool
import pathspec


GITIGNORE_CACHE: dict = {}

def _load_gitignore(root: str) -> pathspec.PathSpec:
    if root in GITIGNORE_CACHE:
        return GITIGNORE_CACHE[root]
    gitignore_path = os.path.join(root, ".gitignore")
    if os.path.exists(gitignore_path):
        with open(gitignore_path) as f:
            spec = pathspec.PathSpec.from_lines("gitwildmatch", f.readlines())
    else:
        spec = pathspec.PathSpec([])
    GITIGNORE_CACHE[root] = spec
    return spec


def _is_ignored(path: str, spec: pathspec.PathSpec, root: str) -> bool:
    rel = os.path.relpath(path, root)
    if rel.startswith(".."):
        return False
    return spec.match_file(rel) if spec else False


MAX_GREP_LINES = 200
MAX_GLOB_FILES = 100


@tool
async def grep_file(pattern: str, include: Optional[str] = None, path: Optional[str] = None) -> str:
    """以正規表示式搜尋檔案內容。
    pattern: regex pattern
    include: 檔案模式過濾（如 "*.py"、"*.{ts,tsx}"）
    path: 搜尋目錄（預設為專案根目錄）
    """
    root = path or os.getcwd()
    spec = _load_gitignore(root)
    include_re = None
    if include:
        include_re = re.compile(
            include.replace(".", "\\.").replace("*", ".*").replace("?", ".").replace("{", "(").replace("}", ")").replace(",", "|")
        )

    def _walk():
        results = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and not _is_ignored(os.path.join(dirpath, d), spec, root)]
            for filename in filenames:
                fpath = os.path.join(dirpath, filename)
                if _is_ignored(fpath, spec, root):
                    continue
                if include_re and not include_re.search(filename):
                    continue
                try:
                    with open(fpath, "r", errors="ignore") as f:
                        for lineno, line in enumerate(f, 1):
                            if re.search(pattern, line):
                                rel = os.path.relpath(fpath, root)
                                results.append(f"{rel}:{lineno}: {line.rstrip()[:200]}")
                                if len(results) >= MAX_GREP_LINES:
                                    return results
                except (OSError, UnicodeDecodeError):
                    continue
        return results

    results = await asyncio.to_thread(_walk)
    if not results:
        return "無符合結果。"
    return "\n".join(results)


@tool
async def glob_file(pattern: str, path: Optional[str] = None) -> str:
    """以 glob 模式匹配搜尋檔案路徑。
    pattern: 如 "**/*.py"、"src/**/*.ts"、"*.{json,yaml}"
    path: 搜尋目錄（預設為專案根目錄）
    回傳按修改時間排序的結果。
    """
    root = path or os.getcwd()
    spec = _load_gitignore(root)
    search_path = os.path.join(root, pattern)

    def _glob():
        matches = pyglob.glob(search_path, recursive=True)
        matches = [m for m in matches if os.path.isfile(m) and not _is_ignored(m, spec, root)]
        matches.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        return matches[:MAX_GLOB_FILES]

    matches = await asyncio.to_thread(_glob)
    if not matches:
        return "無符合檔案。"
    lines = []
    for m in matches:
        rel = os.path.relpath(m, root)
        lines.append(rel)
    return "\n".join(lines)
