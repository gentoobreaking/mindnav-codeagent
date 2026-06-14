import html2text
import httpx
from bs4 import BeautifulSoup
from readability import Document
from langchain_core.tools import tool


@tool
async def scrape_web_page(url: str):
    """抓取並解析網頁內容為 Markdown，適合閱讀 GitHub 或技術文檔。"""
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(url)
            response.raise_for_status()

        doc = Document(response.text)
        content = doc.summary()

        h = html2text.HTML2Text()
        h.ignore_links = False
        return h.handle(content)
    except Exception as e:
        return f"網頁抓取失敗: {e}"
