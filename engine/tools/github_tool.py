import os
import httpx
from langchain_core.tools import tool
from dotenv import load_dotenv

load_dotenv(os.path.expanduser("~/.env"))
load_dotenv()

github_token = os.getenv("GITHUB_TOKEN")


@tool
async def github_browse_repo(repo_full_name: str, path: str = "/"):
    """瀏覽 GitHub 倉庫內容。repo_full_name 格式為 'owner/repo'，path 為路徑。"""
    headers = {"Accept": "application/vnd.github.v3+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"
    url = f"https://api.github.com/repos/{repo_full_name}/contents/{path.lstrip('/')}"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            data = response.json()
            if isinstance(data, list):
                return "\n".join(item["path"] for item in data)
            else:
                import base64
                content = base64.b64decode(data["content"]).decode("utf-8")
                return content
    except httpx.HTTPStatusError as e:
        return f"GitHub 存取失敗 (HTTP {e.response.status_code}): {e.response.text[:200]}"
    except Exception as e:
        return f"GitHub 存取失敗: {e}"
