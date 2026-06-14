import time
import logging
from watchdog.events import FileSystemEventHandler
from engine.config_loader import ConfigLoader

logger = logging.getLogger(__name__)

class RAGSyncHandler(FileSystemEventHandler):
    def __init__(self, kb):
        self.kb = kb
        self.last_sync = 0
        # 從 YAML 配置讀取間隔
        config = ConfigLoader.load_config().get('rag_config', {})
        self.interval = config.get('sync_interval_seconds', 600)

    def on_modified(self, event):
        if event.is_directory:
            return
            
        # 過濾檔案類型
        if not event.src_path.endswith((".py", ".js", ".ts", ".md")):
            return
            
        current_time = time.time()
        # 防彈跳機制 (Debounce)
        if current_time - self.last_sync < self.interval:
            logger.info(f"檔案變更頻率過高，略過自動同步: {event.src_path}")
            return

        logger.info(f"🔄 觸發增量同步: {event.src_path}")
        try:
            with open(event.src_path, 'r', encoding='utf-8') as f:
                content = f.read()
            self.kb.ingest_code(event.src_path, content)
            self.last_sync = current_time
            logger.info("✅ 增量同步完成")
        except Exception as e:
            logger.error(f"同步錯誤: {e}")
