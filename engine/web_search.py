import os
import logging
from langchain_community.tools.tavily_search import TavilySearchResults
from langchain_community.tools.ddg_search import DuckDuckGoSearchRun
from langchain_core.tools import tool
from dotenv import load_dotenv

load_dotenv(os.path.expanduser("~/.env"))
load_dotenv()

logger = logging.getLogger(__name__)


def _search_tavily(query: str):
    tavily_api_key = os.getenv("TAVILY_API_KEY")
    if not tavily_api_key or "your_tavily_api_key" in tavily_api_key:
        raise RuntimeError("TAVILY_API_KEY 未設定")
    search = TavilySearchResults(api_key=tavily_api_key)
    result = search.invoke(query)
    return f"[Tavily] {result}"


def _search_duckduckgo(query: str):
    search = DuckDuckGoSearchRun()
    result = search.invoke(query)
    return f"[DuckDuckGo] {result}"


@tool
def search_web_templates(query: str):
    """搜尋外部開源範本與 API 文件。當需要了解最新的庫用法或參考範本時使用。"""
    last_err = None

    # 1. Tavily (需 API Key)
    for attempt in range(1):
        try:
            return _search_tavily(query)
        except Exception as e:
            logger.warning(f"[web_search] Tavily 失敗: {e}")
            last_err = e

    # 2. DuckDuckGo (免費，免 API Key)
    try:
        return _search_duckduckgo(query)
    except Exception as e:
        logger.warning(f"[web_search] DuckDuckGo 也失敗: {e}")
        last_err = e

    # 3. 全部失敗
    return f"SEARCH UNAVAILABLE: 所有搜尋引擎均不可用，無法搜尋 '{query}'。"

if __name__ == "__main__":
    # Test
    print(search_web_templates.invoke("Python FastAPI best practices"))
