"""
動態並行度管理測試
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from engine.skills.task_weight import TaskWeight, get_task_weight, calculate_batch_weight, DEFAULT_WEIGHTS
from engine.skills.load_monitor import SystemLoadMonitor, create_load_monitor
from engine.skills.dynamic_parallelism import DynamicParallelism, create_dynamic_parallelism


class TestTaskWeight:
    """測試 TaskWeight 類別"""
    
    def test_task_weight_creation(self):
        """測試創建 TaskWeight"""
        weight = TaskWeight(
            task_type="test",
            cpu_weight=0.5,
            memory_weight=0.5,
            io_weight=0.5,
            llm_weight=0.5,
            duration_estimate=10
        )
        assert weight.task_type == "test"
        assert weight.cpu_weight == 0.5
    
    def test_total_weight_calculation(self):
        """測試總權重計算"""
        weight = TaskWeight(
            task_type="test",
            cpu_weight=0.5,
            memory_weight=0.5,
            io_weight=0.5,
            llm_weight=0.5,
            duration_estimate=10
        )
        # total = 0.5*0.3 + 0.5*0.2 + 0.5*0.2 + 0.5*0.3 = 0.15 + 0.1 + 0.1 + 0.15 = 0.5
        assert weight.total_weight == pytest.approx(0.5, rel=1e-2)
    
    def test_total_weight_high_llm(self):
        """測試高 LLM 權重"""
        weight = TaskWeight(
            task_type="code_gen",
            cpu_weight=0.3,
            memory_weight=0.5,
            io_weight=0.1,
            llm_weight=1.0,
            duration_estimate=30
        )
        # total = 0.3*0.3 + 0.5*0.2 + 0.1*0.2 + 1.0*0.3 = 0.09 + 0.1 + 0.02 + 0.3 = 0.51
        assert weight.total_weight == pytest.approx(0.51, rel=1e-2)
    
    def test_to_dict(self):
        """測試轉換為字典"""
        weight = TaskWeight(
            task_type="test",
            cpu_weight=0.5,
            memory_weight=0.5,
            io_weight=0.5,
            llm_weight=0.5,
            duration_estimate=10
        )
        d = weight.to_dict()
        assert d["task_type"] == "test"
        assert "total_weight" in d


class TestDefaultWeights:
    """測試預設權重表"""
    
    def test_get_existing_weight(self):
        """測試取得已定義的權重"""
        weight = get_task_weight("code_generation")
        assert weight.task_type == "code_generation"
        assert weight.llm_weight == 1.0
    
    def test_get_unknown_weight(self):
        """測試取得未知任務權重"""
        weight = get_task_weight("unknown_task_type_xyz")
        assert weight.task_type == "unknown"
        assert weight.total_weight == pytest.approx(0.5, rel=1e-2)
    
    def test_calculate_batch_weight(self):
        """測試批次權重計算"""
        batch = ["web_search", "file_write"]
        weight = calculate_batch_weight(batch)
        # web_search: 0.1*0.3 + 0.1*0.2 + 0.8*0.2 + 0.2*0.3 = 0.03 + 0.02 + 0.16 + 0.06 = 0.27
        # file_write: 0.1*0.3 + 0.1*0.2 + 0.5*0.2 + 0.0*0.3 = 0.03 + 0.02 + 0.1 + 0.0 = 0.15
        # total ≈ 0.42
        assert weight == pytest.approx(0.42, rel=0.1)
    
    def test_all_default_weights_defined(self):
        """測試所有預設權重已定義"""
        assert "web_search" in DEFAULT_WEIGHTS
        assert "code_generation" in DEFAULT_WEIGHTS
        assert "test_execution" in DEFAULT_WEIGHTS
        assert "file_write" in DEFAULT_WEIGHTS
        assert "git_operation" in DEFAULT_WEIGHTS


class TestSystemLoadMonitor:
    """測試 SystemLoadMonitor 類別"""
    
    @pytest.fixture
    def monitor(self):
        """創建監控器實例"""
        return SystemLoadMonitor(load_threshold=0.8, history_size=10)
    
    def test_creation(self, monitor):
        """測試創建監控器"""
        assert monitor.load_threshold == 0.8
        assert monitor.history_size == 10
    
    def test_get_current_load(self, monitor):
        """測試取得當前負載"""
        load = monitor.get_current_load()
        assert "cpu_percent" in load
        assert "memory_percent" in load
        assert "timestamp" in load
        assert load["cpu_percent"] >= 0
        assert load["memory_percent"] >= 0
    
    def test_record_history(self, monitor):
        """測試記錄歷史"""
        for i in range(5):
            monitor.record_history()
        
        assert len(monitor.history) == 5
    
    def test_history_size_limit(self, monitor):
        """測試歷史記錄大小限制"""
        monitor.history_size = 5
        for i in range(10):
            monitor.record_history()
        
        assert len(monitor.history) <= 5
    
    def test_get_average_load_empty(self, monitor):
        """測試空歷史時的平均負載"""
        avg = monitor.get_average_load()
        assert avg["cpu_percent"] == 50.0
        assert avg["memory_percent"] == 50.0
    
    def test_get_average_load_with_history(self, monitor):
        """測試有歷史時的平均負載"""
        monitor.record_history({"cpu_percent": 40, "memory_percent": 50, "disk_io_percent": 20})
        monitor.record_history({"cpu_percent": 60, "memory_percent": 70, "disk_io_percent": 30})
        
        avg = monitor.get_average_load(window=2)
        assert avg["cpu_percent"] == 50.0
        assert avg["memory_percent"] == 60.0
    
    def test_get_load_trend_empty(self, monitor):
        """測試空歷史時的趨勢"""
        trend = monitor.get_load_trend()
        assert trend == "stable"
    
    def test_get_load_summary(self, monitor):
        """測試取得負載摘要"""
        summary = monitor.get_load_summary()
        assert "current" in summary
        assert "average" in summary
        assert "trend" in summary
        assert "is_overloaded" in summary
    
    @patch('engine.skills.load_monitor.SystemLoadMonitor._check_psutil', return_value=False)
    def test_mock_load_when_psutil_unavailable(self, mock_check, monitor):
        """測試 psutil 不可用時的模擬負載"""
        load = monitor.get_current_load()
        assert load.get("mock") is True


class TestDynamicParallelism:
    """測試 DynamicParallelism 類別"""
    
    @pytest.fixture
    def parallelism(self):
        """創建並行度管理器實例"""
        return DynamicParallelism(max_parallel=4, min_parallel=1)
    
    @pytest.fixture
    def mock_tasks(self):
        """模擬任務清單"""
        return [
            {"task_id": "T001", "objective": "search web for docs"},
            {"task_id": "T002", "objective": "write test file"},
            {"task_id": "T003", "objective": "generate code implementation"},
            {"task_id": "T004", "objective": "git commit changes"},
        ]
    
    def test_classify_task_web_search(self, parallelism):
        """測試任務分類：web search"""
        task = {"objective": "search web for API docs"}
        task_type = parallelism.classify_task(task)
        assert task_type == "web_search"
    
    def test_classify_task_code_generation(self, parallelism):
        """測試任務分類：code generation"""
        task = {"objective": "implement new feature"}
        task_type = parallelism.classify_task(task)
        assert task_type == "code_generation"
    
    def test_classify_task_test(self, parallelism):
        """測試任務分類：test"""
        task = {"objective": "寫測試"}
        task_type = parallelism.classify_task(task)
        assert task_type == "test_execution"
    
    def test_classify_task_git(self, parallelism):
        """測試任務分類：git"""
        task = {"objective": "git push to remote"}
        task_type = parallelism.classify_task(task)
        assert task_type == "git_operation"
    
    def test_classify_task_file_write(self, parallelism):
        """測試任務分類：file write"""
        task = {"objective": "save file to disk"}
        task_type = parallelism.classify_task(task)
        assert task_type == "file_write"
    
    def test_classify_task_default(self, parallelism):
        """測試任務分類：預設"""
        task = {"objective": "do something"}
        task_type = parallelism.classify_task(task)
        assert task_type == "code_generation"
    
    def test_calculate_parallelism_empty_tasks(self, parallelism):
        """測試空任務清單的並行度"""
        parallelism = parallelism.calculate_parallelism([])
        assert parallelism == 1  # min_parallel
    
    @patch.object(SystemLoadMonitor, 'is_overloaded', return_value=False)
    @patch.object(SystemLoadMonitor, 'get_current_load')
    def test_calculate_parallelism_light_tasks(self, mock_load, mock_overload, parallelism, mock_tasks):
        """測試輕量任務的並行度"""
        mock_load.return_value = {"cpu_percent": 30, "memory_percent": 40, "disk_io_percent": 10}
        
        # 只取輕量任務（web_search + file_write）
        light_tasks = [
            {"task_id": "T001", "objective": "search web"},
            {"task_id": "T002", "objective": "save file"},
        ]
        
        parallelism_val = parallelism.calculate_parallelism(light_tasks)
        assert parallelism_val >= 1
        assert parallelism_val <= 4
    
    @patch.object(SystemLoadMonitor, 'is_overloaded', return_value=True)
    def test_calculate_parallelism_overloaded(self, mock_overload, parallelism):
        """測試過載時降低並行度"""
        tasks = [{"task_id": "T001", "objective": "test"}]
        parallelism_val = parallelism.calculate_parallelism(tasks)
        # 過載時應該降低到 max_parallel // 2
        assert parallelism_val <= 2
    
    def test_get_execution_plan_empty(self, parallelism):
        """測試空任務的執行計畫"""
        plan = parallelism.get_execution_plan([])
        assert plan["parallelism"] == 0
        assert plan["total_tasks"] == 0
    
    @patch.object(SystemLoadMonitor, 'is_overloaded', return_value=False)
    @patch.object(SystemLoadMonitor, 'get_current_load')
    def test_get_execution_plan(self, mock_load, mock_overload, parallelism, mock_tasks):
        """測試執行計畫生成"""
        mock_load.return_value = {"cpu_percent": 30, "memory_percent": 40, "disk_io_percent": 10}
        
        plan = parallelism.get_execution_plan(mock_tasks)
        
        assert "parallelism" in plan
        assert "total_tasks" in plan
        assert "batches" in plan
        assert "batch_count" in plan
        assert "estimated_duration" in plan
        
        assert plan["total_tasks"] == len(mock_tasks)
        assert len(plan["batches"]) > 0
    
    def test_get_task_priorities(self, parallelism, mock_tasks):
        """測試任務優先級排序"""
        prioritized = parallelism.get_task_priorities(mock_tasks)
        
        assert len(prioritized) == len(mock_tasks)
        assert all("priority_score" in p for p in prioritized)
        assert all("task_type" in p for p in prioritized)
        
        # 應該是按優先級排序的
        scores = [p["priority_score"] for p in prioritized]
        assert scores == sorted(scores, reverse=True)
    
    def test_should_throttle_normal(self, parallelism):
        """測試節流判斷（正常負載）"""
        # 正常負載下不應該節流
        with patch.object(parallelism.load_monitor, 'get_current_load') as mock_load:
            mock_load.return_value = {"cpu_percent": 50, "memory_percent": 50}
            assert parallelism.should_throttle() is False
    
    def test_should_throttle_high(self, parallelism):
        """測試節流判斷（高負載）"""
        # 高負載下應該節流
        with patch.object(parallelism.load_monitor, 'get_current_load') as mock_load:
            mock_load.return_value = {"cpu_percent": 95, "memory_percent": 50}
            assert parallelism.should_throttle() is True
    
    def test_get_recommended_delay(self, parallelism):
        """測試推薦延遲時間"""
        with patch.object(parallelism.load_monitor, 'get_current_load') as mock_load:
            # 正常負載無延遲
            mock_load.return_value = {"cpu_percent": 50, "memory_percent": 50}
            delay = parallelism.get_recommended_delay()
            assert delay == 0.0
            
            # 高負載有延遲
            mock_load.return_value = {"cpu_percent": 95, "memory_percent": 50}
            delay = parallelism.get_recommended_delay()
            assert delay >= 1.0


class TestFactoryFunctions:
    """測試工廠函數"""
    
    def test_create_load_monitor(self):
        """測試創建負載監控器"""
        monitor = create_load_monitor({"load_threshold": 0.9})
        assert monitor.load_threshold == 0.9
    
    def test_create_dynamic_parallelism(self):
        """測試創建並行度管理器"""
        parallelism = create_dynamic_parallelism({"max_parallel": 8})
        assert parallelism.max_parallel == 8
    
    def test_create_with_empty_config(self):
        """測試空配置"""
        monitor = create_load_monitor()
        assert monitor.load_threshold == 0.8
        
        parallelism = create_dynamic_parallelism()
        assert parallelism.max_parallel == 4


class TestIntegration:
    """整合測試"""
    
    @patch.object(SystemLoadMonitor, 'is_overloaded', return_value=False)
    @patch.object(SystemLoadMonitor, 'get_current_load')
    def test_full_workflow(self, mock_load, mock_overload):
        """測試完整工作流程"""
        mock_load.return_value = {"cpu_percent": 30, "memory_percent": 40, "disk_io_percent": 10}
        
        # 創建並行度管理器
        parallelism = create_dynamic_parallelism({"max_parallel": 4})
        
        # 準備任務
        tasks = [
            {"task_id": "T001", "objective": "search web"},
            {"task_id": "T002", "objective": "generate code"},
            {"task_id": "T003", "objective": "write test"},
        ]
        
        # 取得執行計畫
        plan = parallelism.get_execution_plan(tasks)
        
        # 驗證計畫
        assert plan["total_tasks"] == 3
        assert plan["parallelism"] >= 1
        assert len(plan["batches"]) > 0
        
        # 取得優先級
        prioritized = parallelism.get_task_priorities(tasks)
        assert len(prioritized) == 3
        
        # 檢查是否需要節流
        should_throttle = parallelism.should_throttle()
        assert isinstance(should_throttle, bool)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
