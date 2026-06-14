"""
角色檔案 API 測試
"""

import pytest
import os
import tempfile
import shutil
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from frontend_api.app import app


@pytest.fixture
def test_config_dir(tmp_path):
    """建立測試用配置目錄"""
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    
    # 建立測試角色目錄
    for role in ["coder", "pm", "qa"]:
        role_dir = config_dir / role
        role_dir.mkdir()
        
        # 建立測試檔案
        (role_dir / "SOUL.md").write_text(f"# {role.upper()} SOUL\n\nTest content.")
        (role_dir / "TOOLS.md").write_text(f"# {role.upper()} TOOLS\n\n- gh\n- pytest")
    
    return config_dir


@pytest.fixture
def client(test_config_dir):
    """建立測試客戶端"""
    # 暫時替換 CONFIG_DIR
    import frontend_api.routers.role_files as role_files_module
    original_dir = role_files_module.CONFIG_DIR
    
    role_files_module.CONFIG_DIR = str(test_config_dir)
    
    with TestClient(app) as client:
        yield client
    
    # 恢復原始目錄
    role_files_module.CONFIG_DIR = original_dir


class TestListRoles:
    """測試列出角色"""
    
    def test_list_roles_success(self, client):
        """測試成功列出角色"""
        response = client.get("/api/roles")
        
        assert response.status_code == 200
        data = response.json()
        assert "roles" in data
        assert "total" in data
        
    def test_list_roles_contains_expected(self, client):
        """測試角色列表包含預期角色"""
        response = client.get("/api/roles")
        data = response.json()
        
        role_names = [r["name"] for r in data["roles"]]
        assert "coder" in role_names
        assert "pm" in role_names


class TestListRoleFiles:
    """測試列出角色檔案"""
    
    def test_list_files_success(self, client):
        """測試成功列出檔案"""
        response = client.get("/api/roles/coder/files")
        
        assert response.status_code == 200
        data = response.json()
        assert data["role"] == "coder"
        assert "files" in data
        
    def test_list_files_not_found(self, client):
        """測試角色不存在"""
        response = client.get("/api/roles/nonexistent/files")
        
        assert response.status_code == 404
        
    def test_list_files_includes_md(self, client):
        """測試只包含 .md 檔案"""
        response = client.get("/api/roles/coder/files")
        data = response.json()
        
        for f in data["files"]:
            if f["exists"]:
                assert f["name"].endswith(".md")


class TestGetRoleFile:
    """測試取得角色檔案"""
    
    def test_get_file_success(self, client):
        """測試成功取得檔案"""
        response = client.get("/api/roles/coder/files/SOUL.md")
        
        assert response.status_code == 200
        data = response.json()
        assert data["role"] == "coder"
        assert data["filename"] == "SOUL.md"
        assert "content" in data
        
    def test_get_file_not_found(self, client):
        """測試檔案不存在"""
        response = client.get("/api/roles/coder/files/nonexistent.md")
        
        assert response.status_code == 404
        
    def test_get_file_role_not_found(self, client):
        """測試角色不存在"""
        response = client.get("/api/roles/nonexistent/files/SOUL.md")
        
        assert response.status_code == 404
        
    def test_get_file_invalid_extension(self, client):
        """測試無效檔案副檔名"""
        response = client.get("/api/roles/coder/files/test.txt")
        
        assert response.status_code == 400


class TestUpdateRoleFile:
    """測試更新角色檔案"""
    
    def test_update_file_success(self, client, test_config_dir):
        """測試成功更新檔案"""
        new_content = "# Updated Content\n\nNew test content."
        
        response = client.put(
            "/api/roles/coder/files/SOUL.md",
            json={"content": new_content}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "File updated successfully"
        
        # 驗證檔案內容
        file_path = test_config_dir / "coder" / "SOUL.md"
        assert file_path.read_text() == new_content
        
    def test_update_creates_backup(self, client, test_config_dir):
        """測試更新時建立備份"""
        original_content = (test_config_dir / "coder" / "SOUL.md").read_text()
        
        response = client.put(
            "/api/roles/coder/files/SOUL.md",
            json={"content": "# New Content"}
        )
        
        assert response.status_code == 200
        assert response.json()["backup_created"] is True
        
        # 驗證備份
        backup_path = test_config_dir / "coder" / "SOUL.md.bak"
        assert backup_path.exists()
        assert backup_path.read_text() == original_content
        
    def test_update_invalid_extension(self, client):
        """測試更新無效副檔名"""
        response = client.put(
            "/api/roles/coder/files/test.txt",
            json={"content": "test"}
        )
        
        assert response.status_code == 400


class TestResetRoleFile:
    """測試重置角色檔案"""
    
    def test_reset_success(self, client, test_config_dir):
        """測試成功重置檔案"""
        # 先更新檔案（建立備份）
        client.put(
            "/api/roles/coder/files/SOUL.md",
            json={"content": "# Modified"}
        )
        
        # 重置
        response = client.post("/api/roles/coder/files/SOUL.md/reset")
        
        assert response.status_code == 200
        assert "reset to backup" in response.json()["message"].lower()
        
    def test_reset_no_backup(self, client):
        """測試無備份時重置"""
        response = client.post("/api/roles/coder/files/TOOLS.md/reset")
        
        assert response.status_code == 404


class TestDeleteRoleFile:
    """測試刪除角色檔案"""
    
    def test_delete_success(self, client, test_config_dir):
        """測試成功刪除檔案"""
        response = client.delete("/api/roles/coder/files/TOOLS.md")
        
        assert response.status_code == 200
        
        # 驗證檔案已刪除
        file_path = test_config_dir / "coder" / "TOOLS.md"
        assert not file_path.exists()
        
    def test_delete_not_found(self, client):
        """測試刪除不存在的檔案"""
        response = client.delete("/api/roles/coder/files/nonexistent.md")
        
        assert response.status_code == 404


class TestGetBackup:
    """測試取得備份"""
    
    def test_get_backup_success(self, client, test_config_dir):
        """測試成功取得備份"""
        # 先建立備份
        client.put(
            "/api/roles/coder/files/SOUL.md",
            json={"content": "# Modified"}
        )
        
        response = client.get("/api/roles/coder/files/SOUL.md/backup")
        
        assert response.status_code == 200
        assert "content" in response.json()
        
    def test_get_backup_not_found(self, client):
        """測試備份不存在"""
        response = client.get("/api/roles/coder/files/SOUL.md/backup")
        
        assert response.status_code == 404


class TestGetDiff:
    """測試取得差異"""
    
    def test_get_diff_success(self, client, test_config_dir):
        """測試成功取得差異"""
        # 修改檔案並建立備份
        original = (test_config_dir / "coder" / "SOUL.md").read_text()
        client.put(
            "/api/roles/coder/files/SOUL.md",
            json={"content": "# Modified Content"}
        )
        
        response = client.get("/api/roles/coder/files/SOUL.md/diff")
        
        assert response.status_code == 200
        data = response.json()
        assert "current_lines" in data
        assert "backup_lines" in data
        assert data["changed"] is True
        
    def test_get_diff_no_backup(self, client):
        """測試無備份時取得差異"""
        response = client.get("/api/roles/coder/files/SOUL.md/diff")
        
        assert response.status_code == 404


class TestDefaultTemplates:
    """測試預設模板"""
    
    def test_get_file_returns_template_if_not_exists(self, client):
        """測試檔案不存在時返回模板"""
        # BOOTSTRAP.md 應該不存在
        response = client.get("/api/roles/coder/files/BOOTSTRAP.md")
        
        # 應該返回預設模板
        assert response.status_code == 200
        data = response.json()
        assert data["is_default"] is True
        assert "BOOTSTRAP" in data["content"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
