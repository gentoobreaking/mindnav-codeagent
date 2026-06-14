from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import uvicorn
import os
from dotenv import load_dotenv

load_dotenv(os.path.expanduser("~/.env"))
load_dotenv()

app = FastAPI(title="MindNav Git Review API")

class ReviewRequest(BaseModel):
    diff: str
    project_name: str = "default"

class ReviewResponse(BaseModel):
    status: str
    reason: str

from engine.llm_factory import LLMFactory

@app.post("/git/review", response_model=ReviewResponse)
async def review_code(request: ReviewRequest):
    # 使用工廠模式取得 LLM
    llm = LLMFactory.get_llm(temperature=0)
    
    system_prompt = (
        "你是一個資深代碼審查專家。請分析用戶提供的 git diff。\n"
        "1. 如果發現邏輯錯誤、安全隱患或嚴重的代碼異味，請以 'REJECT' 開頭，並列出具體原因。\n"
        "2. 如果代碼看起來沒問題，請回覆 'APPROVE'。\n"
        "請保持回覆簡短精煉。"
    )
    
    try:
        response = await llm.ainvoke([
            ("system", system_prompt),
            ("human", f"以下是代碼變更：\n\n{request.diff}")
        ])

        
        content = response.content
        status = "rejected" if "REJECT" in content.upper() else "approved"
        
        return ReviewResponse(status=status, reason=content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
