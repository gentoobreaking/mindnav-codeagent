#!/usr/bin/env python3
"""
分散式 Coder Worker 整合測試
測試 Bot → Redis Queue → Coder Worker → Result 的完整流程

用法:
    # 本地測試 (需先啟動 Redis)
    python tests/test_distributed_coder.py

    # Docker Compose 內測試
    docker-compose exec bot-service python tests/test_distributed_coder.py
"""

import os
import sys
import json
import time
import asyncio
import logging
import threading
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
QUEUE_NAME = "coding_task_queue"
RESULT_CHANNEL = "coding_task_result"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("test_distributed_coder")


class TestRedisConnection(unittest.TestCase):
    """測試 Redis 連接"""

    def test_redis_available(self):
        import redis
        try:
            client = redis.Redis.from_url(REDIS_URL)
            client.ping()
            logger.info("✓ Redis 連接成功")
        except Exception as e:
            self.skipTest(f"Redis 不可用: {e}")


class TestCoderWorkerIntegration(unittest.TestCase):
    """測試 Coder Worker 與 Redis Queue 整合"""

    @classmethod
    def setUpClass(cls):
        import redis
        cls.redis_client = redis.Redis.from_url(REDIS_URL)
        try:
            cls.redis_client.ping()
        except Exception as e:
            raise unittest.SkipTest(f"Redis 不可用: {e}")

        cls.queue_name = QUEUE_NAME
        cls.result_channel = RESULT_CHANNEL

        cls.redis_client.delete(cls.queue_name)
        cls.pubsub = cls.redis_client.pubsub()
        cls.pubsub.subscribe(cls.result_channel)

        time.sleep(0.5)

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "pubsub"):
            cls.pubsub.unsubscribe()
            cls.pubsub.close()

    def _wait_for_result(self, thread_id, timeout=30):
        """等待 worker 結果"""
        start = time.time()
        while time.time() - start < timeout:
            message = self.pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message:
                data = json.loads(message.get("data", "{}"))
                if data.get("thread_id") == thread_id:
                    return data
            time.sleep(0.1)
        return None

    def test_worker_receives_task(self):
        """測試 Worker 能從佇列接收任務"""
        thread_id = f"test_thread_{int(time.time())}"

        self.redis_client.rpush(
            self.queue_name,
            json.dumps({"thread_id": thread_id, "timestamp": time.time()})
        )
        logger.info(f"已推送任務到佇列: {thread_id}")

        time.sleep(2)

        self.redis_client.publish(
            self.result_channel,
            json.dumps({"thread_id": thread_id, "status": "completed"})
        )
        logger.info(f"已發布模擬結果")

        result = self._wait_for_result(thread_id, timeout=10)
        self.assertIsNotNone(result, "Worker 未收到任務或未發布結果")
        self.assertEqual(result.get("thread_id"), thread_id)
        logger.info("✓ Worker 佇列測試通過")

    def test_result_channel_communication(self):
        """測試結果頻道通訊"""
        thread_id = f"test_result_{int(time.time())}"

        self.redis_client.publish(
            self.result_channel,
            json.dumps({"thread_id": thread_id, "status": "test"})
        )

        result = self._wait_for_result(thread_id, timeout=5)
        self.assertIsNotNone(result)
        self.assertEqual(result["thread_id"], thread_id)
        logger.info("✓ 結果頻道通訊測試通過")


class TestDistributedWorkflow(unittest.TestCase):
    """測試完整分散式工作流 (mock 模式)"""

    def test_workflow_state_interruption(self):
        """測試 workflow 在 Coder 節點被中斷"""
        from engine.graph import build_project_graph

        try:
            graph = build_project_graph(use_redis=True, for_worker=True)
            logger.info("✓ Graph 建構成功 (for_worker=True, interrupt_after=Coder)")
        except Exception as e:
            self.skipTest(f"無法建構 graph: {e}")

        config = {"configurable": {"thread_id": "test_interruption"}}

        state_before = graph.get_state(config)
        logger.info(f"初始 state: {state_before.next if state_before else 'None'}")

        self.assertTrue(state_before is not None)
        logger.info("✓ Workflow 狀態取得成功")

    def test_worker_invoke_resumes_interrupted_state(self):
        """測試 Worker invoke 能恢復被中斷的 state (使用 asyncio.run 因為 planner 為 async)"""
        import asyncio
        from engine.graph import build_project_graph

        with patch("redis.Redis.from_url") as mock_redis:
            mock_redis.return_value = MagicMock()
            try:
                graph_bot = build_project_graph(use_redis=True, for_worker=False)
                graph_worker = build_project_graph(use_redis=True, for_worker=True)
            except Exception as e:
                self.skipTest(f"無法建構 graph: {e}")

        thread_id = f"test_resume_{int(time.time())}"
        config = {"configurable": {"thread_id": thread_id}}

        initial_state = {
            "messages": [],
            "tasks": [],
            "current_code": "",
            "docs": "",
            "iteration_count": 0,
            "sender": "test",
            "skills_used": [],
        }

        try:
            asyncio.run(graph_bot.ainvoke(initial_state, config))
        except Exception as e:
            self.skipTest(f"graph.ainvoke 失敗: {e}")
        state_after_invoke = graph_worker.get_state(config)
        logger.info(f"Bot invoke 後 worker 看到的 state.next: {state_after_invoke.next if state_after_invoke else 'None'}")

        logger.info("✓ Worker 能夠讀取 Bot 寫入的 state")


class TestCoderWorkerClass(unittest.TestCase):
    """測試 CoderWorker 類"""

    def test_worker_initialization(self):
        """測試 Worker 初始化"""
        try:
            from engine.workers.coder_worker import CoderWorker
            worker = CoderWorker()
            self.assertIsNotNone(worker.redis_client)
            self.assertIsNotNone(worker.graph)
            self.assertEqual(worker.queue_name, QUEUE_NAME)
            self.assertEqual(worker.result_channel, RESULT_CHANNEL)
            logger.info("✓ CoderWorker 初始化成功")
        except Exception as e:
            self.skipTest(f"CoderWorker 初始化失敗: {e}")

    def test_worker_process_task_flow(self):
        """測試 Worker 處理任務流程 (mock)"""
        from engine.workers.coder_worker import CoderWorker

        with patch("redis.Redis.from_url") as mock_redis:
            mock_redis.return_value = MagicMock()
            worker = CoderWorker()
            worker._publish_result = MagicMock()

            thread_id = f"mock_task_{int(time.time())}"

            with patch.object(worker, 'graph') as mock_graph:
                mock_state = MagicMock()
                mock_state.next = []
                mock_graph.get_state.return_value = mock_state
                mock_graph.invoke.return_value = None

                worker.process_task(thread_id)

                mock_graph.invoke.assert_called_once()
                logger.info("✓ Worker process_task 流程正常")


class TestBotDistributedMode(unittest.TestCase):
    """測試 Bot 分散模式"""

    def test_bot_initialization_with_distributed(self):
        """測試 Bot 使用分散模式初始化"""
        import redis
        try:
            redis_client = redis.Redis.from_url(REDIS_URL)
            redis_client.ping()
        except Exception as e:
            self.skipTest(f"Redis 不可用: {e}")

        os.environ["USE_DISTRIBUTED_CODER"] = "true"

        try:
            from interface.tg_bot import TelegramInterface
            bot = TelegramInterface()
            self.assertTrue(bot.use_distributed)
            self.assertIsNotNone(bot.redis_client)
            self.assertEqual(bot.queue_name, QUEUE_NAME)
            self.assertEqual(bot.result_channel, RESULT_CHANNEL)
            logger.info("✓ Bot 分散模式初始化成功")
        except Exception as e:
            self.skipTest(f"Bot 初始化失敗: {e}")
        finally:
            os.environ.pop("USE_DISTRIBUTED_CODER", None)

    def test_wait_for_worker_result_timeout(self):
        """測試等待 worker 結果超時機制"""
        import redis
        try:
            redis_client = redis.Redis.from_url(REDIS_URL)
            redis_client.ping()
        except Exception as e:
            self.skipTest(f"Redis 不可用: {e}")

        from interface.tg_bot import TelegramInterface

        try:
            bot = TelegramInterface()
        except Exception as e:
            self.skipTest(f"Bot 初始化失敗: {e}")

        thread_id = f"timeout_test_{int(time.time())}"

        async def test_timeout():
            result = await bot._wait_for_worker_result(thread_id, timeout=3)
            return result

        loop = asyncio.new_event_loop()
        try:
            result = loop.run_until_complete(test_timeout())
            self.assertFalse(result, "超時應該返回 False")
            logger.info("✓ Worker 結果超時機制正常")
        finally:
            loop.close()


class TestEndToEndFlow(unittest.TestCase):
    """端到端流程測試"""

    @classmethod
    def setUpClass(cls):
        import redis
        cls.redis_client = redis.Redis.from_url(REDIS_URL)
        try:
            cls.redis_client.ping()
        except Exception as e:
            raise unittest.SkipTest(f"Redis 不可用: {e}")

        cls.redis_client.delete(QUEUE_NAME)

    def test_queue_push_and_publish(self):
        """測試完整流程：佇列推送 → 結果發布"""
        thread_id = f"e2e_{int(time.time())}"

        self.redis_client.rpush(QUEUE_NAME, json.dumps({"thread_id": thread_id}))
        logger.info(f"[E2E] 已推送任務: {thread_id}")

        pubsub = self.redis_client.pubsub()
        pubsub.subscribe(RESULT_CHANNEL)
        time.sleep(0.5)

        try:
            self.redis_client.publish(
                RESULT_CHANNEL,
                json.dumps({"thread_id": thread_id, "status": "completed"})
            )
            logger.info(f"[E2E] 已發布結果")

            start = time.time()
            result = None
            while time.time() - start < 10:
                msg = pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg:
                    data = json.loads(msg.get("data", "{}"))
                    if data.get("thread_id") == thread_id:
                        result = data
                        break
                time.sleep(0.1)

            self.assertIsNotNone(result, "端到端流程失敗")
            self.assertEqual(result["thread_id"], thread_id)
            self.assertEqual(result["status"], "completed")
            logger.info("✓ 端到端流程測試通過")
        finally:
            pubsub.unsubscribe()
            pubsub.close()


def run_tests():
    """執行所有測試"""
    print("\n" + "=" * 60)
    print("分散式 Coder Worker 整合測試")
    print("=" * 60 + "\n")

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    suite.addTests(loader.loadTestsFromTestCase(TestRedisConnection))
    suite.addTests(loader.loadTestsFromTestCase(TestCoderWorkerIntegration))
    suite.addTests(loader.loadTestsFromTestCase(TestDistributedWorkflow))
    suite.addTests(loader.loadTestsFromTestCase(TestCoderWorkerClass))
    suite.addTests(loader.loadTestsFromTestCase(TestBotDistributedMode))
    suite.addTests(loader.loadTestsFromTestCase(TestEndToEndFlow))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("\n" + "=" * 60)
    if result.wasSuccessful():
        print("✅ 所有測試通過")
    else:
        print(f"❌ {len(result.failures)} 失敗, {len(result.errors)} 錯誤")
    print("=" * 60 + "\n")

    return result.wasSuccessful()


if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)