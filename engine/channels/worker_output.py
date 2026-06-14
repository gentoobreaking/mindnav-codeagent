import json
import logging
import os
import time

logger = logging.getLogger(__name__)


class WorkerOutputChannel:
    def __init__(self, redis_url=None, channel_name="worker_output"):
        self.channel_name = channel_name
        self.redis_url = redis_url or os.getenv("REDIS_URL", "redis://localhost:6379")
        self._redis = None
        self._pubsub = None
        self._enabled = True

    def _get_redis(self):
        if self._redis is None:
            try:
                import redis
                self._redis = redis.Redis.from_url(
                    self.redis_url, socket_connect_timeout=2
                )
                self._redis.ping()
            except Exception as e:
                logger.warning(f"WorkerOutputChannel: Redis unavailable - {e}")
                self._enabled = False
                self._redis = None
        return self._redis

    def publish(self, task_id, node, output):
        if not self._enabled:
            return
        truncated = str(output)[:500]
        payload = json.dumps({
            "task_id": task_id,
            "node": node,
            "output": truncated,
            "timestamp": int(time.time()),
        })
        try:
            r = self._get_redis()
            if r:
                r.publish(self.channel_name, payload)
        except Exception as e:
            logger.warning(f"WorkerOutputChannel: publish failed - {e}")
            self._enabled = False

    def subscribe(self):
        r = self._get_redis()
        if not r:
            return None
        self._pubsub = r.pubsub()
        self._pubsub.subscribe(self.channel_name)
        return self._pubsub


_instance = None


def get_channel():
    global _instance
    if _instance is None:
        _instance = WorkerOutputChannel()
    return _instance
