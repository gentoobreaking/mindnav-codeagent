import json
import redis
import os
import socket
import logging
import time
import threading
from engine.graph import build_project_graph
from engine.db.kanban_db import KanbanDB

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class CoderWorker:
    def __init__(self):
        self.redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
        self.redis_client = redis.Redis.from_url(self.redis_url)
        self.queue_name = "coding_task_queue"
        self.result_channel = "coding_task_result"
        self.graph = build_project_graph(use_redis=True, for_worker=True)
        self.result_ttl = 300
        self.worker_id = f"worker-{socket.gethostname()}-{os.getpid()}"
        self.hostname = socket.gethostname()
        self.pid = os.getpid()

    def _start_heartbeat(self):
        def heartbeat():
            while True:
                try:
                    KanbanDB.heartbeat_worker(self.worker_id)
                except Exception as e:
                    logger.warning(f"Heartbeat failed: {e}")
                time.sleep(30)
        
        t = threading.Thread(target=heartbeat, daemon=True)
        t.start()

    def run(self):
        logger.info(f"Coder Worker 啟動: {self.worker_id}, 監聽佇列: {self.queue_name}")
        KanbanDB.register_worker(self.worker_id, self.hostname, self.pid)
        self._start_heartbeat()

        while True:
            result = self.redis_client.blpop(self.queue_name, timeout=5)
            if result is None:
                continue

            _, task_data = result
            task = json.loads(task_data)
            thread_id = task.get("thread_id")

            logger.info(f"接收到任務，Thread: {thread_id}")

            run_id = KanbanDB.start_task_run(thread_id, self.worker_id, self.pid)
            try:
                self.process_task(thread_id)
                KanbanDB.end_task_run(run_id, "completed")
            except Exception as e:
                logger.error(f"Worker 執行錯誤: {e}")
                KanbanDB.end_task_run(run_id, "failed", str(e))
                self._publish_result(thread_id, {"status": "error", "error": str(e)})

    def process_task(self, thread_id: str):
        config = {"configurable": {"thread_id": thread_id}}

        state_before = self.graph.get_state(config)
        logger.info(f"Worker state before invoke: next={state_before.next if state_before else 'None'}")

        self.graph.invoke(None, config)

        state_after = self.graph.get_state(config)
        logger.info(f"Worker state after invoke: next={state_after.next if state_after else 'None'}")

        self._publish_result(thread_id, {"status": "completed"})

    def _publish_result(self, thread_id: str, data: dict):
        payload = json.dumps({"thread_id": thread_id, **data})
        self.redis_client.publish(self.result_channel, payload)

        result_key = f"worker_result:{thread_id}"
        self.redis_client.setex(result_key, self.result_ttl, json.dumps(data))
        logger.info(f"已發布結果至 {self.result_channel}: {payload}")


if __name__ == "__main__":
    worker = CoderWorker()
    worker.run()
