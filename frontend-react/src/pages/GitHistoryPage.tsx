import { useEffect, useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { Layout } from '../components/Layout'
import { isAuthenticated } from '../api/client'

interface Commit {
  commit: string
  author: string
  date: string
  subject: string
  refs?: string
}

interface StatusFile {
  file: string
  status: string
}

interface GitStatus {
  branch: string
  clean: boolean
  staged: StatusFile[]
  unstaged: StatusFile[]
  untracked: StatusFile[]
  summary?: string
}

interface Remote {
  name: string
  url: string
  direction: string
}

function shortHash(h: string) { return h ? h.slice(0, 7) : '' }

function formatDate(d: string) {
  try { return new Date(d).toLocaleString('zh-TW') } catch { return d }
}

export function GitHistoryPage() {
  const navigate = useNavigate()
  const [target, setTarget] = useState('mindnav-codeagent')
  const [commits, setCommits] = useState<Commit[]>([])
  const [status, setStatus] = useState<GitStatus | null>(null)
  const [remotes, setRemotes] = useState<Remote[]>([])
  const [loading, setLoading] = useState(true)
  const [diffCommit, setDiffCommit] = useState<string | null>(null)
  const [diffContent, setDiffContent] = useState('')
  const [diffLoading, setDiffLoading] = useState(false)
  const [remoteUrl, setRemoteUrl] = useState('')
  const [remoteName, setRemoteName] = useState('origin')
  const [savingRemote, setSavingRemote] = useState(false)
  const [initLoading, setInitLoading] = useState(false)
  const [message, setMessage] = useState('')
  const [showStatus, setShowStatus] = useState(false)
  const [showRemote, setShowRemote] = useState(false)

  const token = () => localStorage.getItem('token') || ''

  const loadAll = useCallback(async () => {
    setLoading(true)
    setMessage('')
    const [logRes, statusRes, remoteRes] = await Promise.all([
      fetch(`/api/v1/git/${encodeURIComponent(target)}/log?limit=50`, {
        headers: { Authorization: `Bearer ${token()}` },
      }),
      fetch(`/api/v1/git/${encodeURIComponent(target)}/status`, {
        headers: { Authorization: `Bearer ${token()}` },
      }),
      fetch(`/api/v1/git/${encodeURIComponent(target)}/remote`, {
        headers: { Authorization: `Bearer ${token()}` },
      }),
    ])
    const logData = await logRes.json()
    const statusData = await statusRes.json()
    const remoteData = await remoteRes.json()
    if (logData.success) setCommits(logData.data.commits)
    if (statusData.success) setStatus(statusData.data)
    if (remoteData.success && remoteData.data.remotes.length > 0) {
      setRemotes(remoteData.data.remotes)
      const push = remoteData.data.remotes.find((r: Remote) => r.direction === '(push)')
      if (push) { setRemoteUrl(push.url); setRemoteName(push.name) }
    }
    setLoading(false)
  }, [target])

  useEffect(() => {
    if (!isAuthenticated()) { navigate('/login', { replace: true }); return }
    loadAll()
  }, [navigate, loadAll])

  const showDiff = useCallback(async (hash: string) => {
    setDiffCommit(hash)
    setDiffLoading(true)
    try {
      const res = await fetch(`/api/v1/git/${encodeURIComponent(target)}/diff/${hash}`, {
        headers: { Authorization: `Bearer ${token()}` },
      })
      const data = await res.json()
      if (data.success) setDiffContent(data.data.diff)
      else setDiffContent('無法載入 diff')
    } catch { setDiffContent('載入失敗') }
    setDiffLoading(false)
  }, [target])

  const handleInit = useCallback(async () => {
    setInitLoading(true)
    try {
      const res = await fetch(`/api/v1/git/${encodeURIComponent(target)}/init`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token()}`, 'Content-Type': 'application/json' },
      })
      const data = await res.json()
      if (data.success) {
        setMessage('✅ git init 完成')
        loadAll()
      } else {
        setMessage(`❌ ${data.error || '初始化失敗'}`)
      }
    } catch { setMessage('❌ 初始化失敗') }
    setInitLoading(false)
  }, [target, loadAll])

  const handleSaveRemote = useCallback(async () => {
    if (!remoteUrl) return
    setSavingRemote(true)
    try {
      const res = await fetch(`/api/v1/git/${encodeURIComponent(target)}/remote`, {
        method: 'PUT',
        headers: { Authorization: `Bearer ${token()}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: remoteUrl, name: remoteName }),
      })
      const data = await res.json()
      if (data.success) setMessage('✅ remote 已儲存')
      else setMessage(`❌ ${data.error || '儲存失敗'}`)
    } catch { setMessage('❌ 儲存失敗') }
    setSavingRemote(false)
  }, [target, remoteUrl, remoteName])

  if (loading) {
    return (
      <Layout title="📜 Git History" onLogout={() => { localStorage.removeItem('token'); navigate('/login') }}>
        <p className="text-center py-[60px]" style={{ color: 'var(--text-muted)' }}>載入中...</p>
      </Layout>
    )
  }

  return (
    <Layout title="📜 Git History" onRefresh={loadAll} onLogout={() => { localStorage.removeItem('token'); navigate('/login') }}>
      {message && (
        <div className="mb-4 px-4 py-3 rounded-lg text-[13px]" style={{ backgroundColor: message.startsWith('✅') ? '#e8f5e9' : '#ffebee', color: message.startsWith('✅') ? '#2e7d32' : '#c62828' }}>
          {message}
          <button onClick={() => setMessage('')} className="ml-3 text-[11px] opacity-60 bg-transparent border-0 cursor-pointer">✕</button>
        </div>
      )}

      <div className="flex items-center gap-3 mb-5 flex-wrap">
        <span className="text-[13px] font-semibold" style={{ color: 'var(--text-primary)' }}>目標:</span>
        <select value={target} onChange={e => setTarget(e.target.value)}
          className="px-3 py-1.5 text-[13px] border rounded-md"
          style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }}>
          <option value="tasks">📁 ~/Tasks</option>
          <option value="mindnav-codeagent">📁 mindnav-codeagent</option>
          <option value="gold-analysis">📁 gold-analysis</option>
          <option value="cnyes-stock">📁 cnyes-stock</option>
          <option value="kgi-monitor">📁 kgi-monitor</option>
          <option value="md-viewer">📁 md-viewer</option>
          <option value="JARVIS-on-mac">📁 JARVIS-on-mac</option>
        </select>
        <button onClick={() => setShowStatus(v => !v)}
          className="px-3 py-1.5 text-[12px] border rounded-md" style={{ borderColor: 'var(--border-color)', color: 'var(--text-secondary)' }}>
          📊 Status
        </button>
        <button onClick={() => setShowRemote(v => !v)}
          className="px-3 py-1.5 text-[12px] border rounded-md" style={{ borderColor: 'var(--border-color)', color: 'var(--text-secondary)' }}>
          🌐 Remote
        </button>
        <button onClick={handleInit} disabled={initLoading}
          className="px-3 py-1.5 text-[12px] border rounded-md" style={{ borderColor: 'var(--border-color)', color: 'var(--text-secondary)' }}>
          {initLoading ? '初始化中...' : '🚀 git init'}
        </button>
      </div>

      {status && showStatus && (
        <div className="mb-5 border rounded-lg p-4" style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-card)' }}>
          <div className="flex items-center justify-between mb-3">
            <span className="text-[14px] font-semibold" style={{ color: 'var(--text-primary)' }}>
              📊 Git Status — <span className="font-mono">{status.branch}</span>
              {status.clean && <span className="text-green-600 ml-2">✓ clean</span>}
            </span>
          </div>
          {status.staged.length > 0 && (
            <div className="mb-2">
              <div className="text-[11px] font-semibold text-green-700 mb-1">📌 Staged:</div>
              {status.staged.map((f, i) => (
                <div key={i} className="text-[12px] font-mono px-2 py-0.5 rounded mb-0.5" style={{ backgroundColor: '#e8f5e9' }}>
                  <span className="font-bold text-green-700">{f.status}</span> {f.file}
                </div>
              ))}
            </div>
          )}
          {status.unstaged.length > 0 && (
            <div className="mb-2">
              <div className="text-[11px] font-semibold text-orange-700 mb-1">✏️ Unstaged:</div>
              {status.unstaged.map((f, i) => (
                <div key={i} className="text-[12px] font-mono px-2 py-0.5 rounded mb-0.5" style={{ backgroundColor: '#fff3e0' }}>
                  <span className="font-bold text-orange-700">{f.status}</span> {f.file}
                </div>
              ))}
            </div>
          )}
          {status.untracked.length > 0 && (
            <div>
              <div className="text-[11px] font-semibold text-red-700 mb-1">❓ Untracked:</div>
              {status.untracked.map((f, i) => (
                <div key={i} className="text-[12px] font-mono px-2 py-0.5 rounded mb-0.5" style={{ backgroundColor: '#ffebee' }}>
                  {f.file}
                </div>
              ))}
            </div>
          )}
          {status.clean && <p className="text-[12px]" style={{ color: 'var(--text-muted)' }}>乾淨的工作區，無任何變更</p>}
        </div>
      )}

      {remotes.length > 0 && showRemote && (
        <div className="mb-5 border rounded-lg p-4" style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-card)' }}>
          <div className="text-[14px] font-semibold mb-3" style={{ color: 'var(--text-primary)' }}>🌐 Remote</div>
          {remotes.map((r, i) => (
            <div key={i} className="text-[12px] font-mono mb-1 px-2 py-1 rounded" style={{ backgroundColor: 'var(--bg-input)' }}>
              <span className="font-bold">{r.name}</span> {r.url} <span className="opacity-50">({r.direction})</span>
            </div>
          ))}
        </div>
      )}

      {showRemote && (
        <div className="mb-5 border rounded-lg p-4" style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-card)' }}>
          <div className="text-[13px] font-semibold mb-2" style={{ color: 'var(--text-primary)' }}>設定 Remote</div>
          <div className="flex items-center gap-2 flex-wrap">
            <input placeholder="remote name" value={remoteName} onChange={e => setRemoteName(e.target.value)}
              className="px-2 py-1 text-[12px] border rounded w-20" style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }} />
            <input placeholder="https://github.com/user/repo.git" value={remoteUrl} onChange={e => setRemoteUrl(e.target.value)}
              className="px-2 py-1 text-[12px] border rounded flex-1 min-w-[200px]" style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }} />
            <button onClick={handleSaveRemote} disabled={savingRemote || !remoteUrl}
              className="px-3 py-1 text-[12px] rounded-md text-white disabled:opacity-50" style={{ backgroundColor: 'var(--color-primary)' }}>
              {savingRemote ? '儲存中...' : '💾 儲存'}
            </button>
          </div>
        </div>
      )}

      <div className="mb-3 text-[12px]" style={{ color: 'var(--text-muted)' }}>
        共 {commits.length} 個 commits
      </div>

      {commits.length === 0 ? (
        <div className="text-center py-20" style={{ color: 'var(--text-muted)' }}>
          <p className="text-[15px]">尚無 commit 記錄</p>
          <button onClick={handleInit} className="mt-2 px-4 py-2 text-[13px] rounded-md text-white" style={{ backgroundColor: 'var(--color-primary)' }}>
            初始化 git repo
          </button>
        </div>
      ) : (
        <div className="space-y-1">
          {commits.map(c => (
            <div key={c.commit} className="border rounded-lg overflow-hidden" style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-card)' }}>
              <button onClick={() => showDiff(c.commit)}
                className="w-full flex items-center gap-3 px-4 py-2.5 text-left hover:opacity-80 transition-all">
                <span className="text-[11px] font-mono font-bold" style={{ color: 'var(--color-primary)' }}>{shortHash(c.commit)}</span>
                <span className="text-[12px] flex-1 truncate" style={{ color: 'var(--text-primary)' }}>{c.subject}</span>
                <span className="text-[11px] hidden sm:inline" style={{ color: 'var(--text-muted)' }}>{c.author}</span>
                <span className="text-[11px] shrink-0" style={{ color: 'var(--text-muted)' }}>{formatDate(c.date)}</span>
                <span className="text-[11px] opacity-50" style={{ color: 'var(--text-secondary)' }}>{diffCommit === c.commit ? '▲' : '▼'}</span>
              </button>
              {diffCommit === c.commit && (
                <div className="border-t" style={{ borderColor: 'var(--border-color)' }}>
                  <pre className="px-4 py-3 text-[12px] leading-relaxed overflow-x-auto max-h-[500px] overflow-y-auto font-mono"
                    style={{ color: 'var(--text-secondary)', backgroundColor: 'var(--bg-input)' }}>
                    {diffLoading ? '載入中...' : diffContent || '無 diff 內容'}
                  </pre>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </Layout>
  )
}
