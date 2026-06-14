import asyncio
import os
import tempfile
import shutil
import unittest
from engine.tools.file_tool import read_file, write_file, edit_file, apply_patch


class TestFileTools(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.old_cwd = os.getcwd()
        os.chdir(self.tempdir)
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.read_file = read_file
        self.write_file = write_file
        self.edit_file = edit_file
        self.apply_patch = apply_patch

    def tearDown(self):
        self.loop.close()
        os.chdir(self.old_cwd)
        shutil.rmtree(self.tempdir)

    def _run(self, tool, **kwargs):
        return self.loop.run_until_complete(tool.ainvoke(kwargs))

    def test_write_and_read_file(self):
        result = self._run(self.write_file, path="test.txt", content="hello world")
        self.assertIn("已寫入", result)

        result = self._run(self.read_file, path="test.txt")
        self.assertIn("hello world", result)

    def test_read_file_with_offset_limit(self):
        self._run(self.write_file, path="lines.txt", content="a\nb\nc\nd\ne\n")
        result = self._run(self.read_file, path="lines.txt", offset=2, limit=3)
        self.assertIn("b", result)
        self.assertIn("c", result)
        self.assertIn("d", result)
        self.assertNotIn("a", result)
        self.assertNotIn("e", result)

    def test_edit_file(self):
        self._run(self.write_file, path="edit.txt", content="foo bar baz")
        result = self._run(self.edit_file, path="edit.txt", old_string="bar", new_string="qux")
        self.assertIn("已編輯", result)

        content = self._run(self.read_file, path="edit.txt")
        self.assertIn("foo qux baz", content)

    def test_edit_file_replace_all(self):
        self._run(self.write_file, path="replace.txt", content="x x x")
        self._run(self.edit_file, path="replace.txt", old_string="x", new_string="y", replace_all=True)
        content = self._run(self.read_file, path="replace.txt")
        self.assertIn("y y y", content)

    def test_edit_file_not_found(self):
        result = self._run(self.edit_file, path="nope.txt", old_string="a", new_string="b")
        self.assertIn("錯誤", result)
        self.assertIn("不存在", result)

    def test_edit_string_not_found(self):
        self._run(self.write_file, path="nomatch.txt", content="hello")
        result = self._run(self.edit_file, path="nomatch.txt", old_string="zzz", new_string="yyy")
        self.assertIn("錯誤", result)
        self.assertIn("找不到", result)

    def test_write_in_git_blocked(self):
        with self.assertRaises(PermissionError):
            self._run(self.write_file, path=".git/config", content="evil")

    def test_write_sensitive_env_blocked(self):
        with self.assertRaises(PermissionError):
            self._run(self.write_file, path=".env", content="KEY=value")

    def test_write_sensitive_env_local_blocked(self):
        with self.assertRaises(PermissionError):
            self._run(self.write_file, path=".env.local", content="KEY=value")

    def test_path_traversal_blocked(self):
        with self.assertRaises(PermissionError):
            self._run(self.write_file, path="../../evil.txt", content="pwned")

    def test_apply_patch(self):
        self._run(self.write_file, path="patch_test.txt", content="line1\nline2\nline3\n")
        patch_content = "@@ -1,3 +1,3 @@\n line1\n-line2\n+modified2\n line3\n"
        result = self._run(self.apply_patch, path="patch_test.txt", patch_content=patch_content)
        self.assertIn("已套用", result)
        content = self._run(self.read_file, path="patch_test.txt")
        self.assertIn("modified2", content)


if __name__ == "__main__":
    unittest.main()
