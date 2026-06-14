import os
import yaml
import subprocess
from typing import Dict, Any
from engine.skills.base import BaseSkill

class ClawhubAdapterSkill(BaseSkill):
    """將 ClawHub 技能轉接為系統原生技能的適配器"""
    
    def __init__(self, skill_path: str):
        self.skill_path = skill_path
        self.md_path = os.path.join(skill_path, "skill.md")
        self.script_path = os.path.join(skill_path, "script.py")
        self.metadata = self._load_metadata()

    def _load_metadata(self) -> Dict[str, Any]:
        """解析 skill.md 中的 YAML header"""
        with open(self.md_path, 'r', encoding='utf-8') as f:
            content = f.read()
            # 簡單解析 --- ... --- 之間的 YAML
            import re
            match = re.search(r'^---\s*(.*?)\s*---', content, re.DOTALL)
            if match:
                return yaml.safe_load(match.group(1))
        return {}

    def execute(self, params: Dict[str, Any]) -> str:
        """執行 ClawHub 的腳本，並將參數傳入"""
        try:
            # 構建執行參數 (將 dict 轉為 shell args 或適當格式)
            args = [str(v) for v in params.values()]
            result = subprocess.run(
                ["python3", self.script_path] + args,
                capture_output=True,
                text=True,
                check=True
            )
            return result.stdout
        except subprocess.CalledProcessError as e:
            return f"ClawHub 技能執行失敗: {e.stderr}"
