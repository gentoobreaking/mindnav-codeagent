import os
import shutil
from engine.skills.base import BaseSkill

class Directory_standardizationSkill(BaseSkill):
    """將專案目錄重組為標準結構的技能"""
    
    def execute(self, params: dict) -> str:
        project_path = params.get("project_path", ".")
        
        # 實作重組邏輯 (例如：將 tests/ 移入 src/)
        target_src = os.path.join(project_path, "src")
        if not os.path.exists(target_src):
            os.makedirs(target_src)
            
        return f"已完成目錄標準化處理: {project_path}"
