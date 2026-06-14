import { useEffect, useState, useCallback, useMemo, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { Layout } from '../components/Layout'
import { isAuthenticated } from '../api/client'

interface Session {
  thread_id: string
  timestamp: string
  date: string
  status: string
  summary: string
  skills_used: string[]
  last_sender: string
  iteration_count: number
  outcome: string
}

interface Message {
  type: string
  role: string | null
  content: string
  name: string | null
  id: string | null
}

interface SessionDetail {
  thread_id: string
  outcome: Record<string, unknown>
  summary: Record<string, unknown>
  messages?: Message[]
  cross_memory?: {
    overview: string
    decisions: string
    outcomes: string
    tech_choices: string
    pending: string
  }
}

interface ListMeta {
  total: number
  page: number
  page_size: number
  has_more: boolean
}

const statusBadge: Record<string, string> = {
  success: 'bg-green-100 text-green-700',
  failed: 'bg-red-100 text-red-700',
  working: 'bg-blue-100 text-blue-700',
  cancelled: 'bg-gray-100 text-gray-500',
}

const statusLabel: Record<string, string> = {
  success: '✅ 成功',
  failed: '❌ 失敗',
  working: '🔄 進行中',
  cancelled: '⏹️ 取消',
}

const roleColors: Record<string, string> = {
  user: 'bg-blue-100 text-blue-700',
  assistant: 'bg-green-100 text-green-700',
  system: 'bg-gray-100 text-gray-700',
  tool: 'bg-yellow-100 text-yellow-700',
}

const roleLabels: Record<string, string> = {
  user: '👤 用戶',
  assistant: '🤖 助理',
  system: '⚙️ 系統',
  tool: '🔧 工具',
}

function messageRole(msg: Message): string {
  const type = msg.type?.toLowerCase() || ''
  if (type === 'human' || type === 'usermessage') return 'user'
  if (type === 'ai' || type === 'aimessage') return 'assistant'
  if (type === 'system' || type === 'systemmessage') return 'system'
  if (type === 'tool' || type === 'toolmessage') return 'tool'
  return msg.role || type || 'unknown'
}

function MessageBubble({ msg }: { msg: Message }) {
  const [folded, setFolded] = useState(false)
  const role = messageRole(msg)
  const colorClass = roleColors[role] || 'bg-gray-100 text-gray-700'
  const label = roleLabels[role] || role
  const isToolCall = role === 'tool' || msg.type === 'ToolMessage'

  const content = typeof msg.content === 'string' ? msg.content : JSON.stringify(msg.content, null, 2)
  const isLong = content.length > 500

  return (
    <div className="flex gap-2 items-start">
      <span className={`text-[11px] px-1.5 py-0.5 rounded font-medium whitespace-nowrap mt-0.5 ${colorClass}`}>
        {label}
      </span>
      <div className="flex-1 text-[13px]">
        {isToolCall && msg.name && (
          <span className="text-[#667eea] font-medium mr-1">[{msg.name}]</span>
        )}
        {isLong && folded ? (
          <span>
            <span className="text-[#999]">{content.slice(0, 200)}...</span>
            <button
              onClick={() => setFolded(false)}
              className="ml-2 text-[12px] text-[--color-primary] hover:underline bg-transparent border-0 cursor-pointer"
            >
              展開
            </button>
          </span>
        ) : (
          <span>
            <pre className="whitespace-pre-wrap break-all text-[#333] font-sans" style={{ fontFamily: 'inherit' }}>
              {content}
            </pre>
            {isLong && (
              <button
                onClick={() => setFolded(true)}
                className="mt-1 text-[12px] text-[#999] hover:text-[#667eea] bg-transparent border-0 cursor-pointer"
              >
                摺疊
              </button>
            )}
          </span>
        )}
      </div>
    </div>
  )
}

interface MessageGroup {
  role: string
  messages: Message[]
}

function groupMessages(messages: Message[]): MessageGroup[] {
  const groups: MessageGroup[] = []
  for (const msg of messages) {
    const role = messageRole(msg)
    const last = groups[groups.length - 1]
    if (last && last.role === role && role === 'tool') {
      last.messages.push(msg)
    } else {
      groups.push({ role, messages: [msg] })
    }
  }
  return groups
}

function MessageGroups({ messages }: { messages: Message[] }) {
  const groups = useMemo(() => groupMessages(messages), [messages])
  return (
    <>
      {groups.map((group, gi) => (
        group.role === 'tool' && group.messages.length > 1
          ? <ToolCallGroup key={gi} messages={group.messages} />
          : <MessageBubble key={gi} msg={group.messages[0]} />
      ))}
    </>
  )
}

function ToolCallGroup({ messages }: { messages: Message[] }) {
  const [folded, setFolded] = useState(true)
  return (
    <div className="border border-[#f0e6b8] rounded-lg overflow-hidden">
      <button
        onClick={() => setFolded(v => !v)}
        className="w-full flex items-center justify-between px-3 py-2 bg-[#fffbe6] hover:bg-[#fff3cc] text-left"
      >
        <div className="flex items-center gap-2">
          <span className="text-[11px] px-1.5 py-0.5 rounded font-medium bg-yellow-100 text-yellow-700">🔧 工具</span>
          <span className="text-[13px] text-[#555] font-medium">
            {messages.length} 次工具呼叫
          </span>
          <span className="text-[12px] text-[#999]">
            {folded ? `點擊展開` : `收起`}
          </span>
        </div>
        <span className="text-[#999] text-[13px]">{folded ? '▼' : '▲'}</span>
      </button>
      {!folded && (
        <div className="space-y-2 p-2">
          {messages.map((msg, idx) => (
            <MessageBubble key={idx} msg={msg} />
          ))}
        </div>
      )}
    </div>
  )
}

export function SessionsPage() {
  const navigate = useNavigate()
  const [sessions, setSessions] = useState<Session[]>([])
  const [meta, setMeta] = useState<ListMeta | null>(null)
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<SessionDetail | null>(null)
  const [selectedLoading, setSelectedLoading] = useState(false)
  const [messagesExpanded, setMessagesExpanded] = useState(false)
  const [liveThreads, setLiveThreads] = useState<Set<string>>(new Set())
  const selectedThreadIdRef = useRef<string | null>(null)

  const loadSessions = useCallback(async (pageNum: number = 1, q?: string) => {
    setLoading(true)
    try {
      const params = new URLSearchParams({
        page: String(pageNum),
        page_size: '20',
      })
      if (q) params.set('q', q)
      const res = await fetch(`/api/v1/sessions?${params}`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('token') || ''}` },
      })
      const data = await res.json()
      if (data.success) {
        setSessions(data.data)
        setMeta(data.meta)
        setPage(pageNum)
      }
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!isAuthenticated()) {
      navigate('/login')
      return
    }
    loadSessions(1)
  }, [navigate, loadSessions])

  const fetchLive = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/sessions/live', {
        headers: { Authorization: `Bearer ${localStorage.getItem('token') || ''}` },
      })
      const data = await res.json()
      if (data.success && data.data.live_threads) {
        setLiveThreads(new Set(data.data.live_threads))
      }
    } catch {}
  }, [])

  useEffect(() => {
    fetchLive()
    const id = setInterval(fetchLive, 10000)
    return () => clearInterval(id)
  }, [fetchLive])

  useEffect(() => {
    if (!selected) return
    const id = setInterval(async () => {
      if (!selectedThreadIdRef.current) return
      setSelectedLoading(true)
      try {
        const res = await fetch(`/api/v1/sessions/${selectedThreadIdRef.current}`, {
          headers: { Authorization: `Bearer ${localStorage.getItem('token') || ''}` },
        })
        const data = await res.json()
        if (data.success) setSelected(data.data)
      } catch {} finally {
        setSelectedLoading(false)
      }
    }, 8000)
    return () => clearInterval(id)
  }, [selected])

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault()
    loadSessions(1, search)
  }

  const handlePage = (newPage: number) => {
    loadSessions(newPage, search || undefined)
    setSelected(null)
    selectedThreadIdRef.current = null
  }

  const openSession = async (threadId: string) => {
    const isRefresh = selectedThreadIdRef.current === threadId
    selectedThreadIdRef.current = threadId
    setSelectedLoading(true)
    try {
      const res = await fetch(`/api/v1/sessions/${threadId}`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('token') || ''}` },
      })
      const data = await res.json()
      if (data.success) {
        setSelected(data.data)
        if (!isRefresh) setMessagesExpanded(false)
      }
    } finally {
      setSelectedLoading(false)
    }
  }

  const deleteSession = async (threadId: string) => {
    if (!confirm('確定要刪除這個 session 嗎？')) return
    const res = await fetch(`/api/v1/sessions/${threadId}`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${localStorage.getItem('token') || ''}` },
    })
    const data = await res.json()
    if (data.success) {
      setSelected(null)
      selectedThreadIdRef.current = null
      loadSessions(page, search || undefined)
    }
  }

  const formatTime = (ts: string) => {
    try {
      return new Date(ts).toLocaleString('zh-TW', { hour: '2-digit', minute: '2-digit' })
    } catch {
      return ts
    }
  }

  const formatDate = (ts: string) => {
    try {
      return new Date(ts).toLocaleDateString('zh-TW', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
    } catch {
      return ts
    }
  }

  const renderSummarySection = (title: string, content: unknown) => {
    if (!content) return null
    const items = Array.isArray(content) ? content : []
    if (!items.length) return null
    return (
      <div className="mb-4">
        <h4 className="text-[13px] font-semibold text-[#555] mb-1">{title}</h4>
        <ul className="list-disc list-inside text-[13px] text-[#666] space-y-0.5">
          {items.map((item: string, i: number) => (
            <li key={i}>{item}</li>
          ))}
        </ul>
      </div>
    )
  }

  const renderCrossMemory = (cm: SessionDetail['cross_memory']) => {
    if (!cm) return null
    const parseJson = (str: string) => {
      if (!str) return []
      try { return JSON.parse(str) } catch { return [] }
    }
    return (
      <div className="bg-[#f8f9ff] rounded-lg p-4 mt-3">
        <h3 className="text-[14px] font-semibold text-[--color-primary] mb-3">📚 跨 Session 記憶</h3>
        {cm.overview && (
          <div className="mb-3">
            <p className="text-[13px] text-[#555]">{cm.overview}</p>
          </div>
        )}
        {renderSummarySection('決策', parseJson(cm.decisions))}
        {renderSummarySection('成果', parseJson(cm.outcomes))}
        {renderSummarySection('技術選擇', parseJson(cm.tech_choices))}
        {renderSummarySection('待辦', parseJson(cm.pending))}
      </div>
    )
  }

  return (
    <Layout title="💬 Sessions" onRefresh={() => loadSessions(page, search || undefined)}>
      <form onSubmit={handleSearch} className="flex gap-2 mb-4">
        <input
          type="text"
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder="全文搜索 sessions..."
          className="flex-1 px-3 py-2 text-[13px] border border-[#ddd] rounded-md outline-none focus:border-[--color-primary]"
        />
        <button type="submit" className="px-4 py-2 text-[13px] bg-[--color-primary] text-white rounded-md hover:bg-[--color-primary-hover]">
          搜尋
        </button>
      </form>

      {loading ? (
        <p className="text-center text-[#999] py-[60px]">載入中...</p>
      ) : sessions.length === 0 ? (
        <p className="text-center text-[#999] py-[60px]">尚無 session 記錄</p>
      ) : (
        <>
          <div className="bg-white rounded-[10px] shadow-[0_2px_8px_rgba(0,0,0,.06)] overflow-hidden">
            <table className="w-full">
              <thead>
                <tr className="border-b border-[#eee]">
                  <th className="text-left px-3.5 py-2.5 text-[13px] font-semibold text-[#555] bg-[#f8f9fa]">時間</th>
                  <th className="text-left px-3.5 py-2.5 text-[13px] font-semibold text-[#555] bg-[#f8f9fa]">狀態</th>
                  <th className="text-left px-3.5 py-2.5 text-[13px] font-semibold text-[#555] bg-[#f8f9fa]">Thread ID</th>
                  <th className="text-left px-3.5 py-2.5 text-[13px] font-semibold text-[#555] bg-[#f8f9fa]">摘要</th>
                  <th className="text-left px-3.5 py-2.5 text-[13px] font-semibold text-[#555] bg-[#f8f9fa]">技能</th>
                  <th className="text-left px-3.5 py-2.5 text-[13px] font-semibold text-[#555] bg-[#f8f9fa]">操作</th>
                </tr>
              </thead>
              <tbody>
                {sessions.map(s => {
                    const isLive = liveThreads.has(s.thread_id)
                    return (
                      <tr key={`${s.thread_id}-${s.timestamp}`} className={`hover:bg-[#f8f9ff] border-b border-[#eee] ${isLive ? 'bg-[#f0fff0]' : ''}`}>
                        <td className="px-3.5 py-2.5 text-[12px] text-[#999] whitespace-nowrap">
                          {isLive && <span className="inline-block w-1.5 h-1.5 rounded-full bg-green-500 mr-1 animate-pulse" />}
                          <div>{s.date}</div>
                          <div>{formatTime(s.timestamp)}</div>
                          {isLive && <div className="text-[10px] text-green-600 font-medium">● LIVE</div>}
                        </td>
                        <td className="px-3.5 py-2.5">
                          <span className={`inline-block text-[11px] px-1.5 py-0.5 rounded font-medium ${statusBadge[s.status] || 'bg-gray-100 text-gray-600'}`}>
                            {statusLabel[s.status] || s.status || '未知'}
                          </span>
                        </td>
                        <td className="px-3.5 py-2.5 text-[13px] font-mono text-[#667eea]">{s.thread_id}</td>
                        <td className="px-3.5 py-2.5 text-[13px]">
                          <button
                            onClick={() => openSession(s.thread_id)}
                            className="text-[#333] hover:underline bg-transparent border-0 cursor-pointer text-left line-clamp-2"
                          >
                            {s.summary || '（無摘要）'}
                          </button>
                        </td>
                        <td className="px-3.5 py-2.5">
                          <div className="flex flex-wrap gap-1">
                            {(s.skills_used || []).map(skill => (
                              <span key={skill} className="text-[11px] bg-[#eef] text-[#667eea] px-1.5 py-0.5 rounded">{skill}</span>
                            ))}
                          </div>
                        </td>
                        <td className="px-3.5 py-2.5">
                          <div className="flex gap-2">
                            <button
                              onClick={() => openSession(s.thread_id)}
                              className="text-[12px] text-[--color-primary] hover:underline bg-transparent border-0 cursor-pointer"
                            >
                              詳情
                            </button>
                            <button
                              onClick={() => deleteSession(s.thread_id)}
                              className="text-[12px] text-[#e74c3c] hover:underline bg-transparent border-0 cursor-pointer"
                            >
                              刪除
                            </button>
                          </div>
                        </td>
                      </tr>
                    )
                  })}
              </tbody>
            </table>
          </div>

          {meta && (
            <div className="flex items-center justify-center gap-4 mt-4">
              <button
                onClick={() => handlePage(page - 1)}
                disabled={page <= 1}
                className="px-3 py-1.5 text-[13px] border border-[#ddd] rounded-md bg-white disabled:opacity-40 hover:bg-[#f5f5f5]"
              >
                ← 上一頁
              </button>
              <span className="text-[13px] text-[#666]">
                第 {meta.page} 頁 · 共 {meta.total} 筆
              </span>
              <button
                onClick={() => handlePage(page + 1)}
                disabled={!meta.has_more}
                className="px-3 py-1.5 text-[13px] border border-[#ddd] rounded-md bg-white disabled:opacity-40 hover:bg-[#f5f5f5]"
              >
                下一頁 →
              </button>
            </div>
          )}
        </>
      )}

      {/* Session Detail Modal */}
      {selected && (
        <div className="fixed inset-0 bg-black/40 z-[999] flex items-start justify-center pt-[5%] overflow-y-auto" onClick={() => { setSelected(null); selectedThreadIdRef.current = null; }}>
          <div
            className="bg-white rounded-xl w-[90%] max-w-3xl shadow-[0_8px_40px_rgba(0,0,0,.2)] z-[1000] m-4"
            onClick={e => e.stopPropagation()}
          >
            <div className="flex items-center justify-between px-6 py-4 border-b border-[#eee]">
              <div>
                <h2 className="font-semibold text-[15px]">Session: {selected.thread_id}</h2>
                <p className="text-[12px] text-[#999] mt-0.5">
                  {selected.outcome?.timestamp ? formatDate(selected.outcome.timestamp as string) : ''}
                </p>
              </div>
              <div className="flex items-center gap-2">
                {selected.messages && selected.messages.length > 0 && (
                  <button
                    onClick={() => setMessagesExpanded(v => !v)}
                    className={`px-3 py-1.5 text-[13px] rounded-md border ${
                      messagesExpanded
                        ? 'bg-[--color-primary] text-white border-[--color-primary]'
                        : 'text-[--color-primary] border-[--color-primary] hover:bg-[--color-primary] hover:text-white'
                    }`}
                  >
                    💬 對話紀錄 ({selected.messages.length})
                  </button>
                )}
                <button
                  onClick={() => deleteSession(selected.thread_id)}
                  className="px-3 py-1.5 text-[13px] text-[#e74c3c] border border-[#e74c3c] rounded-md hover:bg-[#fef0f0]"
                >
                  刪除
                </button>
                <button
                  onClick={() => { setSelected(null); selectedThreadIdRef.current = null; }}
                  className="text-[#999] hover:text-[#333] text-xl bg-transparent border-0 cursor-pointer p-1"
                >
                  ✕
                </button>
              </div>
            </div>

            <div className="p-6 overflow-y-auto max-h-[80vh]">
              {/* Outcome */}
              {selected.outcome && (
                <div className="mb-4">
                  <h3 className="text-[14px] font-semibold text-[#555] mb-2">任務結果</h3>
                  <div className="bg-[#f8f9f8] rounded-lg p-3 text-[13px]">
                    <div className="grid grid-cols-2 gap-2 mb-2">
                      <div>狀態: <span className="font-medium">{selected.outcome.status as string}</span></div>
                      <div>結束者: <span className="font-medium">{selected.outcome.finished_by as string}</span></div>
                      <div>迭代: <span className="font-medium">{selected.outcome.iteration_count as number}</span></div>
                      <div>結果: <span className="font-medium">{selected.outcome.outcome as string}</span></div>
                    </div>
                    {(selected.outcome.summary as React.ReactNode) && (
                      <p className="text-[#444]">{selected.outcome.summary as string}</p>
                    )}
                  </div>
                </div>
              )}

              {/* Summary */}
              {selected.summary && (
                <div className="mb-4">
                  <h3 className="text-[14px] font-semibold text-[#555] mb-2">摘要</h3>
                  {String(selected.summary.overview) && (
                    <div className="bg-[#f0f4ff] rounded-lg p-3 mb-3">
                      <p className="text-[13px] text-[#333]">{selected.summary.overview as string}</p>
                    </div>
                  )}
                  {renderSummarySection('決策', selected.summary.decisions)}
                  {renderSummarySection('成果', selected.summary.outcomes)}
                  {renderSummarySection('技術選擇', selected.summary.tech_choices)}
                  {renderSummarySection('待辦', selected.summary.pending)}
                </div>
              )}

              {/* Cross Memory */}
              {selected.cross_memory && renderCrossMemory(selected.cross_memory)}

              {/* Messages */}
              {messagesExpanded && selected.messages && selected.messages.length > 0 && (
                <div className="mt-4">
                  <h3 className="text-[14px] font-semibold text-[#555] mb-3">💬 對話紀錄</h3>
                  <div className="space-y-2">
                    <MessageGroups messages={selected.messages} />
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {selectedLoading && (
        <div className="fixed inset-0 bg-black/20 z-[999] flex items-center justify-center">
          <div className="bg-white rounded-lg p-6 text-[14px] text-[#666]">載入中...</div>
        </div>
      )}
    </Layout>
  )
}