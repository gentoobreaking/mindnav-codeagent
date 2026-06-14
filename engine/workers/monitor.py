import time
import logging
import os
from engine.db.kanban_db import KanbanDB

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("TaskMonitor")

class TaskMonitor:
    def __init__(self, heartbeat_timeout_sec: int = 120):
        self.heartbeat_timeout_sec = heartbeat_timeout_sec

    def check_and_reclaim(self):
        """檢查停滯的任務並回收"""
        stalled = KanbanDB.get_stalled_tasks(self.heartbeat_timeout_sec)
        if not stalled:
            return

        for task in stalled:
            task_id = task['task_id']
            run_id = task['run_id']
            started_at = task['started']
            
            # 判斷是心跳過期還是執行超時
            # 這裡簡化邏輯，統一標記為需要回收
            reason = "heartbeat_timeout"
            
            logger.warning(f"偵測到停滯任務: {task_id} (Run ID: {run_id}, Started: {started_at})")
            
            try:
                KanbanDB.reclaim_task(run_id, reason)
                logger.info(f"已成功回收任務 {task_id}，狀態設為 READY")
            except Exception as e:
                logger.error(f"回收任務 {task_id} 失敗: {e}")

    def run(self):
        logger.info("Task Monitor 啟動，每 60 秒檢查一次停滯任務...")
        while True:
            try:
                self.check_and_reclaim()
            except Exception as e:
                logger.error(f"Monitor 循環錯誤: {e}")
            time.sleep(60)

if __name__ == "__main__":
    monitor = TaskMonitor()
    monitor.run()
