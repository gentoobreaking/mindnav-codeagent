import { useEffect, useState, useCallback, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { Layout } from '../components/Layout'
import { isAuthenticated } from '../api/client'

interface LogEntry {
  timestamp: string
  level: string
  logger: string
  component: string
  message: string
  exception?: string
}

interface FileInfo {
  path: string
  exists: boolean
  size: number
  total_lines: number
}

const levelColors: Record<string, string> = {
  DEBUG: 'text-gray-400',
  INFO: 'text-blue-600',
  WARNING: 'text-yellow-600',
  ERROR: 'text-red-600',
}

const levelBg: Record<string, string> = {
  DEBUG: 'bg-gray-100',
  INFO: 'bg-blue-50',
  WARNING: 'bg-yellow-50',
  ERROR: 'bg-red-50',
}

const LOG_TYPES = [
  { id: 'gateway', label: 'Gateway' },
  { id: 'agent', label: 'Agent' },
  { id: 'errors', label: 'Errors' },
]

const LEVELS = ['ALL', 'DEBUG', 'INFO', 'WARNING', 'ERROR'] as const
const COMPONENTS = ['all', 'gateway', 'agent', 'tools', 'cli', 'cron'] as const
const LINE_OPTIONS = [50, 100, 200, 500] as const

export function LogsPage() {
  const navigate = useNavigate()
  const [logs, setLogs] = useState<LogEntry[]>([])
  const [fileInfo, setFileInfo] = useState<FileInfo | null>(null)
  const [loading, setLoading] = useState(true)
  const [logType, setLogType] = useState('gateway')
  const [level, setLevel] = useState('ALL')
  const [component, setComponent] = useState('all')
  const [lines, setLines] = useState(100)
  const [autoRefresh, setAutoRefresh] = useState(false)
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)

  const loadLogs = useCallback(async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams({
        type: logType,
        level,
        component,
        lines: String(lines),
      })
      const res = await fetch(`/api/v1/logs?${params}`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('token') || ''}` },
      })
      const data = await res.json()
      if (data.success) {
        setLogs(data.data.entries)
        setFileInfo(data.data.file_info)
      }
    } finally {
      setLoading(false)
    }
  }, [logType, level, component, lines])

  useEffect(() => {
    if (!isAuthenticated()) {
      navigate('/login')
      return
    }
    loadLogs()
  }, [navigate, loadLogs])

  useEffect(() => {
    if (autoRefresh) {
      intervalRef.current = setInterval(loadLogs, 3000)
    } else if (intervalRef.current) {
      clearInterval(intervalRef.current)
      intervalRef.current = null
    }
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current)
    }
  }, [autoRefresh, loadLogs])

  const formatTime = (ts: string) => {
    try {
      const d = new Date(ts)
      return d.toLocaleString('zh-TW', {
        month: 'short', day: 'numeric',
        hour: '2-digit', minute: '2-digit', second: '2-digit',
      })
    } catch {
      return ts
    }
  }

  return (
    <Layout title="📋 Logs" onRefresh={loadLogs}>
      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 mb-4">
        {/* Log type tabs */}
        <div className="flex gap-1 bg-[#f0f0f0] rounded-lg p-0.5">
          {LOG_TYPES.map(t => (
            <button
              key={t.id}
              onClick={() => setLogType(t.id)}
              className={`px-3 py-1.5 text-[12px] rounded-md font-medium transition-all ${
                logType === t.id
                  ? 'bg-white text-[#333] shadow-sm'
                  : 'text-[#666] hover:text-[#333]'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {/* Level filter */}
        <select
          value={level}
          onChange={e => setLevel(e.target.value)}
          className="px-2.5 py-1.5 text-[12px] border border-[#ddd] rounded-md outline-none focus:border-[--color-primary] bg-white"
        >
          {LEVELS.map(l => (
            <option key={l} value={l}>{l}</option>
          ))}
        </select>

        {/* Component filter */}
        <select
          value={component}
          onChange={e => setComponent(e.target.value)}
          className="px-2.5 py-1.5 text-[12px] border border-[#ddd] rounded-md outline-none focus:border-[--color-primary] bg-white"
        >
          {COMPONENTS.map(c => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>

        {/* Line count */}
        <select
          value={lines}
          onChange={e => setLines(Number(e.target.value))}
          className="px-2.5 py-1.5 text-[12px] border border-[#ddd] rounded-md outline-none focus:border-[--color-primary] bg-white"
        >
          {LINE_OPTIONS.map(n => (
            <option key={n} value={n}>{n} lines</option>
          ))}
        </select>

        {/* Auto refresh toggle */}
        <button
          onClick={() => setAutoRefresh(v => !v)}
          className={`px-3 py-1.5 text-[12px] rounded-md font-medium border transition-all ${
            autoRefresh
              ? 'bg-green-50 text-green-700 border-green-300'
              : 'text-[#666] border-[#ddd] hover:bg-[#f5f5f5]'
          }`}
        >
          {autoRefresh ? '● Live' : 'Auto'}
        </button>

        {fileInfo && (
          <span className="text-[11px] text-[#999] ml-auto">
            {fileInfo.total_lines} lines · {fileInfo.exists ? `${(fileInfo.size / 1024).toFixed(1)} KB` : 'no file'}
          </span>
        )}
      </div>

      {/* Log entries */}
      {loading && logs.length === 0 ? (
        <p className="text-center text-[#999] py-[60px]">載入中...</p>
      ) : logs.length === 0 ? (
        <p className="text-center text-[#999] py-[60px]">尚無日誌記錄</p>
      ) : (
        <div className="bg-white rounded-[10px] shadow-[0_2px_8px_rgba(0,0,0,.06)] overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-[#eee]">
                  <th className="text-left px-3 py-2 text-[12px] font-semibold text-[#555] bg-[#f8f9fa] whitespace-nowrap w-[160px]">時間</th>
                  <th className="text-left px-3 py-2 text-[12px] font-semibold text-[#555] bg-[#f8f9fa] whitespace-nowrap w-[70px]">等級</th>
                  <th className="text-left px-3 py-2 text-[12px] font-semibold text-[#555] bg-[#f8f9fa] whitespace-nowrap w-[80px]">組件</th>
                  <th className="text-left px-3 py-2 text-[12px] font-semibold text-[#555] bg-[#f8f9fa] whitespace-nowrap w-[120px]">Logger</th>
                  <th className="text-left px-3 py-2 text-[12px] font-semibold text-[#555] bg-[#f8f9fa]">訊息</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((entry, i) => (
                  <tr
                    key={i}
                    className={`hover:bg-[#f8f9ff] border-b border-[#eee] ${levelBg[entry.level] || ''}`}
                  >
                    <td className="px-3 py-1.5 text-[11px] text-[#888] font-mono whitespace-nowrap">
                      {formatTime(entry.timestamp)}
                    </td>
                    <td className="px-3 py-1.5">
                      <span className={`text-[11px] font-semibold ${levelColors[entry.level] || 'text-gray-600'}`}>
                        {entry.level}
                      </span>
                    </td>
                    <td className="px-3 py-1.5">
                      <span className="text-[11px] bg-[#eef] text-[#667eea] px-1.5 py-0.5 rounded">
                        {entry.component}
                      </span>
                    </td>
                    <td className="px-3 py-1.5 text-[11px] text-[#999] font-mono truncate max-w-[120px]" title={entry.logger}>
                      {entry.logger}
                    </td>
                    <td className="px-3 py-1.5">
                      <pre className={`text-[12px] whitespace-pre-wrap break-all font-sans ${
                        entry.level === 'ERROR' ? 'text-red-700' :
                        entry.level === 'WARNING' ? 'text-yellow-700' :
                        entry.level === 'DEBUG' ? 'text-gray-400' :
                        'text-[#333]'
                      }`} style={{ fontFamily: 'inherit' }}>
                        {entry.message}
                        {entry.exception && (
                          <span className="block mt-1 text-red-600 text-[11px]">{entry.exception}</span>
                        )}
                      </pre>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Layout>
  )
}
