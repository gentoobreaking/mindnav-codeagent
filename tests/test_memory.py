from engine.core.memory_mgmt import MemoryManager

def test_memory():
    # 模擬 thread_id
    thread_id = "test_chat_12345"
    manager = MemoryManager()
    
    print("🧠 測試記憶管理...")
    
    # 1. 測試 Stats
    print(f"狀態查詢: {manager.get_memory_usage(thread_id)}")
    
    # 2. 測試 Forget
    if manager.forget_thread(thread_id):
        print("✅ 成功清除記憶")
    else:
        print("❌ 清除失敗")

if __name__ == "__main__":
    test_memory()
