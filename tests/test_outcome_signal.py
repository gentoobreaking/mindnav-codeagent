import pytest
import json
import os
import datetime
from engine.core.outcome_signal import OutcomeSignal, OUTCOME_DIR
from langchain_core.messages import AIMessage, HumanMessage


class TestOutcomeSignal:
    def test_success_from_pm_finished(self):
        state = {
            "messages": [AIMessage(content="任務完成。FINISHED")],
            "iteration_count": 3,
            "sender": "PM",
        }
        s = OutcomeSignal.from_state(state, finished_by="PM")
        assert s.status == "success"
        assert s.iteration_count == 3
        assert s.finished_by == "PM"

    def test_partial_from_iteration_limit(self):
        state = {
            "messages": [AIMessage(content="還在處理")],
            "iteration_count": 8,
            "sender": "Coder",
        }
        s = OutcomeSignal.from_state(state, finished_by="iteration_limit")
        assert s.status == "partial"
        assert s.finished_by == "iteration_limit"

    def test_failure_from_error(self):
        state = {
            "messages": [AIMessage(content="發生錯誤: Connection refused")],
            "iteration_count": 2,
            "sender": "Coder",
        }
        s = OutcomeSignal.from_state(state, finished_by="error")
        assert s.status == "failure"
        assert s.had_errors is True

    def test_had_errors_chinese(self):
        state = {
            "messages": [AIMessage(content="執行失敗，發生異常: timeout")],
            "iteration_count": 1,
            "sender": "Coder",
        }
        s = OutcomeSignal.from_state(state, finished_by="error")
        assert s.had_errors is True

    def test_had_errors_english(self):
        state = {
            "messages": [AIMessage(content="CRITICAL: exception in worker thread")],
            "iteration_count": 1,
            "sender": "Coder",
        }
        s = OutcomeSignal.from_state(state, finished_by="error")
        assert s.had_errors is True

    def test_no_errors(self):
        state = {
            "messages": [AIMessage(content="一切正常，測試通過")],
            "iteration_count": 2,
            "sender": "QA",
        }
        s = OutcomeSignal.from_state(state, finished_by="PM")
        assert s.had_errors is False

    def test_persist_and_read(self):
        import time
        thread_id = f"test-persist-{int(time.time() * 1000000)}"
        s = OutcomeSignal.from_state(
            {"messages": [AIMessage(content="done. FINISHED")], "iteration_count": 1, "sender": "PM"},
            finished_by="PM", summary="測試 persist"
        )
        s.thread_id = thread_id
        s.persist()

        today = datetime.date.today().isoformat()
        path = os.path.join(OUTCOME_DIR, f"{today}.jsonl")
        assert os.path.exists(path)

        with open(path) as f:
            lines = [json.loads(l) for l in f if l.strip()]
            matches = [l for l in lines if l.get("thread_id") == thread_id]
            assert len(matches) == 1
            assert matches[0]["status"] == "success"
            assert matches[0]["iteration_count"] == 1

    def test_to_dict_keys(self):
        state = {
            "messages": [AIMessage(content="FINISHED")],
            "iteration_count": 2,
            "sender": "PM",
        }
        s = OutcomeSignal.from_state(state, finished_by="PM")
        d = s.to_dict()
        expected_keys = {"status", "summary", "iteration_count", "had_errors",
                         "finished_by", "skills_used", "last_sender", "thread_id", "timestamp"}
        assert set(d.keys()) == expected_keys

    def test_default_skills_used_is_empty(self):
        state = {
            "messages": [AIMessage(content="FINISHED")],
            "iteration_count": 1,
            "sender": "PM",
        }
        s = OutcomeSignal.from_state(state, finished_by="PM")
        assert s.skills_used == []

    def test_empty_messages(self):
        state = {"messages": [], "iteration_count": 0, "sender": ""}
        s = OutcomeSignal.from_state(state, finished_by="Supervisor")
        assert s.status == "partial"
        assert s.summary == ""
