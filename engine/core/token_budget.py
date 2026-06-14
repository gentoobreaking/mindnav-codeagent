import logging
from typing import Dict, Optional
from engine.config_loader import ConfigLoader
from engine.helpers import get_message_content


logger = logging.getLogger(__name__)


DEFAULT_ROLE_BUDGETS: Dict[str, int] = {
    "Supervisor": 500,
    "PO": 1000,
    "PM": 1500,
    "Architect": 2000,
    "Coder": 3000,
    "QA": 1500,
    "Security": 1000,
    "Doc": 1000,
    "Researcher": 1000,
    "DevOps": 1000,
    "Verifier": 1000,
    "ReviewGate": 500,
    "planner": 2000,
    "task_executor": 1000,
}

CONSUMPTION_WEIGHT_PER_MSG = 50
CONSUMPTION_WEIGHT_PER_CHAR = 0.3


class TokenBudgetManager:
    def __init__(self, budgets: Optional[Dict[str, int]] = None):
        config = ConfigLoader.load_config()
        token_budgets_config = config.get("memory_policy", {}).get("token_budgets", {})
        self.budgets: Dict[str, int] = {**DEFAULT_ROLE_BUDGETS, **token_budgets_config}
        if budgets:
            self.budgets.update(budgets)
        self.consumption: Dict[str, int] = {}

    def get_budget(self, role: str) -> int:
        return self.budgets.get(role, 1000)

    def get_consumption(self, role: str) -> int:
        return self.consumption.get(role, 0)

    def is_over_budget(self, role: str) -> bool:
        return self.get_consumption(role) > self.get_budget(role)

    def get_usage_ratio(self, role: str) -> float:
        budget = self.get_budget(role)
        used = self.get_consumption(role)
        return used / budget if budget > 0 else 1.0

    def record_usage(self, role: str, tokens: int):
        self.consumption[role] = self.get_consumption(role) + tokens
        budget = self.get_budget(role)
        logger.debug(f"[TokenBudget] {role}: +{tokens} = {self.consumption[role]}/{budget}")

    def estimate_message_tokens(self, messages: list) -> int:
        total = 0
        for msg in messages:
            total += CONSUMPTION_WEIGHT_PER_MSG
            content = get_message_content(msg)
            total += int(len(content) * CONSUMPTION_WEIGHT_PER_CHAR)
        return total

    def should_truncate(self, role: str, message_count: int) -> int:
        if not self.is_over_budget(role):
            return 0
        ratio = self.get_usage_ratio(role)
        if ratio > 3.0:
            return max(1, message_count - 3)
        if ratio > 2.0:
            return max(1, message_count - 5)
        return max(1, message_count - 8)

    def to_state_dict(self) -> Dict[str, int]:
        return dict(self.consumption)


_budget_manager_instance: Optional[TokenBudgetManager] = None


def get_token_budget_manager() -> TokenBudgetManager:
    global _budget_manager_instance
    if _budget_manager_instance is None:
        _budget_manager_instance = TokenBudgetManager()
    return _budget_manager_instance


def reset_token_budget_manager():
    global _budget_manager_instance
    _budget_manager_instance = None
