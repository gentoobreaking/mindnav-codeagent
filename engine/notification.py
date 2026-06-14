import asyncio
import json
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

_notification_hooks = None


def _discover_hooks():
    global _notification_hooks
    if _notification_hooks is not None:
        return _notification_hooks

    hooks = []
    project_root = Path(__file__).resolve().parent.parent
    skills_dir = project_root / "skills"

    if not skills_dir.is_dir():
        logger.warning(f"Skills directory not found: {skills_dir}")
        _notification_hooks = hooks
        return hooks

    for skill_dir in sorted(skills_dir.iterdir()):
        settings_path = skill_dir / "settings.json"
        if not settings_path.is_file():
            continue
        try:
            with open(settings_path) as f:
                config = json.load(f)
        except Exception as e:
            logger.warning(f"Failed to parse {settings_path}: {e}")
            continue

        notifications = config.get("hooks", {}).get("Notification", [])
        for entry in notifications:
            for hook in entry.get("hooks", []):
                if hook.get("type") != "command":
                    continue
                cmd = hook["command"]
                if not os.path.isabs(cmd):
                    cmd = str(project_root / cmd)
                hooks.append({
                    "command": cmd,
                    "skill": skill_dir.name,
                })

    _notification_hooks = hooks
    if hooks:
        logger.info(f"Discovered {len(hooks)} notification hook(s): {[h['skill'] for h in hooks]}")
    return hooks


async def dispatch(event: str, title: str, message: str, level: str = "info", **kwargs):
    if os.environ.get("NOTIFY_DISABLE") or os.environ.get("PYTEST_CURRENT_TEST"):
        return
    hooks = _discover_hooks()
    if not hooks:
        return

    payload = {
        "event": event,
        "title": title,
        "message": message,
        "level": level,
        **kwargs,
    }
    payload_json = json.dumps(payload, ensure_ascii=False)

    tasks = [_run_hook(h["command"], payload_json, h["skill"]) for h in hooks]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            logger.warning(f"Notification hook [{hooks[i]['skill']}] failed: {result}")


async def _run_hook(command: str, payload_json: str, skill_name: str):
    script = Path(command)
    if not script.is_file():
        logger.warning(f"Notification hook script not found: {command}")
        return False
    if not os.access(command, os.X_OK):
        logger.warning(f"Notification hook script not executable: {command}")
        return False

    try:
        proc = await asyncio.create_subprocess_exec(
            command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate(input=payload_json.encode("utf-8"))
        if proc.returncode != 0:
            stderr_text = stderr.decode("utf-8", errors="replace").strip()
            if stderr_text:
                logger.warning(f"[{skill_name}] hook stderr: {stderr_text}")
            logger.info(f"[{skill_name}] hook exited with code {proc.returncode}")
        return True
    except Exception as e:
        logger.warning(f"[{skill_name}] hook execution error: {e}")
        return False
