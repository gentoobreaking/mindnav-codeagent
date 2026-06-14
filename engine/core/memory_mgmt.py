import logging
import tiktoken
from langchain_core.messages import get_buffer_string
from langgraph.checkpoint.memory import MemorySaver
from engine.config_loader import ConfigLoader

logger = logging.getLogger(__name__)


class MemoryManager:
    def __init__(self):
        self.checkpointer = MemorySaver()
        policy = ConfigLoader.load_config().get('memory_policy', {})
        self.max_token_size = policy.get('max_token_size', 3500)

    def get_session_token_count(self, messages: list) -> int:
        encoding = tiktoken.get_encoding("cl100k_base")
        content = get_buffer_string(messages)
        return len(encoding.encode(content))

    def is_session_overloaded(self, messages: list) -> bool:
        return self.get_session_token_count(messages) > self.max_token_size

    def forget_thread(self, thread_id: str) -> bool:
        try:
            self.checkpointer.delete(thread_id)
            logger.info(f"Memory cleared for thread: {thread_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to clear memory: {e}")
            return False

    def clear_by_keyword(self, thread_id: str, keyword: str) -> bool:
        try:
            state = self.checkpointer.get(thread_id)
            if not state or "messages" not in state:
                return False
            messages = [m for m in state["messages"] if keyword not in str(m.content)]
            self.checkpointer.put(thread_id, {"messages": messages})
            return True
        except Exception as e:
            logger.error(f"Failed to clear by keyword: {e}")
            return False

    def clear_before_date(self, thread_id: str, timestamp: float) -> bool:
        try:
            state = self.checkpointer.get(thread_id)
            if not state or "messages" not in state:
                return False
            messages = [m for m in state["messages"] if getattr(m, 'timestamp', 0) >= timestamp]
            self.checkpointer.put(thread_id, {"messages": messages})
            return True
        except Exception as e:
            logger.error(f"Failed to clear by date: {e}")
            return False

    def get_memory_usage(self, thread_id: str) -> str:
        try:
            state = self.checkpointer.get(thread_id)
            if not state:
                return "目前沒有對話紀錄。"
            messages = state.get("messages", [])
            count = self.get_session_token_count(messages)
            return f"當前 Token 數量: {count} / {self.max_token_size}"
        except Exception as e:
            return f"無法讀取記憶體狀態: {e}"
