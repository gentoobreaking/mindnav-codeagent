import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from engine.prompt_assembly import PromptAssembler, load_convention_file
from langchain_core.messages import SystemMessage

def test_load_convention_file(tmp_path):
    # Test loading a file
    test_file = tmp_path / "AGENTS.md"
    content = "Stable rules"
    test_file.write_text(content)
    
    # Clear cache for this test (since it's a global function with lru_cache)
    load_convention_file.cache_clear()
    
    result = load_convention_file(str(test_file))
    assert result == content
    
    # Test non-existent file
    assert load_convention_file(str(tmp_path / "NON_EXISTENT.md")) is None

def test_prompt_assembler_disabled():
    config = {"system_prompt": "Legacy prompt"}
    state = {"messages": []}
    
    with patch("engine.config_loader.ConfigLoader.load_config") as mock_load:
        mock_load.return_value = {"prompt_layering": {"enabled": False}}
        messages = PromptAssembler.assemble("coder", "task", state, config)
        
    assert len(messages) == 1
    assert messages[0].content == "Legacy prompt"

@patch("engine.prompt_assembly.load_convention_file")
@patch("engine.prompt_assembly._get_skill_matcher")
@patch("engine.prompt_assembly._get_cross_session_memory")
@patch("engine.config_loader.ConfigLoader.load_config")
def test_prompt_assembler_enabled(mock_config, mock_memory, mock_matcher, mock_load_file):
    mock_config.return_value = {"prompt_layering": {"enabled": True}}
    
    # Mock Stable Layer
    mock_load_file.side_effect = lambda path: "Stable Layer Content" if "AGENTS.md" in path else None
    
    # Mock Skill Layer
    mock_skill_instance = MagicMock()
    mock_skill_instance.match.return_value = [{"name": "test_skill", "body": "Skill body"}]
    mock_skill_instance.format_context.return_value = "Formatted Skill Content"
    mock_matcher.return_value = mock_skill_instance
    
    # Mock Memory Layer
    mock_memory_instance = MagicMock()
    mock_memory_instance.search.return_value = [{"full_text": "Memory text"}]
    mock_memory_instance.format_context.return_value = "Formatted Memory Content"
    mock_memory.return_value = mock_memory_instance
    
    state = {"messages": [MagicMock(content="User query")], "skills_used": []}
    config = {"system_prompt": "Should be ignored if AGENTS.md exists"}
    
    messages = PromptAssembler.assemble("coder", "task description", state, config)
    
    assert len(messages) == 3
    assert "Stable Layer Content" in messages[0].content
    assert messages[1].content == "Formatted Skill Content"
    assert messages[2].content == "Formatted Memory Content"
    assert "test_skill" in state["skills_used"]

def test_stable_layer_fallback():
    # Test fallback to agents.yaml when no convention files exist
    config = {"system_prompt": "Agents.yaml prompt"}
    state = {"messages": []}
    
    with patch("engine.config_loader.ConfigLoader.load_config") as mock_load:
        mock_load.return_value = {"prompt_layering": {"enabled": True}}
        with patch("engine.prompt_assembly.load_convention_file", return_value=None):
            messages = PromptAssembler.assemble("coder", "task", state, config)
            
    assert len(messages) == 1
    assert messages[0].content == "Agents.yaml prompt"

@pytest.mark.asyncio
async def test_agent_node_integration():
    from engine.nodes.base import agent_node
    from langchain_core.messages import AIMessage, HumanMessage
    
    state = {
        "messages": [HumanMessage(content="Hello")],
        "iteration_count": 0
    }
    config = {
        "system_prompt": "Base prompt"
    }
    
    # Mock LLM and Chain
    mock_llm = MagicMock()
    mock_chain = AsyncMock()
    mock_chain.ainvoke.return_value = AIMessage(content="Response")
    
    with patch("langchain_core.prompts.ChatPromptTemplate.from_messages") as mock_from_messages:
        mock_from_messages.return_value = MagicMock(__or__=lambda self, other: mock_chain)
        
        with patch("engine.prompt_assembly.PromptAssembler.assemble") as mock_assemble:
            mock_assemble.return_value = [SystemMessage(content="Assembled prompt")]
            
            result = await agent_node(state, config, mock_llm, "coder")
            
            assert result["messages"][0].content == "Response"
            assert result["iteration_count"] == 1
            mock_assemble.assert_called_once()
            # Check if task_description was passed (content of last message)
            args, kwargs = mock_assemble.call_args
            assert kwargs["task_description"] == "Hello"
