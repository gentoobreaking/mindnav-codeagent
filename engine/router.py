from typing import Literal
from pydantic import BaseModel, Field
from langchain_core.prompts import ChatPromptTemplate
from dotenv import load_dotenv
import os

load_dotenv(os.path.expanduser("~/.env"))
load_dotenv()

class RouteDecision(BaseModel):
    """判定用戶問題的路由決策"""
    target_source: Literal["code", "spec", "live_log", "web_search", "general"] = Field(
        description="判定問題應導向的來源。code: 代碼實現；spec: 需求與規格文件；live_log: 運行日誌；web_search: 需要外部資訊；general: 一般對話。"
    )
    justification: str = Field(description="選擇該路由的簡短理由。")

from engine.llm_factory import LLMFactory


def verify_router() -> bool:
    try:
        from engine.config_loader import ConfigLoader
        config = ConfigLoader.load_config("agents.yaml")
        return "agents" in config
    except Exception:
        return False

class RouterAgent:
    def __init__(self):
        # 使用工廠模式取得 LLM
        self.llm = LLMFactory.get_llm(temperature=0)
        self.structured_llm = self.llm.with_structured_output(RouteDecision)
        
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", """你是一個專家級的路由代理，負責判定用戶問題應導向哪個知識來源。
可用來源如下：
- code: 與代碼實現、函式庫使用、具體編程邏輯相關的問題。
- spec: 與系統架構、需求文件、設計規格相關的問題。
- live_log: 與運行錯誤、異常日誌、測試結果、即時狀態監控相關的問題。
- web_search: 需要獲取互聯網上的最新資訊、第三方庫的最新版本、或本地知識庫中沒有的信息。
- general: 一般性的問候、閒聊或不屬於上述類別的問題。

請根據用戶問題的意圖，精確選擇最合適的一個來源。"""),
            ("human", "{query}")
        ])
        
        self.chain = self.prompt | self.structured_llm


    def route(self, query: str) -> RouteDecision:
        return self.chain.invoke({"query": query})

if __name__ == "__main__":
    router = RouterAgent()
    
    test_queries = [
        "如何實作 LocalProjectKnowledgeBase？",
        "系統的架構規格是什麼？",
        "為什麼昨天的測試失敗了？查一下日誌。",
        "最新的 Python 3.12 特性有哪些？",
        "你好啊！"
    ]
    
    for q in test_queries:
        decision = router.route(q)
        print(f"Query: {q}")
        print(f"Decision: {decision.target_source} ({decision.justification})")
        print("-" * 20)
