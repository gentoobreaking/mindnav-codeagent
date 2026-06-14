import yaml
import subprocess
import importlib
import logging
from engine.config_loader import ConfigLoader

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class SystemVerifier:
    def __init__(self):
        self.config = ConfigLoader.load_config(config_name="verification_list.yaml")
        self.results = {}

    def _run_command(self, cmd):
        try:
            res = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
            return res.stdout + res.stderr
        except Exception as e:
            return str(e)

    def _run_module_check(self, check_path: str, method: str, expected) -> bool:
        try:
            module = importlib.import_module(check_path)
            func = getattr(module, method, None)
            if func is None:
                logger.warning(f"{check_path} 中無 {method} 方法")
                return False
            result = func()
            if expected is True or expected is False:
                return result is expected
            return result == expected
        except Exception as e:
            logger.error(f"模組檢查失敗 {check_path}.{method}: {e}")
            return False

    def run_all(self):
        print("🔍 開始全系統功能驗證...")
        for key, task in self.config.get('verifications', {}).items():
            print(f"正在驗證: {task['name']}...", end=" ")
            if 'command' in task:
                result = self._run_command(task['command'])
                self.results[key] = task['expected'] in result
            elif 'check' in task:
                self.results[key] = self._run_module_check(
                    task['check'], task['method'], task.get('expected', True)
                )
            else:
                self.results[key] = False
            icon = "✅" if self.results[key] is True else "❌"
            print(icon)
        self._generate_report()

    def _generate_report(self):
        os.makedirs("projects/mindnav/logs", exist_ok=True)
        with open("projects/mindnav/logs/verification_report.md", "w") as f:
            f.write("# 系統驗證報告\n\n")
            f.write(f"- 執行時間: 2026-05-16\n")
            f.write(f"- 驗證項目數: {len(self.results)}\n\n")
            for key, status in self.results.items():
                icon = "✅" if status is True else "❌"
                f.write(f"- {key}: {icon}\n")
        print("📝 驗證報告已產生: projects/mindnav/logs/verification_report.md")

if __name__ == "__main__":
    import os
    verifier = SystemVerifier()
    verifier.run_all()
