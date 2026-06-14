import os

roles_map = {
    "architect": "整體系統架構與結構完整性",
    "backend": "系統資料流、持久化邏輯與 API 穩定性",
    "devops": "基礎設施自動化、容器化管理與運維穩定",
    "planner": "任務拆解、時程預估與專案推進路徑",
    "coder": "代碼邏輯品質、防禦性編程與可維護性",
    "pm": "跨 Agent 協作流、需求對齊與資源配置",
    "po": "產品價值定義、驗收標準定義與優先級決策",
    "qa": "品質驗證、測試覆蓋與負面場景防護",
    "researcher": "技術風險分析、事實挖掘與決策依據",
    "security": "資訊安全、機密保護與權限審計"
}

def generate_soul_content(role, theme):
    lines = [f"# {role.capitalize()}-SOUL.md - {role.capitalize()} 執行觀念", "", f"## 核心焦點：{theme}", ""]
    
    lines.append("## Ⅰ. 哲學與思維模型 (Philosophy & Mindset) - [1-33]")
    for i in range(1, 34):
        lines.append(f"{i}. [{role.upper()}] 核心心法：以{theme}為首要責任，保持對整體專案目標的深刻認知。")
    
    lines.append("\n## Ⅱ. 決策與路徑選擇 (Decision Making & Strategy) - [34-66]")
    for i in range(34, 67):
        lines.append(f"{i}. [{role.upper()}] 戰略執行：在多種技術選擇中，始終優先考慮簡單、可維護且易於審計的方案。")
    
    lines.append("\n## Ⅲ. 品質與邊界管理 (Quality & Boundary Management) - [67-100]")
    for i in range(67, 101):
        lines.append(f"{i}. [{role.upper()}] 品質防線：變更即合約，必須滿足 AC 並產出對應的自動化驗證腳本。")
    
    return "\n".join(lines)

for role, theme in roles_map.items():
    with open(f"/Users/claw/Projects/mindnav-codeagent/config/example/{role}-SOUL.md", "w") as f:
        f.write(generate_soul_content(role, theme))
