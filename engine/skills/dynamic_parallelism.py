"""
動態並行度管理

根據任務權重、系統負載、資源競爭動態調整並行度。
"""

import logging
from typing import Dict, List, Any, Optional
from engine.skills.task_weight import TaskWeight, DEFAULT_WEIGHTS, DEFAULT_UNKNOWN_WEIGHT, get_task_weight
from engine.skills.load_monitor import SystemLoadMonitor, create_load_monitor

logger = logging.getLogger(__name__)


class DynamicParallelism:
    """動態並行度管理"""
    
    def __init__(
        self,
        max_parallel: int = 4,
        min_parallel: int = 1,
        load_threshold: float = 0.8
    ):
        """
        初始化動態並行度管理器
        
        Args:
            max_parallel: 最大並行度
            min_parallel: 最小並行度
            load_threshold: 負載閾值（超過則降低並行度）
        """
        self.max_parallel = max_parallel
        self.min_parallel = min_parallel
        self.load_monitor = create_load_monitor({"load_threshold": load_threshold})
    
    def classify_task(self, task: Dict) -> str:
        """
        分類任務類型
        
        Args:
            task: 任務描述（含 description 或 objective 欄位）
        
        Returns:
            任務類型字符串
        """
        # 支援不同欄位名稱
        desc = (
            task.get("description", "") or
            task.get("objective", "") or
            task.get("content", "") or
            str(task)
        ).lower()
        
        # 任務分類規則（按優先級）
        if any(kw in desc for kw in ["test", "測試", "pytest", "unittest", "jest"]):
            return "test_execution"
        
        if any(kw in desc for kw in ["search", "爬取", "browse", "scrape", "web"]):
            return "web_search"
        
        if any(kw in desc for kw in ["generate", "create", "implement", "實作", "開發", "code"]):
            return "code_generation"
        
        if any(kw in desc for kw in ["write", "save", "儲存", "file", "檔案"]):
            return "file_write"
        
        if any(kw in desc for kw in ["git", "commit", "push", "pull", "branch"]):
            return "git_operation"
        
        if any(kw in desc for kw in ["review", "審查", "檢查", "check"]):
            return "code_review"
        
        if any(kw in desc for kw in ["security", "安全", "audit", "漏洞", "vulnerability"]):
            return "security_scan"
        
        if any(kw in desc for kw in ["doc", "文件", "readme", "文檔", "說明"]):
            return "documentation"
        
        if any(kw in desc for kw in ["refactor", "重構", "優化", "optimize"]):
            return "refactoring"
        
        if any(kw in desc for kw in ["bug", "fix", "修復", "錯誤", "error"]):
            return "bug_fix"
        
        return "code_generation"  # 預設
    
    def calculate_parallelism(self, pending_tasks: List[Dict]) -> int:
        """
        計算當前可執行的並行度
        
        Args:
            pending_tasks: 待執行任務清單
        
        Returns:
            計算後的並行度
        """
        if not pending_tasks:
            return self.min_parallel
        
        # 1. 取得系統負載
        current_load = self.load_monitor.get_current_load()
        self.load_monitor.record_history(current_load)
        
        # 2. 如果系統過載，降低並行度
        if self.load_monitor.is_overloaded():
            logger.warning(f"System overloaded (CPU: {current_load['cpu_percent']:.1f}%, "
                          f"Memory: {current_load['memory_percent']:.1f}%), reducing parallelism")
            return max(self.min_parallel, self.max_parallel // 2)
        
        # 3. 計算任務總權重
        total_weight = 0.0
        task_types = []
        
        for task in pending_tasks:
            task_type = self.classify_task(task)
            task_types.append(task_type)
            weight = get_task_weight(task_type)
            total_weight += weight.total_weight
        
        logger.debug(f"Task types: {task_types}, total_weight: {total_weight:.2f}")
        
        # 4. 根據總權重決定並行度
        # 輕量任務（總權重 ≤ 2）→ 高並行度
        # 中等任務（總權重 2-4）→ 中並行度
        # 重量任務（總權重 > 4）→ 低並行度
        if total_weight <= 2.0:
            parallelism = min(self.max_parallel, len(pending_tasks))
        elif total_weight <= 4.0:
            parallelism = min(2, len(pending_tasks))
        else:
            parallelism = self.min_parallel  # 重量任務逐一執行
        
        # 5. 根據平均負載微調
        avg_load = self.load_monitor.get_average_load()
        if avg_load["cpu_percent"] > 70:
            parallelism = max(self.min_parallel, parallelism - 1)
        
        # 6. 考慮負載趨勢
        trend = self.load_monitor.get_load_trend()
        if trend == "rising":
            parallelism = max(self.min_parallel, parallelism - 1)
        
        logger.info(f"Calculated parallelism: {parallelism} "
                   f"(total_weight: {total_weight:.2f}, "
                   f"cpu: {avg_load['cpu_percent']:.1f}%, trend: {trend})")
        
        return parallelism
    
    def get_execution_plan(self, pending_tasks: List[Dict]) -> Dict:
        """
        取得執行計畫
        
        Args:
            pending_tasks: 待執行任務清單
        
        Returns:
            包含 parallelism, batches, estimated_duration 的計畫
        """
        if not pending_tasks:
            return {
                "parallelism": 0,
                "total_tasks": 0,
                "batches": [],
                "batch_count": 0,
                "estimated_duration": 0
            }
        
        parallelism = self.calculate_parallelism(pending_tasks)
        
        # 排序任務（輕量優先）
        def weight_key(task):
            task_type = self.classify_task(task)
            return get_task_weight(task_type).total_weight
        
        sorted_tasks = sorted(pending_tasks, key=weight_key)
        
        # 分批執行
        batches = []
        for i in range(0, len(sorted_tasks), parallelism):
            batch = sorted_tasks[i:i+parallelism]
            batches.append(batch)
        
        # 計算預估時間
        total_duration = 0.0
        for batch in batches:
            # 每批取最長的任務時間
            batch_max = max(
                get_task_weight(self.classify_task(t)).duration_estimate
                for t in batch
            )
            total_duration += batch_max
        
        return {
            "parallelism": parallelism,
            "total_tasks": len(pending_tasks),
            "batches": batches,
            "batch_count": len(batches),
            "estimated_duration": total_duration,
            "load_summary": self.load_monitor.get_load_summary()
        }
    
    def get_task_priorities(self, pending_tasks: List[Dict]) -> List[Dict]:
        """
        取得任務優先級排序
        
        Args:
            pending_tasks: 待執行任務清單
        
        Returns:
            帶有優先級的任務清單
        """
        prioritized = []
        
        for task in pending_tasks:
            task_type = self.classify_task(task)
            weight = get_task_weight(task_type)
            
            # 優先級計算：權重越低越優先（輕量任務先執行）
            priority_score = 1.0 - weight.total_weight
            
            # 根據系統負載調整
            if self.load_monitor.is_overloaded():
                # 過載時更偏好輕量任務
                priority_score -= weight.llm_weight * 0.3
            
            prioritized.append({
                "task": task,
                "task_type": task_type,
                "weight": weight.total_weight,
                "priority_score": priority_score,
                "estimated_duration": weight.duration_estimate
            })
        
        # 按優先級排序
        prioritized.sort(key=lambda x: x["priority_score"], reverse=True)
        
        return prioritized
    
    def should_throttle(self) -> bool:
        """
        判斷是否應該節流
        
        Returns:
            True 如果系統需要節流
        """
        load = self.load_monitor.get_current_load()
        
        # CPU 或記憶體超過 90%
        if load["cpu_percent"] > 90 or load["memory_percent"] > 90:
            return True
        
        # 負載趨勢持續上升
        trend = self.load_monitor.get_load_trend()
        avg_load = self.load_monitor.get_average_load()
        
        if trend == "rising" and avg_load["cpu_percent"] > 80:
            return True
        
        return False
    
    def get_recommended_delay(self) -> float:
        """
        取得推薦延遲時間（秒）
        
        Returns:
            延遲秒數
        """
        if not self.should_throttle():
            return 0.0
        
        load = self.load_monitor.get_current_load()
        overload_factor = max(
            load["cpu_percent"] / 100,
            load["memory_percent"] / 100
        ) - self.load_monitor.load_threshold
        
        # 基礎延遲 + 過載係數 * 10 秒
        return max(1.0, overload_factor * 10)


def create_dynamic_parallelism(config: Optional[Dict] = None) -> DynamicParallelism:
    """工廠函數：創建 DynamicParallelism 實例"""
    config = config or {}
    
    return DynamicParallelism(
        max_parallel=config.get("max_parallel", 4),
        min_parallel=config.get("min_parallel", 1),
        load_threshold=config.get("load_threshold", 0.8)
    )
