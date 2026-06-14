"""
系統負載監控器

監控系統資源使用率，為動態並行度計算提供依據。
"""

import os
import logging
from datetime import datetime
from typing import Dict, List, Optional
from collections import deque

logger = logging.getLogger(__name__)


class SystemLoadMonitor:
    """系統負載監控器"""
    
    def __init__(
        self,
        load_threshold: float = 0.8,
        history_size: int = 100,
        sample_interval: float = 1.0
    ):
        """
        初始化負載監控器
        
        Args:
            load_threshold: 負載閾值（0-1），超過則視為過載
            history_size: 歷史記錄保留數量
            sample_interval: 取樣間隔（秒）
        """
        self.load_threshold = load_threshold
        self.history_size = history_size
        self.sample_interval = sample_interval
        self.history: List[Dict] = []
        self._last_io_bytes: Optional[int] = None
        self._last_io_time: Optional[float] = None
        
        # 嘗試導入 psutil
        self._psutil_available = self._check_psutil()
    
    def _check_psutil(self) -> bool:
        """檢查 psutil 是否可用"""
        try:
            import psutil
            return True
        except ImportError:
            logger.warning("psutil not available, using mock values")
            return False
    
    def get_current_load(self) -> Dict:
        """取得當前系統負載"""
        timestamp = datetime.now().isoformat()
        
        if not self._psutil_available:
            return self._get_mock_load(timestamp)
        
        import psutil
        
        try:
            cpu_percent = psutil.cpu_percent(interval=self.sample_interval)
            memory = psutil.virtual_memory()
            disk_io = self._get_disk_io_percent()
            
            return {
                "cpu_percent": cpu_percent,
                "memory_percent": memory.percent,
                "disk_io_percent": disk_io_percent,
                "timestamp": timestamp
            }
        except Exception as e:
            logger.error(f"Failed to get system load: {e}")
            return self._get_mock_load(timestamp)
    
    def _get_mock_load(self, timestamp: str) -> Dict:
        """取得模擬負載（psutil 不可用時）"""
        return {
            "cpu_percent": 50.0,
            "memory_percent": 50.0,
            "disk_io_percent": 30.0,
            "timestamp": timestamp,
            "mock": True
        }
    
    def _get_disk_io_percent(self) -> float:
        """取得磁碟 I/O 使用率"""
        if not self._psutil_available:
            return 30.0
        
        import psutil
        import time
        
        try:
            disk_io = psutil.disk_io_counters()
            if disk_io is None:
                return 0.0
            
            current_bytes = disk_io.read_bytes + disk_io.write_bytes
            current_time = time.time()
            
            if self._last_io_bytes is not None and self._last_io_time is not None:
                time_delta = current_time - self._last_io_time
                if time_delta > 0:
                    bytes_delta = current_bytes - self._last_io_bytes
                    # MB/s 轉換為百分比（假設基準 100 MB/s）
                    mb_per_sec = bytes_delta / (1024 * 1024 * time_delta)
                    percent = min(100, mb_per_sec)  # 假設 100 MB/s 為 100%
                else:
                    percent = 0.0
            else:
                percent = 0.0
            
            self._last_io_bytes = current_bytes
            self._last_io_time = current_time
            
            return percent
        except Exception as e:
            logger.debug(f"Failed to get disk IO: {e}")
            return 0.0
    
    def is_overloaded(self) -> bool:
        """檢查系統是否過載"""
        load = self.get_current_load()
        threshold_percent = self.load_threshold * 100
        
        return (
            load["cpu_percent"] > threshold_percent or
            load["memory_percent"] > threshold_percent
        )
    
    def record_history(self, load: Optional[Dict] = None):
        """記錄負載歷史"""
        if load is None:
            load = self.get_current_load()
        
        self.history.append(load)
        
        # 保留最近 N 筆
        if len(self.history) > self.history_size:
            self.history.pop(0)
    
    def get_average_load(self, window: int = 10) -> Dict:
        """取得平均負載"""
        if not self.history:
            return {
                "cpu_percent": 50.0,
                "memory_percent": 50.0,
                "disk_io_percent": 30.0
            }
        
        recent = self.history[-window:] if len(self.history) >= window else self.history
        
        return {
            "cpu_percent": sum(h["cpu_percent"] for h in recent) / len(recent),
            "memory_percent": sum(h["memory_percent"] for h in recent) / len(recent),
            "disk_io_percent": sum(h.get("disk_io_percent", 0) for h in recent) / len(recent)
        }
    
    def get_load_trend(self, window: int = 5) -> str:
        """
        取得負載趨勢
        
        Returns:
            "rising" | "falling" | "stable"
        """
        if len(self.history) < window:
            return "stable"
        
        recent = self.history[-window:]
        cpu_values = [h["cpu_percent"] for h in recent]
        
        # 簡單線性回歸斜率
        n = len(cpu_values)
        x_mean = (n - 1) / 2
        y_mean = sum(cpu_values) / n
        
        numerator = sum((i - x_mean) * (cpu_values[i] - y_mean) for i in range(n))
        denominator = sum((i - x_mean) ** 2 for i in range(n))
        
        if denominator == 0:
            return "stable"
        
        slope = numerator / denominator
        
        if slope > 2:  # 每秒上升超過 2%
            return "rising"
        elif slope < -2:
            return "falling"
        else:
            return "stable"
    
    def get_load_summary(self) -> Dict:
        """取得負載摘要"""
        current = self.get_current_load()
        average = self.get_average_load()
        trend = self.get_load_trend()
        
        return {
            "current": current,
            "average": average,
            "trend": trend,
            "is_overloaded": self.is_overloaded(),
            "load_threshold": self.load_threshold,
            "history_size": len(self.history)
        }


def create_load_monitor(config: Optional[Dict] = None) -> SystemLoadMonitor:
    """工廠函數：創建 SystemLoadMonitor 實例"""
    config = config or {}
    
    return SystemLoadMonitor(
        load_threshold=config.get("load_threshold", 0.8),
        history_size=config.get("history_size", 100),
        sample_interval=config.get("sample_interval", 1.0)
    )
