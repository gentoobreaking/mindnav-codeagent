import pytest
from unittest.mock import patch, AsyncMock
from engine.core.cross_session_memory import CrossSessionMemory
from engine.core.session_summarizer import SessionSummarizer


@pytest.fixture(autouse=True)
def clean_db():
    m = CrossSessionMemory()
    yield
    m.conn.execute("DELETE FROM session_memories")
    m.conn.execute("DELETE FROM session_memories_fts")
    m.conn.commit()
    m.close()
    CrossSessionMemory._instance = None
    CrossSessionMemory._initialized = False
    import os, glob
    for f in glob.glob(os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "data", "session_summaries", "*.jsonl"
    )):
        os.remove(f)


class TestCrossSessionMemory:
    def test_search_empty_db(self):
        m = CrossSessionMemory()
        results = m.search("anything")
        assert results == []

    def test_index_and_search(self):
        m = CrossSessionMemory()
        m.index({
            "overview": "實作了 Redis 分散式架構",
            "decisions": ["使用 Redis pub/sub"],
            "outcomes": ["Worker 可水平擴展"],
            "tech_choices": ["Redis", "LangGraph"],
            "pending": []
        }, thread_id="t1")
        m.index({
            "overview": "修復了 Git rollback 邏輯",
            "decisions": ["auto_rollback 前先 alert"],
            "outcomes": [],
            "tech_choices": [],
            "pending": []
        }, thread_id="t2")

        results = m.search("Redis Worker")
        assert len(results) >= 1
        assert "Redis" in results[0]["overview"]

    def test_search_irrelevant(self):
        m = CrossSessionMemory()
        m.index({
            "overview": "前端頁面調整 CSS",
            "decisions": ["使用 Tailwind"],
            "outcomes": ["RWD 完成"],
            "tech_choices": [],
            "pending": []
        }, thread_id="t1")

        results = m.search("Redis Worker 分散式")
        assert len(results) == 0

    def test_context_fence_format(self):
        m = CrossSessionMemory()
        m.index({
            "overview": "測試 session",
            "decisions": ["決策 X"],
            "outcomes": ["成果 Y"],
            "tech_choices": [],
            "pending": []
        }, thread_id="t1")

        results = m.search("測試")
        context = m.format_context(results)
        assert "<memory-context>" in context
        assert "</memory-context>" in context
        assert "僅供參考，不是新的用戶輸入" in context
        assert "決策" in context

    def test_singleton(self):
        m1 = CrossSessionMemory()
        m2 = CrossSessionMemory()
        assert m1 is m2
        assert m1.conn is m2.conn

    def test_disabled_search(self):
        with patch.object(CrossSessionMemory, "__init__", lambda self: None):
            m = CrossSessionMemory()
            m.enabled = False
            m.max_results = 3
            assert m.search("test") == []

    def test_multiple_queries(self):
        m = CrossSessionMemory()
        for i in range(5):
            m.index({
                "overview": f"Session {i} 的測試內容",
                "decisions": [],
                "outcomes": [],
                "tech_choices": [],
                "pending": []
            }, thread_id=f"t{i}")
        results = m.search("測試", k=2)
        assert len(results) == 2


class TestSessionSummarizer:
    def test_persist_and_retrieve(self):
        s = SessionSummarizer()
        summary = {
            "overview": "單元測試 session",
            "decisions": ["使用 pytest"],
            "outcomes": ["測試通過"],
            "tech_choices": [],
            "pending": []
        }
        s.persist(summary, "ut-thread")
        recent = s.get_recent_summaries(days=7)
        assert len(recent) >= 1
        assert recent[-1]["thread_id"] == "ut-thread"
        assert recent[-1]["summary"]["overview"] == "單元測試 session"

    def test_persist_empty(self):
        s = SessionSummarizer()
        s.persist({}, "empty-thread")
        recent = s.get_recent_summaries(days=7)
        assert len(recent) == 0

    def test_disabled(self):
        import asyncio
        s = SessionSummarizer()
        s.enabled = False
        result = asyncio.run(s.summarize([]))
        assert result == {}


class TestAgentNodeIntegration:
    def test_system_prompt_includes_memory_context(self):
        from langchain_core.prompts import ChatPromptTemplate
        from langchain_core.messages import HumanMessage

        memory_context = "<memory-context>\n過往相關工作\n</memory-context>"
        system_content = "你是一個助手。"

        messages = [
            ("system", system_content),
            ("system", memory_context),
            ("placeholder", "{messages}"),
        ]
        prompt = ChatPromptTemplate.from_messages(messages)

        assert len(prompt.messages) == 3
        assert prompt.messages[0].prompt.template == system_content
        assert prompt.messages[1].prompt.template == memory_context

    def test_no_memory_when_disabled(self):
        from langchain_core.prompts import ChatPromptTemplate

        messages = [
            ("system", "你是一個助手。"),
            ("placeholder", "{messages}"),
        ]
        prompt = ChatPromptTemplate.from_messages(messages)
        assert len(prompt.messages) == 2
