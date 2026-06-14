import os
import subprocess
from typing import Dict, Any
from engine.skills.base import BaseSkill

class Ideas2tasksSkill(BaseSkill):
    """適配器：執行舊版 Ideas2tasks 專案邏輯"""
    
    def __init__(self):
        # 設定指向該專案的根目錄
        self.project_root = os.path.join(os.getcwd(), "clawhub", "ideas2tasks")

    def execute(self, params: Dict[str, Any]) -> str:
        # 將 Agent 參數轉譯為舊版腳本指令
        # 預設執行 lifecycle.py，若指定 scan 則執行 scan.py
        action = params.get("action", "sync")
        script = "scan.py" if action == "scan" else "lifecycle.py"
        script_path = os.path.join(self.project_root, "scripts", script)
        
        cmd = ["python3", script_path]
        
        try:
            # 在目前的架構下使用 subprocess 執行
            result = subprocess.run(
                cmd, 
                capture_output=True, 
                text=True, 
                check=True,
                cwd=self.project_root # 設定工作目錄為舊專案路徑
            )
            return f"✅ 技能執行成功:\n{result.stdout}"
        except Exception as e:
            return f"❌ 技能執行失敗: {str(e)}"
