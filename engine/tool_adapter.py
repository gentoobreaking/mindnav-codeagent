from langchain_core.tools import tool
from engine.skills.manager import SkillManager

@tool
def trigger_skill(skill_name: str, params: dict):
    """
    調用複雜自動化技能。
    skill_name: 技能名稱 (如 directory_standardization)
    params: 參數字典
    """
    return SkillManager.execute_skill(skill_name, params)
