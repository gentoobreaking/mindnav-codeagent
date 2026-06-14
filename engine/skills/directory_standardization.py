import os
import shutil
from typing import Dict, Any
from engine.skills.base import BaseSkill

class Directory_standardizationSkill(BaseSkill):
    """將專案目錄重組為標準結構的技能"""
    
    def execute(self, params: Dict[str, Any]) -> str:
        project_path = params.get("project_path", ".")
        
        try:
            # 建立標準目錄結構
            folders = ["src/core", "src/interface", "src/tools"]
            for folder in folders:
                path = os.path.join(project_path, folder)
                os.makedirs(path, exist_ok=True)
            
            return f"✅ 專案目錄 {project_path} 已標準化處理，建立了: {', '.join(folders)}"
        except Exception as e:
            return f"❌ 目錄標準化失敗: {e}"
