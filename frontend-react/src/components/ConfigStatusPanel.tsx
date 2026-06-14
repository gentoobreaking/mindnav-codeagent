/**
 * 配置檔載入狀態面板
 * 
 * 顯示各角色的配置檔讀取狀態燈號。
 */

import React, { useState, useEffect } from 'react';
import axios from 'axios';

// Types
interface ConfigFile {
  name: string;
  loaded: boolean;
  size: number;
  path: string;
  last_modified?: string;
}

interface RoleStatus {
  role: string;
  global_policy_loaded: boolean;
  files: ConfigFile[];
  total_files: number;
  loaded_files: number;
}

interface ApiResponse {
  roles: RoleStatus[];
  global_config_status: ConfigFile[];
  timestamp: string;
}

// 角色中文名稱
const ROLE_NAMES: Record<string, string> = {
  po: '產品負責人',
  pm: '專案經理',
  architect: '架構師',
  coder: '工程師',
  security: '安全專家',
  qa: '品質工程師',
  doc: '技術寫手',
  researcher: '研究者',
  devops: '運維工程師',
};

// 檔案顯示名稱
const FILE_DISPLAY_NAMES: Record<string, string> = {
  'SOUL.md': 'SOUL',
  'TOOLS.md': 'TOOLS',
  'USER.md': 'USER',
  'BOOTSTRAP.md': 'BOOTSTRAP',
  'AGENTS.md': 'AGENTS',
  'IDENTITY.md': 'IDENTITY',
  'MEMORY.md': 'MEMORY',
  'HEARTBEAT.md': 'HEARTBEAT',
};

export const ConfigStatusPanel: React.FC = () => {
  const [data, setData] = useState<ApiResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedRole, setSelectedRole] = useState<string | null>(null);

  useEffect(() => {
    fetchStatus();
  }, []);

  const fetchStatus = async () => {
    try {
      setLoading(true);
      const res = await axios.get<ApiResponse>('/api/config/status');
      setData(res.data);
      setError(null);
    } catch (err) {
      setError('Failed to load config status');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  // 獲取狀態燈號
  const getStatusIcon = (loaded: boolean): string => loaded ? '🟢' : '🔴';

  // 獲取总体状态图标
  const getOverallStatus = (role: RoleStatus): string => {
    if (role.loaded_files === role.total_files && role.global_policy_loaded) return '🟢';
    if (role.loaded_files === 0) return '🔴';
    return '🟡';
  };

  // 加载状态显示文字
  const getStatusText = (role: RoleStatus): string => {
    if (role.loaded_files === role.total_files && role.global_policy_loaded) return '已載入';
    if (role.loaded_files === 0) return '未載入';
    return '部分載入';
  };

  if (loading) {
    return (
      <div className="config-status-panel loading">
        <p>載入中...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="config-status-panel error">
        <p>❌ {error}</p>
        <button onClick={fetchStatus}>重試</button>
      </div>
    );
  }

  if (!data) return null;

  return (
    <div className="config-status-panel">
      <div className="panel-header">
        <h2>⚙️ 配置檔載入狀態</h2>
        <span className="timestamp">上次更新: {new Date(data.timestamp).toLocaleString()}</span>
      </div>

      {/* Global Config Status */}
      <div className="global-config">
        <h3>🌍 Global 配置</h3>
        <div className="config-files">
          {data.global_config_status.map(file => (
            <span key={file.name} className={`file-badge ${file.loaded ? 'loaded' : 'not-loaded'}`}>
              {getStatusIcon(file.loaded)} {file.name}
            </span>
          ))}
        </div>
      </div>

      {/* Roles Overview Table */}
      <div className="roles-overview">
        <h3>👥 角色配置狀態</h3>
        <table className="status-table">
          <thead>
            <tr>
              <th>狀態</th>
              <th>角色</th>
              <th>已載入/總數</th>
              <th>狀態說明</th>
            </tr>
          </thead>
          <tbody>
            {data.roles.map(role => (
              <tr 
                key={role.role} 
                onClick={() => setSelectedRole(selectedRole === role.role ? null : role.role)}
                className={`role-row ${selectedRole === role.role ? 'selected' : ''}`}
              >
                <td className="status-icon">{getOverallStatus(role)}</td>
                <td>{ROLE_NAMES[role.role] || role.role}</td>
                <td>{role.loaded_files}/{role.total_files}</td>
                <td>{getStatusText(role)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Selected Role Detail */}
      {selectedRole && data.roles.find(r => r.role === selectedRole) && (
        <div className="role-detail">
          <h3>
            {getOverallStatus(data.roles.find(r => r.role === selectedRole)!)} {' '}
            {ROLE_NAMES[selectedRole]} 配置檔
          </h3>
          <table className="detail-table">
            <thead>
              <tr>
                <th>檔案</th>
                <th>狀態</th>
                <th>大小</th>
                <th>最後修改</th>
              </tr>
            </thead>
            <tbody>
              {data.roles.find(r => r.role === selectedRole)!.files.map(file => (
                <tr key={file.name} className={file.loaded ? 'loaded' : 'not-loaded'}>
                  <td>{FILE_DISPLAY_NAMES[file.name] || file.name}</td>
                  <td>{getStatusIcon(file.loaded)}</td>
                  <td>{file.size > 0 ? `${file.size} B` : '-'}</td>
                  <td>{file.last_modified || '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};