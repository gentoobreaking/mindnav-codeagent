#!/usr/bin/env python3
from __future__ import annotations
"""
ideas2tasks executor.py
獨立工具：掃描 Ideas/ 建立 Tasks、GitHub Issue 同步、Status 格式統一

v3.0.0：預設模式直接掃描 Ideas/，不再依賴 lifecycle_status.json。

用法：
  python3 executor.py                        # 掃描 Ideas/，建立缺漏的 Tasks
  python3 executor.py --github               # 建 Tasks 後同步到 GitHub Issues + Board
  python3 executor.py --dry-run              # 預覽模式
  python3 executor.py --sync-github          # 直接掃 T*.md，建缺漏的 GitHub Issue
  python3 executor.py --normalize            # 統一 Tasks/ 的 Status 格式
"""

import argparse
import json
import re
import subprocess
import sys
import os
from datetime import datetime
from pathlib import Path

# 共用模組
sys.path.insert(0, str(Path(__file__).parent))
from state_sync import (
    TASKS_DIR, IDEAS_DIR,
    get_tasks_dir_status, read_task_status, write_task_status,
    should_skip_task, merge_classify_with_tasks_status,
)
from scan import scan_ideas
from classify import classify_idea

# 模板路徑
TEMPLATE_PATH = Path(__file__).parent.parent / "templates" / "task-template.md"

# GitHub 設定
GH_OWNER = "openclawchen8-lgtm"
GH_REPO  = "openclaw-tasks"
GH_PROJECT_ID = "PVT_kwHOD-tSg84BUX2a"
GH_PROJECT_NUMBER = 1

# Assignee → AgentId 映射
ASSIGNEE_MAP = {
    "寶寶": "main",
    "豪": "main",
    "豪（用戶）": "main",
    "碼農1號": "agent-coder1",
    "碼農 1 號": "agent-coder1",
    "碼農2號": "agent-coder2",
    "碼農 2 號": "agent-coder2",
    "安安": "agent-ann",
    "樂樂": "agent-lele",
    "研研": "agent-researcher",
}


# ===== Task 建立（使用 template）=====

def load_template() -> str:
    """讀取 task-template.md，不存在則報錯。"""
    if not TEMPLATE_PATH.exists():
        print(f"❌ template 不存在: {TEMPLATE_PATH}", file=sys.stderr)
        sys.exit(1)
    return TEMPLATE_PATH.read_text(encoding="utf-8")


def create_task_file(task_dir: Path, task_num: int, task: dict) -> Path:
    """建立 task 檔案，優先使用 template。"""
    task_file = task_dir / f"T{task_num:03d}.md"
    now_str = datetime.now().strftime("%Y-%m-%d")

    tmpl = load_template()
    content = tmpl.format(
        title=task["title"][:50],
        status="pending",
        assignee=task["assignee"],
        created=now_str,
        updated=now_str,
        github="",
        num=f"{task_num:03d}",
        description=task.get("description", task["title"]),
    )
    task_file.write_text(content, encoding="utf-8")
    return task_file


def update_project_readme(project_dir: Path, project_name: str, tasks: list):
    """更新專案 README（使用 migrate_readme.py 會更好，此處為簡化版）。"""
    readme_file = project_dir / "README.md"

    tasks_status = get_tasks_dir_status(project_name)
    table_lines = ["| Task | 標題 | 負責人 | 優先級 | 狀態 |", "|------|------|--------|--------|------|"]

    for t in tasks:
        t_num = f"T{t['num']:03d}"
        status = tasks_status.get(t_num, t.get("status", "pending"))
        status_icon = "✅" if status == "done" else ("🔄" if status == "in-progress" else "⏳")
        table_lines.append(
            f"| {t_num} | {t['title'][:28]} | {t['assignee']} | {t['priority']} | {status_icon} |"
        )

    total = len(tasks)
    done = sum(1 for t in tasks if tasks_status.get(f"T{t['num']:03d}", "") == "done")

    content = f"""# {project_name} 專案

## 概述
由 ideas2tasks 自動建立的任務。

## Tasks 清單

{chr(10).join(table_lines)}

## 進度
- **完成**: {done}/{total}
- **進行中**: 0
- **待處理**: {total - done}

---

_建立日期: {datetime.now().strftime('%Y-%m-%d')}_
"""
    readme_file.write_text(content, encoding="utf-8")


def create_tasks_from_ideas(dry_run: bool = False) -> list:
    """
    直接掃描 Ideas/，分類後建立缺漏的 Tasks。
    不依賴 lifecycle_status.json。

    流程：scan_ideas() → classify_idea() → merge → 去重 → 建 T*.md
    """
    ideas = scan_ideas()
    if not ideas:
        print("  📭 無待處理 ideas")
        return []

    created = []
    for idea in ideas:
        # 分類
        raw_result = classify_idea(idea)
        merged = merge_classify_with_tasks_status(raw_result)

        # 無待處理 tasks → 跳過
        if merged.get("pending_count", 0) == 0:
            print(f"  ⏭️  {merged['project_name']}/ — 無待處理 tasks")
            continue

        project_name = merged["project_name"]
        project_dir = TASKS_DIR / project_name

        if not dry_run:
            project_dir.mkdir(exist_ok=True)
            (project_dir / "tasks").mkdir(exist_ok=True)

        tasks_info = []
        task_num = get_next_task_num(project_dir)
        extra_norm_set = set()

        for task in merged.get("tasks", []):
            task_desc = task.get("description", task.get("body", ""))
            skip, reason = should_skip_task(task["title"], project_dir, extra_norm_set, new_desc=task_desc)
            if skip:
                print(f"  🔄 {project_name}: 跳過「{task['title'][:40]}」— {reason}")
                continue

            task_info = {
                "num": task_num,
                "title": task["title"],
                "assignee": task["assignee"],
                "priority": task.get("priority", "Medium"),
                "category": task.get("category", "general"),
                "description": task.get("description", ""),
                "status": "pending",
            }

            if not dry_run:
                create_task_file(project_dir / "tasks", task_num, task_info)
                norm = task["title"].strip()
                norm = re.sub(r'^T\d+\s*[-–—:]\s*', '', norm)
                norm = re.sub(r'\d{4}[-/]\d{2}[-/]\d{2}', '', norm)
                norm = re.sub(r'https?://\S+', '', norm)
                norm = re.sub(r'[^\w\u4e00-\u9fff]', '', norm)
                norm = re.sub(r'\s+', '', norm).lower()
                extra_norm_set.add(norm)

            tasks_info.append(task_info)
            created.append({
                "project": project_name,
                "task_num": task_num,
                "title": task["title"],
                "assignee": task["assignee"],
                "agent_id": ASSIGNEE_MAP.get(task["assignee"], "main"),
            })
            task_num += 1

        if not dry_run and tasks_info:
            update_project_readme(project_dir, project_name, tasks_info)
            print(f"  📁 {project_name}/ — 建立 {len(tasks_info)} 個 tasks")
        elif dry_run and tasks_info:
            print(f"  📁 {project_name}/ — 將建立 {len(tasks_info)} 個 tasks")

    return created


def get_next_task_num(project_dir: Path) -> int:
    """取得專案下一個 task 編號"""
    tasks_dir = project_dir / "tasks"
    if not tasks_dir.exists():
        return 1
    existing = list(tasks_dir.glob("T*.md"))
    nums = [int(f.stem[1:]) for f in existing if f.stem[1:].isdigit()]
    return max(nums) + 1 if nums else 1


def build_telegram_report(created: list) -> str:
    """建立 Telegram 友善格式的報告"""
    if not created:
        return "✅ 無待處理 tasks"

    lines = ["✅ Tasks 已建立", ""]

    by_project = {}
    for c in created:
        by_project.setdefault(c["project"], []).append(c)

    for proj, tasks in by_project.items():
        lines.append(f"📁 {proj}/")
        for i, t in enumerate(tasks):
            prefix = "└─" if i == len(tasks) - 1 else "├─"
            lines.append(f"  {prefix} T{t['task_num']:03d} → {t['assignee']} (pending)")
        lines.append("")

    lines.append(f"📊 統計：建立 {len(created)} 個 tasks")
    return "\n".join(lines)


# ─────────────────────────────────────────
# GitHub 相關
# ─────────────────────────────────────────

def gh_run(cmd: str, timeout: int = 15) -> subprocess.CompletedProcess:
    """執行 gh CLI"""
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)


def gh_gql(query: str) -> dict:
    """執行 GitHub GraphQL query"""
    cmd = "gh api graphql --method POST --field 'query=" + query + "'"
    r = gh_run(cmd)
    if not r.stdout.strip():
        return {}
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {}


def _humanize_issue_title(raw_title: str, max_len: int = 72) -> str:
    """將原始 task 標題轉為人類可讀的 GitHub Issue 標題。"""
    t = raw_title.strip()
    t = re.sub(r'https?://\S+', '', t)
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'^(請|幫我|請幫我|我要|需要|想要)\s*', '', t)
    if not t.strip():
        t = raw_title.strip()
    if len(t) > max_len:
        cut = max_len
        for sep in ['。', '？', '！', '；', '、', '，', '：', ' ']:
            pos = t.rfind(sep, 0, max_len)
            if pos > max_len // 2:
                cut = pos + 1
                break
        t = t[:cut].rstrip('，。、；：！？ ')
    if len(t) > max_len:
        t = t[:max_len - 1] + '…'
    return t


# ===== Helpers =====

def read_frontmatter_field(content: str, field_name: str) -> str:
    """從 frontmatter 中讀取指定欄位，支援 markdown 標記與不分大小寫。"""
    # 支援：- **Status**: done / Status: done / status: done 等格式
    pattern = rf'^\-?\s*(\*+\s*)?{field_name}(\s*\*+)?\s*:\s*(.+)'
    m = re.search(pattern, content, re.IGNORECASE | re.MULTILINE)
    if m:
        val = m.group(3).strip().strip('"').strip("'")
        # 去除行內註解
        return val.split('#')[0].strip()
    return ""


# ===== Task 建立（使用 template）=====
...
def _update_github_issue_url(task_md_path: Path, issue_url: str):
    """更新 T*.md frontmatter 的 github_issue 欄位"""
    content = task_md_path.read_text(encoding="utf-8")
    
    # 檢查是否已有 github_issue 欄位（無論是否有值）
    # Group 1 捕捉 Key 部分（包含可能的前導 - 或 ** 標記）
    pattern = r'^(\-?\s*(\*+\s*)?github_issue(\s*\*+)?\s*:\s*)(.*)'
    if re.search(pattern, content, re.IGNORECASE | re.MULTILINE):
        # 替換現有欄位，保留 Key 的格式（\1）
        content = re.sub(pattern, rf"\1{issue_url}", content, flags=re.IGNORECASE | re.MULTILINE)
    else:
        # 插入新欄位到 frontmatter 頂部
        lines = content.splitlines()
        insert_pos = 0
        for i, line in enumerate(lines):
            if line.strip() == "---":
                insert_pos = i + 1
                break
        new_lines = lines[:insert_pos] + [f"github_issue: {issue_url}"] + lines[insert_pos:]
        content = "\n".join(new_lines)
    task_md_path.write_text(content, encoding="utf-8")


def sync_single_task_to_github(proj: str, tid: str, task_md_path: Path) -> dict:
    """同步單一 T*.md 到 GitHub Issue。"""
    raw_body = task_md_path.read_text(encoding="utf-8")
    github_blob_url = (
        f"https://github.com/{GH_OWNER}/{GH_REPO}"
        f"/blob/main/{proj}/tasks/{tid}.md"
    )
    full_body = raw_body.strip() + f"\n\n---\n📂 GitHub: {github_blob_url}\n"

    body_file = f"/tmp/gh_body_{os.getpid()}_{tid}.txt"
    with open(body_file, "w") as f:
        f.write(full_body)

    raw_title = read_frontmatter_field(raw_body, "title") or tid
    raw_title = re.sub(r'^T\d{3}\s*—\s*', '', raw_title)
    title = f"[{proj}] {tid} — {_humanize_issue_title(raw_title)}"
    title_esc = title.replace('"', '\\"')

    cmd = (f'gh issue create --repo {GH_OWNER}/{GH_REPO}'
           f' --title "{title_esc}" --body-file {body_file}')
    r = gh_run(cmd)
    os.unlink(body_file)

    if r.returncode != 0:
        print(f"  ❌ {tid} 建立 Issue 失敗: {r.stderr[:80]}")
        return {"tid": tid, "issue_url": None, "added_to_board": False}

    m = re.search(r'/issues/(\d+)', r.stdout)
    issue_num = int(m.group(1)) if m else None
    issue_url = f"https://github.com/{GH_OWNER}/{GH_REPO}/issues/{issue_num}" if issue_num else None

    added_board = False
    if issue_num:
        node_cmd = f'gh api /repos/{GH_OWNER}/{GH_REPO}/issues/{issue_num} --jq .node_id'
        nr = gh_run(node_cmd)
        content_id = nr.stdout.strip().strip('"') if nr.returncode == 0 else None
        if content_id:
            gql = (f"mutation{{addProjectV2ItemById(input:{{projectId:\"{GH_PROJECT_ID}\","
                   f"contentId:\"{content_id}\"}}){{clientMutationId}}}}")
            d = gh_gql(gql)
            added_board = d.get("data", {}).get("addProjectV2ItemById", {}).get("clientMutationId") is None

    _update_github_issue_url(task_md_path, issue_url)

    status_emoji = "✅" if added_board else "⚠️"
    print(f"  {status_emoji} {tid} → Issue #{issue_num} | Board: {'✅' if added_board else '❌'}")
    return {"tid": tid, "issue_url": issue_url, "added_to_board": added_board}


def sync_todos_to_github(dry_run: bool = False) -> list:
    """
    直接掃描 Tasks/ 下所有 T*.md，
    檢查 frontmatter 有無 github_issue:，缺則建立 GitHub Issue。
    """
    results = []
    tasks_dir = TASKS_DIR
    if not tasks_dir.exists():
        print("❌ Tasks 目錄不存在")
        return results

    done_dir = tasks_dir / "_done"
    t_files = []
    for proj_dir in sorted(tasks_dir.iterdir()):
        if not proj_dir.is_dir() or proj_dir == done_dir or proj_dir.name.startswith("_"):
            continue
        tasks_sub = proj_dir / "tasks"
        if not tasks_sub.exists():
            continue
        for tf in sorted(tasks_sub.glob("T*.md")):
            t_files.append((proj_dir.name, tf))

    print(f"\n🌐 GitHub Sync 模式：掃描 {len(t_files)} 個 T*.md...")

    for proj, tf in t_files:
        tid = tf.stem
        content = tf.read_text(encoding="utf-8")

        # 檢查是否已有 GitHub Issue URL
        existing_issue = read_frontmatter_field(content, "github_issue")
        if existing_issue.startswith("http"):
            print(f"  ⏭️  {proj}/{tid} — 已有 Issue URL，跳過")
            continue

        # 檢查任務狀態（使用 state_sync 的強健邏輯）
        status = read_task_status(tf)
        if status in ("done", "skip"):
            print(f"  ⏭️  {proj}/{tid} — status={status}，不建立 Issue")
            continue

        print(f"  → {proj}/{tid} — 建立 Issue...")
        if dry_run:
            print(f"     [DRY RUN] 將建立 Issue")
            results.append({"tid": tid, "issue_url": None, "added_to_board": False})
        else:
            r = sync_single_task_to_github(proj, tid, tf)
            results.append(r)

    return results


def sync_tasks_to_github(created: list) -> list:
    """將新建立的 tasks 同步到 GitHub Issues + Board。"""
    results = []
    for c in created:
        proj = c["project"]
        tnum = c["task_num"]
        tid = f"T{tnum:03d}"
        task_md_path = TASKS_DIR / proj / "tasks" / f"{tid}.md"

        if not task_md_path.exists():
            print(f"  ⚠️ 找不到 {task_md_path}，跳過")
            continue

        # 使用共用函式簡化邏輯
        r = sync_single_task_to_github(proj, tid, task_md_path)
        r["task_num"] = tnum # 相容原本回傳格式
        results.append(r)

    return results


# ===== Main =====

def main():
    parser = argparse.ArgumentParser(description="ideas2tasks executor")
    parser.add_argument("--no-spawn", action="store_true", help="只建立 tasks，不 spawn agents")
    parser.add_argument("--dry-run", action="store_true", help="乾跑模式")
    parser.add_argument("--normalize", action="store_true", help="執行前先統一所有 Tasks/ 的 Status 格式")
    parser.add_argument("--github", action="store_true",
                        help="建 Tasks 後同步到 GitHub Issues + Board")
    parser.add_argument("--sync-github", action="store_true",
                        help="直接掃 T*.md 建立缺漏的 GitHub Issue（不掃 Ideas）")
    args = parser.parse_args()

    # ── 獨立模式：--sync-github（只同步 GitHub，不掃 Ideas）──────────────
    if args.sync_github:
        print("🚀 executor.py — GitHub Sync 模式（直接讀 T*.md）")
        results = sync_todos_to_github(dry_run=args.dry_run)
        ok = sum(1 for r in results if r["issue_url"])
        print(f"\n✅ 完成：{ok}/{len(results)} 個 Issue 已建立/已存在")
        return
    # ────────────────────────────────────────────────────────────────

    # ── 預設模式：掃描 Ideas/ → 建立 Tasks ──────────────────────────
    print("🚀 executor.py 啟動（直接掃描 Ideas/）")

    # 0. 統一歷史 Status 格式（可選）
    if args.normalize:
        from state_sync import normalize_all_task_statuses
        fixed = normalize_all_task_statuses()
        print(f"  🔧 修復 {fixed} 個 Status 格式")

    # 1. 掃描 Ideas/ 並建立 tasks
    created = create_tasks_from_ideas(dry_run=args.dry_run)

    # 2. GitHub 同步（可選）
    if args.github and created:
        print("\n🌐 同步 GitHub Issues...")
        gh_results = sync_tasks_to_github(created)
        gh_ok = sum(1 for r in gh_results if r["issue_url"])
        print(f"  ✅ {gh_ok}/{len(gh_results)} 個 Issue 已建立")

    # 3. 匯報
    if args.dry_run:
        print("\n[DRY RUN] 以下 tasks 將被建立：")
        for c in created:
            print(f"  {c['project']}/T{c['task_num']:03d} → {c['assignee']}")
        return

    report = build_telegram_report(created)
    print("\n" + report)

    # 4. 寫入執行狀態
    exec_status = {
        "timestamp": datetime.now().isoformat(),
        "created_count": len(created),
        "created": created,
    }
    exec_file = Path(__file__).parent / "executor_status.json"
    exec_file.write_text(json.dumps(exec_status, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n✅ 狀態已寫入 executor_status.json")

    # 5. 提示 spawn
    if not args.no_spawn and created:
        print("\n💡 提示：使用以下指令 spawn agents：")
        for c in created:
            agent_id = c["agent_id"]
            print(f"  sessions_spawn(agentId=\"{agent_id}\", task=\"執行 {c['project']}/T{c['task_num']:03d}: {c['title'][:40]}\")")


if __name__ == "__main__":
    main()
