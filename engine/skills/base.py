from abc import ABC, abstractmethod
from typing import Dict, Any

class BaseSkill(ABC):
    """所有技能的抽象基底類別"""
    
    @abstractmethod
    def execute(self, params: Dict[str, Any]) -> str:
        """執行技能邏輯，回傳執行結果摘要"""
        pass
