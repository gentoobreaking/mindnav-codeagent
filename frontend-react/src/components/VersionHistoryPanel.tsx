import { useState, useEffect } from 'react'
import axios from 'axios'

interface VersionInfo {
  version_id: string
  timestamp: string
  author: string
  size: number
  preview: string
}

interface DiffResult {
  diff_text: string
  additions: number
  deletions: number
}

interface Props {
  role: string
  filename: string
  onClose?: () => void
}

export function VersionHistoryPanel({ role, filename, onClose }: Props) {
  const [versions, setVersions] = useState<VersionInfo[]>([])
  const [selectedV1, setSelectedV1] = useState<string>('')
  const [selectedV2, setSelectedV2] = useState<string>('')
  const [diffResult, setDiffResult] = useState<DiffResult | null>(null)
  const [loading, setLoading] = useState(true)
  const [compareLoading, setCompareLoading] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)
  const [rollbackVer, setRollbackVer] = useState('')

  useEffect(() => {
    loadVersions()
  }, [role, filename])

  async function loadVersions() {
    setLoading(true)
    try {
      const res = await axios.get(`/api/roles/${role}/files/${filename}/history`)
      setVersions(res.data.versions || [])
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }

  async function compareVersions() {
    if (!selectedV1 || !selectedV2) return
    setCompareLoading(true)
    try {
      const res = await axios.get(
        `/api/roles/${role}/files/${filename}/diff?v1=${selectedV1}&v2=${selectedV2}`
      )
      setDiffResult(res.data)
    } catch (e) {
      console.error(e)
    } finally {
      setCompareLoading(false)
    }
  }

  async function rollback(versionId: string) {
    try {
      await axios.post(`/api/roles/${role}/files/${filename}/rollback/${versionId}`)
      alert('回滾成功')
      setShowConfirm(false)
      loadVersions()
    } catch (e) {
      alert('回滾失敗')
    }
  }

  if (loading) {
    return <div className="p-4">載入中...</div>
  }

  return (
    <div className="bg-gray-800 rounded-lg p-4">
      {/* Header */}
      <div className="flex justify-between items-center mb-4">
        <h3 className="text-lg font-semibold">版本歷史 - {filename}</h3>
        <button onClick={onClose} className="text-gray-400 hover:text-white">✕</button>
      </div>

      {/* Version List */}
      {versions.length === 0 ? (
        <p className="text-gray-400">尚無版本紀錄</p>
      ) : (
        <div className="space-y-2 mb-4">
          {versions.map((v) => (
            <div
              key={v.version_id}
              className="bg-gray-700 rounded p-3 flex justify-between items-center"
            >
              <div>
                <div className="font-mono text-sm">{v.timestamp}</div>
                <div className="text-xs text-gray-400">{v.size} bytes</div>
              </div>
              <button
                onClick={() => { setRollbackVer(v.version_id); setShowConfirm(true) }}
                className="px-3 py-1 bg-red-600 hover:bg-red-700 rounded text-sm"
              >
                回滾
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Compare Section */}
      <div className="border-t border-gray-700 pt-4 mt-4">
        <h4 className="font-semibold mb-2">版本對比</h4>
        <div className="flex gap-2 mb-2">
          <select
            value={selectedV1}
            onChange={(e) => setSelectedV1(e.target.value)}
            className="flex-1 bg-gray-700 rounded px-3 py-2"
          >
            <option value="">選擇版本1</option>
            {versions.map((v) => (
              <option key={v.version_id} value={v.version_id}>
                {v.timestamp}
              </option>
            ))}
          </select>
          <select
            value={selectedV2}
            onChange={(e) => setSelectedV2(e.target.value)}
            className="flex-1 bg-gray-700 rounded px-3 py-2"
          >
            <option value="">選擇版本2</option>
            {versions.map((v) => (
              <option key={v.version_id} value={v.version_id}>
                {v.timestamp}
              </option>
            ))}
          </select>
          <button
            onClick={compareVersions}
            disabled={!selectedV1 || !selectedV2 || compareLoading}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded"
          >
            {compareLoading ? '...' : '對比'}
          </button>
        </div>

        {/* Diff Result */}
        {diffResult && (
          <div className="bg-gray-900 rounded p-3 font-mono text-xs overflow-auto max-h-60">
            <pre className="text-green-400">{diffResult.diff_text || '無差異'}</pre>
            <div className="mt-2 text-sm">
              <span className="text-green-400">+{diffResult.additions}</span>
              {' '}
              <span className="text-red-400">-{diffResult.deletions}</span>
            </div>
          </div>
        )}
      </div>

      {/* Confirm Dialog */}
      {showConfirm && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
          <div className="bg-gray-800 rounded-lg p-6 max-w-sm">
            <h4 className="text-lg font-semibold mb-4">確認回滾</h4>
            <p className="text-gray-300 mb-4">
              確定要回滾到版本 {rollbackVer} 嗎？
            </p>
            <div className="flex gap-2 justify-end">
              <button
                onClick={() => setShowConfirm(false)}
                className="px-4 py-2 bg-gray-600 rounded"
              >
                取消
              </button>
              <button
                onClick={() => rollback(rollbackVer)}
                className="px-4 py-2 bg-red-600 hover:bg-red-700 rounded"
              >
                確認回滾
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
