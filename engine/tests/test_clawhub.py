from engine.skills.manager import SkillManager

def test_clawhub_skill():
    print("🧪 測試 ClawHub 技能載入與執行...")
    
    # 測試執行 ClawHub 技能 "os_info"
    result = SkillManager.execute_skill("os_info", {})
    print(f"結果:\n{result}")
    
    if "系統資訊" in result:
        print("✅ ClawHub 技能載入並執行成功。")
    else:
        print("❌ 執行失敗。")

if __name__ == "__main__":
    test_clawhub_skill()
