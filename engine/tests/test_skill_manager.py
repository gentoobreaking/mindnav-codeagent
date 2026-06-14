from engine.skills.manager import SkillManager

def test_skill_execution():
    print("🧪 測試技能載入與執行...")
    
    # 測試執行目錄標準化技能
    result = SkillManager.execute_skill("directory_standardization", {"project_path": "./test_sandbox"})
    print(f"結果: {result}")
    
    # 測試技能是否被自動快取在 manager 中
    if "directory_standardization" in SkillManager._skills:
        print("✅ 技能已成功載入並被 Manager 快取。")
    else:
        print("❌ 技能未正確快取。")

if __name__ == "__main__":
    test_skill_execution()
