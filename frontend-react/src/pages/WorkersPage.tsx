import { useEffect, useState, useCallback, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { Layout } from '../components/Layout'
import { isAuthenticated } from '../api/client'

interface WorkerOutput {
  task_id: string
  node: string
  output: string
  timestamp: number
}

interface TaskGroup {
  task_id: string
  node: string
  outputs: WorkerOutput[]
  last_update: number
}

export function WorkersPage() {
  const navigate = useNavigate()
  const [groups, setGroups] = useState<Map<string, TaskGroup>>(new Map())
  const [connected, setConnected] = useState(false)
  const [filterTask, setFilterTask] = useState('')
  const [filterNode, setFilterNode] = useState('')
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const wsRef = useRef<WebSocket | null>(null)

  useEffect(() => {
    if (!isAuthenticated()) {
      navigate('/login', { replace: true })
      return
    }

    const token = localStorage.getItem('token')
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const host = window.location.host
    const url = `${protocol}//${host}/api/v1/workers/stream?token=${token}`

    let reconnectTimer: ReturnType<typeof setTimeout>
    let closed = false

    function connect() {
      const ws = new WebSocket(url)
      wsRef.current = ws

      ws.onopen = () => {
        setConnected(true)
      }

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data)
          if (msg.type === 'worker_output' && msg.data) {
            const out: WorkerOutput = msg.data
            const key = `${out.task_id}:${out.node}`
            setGroups(prev => {
              const next = new Map(prev)
              const existing = next.get(key)
              if (existing) {
                existing.outputs.push(out)
                existing.last_update = out.timestamp
              } else {
                next.set(key, {
                  task_id: out.task_id,
                  node: out.node,
                  outputs: [out],
                  last_update: out.timestamp,
                })
              }
              return next
            })
          }
        } catch {
          // ignore parse errors
        }
      }

      ws.onclose = () => {
        setConnected(false)
        wsRef.current = null
        if (!closed) {
          reconnectTimer = setTimeout(connect, 3000)
        }
      }

      ws.onerror = () => {
        ws.close()
      }
    }

    connect()

    return () => {
      closed = true
      clearTimeout(reconnectTimer)
      if (wsRef.current) {
        wsRef.current.close()
        wsRef.current = null
      }
    }
  }, [navigate])

  const toggleExpand = useCallback((key: string) => {
    setExpanded(prev => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }, [])

  const clearAll = useCallback(() => {
    setGroups(new Map())
    setExpanded(new Set())
  }, [])

  const entries = Array.from(groups.values())
    .filter(g => !filterTask || g.task_id.includes(filterTask))
    .filter(g => !filterNode || g.node.includes(filterNode))
    .sort((a, b) => b.last_update - a.last_update)

  const totalTasks = new Set(entries.map(g => g.task_id)).size

  return (
    <Layout
      title="Running Workers"
      onRefresh={clearAll}
      onLogout={() => { localStorage.removeItem('token'); navigate('/login', { replace: true }) }}
    >
      <div className="mb-4 flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <span className={`inline-block w-2.5 h-2.5 rounded-full ${connected ? 'bg-green-500' : 'bg-red-400'} animate-pulse`} />
          <span className="text-[13px]" style={{ color: 'var(--text-muted)' }}>
            {connected ? '已連線' : '連線中斷'}
          </span>
          <span className="text-[13px]" style={{ color: 'var(--text-muted)' }}>
            {entries.length} 個節點 / {totalTasks} 個任務
          </span>
        </div>
        <div className="flex gap-2 items-center">
          <input
            placeholder="過濾 task_id..."
            value={filterTask}
            onChange={e => setFilterTask(e.target.value)}
            className="px-3 py-1.5 text-[13px] border rounded-md"
            style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }}
          />
          <input
            placeholder="過濾 node..."
            value={filterNode}
            onChange={e => setFilterNode(e.target.value)}
            className="px-3 py-1.5 text-[13px] border rounded-md"
            style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }}
          />
          <button
            onClick={clearAll}
            className="px-3 py-1.5 text-[13px] border rounded-md hover:opacity-70"
            style={{ borderColor: 'var(--border-color)', color: 'var(--text-secondary)' }}
          >
            清除全部
          </button>
        </div>
      </div>

      {entries.length === 0 ? (
        <div className="text-center py-20" style={{ color: 'var(--text-muted)' }}>
          <div className="text-4xl mb-3">🛌</div>
          <p className="text-[15px]">目前沒有正在執行的 worker</p>
          <p className="text-[13px] mt-1">Worker 啟動後輸出會自動顯示在此處</p>
        </div>
      ) : (
        <div className="space-y-2">
          {entries.map(g => {
            const key = `${g.task_id}:${g.node}`
            const isExpanded = expanded.has(key)
            const last = g.outputs[g.outputs.length - 1]
            return (
              <div
                key={key}
                className="border rounded-lg overflow-hidden transition-all"
                style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-card)' }}
              >
                <button
                  onClick={() => toggleExpand(key)}
                  className="w-full flex items-center gap-3 px-4 py-3 text-left hover:opacity-80 transition-all"
                >
                  <span className="text-[11px] opacity-50">{isExpanded ? '▼' : '▶'}</span>
                  <span className="text-[13px] font-mono font-semibold min-w-[80px]" style={{ color: 'var(--color-primary)' }}>
                    {g.task_id}
                  </span>
                  <span
                    className="text-[11px] px-2 py-0.5 rounded-full font-medium"
                    style={{
                      backgroundColor: 'color-mix(in srgb, var(--color-primary), transparent 85%)',
                      color: 'var(--color-primary)',
                    }}
                  >
                    {g.node}
                  </span>
                  <span className="text-[12px] flex-1 truncate" style={{ color: 'var(--text-secondary)' }}>
                    {last.output}
                  </span>
                  <span className="text-[11px] whitespace-nowrap" style={{ color: 'var(--text-muted)' }}>
                    {formatTime(last.timestamp)}
                  </span>
                  <span className="text-[11px] px-2 py-0.5 rounded-full" style={{ color: 'var(--text-muted)', backgroundColor: 'var(--bg-hover)' }}>
                    {g.outputs.length}
                  </span>
                </button>
                {isExpanded && (
                  <div className="border-t" style={{ borderColor: 'var(--border-color)' }}>
                    <div className="px-4 py-2 space-y-1 max-h-[400px] overflow-y-auto">
                      {g.outputs.map((out, i) => (
                        <div key={i} className="flex items-start gap-3 py-1.5 text-[13px] border-b last:border-0" style={{ borderColor: 'var(--border-color)' }}>
                          <span className="text-[11px] font-mono whitespace-nowrap opacity-50 mt-0.5" style={{ color: 'var(--text-muted)' }}>
                            {formatTime(out.timestamp)}
                          </span>
                          <span style={{ color: 'var(--text-primary)', wordBreak: 'break-word' }}>
                            {out.output}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </Layout>
  )
}

function formatTime(ts: number): string {
  const d = new Date(ts * 1000)
  return d.toLocaleTimeString('zh-TW', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}
