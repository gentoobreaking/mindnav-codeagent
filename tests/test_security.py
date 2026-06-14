import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
from engine.security import SafeShell


class TestSafeShellWhitelist(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.shell = SafeShell(allowed_dir=self.tempdir)

    def test_ls_allowed(self):
        result = self.shell.run("ls")
        self.assertNotIn("安全警告", result)

    def test_unknown_command_blocked(self):
        result = self.shell.run("curl http://evil.com")
        self.assertIn("安全警告", result)
        self.assertIn("不在白名單", result)

    def test_destructive_rm_blocked(self):
        result = self.shell.run("rm -rf /")
        self.assertIn("安全警告", result)

    def test_destructive_mkfs_blocked(self):
        result = self.shell.run("mkfs.ext4 /dev/sda")
        self.assertIn("安全警告", result)

    def test_destructive_dd_blocked(self):
        result = self.shell.run("dd if=/dev/zero of=/dev/sda")
        self.assertIn("安全警告", result)

    def test_destructive_chmod_blocked(self):
        result = self.shell.run("chmod 777 /etc/shadow")
        self.assertIn("安全警告", result)

    def test_destructive_sudo_blocked(self):
        result = self.shell.run("sudo rm -rf /")
        self.assertIn("安全警告", result)

    def test_empty_command_blocked(self):
        result = self.shell.run("")
        self.assertIn("安全警告", result)

    def test_whitespace_command_blocked(self):
        result = self.shell.run("   ")
        self.assertIn("安全警告", result)


class TestSafeShellPathInjection(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.shell = SafeShell(allowed_dir=self.tempdir)

    def test_absolute_path_blocked(self):
        result = self.shell.run("cat /etc/passwd")
        self.assertIn("安全警告", result)
        self.assertIn("絕對路徑", result)

    def test_path_traversal_blocked(self):
        result = self.shell.run("cat ../../etc/passwd")
        self.assertIn("安全警告", result)
        self.assertIn("目錄跳脫", result)


class TestSafeShellInjection(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.shell = SafeShell(allowed_dir=self.tempdir)

    def test_semicolon_injection_blocked(self):
        result = self.shell.run("ls; rm -rf /")
        self.assertIn("安全警告", result)
        self.assertIn("分號", result)

    def test_pipe_injection_blocked(self):
        result = self.shell.run("ls | cat /etc/passwd")
        self.assertIn("安全警告", result)
        self.assertIn("管線", result)

    def test_subshell_injection_blocked(self):
        result = self.shell.run("ls $(whoami)")
        self.assertIn("安全警告", result)
        self.assertIn("$(", result)

    def test_backtick_injection_blocked(self):
        result = self.shell.run("ls `whoami`")
        self.assertIn("安全警告", result)
        self.assertIn("反引號", result)

    def test_and_injection_blocked(self):
        result = self.shell.run("ls && echo pwned")
        self.assertIn("安全警告", result)
        self.assertIn("&&", result)

    def test_or_injection_blocked(self):
        result = self.shell.run("ls || echo pwned")
        self.assertIn("安全警告", result)

    def test_curly_injection_blocked(self):
        result = self.shell.run("echo ${HOME}")
        self.assertIn("安全警告", result)


class TestSafeShellGit(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.old_cwd = os.getcwd()
        os.chdir(self.tempdir)
        os.system("git init -q")
        os.system('git config user.email "test@test.com"')
        os.system('git config user.name "Test"')
        self.shell = SafeShell(allowed_dir=self.tempdir, whitelist=["git status", "git diff", "git log", "git add", "git commit", "git init", "git config"])

    def tearDown(self):
        os.chdir(self.old_cwd)

    def test_git_status_allowed(self):
        result = self.shell.run("git status")
        self.assertNotIn("安全警告", result)

    def test_git_unknown_subcommand_blocked(self):
        result = self.shell.run("git push --force")
        self.assertIn("安全警告", result)
        self.assertIn("子指令", result)

    def test_git_commit_with_special_message(self):
        import shlex
        msg = "user's changes with 'quotes'"
        cmd = f"git commit --allow-empty -m {shlex.quote(msg)}"
        result = self.shell.run(cmd)
        # git commit may fail with no repo setup, but should not be blocked by safety
        self.assertNotIn("安全警告", result)

    def test_git_add_allowed(self):
        result = self.shell.run("git add .")
        self.assertNotIn("安全警告", result)


class TestSafeShellSubprocess(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.shell = SafeShell(allowed_dir=self.tempdir)

    def test_shell_is_false(self):
        import subprocess
        orig = subprocess.run
        called_with = []

        def tracking_run(*args, **kwargs):
            called_with.append((args, kwargs))
            return subprocess.CompletedProcess(args[0] if args else [], 0, b"", b"")

        from unittest.mock import patch
        with patch("subprocess.run", tracking_run):
            self.shell.run("ls -la")

        self.assertTrue(len(called_with) > 0)
        for args, kwargs in called_with:
            self.assertIs(kwargs.get("shell"), False,
                          "subprocess.run should use shell=False")
            if args:
                cmd = args[0] if isinstance(args[0], list) else kwargs.get("args", [])
                self.assertIsInstance(cmd, list,
                                      "Command should be a list, not a string")


if __name__ == "__main__":
    unittest.main()
