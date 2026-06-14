import pytest
import os
import yaml
import json
from engine.skills.skill_tracker import SkillTracker, UserFeedback, AUTO_SKILL_DIR, FEEDBACK_DIR

def test_record_feedback_weighted(tmp_path):
    # Setup temp dirs
    test_auto_dir = tmp_path / "auto"
    test_auto_dir.mkdir()
    test_feedback_dir = tmp_path / "feedback"
    test_feedback_dir.mkdir()
    
    # Create skill
    skill_path = test_auto_dir / "test_skill.md"
    skill_path.write_text("""---
name: test_skill
usage_count: 1
success_rate: 1.0
version: 1.0.0
---
body""")

    import engine.skills.skill_tracker
    old_auto = engine.skills.skill_tracker.AUTO_SKILL_DIR
    old_feedback = engine.skills.skill_tracker.FEEDBACK_DIR
    engine.skills.skill_tracker.AUTO_SKILL_DIR = str(test_auto_dir)
    engine.skills.skill_tracker.FEEDBACK_DIR = str(test_feedback_dir)
    
    try:
        # 1. Test Reject (Weighted 2.0)
        # Current: UC=1, SR=1.0
        # New: (1*1.0 + 0*2.0) / (1 + 2.0) = 1/3 = 0.333
        feedback = UserFeedback(thread_id="t1", action="reject", related_skills=["test_skill"], comment="Not good")
        SkillTracker.record_feedback(feedback)
        
        with open(skill_path, "r") as f:
            content = f.read()
        
        # Parse YAML
        import re
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", content, re.DOTALL)
        fp = yaml.safe_load(m.group(1))
        
        assert fp["usage_count"] == 3.0 # 1 + 2.0
        assert fp["success_rate"] == 0.333
        assert "Not good" in str(fp.get("feedback_log"))
        
        # 2. Check persistence
        today = __import__('datetime').datetime.now().strftime("%Y-%m-%d")
        feedback_file = test_feedback_dir / f"{today}.jsonl"
        assert feedback_file.exists()
        
    finally:
        engine.skills.skill_tracker.AUTO_SKILL_DIR = old_auto
        engine.skills.skill_tracker.FEEDBACK_DIR = old_feedback

def test_record_feedback_approve(tmp_path):
    test_auto_dir = tmp_path / "auto"
    test_auto_dir.mkdir()
    
    skill_path = test_auto_dir / "app_skill.md"
    skill_path.write_text("""---
name: app_skill
usage_count: 1
success_rate: 0.0
version: 1.0.0
---
body""")

    import engine.skills.skill_tracker
    old_auto = engine.skills.skill_tracker.AUTO_SKILL_DIR
    engine.skills.skill_tracker.AUTO_SKILL_DIR = str(test_auto_dir)
    
    try:
        # 1. Test Approve
        # Current: UC=1, SR=0.0
        # New: (1*0.0 + 1.0) / (1 + 1) = 0.5
        feedback = UserFeedback(thread_id="t2", action="approve", related_skills=["app_skill"])
        SkillTracker.record_feedback(feedback)
        
        with open(skill_path, "r") as f:
            content = f.read()
        
        import re
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", content, re.DOTALL)
        fp = yaml.safe_load(m.group(1))
        
        assert fp["usage_count"] == 2
        assert fp["success_rate"] == 0.5
        
    finally:
        engine.skills.skill_tracker.AUTO_SKILL_DIR = old_auto

@pytest.mark.asyncio
async def test_bot_callback_handling():
    from interface.tg_bot import TelegramInterface
    from unittest.mock import MagicMock, AsyncMock, patch
    
    # Mock Bot and context
    bot = TelegramInterface()
    bot.graph = MagicMock()
    
    update = MagicMock()
    update.callback_query.data = "reject"
    update.effective_chat.id = 123
    update.callback_query.message.text = "Original message"
    # Awaited methods must be AsyncMock
    update.callback_query.answer = AsyncMock()
    update.callback_query.edit_message_text = AsyncMock()
    update.message.reply_text = AsyncMock()
    
    context = MagicMock()
    context.chat_data = {}
    
    # Mock graph state
    mock_state = MagicMock()
    mock_state.values = {"skills_used": ["skill_a"]}
    bot.graph.get_state.return_value = mock_state
    
    with patch("engine.skills.skill_tracker.SkillTracker.record_feedback") as mock_record:
        await bot.handle_callback(update, context)
        
        # Should record initial rejection
        mock_record.assert_called_once()
        assert context.chat_data["awaiting_feedback_comment"]["skills_used"] == ["skill_a"]
        
        # Now mock a message for comment
        msg_update = MagicMock()
        msg_update.message.text = "This is a comment"
        msg_update.effective_chat.id = 123
        msg_update.message.reply_to_message = None
        msg_update.message.reply_text = AsyncMock()
        
        await bot.handle_message(msg_update, context)
        
        # Should record feedback with comment
        assert mock_record.call_count == 2
        last_call_args = mock_record.call_args[0][0]
        assert last_call_args.comment == "This is a comment"
        assert "awaiting_feedback_comment" not in context.chat_data
