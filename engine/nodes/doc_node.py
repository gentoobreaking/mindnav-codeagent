"""
Doc 節點 - 文件生成
"""

import logging
from datetime import datetime
from typing import Dict, Any, Optional
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from engine.llm_factory import LLMFactory
from engine.nodes.agent_models import DocType, DocSection, Documentation

logger = logging.getLogger(__name__)

DOC_TEMPLATES = {
    DocType.README: """# {title}

## 簡介
{description}

## 安裝
{installation}

## 使用方法
{usage}

## 配置
{configuration}

## 授權
MIT License
""",
    
    DocType.API: """# API 文件

## 端點列表
{endpoints}

## 請求範例
{examples}

## 錯誤處理
{errors}
""",
    
    DocType.CHANGELOG: """# 變更日誌

## [{version}] - {date}

### 新增
- {additions}

### 變更
- {changes}

### 修復
- {fixes}
""",
    
    DocType.ARCHITECTURE: """# 架構文件

## 系統概覽
{overview}

## 元件說明
{components}

## 資料流程
{dataflow}

## 技術決策記錄
{adrs}
""",
    
    DocType.USER_GUIDE: """# 使用指南

## 快速開始
{quickstart}

## 功能說明
{features}

## 常見問題
{faq}
"""
}

DOC_SYSTEM_PROMPT = """你是技術文件撰寫專家，負責生成清晰、專業的技術文件。

你的職責：
1. 根據專案資訊生成適當格式的文件
2. 確保文件結構清晰、易於理解
3. 包含必要的程式碼範例和使用說明
4. 遵循 Markdown 格式規範

文件規範：
- 標題層級：# 主標題、## 段落、### 子段落
- 程式碼區塊：使用反引號標註語言
- 連結：使用 [文字](URL) 格式
- 列表：使用 - 或 數字. 格式

注意事項：
- 避免過長的段落（每段不超過 5 行）
- 重要資訊使用 **粗體** 標註
- 程式碼範例必須可執行"""


def _generate_readme(tech_spec: Any, ac_items: list) -> str:
    """生成 README"""
    project_name = getattr(tech_spec, 'project_name', 'Project')
    description = getattr(tech_spec, 'description', '專案描述')
    
    return DOC_TEMPLATES[DocType.README].format(
        title=project_name,
        description=description,
        installation="```bash\npip install -r requirements.txt\n```",
        usage="```python\npython main.py\n```",
        configuration="請參考 config.yaml"
    )


def _generate_api_docs(current_code: str) -> str:
    """生成 API 文件"""
    # 簡化版：提取函數定義
    import re
    
    functions = re.findall(r'def\s+(\w+)\s*\([^)]*\):', current_code)
    endpoints = "\n".join([f"- `{f}()`" for f in functions[:10]])
    
    return DOC_TEMPLATES[DocType.API].format(
        endpoints=endpoints or "尚未定義 API 端點",
        examples="```python\n# 範例代碼\n```",
        errors="| 錯誤碼 | 說明 |\n|--------|------|\n| 400 | 請求參數錯誤 |"
    )


def _generate_changelog(adr_log: list) -> str:
    """生成變更日誌"""
    changes = "\n".join([f"- {adr.get('title', '更新')}" for adr in adr_log[:5]])
    
    return DOC_TEMPLATES[DocType.CHANGELOG].format(
        version="1.0.0",
        date=datetime.now().strftime("%Y-%m-%d"),
        additions="初始版本",
        changes=changes or "無",
        fixes="無"
    )


def create_doc_node(config, llm):
    """創建 Doc 節點"""
    
    async def doc_node_func(state: Dict[str, Any]) -> Dict[str, Any]:
        """Doc 節點 - 文件生成"""
        
        doc_type = state.get("doc_type", DocType.README.value)
        tech_spec = state.get("tech_spec")
        current_code = state.get("current_code", "")
        adr_log = state.get("adr_log", [])
        ac_items = state.get("ac_items", [])
        
        try:
            # 根據類型生成文件
            if doc_type == DocType.README.value or doc_type == "readme":
                content = _generate_readme(tech_spec, ac_items)
            elif doc_type == DocType.API.value or doc_type == "api":
                content = _generate_api_docs(current_code)
            elif doc_type == DocType.CHANGELOG.value or doc_type == "changelog":
                content = _generate_changelog(adr_log)
            else:
                content = _generate_readme(tech_spec, ac_items)
            
            # 組裝 Documentation 結構
            doc = Documentation(
                doc_type=DocType(doc_type) if isinstance(doc_type, str) else doc_type,
                sections=[
                    DocSection(title="Main", content=content, level=1)
                ],
                last_updated=datetime.now()
            )
            
            # 更新 docs 欄位
            existing_docs = state.get("docs", "")
            updated_docs = existing_docs + "\n\n---\n\n" + content if existing_docs else content
            
            return {
                "messages": [AIMessage(content=f"📄 已生成 {doc_type} 文件\n\n{content[:500]}...")],
                "sender": "Doc",
                "docs": updated_docs
            }
            
        except Exception as e:
            logger.error(f"[Doc] 文件生成失敗: {e}")
            
            # Fallback
            from engine.nodes.base import agent_node
            return await agent_node(state, config, llm, "Doc")
    
    return doc_node_func
