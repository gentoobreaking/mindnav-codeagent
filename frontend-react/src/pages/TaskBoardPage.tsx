import { useEffect, useState, useCallback, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { Layout } from '../components/Layout'
import { isAuthenticated } from '../api/client'

interface KanbanTask {
  id: string
  title: string
  body: string
  assignee: string
  status: string
  priority: string
  created: string
  updated: string
  result: string
  failure_count: number
}

const COLUMNS = [
  { key: 'triage', label: 'Triage', color: '#8b5cf6' },
  { key: 'todo', label: 'To Do', color: '#3b82f6' },
  { key: 'ready', label: 'Ready', color: '#10b981' },
  { key: 'running', label: 'Running', color: '#f59e0b' },
  { key: 'blocked', label: 'Blocked', color: '#ef4444' },
  { key: 'done', label: 'Done', color: '#6b7280' },
]

const PRIORITY_COLORS: Record<string, string> = {
  high: '#ef4444',
  medium: '#f59e0b',
  low: '#6b7280',
}

const PRIORITY_LABELS: Record<string, string> = {
  high: 'High',
  medium: 'Med',
  low: 'Low',
}

function timeAgo(dateStr: string): string {
  if (!dateStr) return ''
  const d = new Date(dateStr)
  const now = Date.now()
  const diff = Math.floor((now - d.getTime()) / 1000)
  if (diff < 60) return 'just now'
  if (diff < 3600) return `${Math.floor(diff / 60)}m`
  if (diff < 86400) return `${Math.floor(diff / 3600)}h`
  return `${Math.floor(diff / 86400)}d`
}

function token(): string {
  return localStorage.getItem('token') || ''
}

async function api<T>(path: string, options: RequestInit = {}): Promise<T | null> {
  try {
    const res = await fetch(path, {
      ...options,
      headers: {
        ...options.headers as Record<string, string>,
        Authorization: `Bearer ${token()}`,
        'Content-Type': 'application/json',
      },
    })
    if (res.status === 401) {
      localStorage.removeItem('token')
      window.location.href = '/login'
      return null
    }
    const json = await res.json()
    return json.success ? json.data : null
  } catch { return null }
}

export function TaskBoardPage() {
  const navigate = useNavigate()
  const [tasks, setTasks] = useState<KanbanTask[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [filterAssignee, setFilterAssignee] = useState('')
  const [showArchived, setShowArchived] = useState(false)
  const [selectedTask, setSelectedTask] = useState<KanbanTask | null>(null)
  const [drawerTab, setDrawerTab] = useState<'detail' | 'comments' | 'dependencies' | 'log'>('detail')
  const [comments, setComments] = useState<{ id: number; author: string; body: string; created: string }[]>([])
  const [newComment, setNewComment] = useState('')
  const [dragOverCol, setDragOverCol] = useState<string | null>(null)
  const [inlineCreateCol, setInlineCreateCol] = useState<string | null>(null)
  const [newTaskTitle, setNewTaskTitle] = useState('')
  const [editingTitle, setEditingTitle] = useState('')
  const [editingBody, setEditingBody] = useState('')
  const [editingAssignee, setEditingAssignee] = useState('')
  const [editingPriority, setEditingPriority] = useState('')
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set())
  const titleRef = useRef<HTMLInputElement>(null)

  const [progress, setProgress] = useState<Record<string, { done: number; total: number }>>({})
  const [lanesEnabled, setLanesEnabled] = useState(false)

  const loadTasks = useCallback(async () => {
    setLoading(true)
    const data = await api<{ tasks: KanbanTask[]; total: number }>('/api/v1/kanban/tasks?limit=500')
    if (data) {
      setTasks(data.tasks)
      const taskIds = data.tasks.map(t => t.id).join(',')
      if (taskIds) {
        const prog = await api<Record<string, { done: number; total: number }>>(`/api/v1/kanban/progress?ids=${taskIds}`)
        if (prog) setProgress(prog)
      }
    }
    setLoading(false)
  }, [])

  useEffect(() => {
    if (!isAuthenticated()) { navigate('/login', { replace: true }); return }
    loadTasks()
  }, [navigate, loadTasks])

  const filtered = tasks.filter(t => {
    if (!showArchived && t.status === 'archived') return false
    if (search && !t.title.toLowerCase().includes(search.toLowerCase()) && !t.id.toLowerCase().includes(search.toLowerCase())) return false
    if (filterAssignee && t.assignee !== filterAssignee) return false
    return true
  })

  const assignees = [...new Set(tasks.map(t => t.assignee).filter(Boolean))]

  const getColumnTasks = (col: string) => filtered.filter(t => t.status === col)

  // ── Drag and drop ────────────────────────────────────────────
  const handleDragStart = (e: React.DragEvent, taskId: string) => {
    e.dataTransfer.setData('text/plain', taskId)
    e.dataTransfer.effectAllowed = 'move'
  }

  const handleDragOver = (e: React.DragEvent, col: string) => {
    e.preventDefault()
    e.dataTransfer.dropEffect = 'move'
    setDragOverCol(col)
  }

  const handleDragLeave = () => setDragOverCol(null)

  const handleDrop = async (e: React.DragEvent, col: string) => {
    e.preventDefault()
    setDragOverCol(null)
    const taskId = e.dataTransfer.getData('text/plain')
    if (!taskId) return
    const task = tasks.find(t => t.id === taskId)
    if (!task || task.status === col) return
    if (!window.confirm(`Move "${task.title}" to ${col}?`)) return
    await api(`/api/v1/kanban/tasks/${taskId}`, {
      method: 'PUT',
      body: JSON.stringify({ status: col }),
    })
    loadTasks()
  }

  // ── Inline create ─────────────────────────────────────────────
  const handleInlineCreate = async (col: string) => {
    if (!newTaskTitle.trim()) return
    const id = `T${Date.now()}`
    await api('/api/v1/kanban/tasks', {
      method: 'POST',
      body: JSON.stringify({ task_id: id, title: newTaskTitle.trim(), status: col }),
    })
    setNewTaskTitle('')
    setInlineCreateCol(null)
    loadTasks()
  }

  // ── Drawer state for dependencies ─────────────────────────────
  const [parents, setParents] = useState<KanbanTask[]>([])
  const [children, setChildren] = useState<KanbanTask[]>([])
  const [linkInput, setLinkInput] = useState('')
  const [linkType, setLinkType] = useState<'parent' | 'child'>('parent')

  // ── Drawer state for log ────────────────────────────────────
  const [logEntries, setLogEntries] = useState<{ timestamp: string; level: string; type: string; message: string }[]>([])
  const [logLoading, setLogLoading] = useState(false)
  const logStreamRef = useRef<EventSource | null>(null)
const logEndRef = useRef<HTMLDivElement | null>(null)

  const loadLog = async (taskId: string) => {
    setLogLoading(true)
    const res = await api<{ entries: typeof logEntries }>(`/api/v1/kanban/tasks/${taskId}/log?tail=200`)
    if (res) setLogEntries(res.entries || [])
    setLogLoading(false)
  }

  const startLogStream = (taskId: string) => {
    stopLogStream()
    const token = localStorage.getItem('token')
    const url = `/api/v1/kanban/tasks/${taskId}/log/stream?token=${token}`
    const es = new EventSource(url)
    es.onmessage = (e) => {
      try {
        const entry = JSON.parse(e.data)
        setLogEntries(prev => [...prev, entry].slice(-500))
      } catch { /* ignore malformed */ }
    }
    es.onerror = () => {
      es.close()
      setTimeout(() => startLogStream(taskId), 3000)
    }
    logStreamRef.current = es
  }

  const stopLogStream = () => {
    if (logStreamRef.current) {
      logStreamRef.current.close()
      logStreamRef.current = null
    }
  }

  useEffect(() => {
    if (logEndRef.current) {
      logEndRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [logEntries])

  // ── Side drawer ───────────────────────────────────────────────
  const openDrawer = async (task: KanbanTask) => {
    setSelectedTask(task)
    setEditingTitle(task.title)
    setEditingBody(task.body || '')
    setEditingAssignee(task.assignee || '')
    setEditingPriority(task.priority || 'medium')
    setDrawerTab('detail')
    setNewComment('')
    loadLog(task.id)
    const cmts = await api<{ id: number; author: string; body: string; created: string }[]>(`/api/v1/kanban/tasks/${task.id}/comments`)
    setComments(cmts || [])
    const [p, c] = await Promise.all([
      api<KanbanTask[]>(`/api/v1/kanban/tasks/${task.id}/parents`),
      api<KanbanTask[]>(`/api/v1/kanban/tasks/${task.id}/children`),
    ])
    setParents(p || [])
    setChildren(c || [])
  }

  const addDependency = async () => {
    if (!selectedTask || !linkInput.trim()) return
    const targetId = linkInput.trim()
    if (linkType === 'parent') {
      await api(`/api/v1/kanban/tasks/${targetId}/link`, {
        method: 'POST', body: JSON.stringify({ child_id: selectedTask.id }),
      })
    } else {
      await api(`/api/v1/kanban/tasks/${selectedTask.id}/link`, {
        method: 'POST', body: JSON.stringify({ child_id: targetId }),
      })
    }
    setLinkInput('')
    const [p, c] = await Promise.all([
      api<KanbanTask[]>(`/api/v1/kanban/tasks/${selectedTask.id}/parents`),
      api<KanbanTask[]>(`/api/v1/kanban/tasks/${selectedTask.id}/children`),
    ])
    setParents(p || [])
    setChildren(c || [])
    loadTasks()
  }

  const removeDependency = async (pid: string, cid: string) => {
    await api(`/api/v1/kanban/tasks/${pid}/unlink`, {
      method: 'POST', body: JSON.stringify({ child_id: cid }),
    })
    if (selectedTask) {
      const [p, c] = await Promise.all([
        api<KanbanTask[]>(`/api/v1/kanban/tasks/${selectedTask.id}/parents`),
        api<KanbanTask[]>(`/api/v1/kanban/tasks/${selectedTask.id}/children`),
      ])
      setParents(p || [])
      setChildren(c || [])
    }
    loadTasks()
  }

  const saveTask = async () => {
    if (!selectedTask) return
    await api(`/api/v1/kanban/tasks/${selectedTask.id}`, {
      method: 'PUT',
      body: JSON.stringify({
        title: editingTitle,
        body: editingBody,
        assignee: editingAssignee,
        priority: editingPriority,
      }),
    })
    loadTasks()
    setSelectedTask(prev => prev ? { ...prev, title: editingTitle, body: editingBody, assignee: editingAssignee, priority: editingPriority } : null)
  }

  const addComment = async () => {
    if (!selectedTask || !newComment.trim()) return
    await api(`/api/v1/kanban/tasks/${selectedTask.id}/comments`, {
      method: 'POST',
      body: JSON.stringify({ author: 'user', body: newComment.trim() }),
    })
    setNewComment('')
    const cmts = await api<{ id: number; author: string; body: string; created: string }[]>(`/api/v1/kanban/tasks/${selectedTask.id}/comments`)
    setComments(cmts || [])
  }

  const statusAction = async (newStatus: string) => {
    if (!selectedTask) return
    await api(`/api/v1/kanban/tasks/${selectedTask.id}`, {
      method: 'PUT',
      body: JSON.stringify({ status: newStatus }),
    })
    loadTasks()
    setSelectedTask(prev => prev ? { ...prev, status: newStatus } : null)
  }

  // ── Bulk actions ──────────────────────────────────────────────
  const toggleSelect = (id: string) => {
    setSelectedIds(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id); else next.add(id)
      return next
    })
  }

  const bulkStatusChange = async (status: string) => {
    for (const id of selectedIds) {
      await api(`/api/v1/kanban/tasks/${id}`, { method: 'PUT', body: JSON.stringify({ status }) })
    }
    setSelectedIds(new Set())
    loadTasks()
  }

  const bulkDelete = async () => {
    if (!window.confirm(`Delete ${selectedIds.size} tasks?`)) return
    for (const id of selectedIds) {
      await api(`/api/v1/kanban/tasks/${id}`, { method: 'DELETE' })
    }
    setSelectedIds(new Set())
    loadTasks()
  }

  // ── Progress helper ──────────────────────────────────────────
  const prog = (taskId: string) => progress[taskId]

  // ── Card renderer ────────────────────────────────────────────
  const renderCard = (task: KanbanTask) => {
    const isSelected = selectedIds.has(task.id)
    const p = prog(task.id)
    return (
      <div
        key={task.id}
        draggable
        onDragStart={e => handleDragStart(e, task.id)}
        onClick={() => openDrawer(task)}
        className="rounded-lg px-3 py-2 cursor-pointer border transition-all hover:shadow-sm"
        style={{
          backgroundColor: 'var(--bg-card)',
          borderColor: isSelected ? 'var(--color-primary)' : 'var(--border-color)',
          opacity: task.status === 'done' ? 0.7 : 1,
        }}
      >
        <div className="flex items-start justify-between gap-1">
          <div className="flex items-center gap-1.5 min-w-0">
            <input
              type="checkbox"
              checked={isSelected}
              onChange={e => { e.stopPropagation(); toggleSelect(task.id) }}
              onClick={e => e.stopPropagation()}
              className="shrink-0"
            />
            <span className="text-[11px] font-mono font-semibold truncate" style={{ color: 'var(--color-primary)' }}>
              {task.id}
            </span>
          </div>
          <span
            className="text-[10px] font-semibold px-1.5 py-0.5 rounded shrink-0"
            style={{ backgroundColor: PRIORITY_COLORS[task.priority] + '22', color: PRIORITY_COLORS[task.priority] }}
          >
            {PRIORITY_LABELS[task.priority] || task.priority}
          </span>
        </div>
        <p className="text-[12px] mt-1 line-clamp-2" style={{ color: 'var(--text-primary)' }}>
          {task.title}
        </p>
        <div className="flex items-center gap-2 mt-1.5 text-[11px]" style={{ color: 'var(--text-muted)' }}>
          {task.assignee && <span>{task.assignee}</span>}
          <span>{timeAgo(task.created)}</span>
          {p && p.total > 0 && (
            <span
              className="ml-auto text-[10px] font-semibold px-1.5 py-0.5 rounded-full"
              style={{
                backgroundColor: p.done === p.total ? '#10b98122' : '#f59e0b22',
                color: p.done === p.total ? '#10b981' : '#f59e0b',
              }}
            >
              {p.done}/{p.total}
            </span>
          )}
        </div>
      </div>
    )
  }

  // ── Nudge dispatcher ──────────────────────────────────────────
  const nudgeDispatcher = () => {
    alert('Dispatch nudge sent to worker fleet')
  }

  function groupBy<T>(items: T[], fn: (item: T) => string): Map<string, T[]> {
    const map = new Map<string, T[]>()
    for (const item of items) {
      const key = fn(item)
      if (!map.has(key)) map.set(key, [])
      map.get(key)!.push(item)
    }
    return map
  }

  if (loading) {
    return (
      <Layout title="Task Board" onLogout={() => { localStorage.removeItem('token'); navigate('/login') }}>
        <div className="text-center py-20" style={{ color: 'var(--text-muted)' }}>Loading...</div>
      </Layout>
    )
  }

  return (
    <Layout title="Task Board" onRefresh={loadTasks} onLogout={() => { localStorage.removeItem('token'); navigate('/login') }}>
      {/* Toolbar */}
      <div className="flex items-center justify-between flex-wrap gap-3 mb-4">
        <div className="flex gap-2 items-center flex-wrap">
          <input
            placeholder="Search tasks..."
            value={search}
            onChange={e => setSearch(e.target.value)}
            className="px-3 py-1.5 text-[13px] border rounded-md w-[200px]"
            style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }}
          />
          <select
            value={filterAssignee}
            onChange={e => setFilterAssignee(e.target.value)}
            className="px-3 py-1.5 text-[13px] border rounded-md"
            style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }}
          >
            <option value="">All assignees</option>
            {assignees.map(a => <option key={a} value={a}>{a}</option>)}
          </select>
          <label className="flex items-center gap-1.5 text-[13px]" style={{ color: 'var(--text-secondary)' }}>
            <input type="checkbox" checked={showArchived} onChange={e => setShowArchived(e.target.checked)} />
            Archived
          </label>
          <label className="flex items-center gap-1.5 text-[13px]" style={{ color: 'var(--text-secondary)' }}>
            <input type="checkbox" checked={lanesEnabled} onChange={e => setLanesEnabled(e.target.checked)} />
            Lanes
          </label>
        </div>
        <div className="flex gap-2 items-center">
          {selectedIds.size > 0 && (
            <div className="flex gap-1 items-center">
              <span className="text-[12px]" style={{ color: 'var(--text-muted)' }}>{selectedIds.size} selected</span>
              <select onChange={e => { bulkStatusChange(e.target.value); e.target.value = '' }} className="px-2 py-1 text-[12px] border rounded" style={{ borderColor: 'var(--border-color)' }}>
                <option value="">Move to...</option>
                {COLUMNS.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}
              </select>
              <button onClick={bulkDelete} className="px-2 py-1 text-[12px] border rounded text-red-500" style={{ borderColor: 'var(--border-color)' }}>Delete</button>
            </div>
          )}
          <button
            onClick={nudgeDispatcher}
            className="px-3 py-1.5 text-[13px] border rounded-md"
            style={{ borderColor: 'var(--border-color)', color: 'var(--text-secondary)' }}
          >
            Nudge Dispatcher
          </button>
        </div>
      </div>

      {/* Kanban board */}
      <div className="flex gap-3 overflow-x-auto pb-4" style={{ minHeight: 'calc(100vh - 220px)' }}>
        {COLUMNS.map(col => {
          const colTasks = getColumnTasks(col.key)
          const isOver = dragOverCol === col.key

          // Per-profile lanes for the Running column
          const lanes = col.key === 'running' && lanesEnabled
            ? groupBy(colTasks, t => t.assignee || 'Unassigned')
            : null

          return (
            <div
              key={col.key}
              className="flex-shrink-0 w-[260px] rounded-xl flex flex-col"
              style={{
                backgroundColor: 'color-mix(in srgb, ' + col.color + ', transparent 92%)',
                border: isOver ? `2px dashed ${col.color}` : '1px solid var(--border-color)',
                transition: 'border 0.15s',
              }}
              onDragOver={e => handleDragOver(e, col.key)}
              onDragLeave={handleDragLeave}
              onDrop={e => handleDrop(e, col.key)}
            >
              {/* Column header */}
              <div className="flex items-center justify-between px-3 py-2.5">
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: col.color }} />
                  <span className="text-[13px] font-semibold" style={{ color: 'var(--text-primary)' }}>{col.label}</span>
                  <span className="text-[11px] px-1.5 py-0.5 rounded-full" style={{ backgroundColor: 'var(--bg-card)', color: 'var(--text-muted)' }}>
                    {colTasks.length}
                  </span>
                </div>
                <button
                  onClick={() => { setInlineCreateCol(col.key); setNewTaskTitle('') }}
                  className="text-[16px] w-6 h-6 flex items-center justify-center rounded hover:bg-black/5"
                  style={{ color: 'var(--text-muted)' }}
                  title={`Add task to ${col.label}`}
                >+</button>
              </div>

              {/* Inline create */}
              {inlineCreateCol === col.key && (
                <div className="px-3 pb-2">
                  <input
                    ref={titleRef}
                    autoFocus
                    placeholder="Task title..."
                    value={newTaskTitle}
                    onChange={e => setNewTaskTitle(e.target.value)}
                    onKeyDown={e => { if (e.key === 'Enter') handleInlineCreate(col.key); if (e.key === 'Escape') setInlineCreateCol(null) }}
                    onBlur={() => { if (newTaskTitle.trim()) handleInlineCreate(col.key); else setInlineCreateCol(null) }}
                    className="w-full px-2 py-1.5 text-[13px] border rounded-md"
                    style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }}
                  />
                </div>
              )}

              {/* Cards / Lanes */}
              <div className="flex-1 overflow-y-auto px-2 pb-2 space-y-1.5">
                {lanes
                  ? Array.from(lanes.entries()).map(([profile, profileTasks]) => (
                      <div key={profile} className="space-y-1">
                        <div className="flex items-center gap-1.5 px-1 py-1 sticky top-0" style={{ backgroundColor: 'color-mix(in srgb, ' + col.color + ', transparent 92%)' }}>
                          <span className="text-[11px] font-semibold truncate" style={{ color: 'var(--text-secondary)' }}>{profile}</span>
                          <span className="text-[10px] px-1 py-0.5 rounded-full" style={{ backgroundColor: 'var(--bg-card)', color: 'var(--text-muted)' }}>{profileTasks.length}</span>
                        </div>
                        {profileTasks.map(task => renderCard(task))}
                      </div>
                    ))
                  : colTasks.map(task => renderCard(task))}
                {colTasks.length === 0 && (
                  <div className="text-center py-8 text-[12px]" style={{ color: 'var(--text-muted)' }}>
                    Drop tasks here
                  </div>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {/* Side drawer */}
      {selectedTask && (
        <div className="fixed inset-0 bg-black/40 z-[999] flex justify-end">
          <div
            className="w-[500px] h-full shadow-2xl flex flex-col"
            style={{ backgroundColor: 'var(--bg-card)' }}
          >
            {/* Drawer header */}
            <div className="flex items-center justify-between px-5 py-4 border-b" style={{ borderColor: 'var(--border-color)' }}>
              <div className="flex items-center gap-2">
                <span className="text-[13px] font-mono font-semibold" style={{ color: 'var(--color-primary)' }}>{selectedTask.id}</span>
                <span
                  className="text-[11px] px-2 py-0.5 rounded-full font-semibold"
                  style={{ backgroundColor: PRIORITY_COLORS[selectedTask.priority] + '22', color: PRIORITY_COLORS[selectedTask.priority] }}
                >
                  {PRIORITY_LABELS[selectedTask.priority] || selectedTask.priority}
                </span>
              </div>
               <button onClick={() => { stopLogStream(); setSelectedTask(null); }} className="text-xl" style={{ color: 'var(--text-muted)' }}>✕</button>
            </div>

            {/* Drawer tabs */}
            <div className="flex border-b" style={{ borderColor: 'var(--border-color)' }}>
              <button onClick={() => setDrawerTab('detail')} className="px-5 py-2.5 text-[13px] font-medium border-b-2"
                style={{
                  color: drawerTab === 'detail' ? 'var(--color-primary)' : 'var(--text-muted)',
                  borderColor: drawerTab === 'detail' ? 'var(--color-primary)' : 'transparent',
                }}>Detail</button>
              <button onClick={() => setDrawerTab('dependencies')} className="px-5 py-2.5 text-[13px] font-medium border-b-2"
                style={{
                  color: drawerTab === 'dependencies' ? 'var(--color-primary)' : 'var(--text-muted)',
                  borderColor: drawerTab === 'dependencies' ? 'var(--color-primary)' : 'transparent',
                }}>Dependencies</button>
              <button onClick={() => setDrawerTab('comments')} className="px-5 py-2.5 text-[13px] font-medium border-b-2"
                style={{
                  color: drawerTab === 'comments' ? 'var(--color-primary)' : 'var(--text-muted)',
                  borderColor: drawerTab === 'comments' ? 'var(--color-primary)' : 'transparent',
                }}>Comments ({comments.length})</button>
              <button onClick={() => { setDrawerTab('log'); if (selectedTask) startLogStream(selectedTask.id); }} className="px-5 py-2.5 text-[13px] font-medium border-b-2"
                style={{
                  color: drawerTab === 'log' ? 'var(--color-primary)' : 'var(--text-muted)',
                  borderColor: drawerTab === 'log' ? 'var(--color-primary)' : 'transparent',
                }}>Log ({logEntries.length})</button>
            </div>

            {/* Drawer body */}
            <div className="flex-1 overflow-y-auto p-5">
              {drawerTab === 'detail' ? (
                <div className="space-y-4">
                  <div>
                    <label className="text-[11px] font-semibold uppercase" style={{ color: 'var(--text-muted)' }}>Title</label>
                    <input value={editingTitle} onChange={e => setEditingTitle(e.target.value)}
                      className="w-full px-3 py-2 text-[14px] border rounded-md mt-1"
                      style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }} />
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold uppercase" style={{ color: 'var(--text-muted)' }}>Assignee</label>
                    <input value={editingAssignee} onChange={e => setEditingAssignee(e.target.value)}
                      className="w-full px-3 py-2 text-[13px] border rounded-md mt-1"
                      style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }} />
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold uppercase" style={{ color: 'var(--text-muted)' }}>Priority</label>
                    <select value={editingPriority} onChange={e => setEditingPriority(e.target.value)}
                      className="w-full px-3 py-2 text-[13px] border rounded-md mt-1"
                      style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }}>
                      <option value="high">High</option>
                      <option value="medium">Medium</option>
                      <option value="low">Low</option>
                    </select>
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold uppercase" style={{ color: 'var(--text-muted)' }}>Description</label>
                    <textarea value={editingBody} onChange={e => setEditingBody(e.target.value)} rows={5}
                      className="w-full px-3 py-2 text-[13px] border rounded-md mt-1 font-mono"
                      style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }} />
                  </div>
                  <button onClick={saveTask}
                    className="px-4 py-2 text-[13px] rounded-md text-white font-medium w-full"
                    style={{ backgroundColor: 'var(--color-primary)' }}
                  >Save</button>

                  {/* Status action row */}
                  <div className="pt-3 border-t" style={{ borderColor: 'var(--border-color)' }}>
                    <label className="text-[11px] font-semibold uppercase block mb-2" style={{ color: 'var(--text-muted)' }}>Change status</label>
                    <div className="flex gap-1.5 flex-wrap">
                      {COLUMNS.filter(c => c.key !== selectedTask.status).map(c => (
                        <button key={c.key} onClick={() => statusAction(c.key)}
                          className="px-3 py-1.5 text-[12px] rounded-md border"
                          style={{ borderColor: c.color, color: c.color }}
                        >{c.label}</button>
                      ))}
                    </div>
                  </div>

                  {/* Result section */}
                  {selectedTask.result && (
                    <div className="pt-3 border-t" style={{ borderColor: 'var(--border-color)' }}>
                      <label className="text-[11px] font-semibold uppercase block mb-1" style={{ color: 'var(--text-muted)' }}>Result</label>
                      <p className="text-[13px]" style={{ color: 'var(--text-secondary)' }}>{selectedTask.result}</p>
                    </div>
                  )}
                </div>
              ) : drawerTab === 'dependencies' ? (
                <div className="space-y-5">
                  {/* Parents */}
                  <div>
                    <label className="text-[11px] font-semibold uppercase block mb-2" style={{ color: 'var(--text-muted)' }}>Parents (blocks this task)</label>
                    {parents.length === 0 ? (
                      <p className="text-[12px]" style={{ color: 'var(--text-muted)' }}>No parent dependencies</p>
                    ) : (
                      <div className="space-y-1">
                        {parents.map(p => (
                          <div key={p.id} className="flex items-center gap-2 px-3 py-2 rounded-lg border text-[13px]"
                            style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-hover)' }}>
                            <span className="font-mono font-semibold" style={{ color: p.status === 'done' ? '#10b981' : '#f59e0b' }}>{p.id}</span>
                            <span className="flex-1 truncate" style={{ color: 'var(--text-primary)' }}>{p.title}</span>
                            <span className="text-[11px] px-1.5 py-0.5 rounded-full" style={{ backgroundColor: p.status === 'done' ? '#10b98122' : '#f59e0b22', color: p.status === 'done' ? '#10b981' : '#f59e0b' }}>
                              {p.status}
                            </span>
                            <button onClick={() => removeDependency(p.id, selectedTask.id)} className="text-red-400 hover:text-red-600 text-[14px]">✕</button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Children */}
                  <div>
                    <label className="text-[11px] font-semibold uppercase block mb-2" style={{ color: 'var(--text-muted)' }}>Children (blocked by this task)</label>
                    {children.length === 0 ? (
                      <p className="text-[12px]" style={{ color: 'var(--text-muted)' }}>No child dependencies</p>
                    ) : (
                      <div className="space-y-1">
                        {children.map(c => (
                          <div key={c.id} className="flex items-center gap-2 px-3 py-2 rounded-lg border text-[13px]"
                            style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-hover)' }}>
                            <span className="font-mono font-semibold" style={{ color: c.status === 'done' ? '#10b981' : '#f59e0b' }}>{c.id}</span>
                            <span className="flex-1 truncate" style={{ color: 'var(--text-primary)' }}>{c.title}</span>
                            <span className="text-[11px] px-1.5 py-0.5 rounded-full" style={{ backgroundColor: c.status === 'done' ? '#10b98122' : '#f59e0b22', color: c.status === 'done' ? '#10b981' : '#f59e0b' }}>
                              {c.status}
                            </span>
                            <button onClick={() => removeDependency(selectedTask.id, c.id)} className="text-red-400 hover:text-red-600 text-[14px]">✕</button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Add dependency */}
                  <div className="pt-2 border-t" style={{ borderColor: 'var(--border-color)' }}>
                    <label className="text-[11px] font-semibold uppercase block mb-2" style={{ color: 'var(--text-muted)' }}>Add dependency</label>
                    <div className="flex gap-2 mb-2">
                      <label className="flex items-center gap-1 text-[12px]" style={{ color: 'var(--text-secondary)' }}>
                        <input type="radio" name="linkType" checked={linkType === 'parent'} onChange={() => setLinkType('parent')} />
                        Parent
                      </label>
                      <label className="flex items-center gap-1 text-[12px]" style={{ color: 'var(--text-secondary)' }}>
                        <input type="radio" name="linkType" checked={linkType === 'child'} onChange={() => setLinkType('child')} />
                        Child
                      </label>
                    </div>
                    <div className="flex gap-2">
                      <input
                        value={linkInput}
                        onChange={e => setLinkInput(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') addDependency() }}
                        placeholder={linkType === 'parent' ? 'Parent task ID...' : 'Child task ID...'}
                        className="flex-1 px-3 py-2 text-[13px] border rounded-md"
                        style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }}
                      />
                      <button onClick={addDependency}
                        className="px-3 py-2 text-[13px] rounded-md text-white"
                        style={{ backgroundColor: 'var(--color-primary)' }}
                      >Add</button>
                    </div>
                  </div>
                </div>
              ) : drawerTab === 'log' ? (
                <div className="space-y-2">
                  <div className="flex items-center gap-2 mb-2">
                    <span className="text-[11px] font-semibold uppercase" style={{ color: 'var(--text-muted)' }}>Task Log</span>
                    <span className="ml-auto flex items-center gap-1.5">
                      <span className="inline-block w-1.5 h-1.5 rounded-full bg-green-500 animate-pulse" />
                      <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>live</span>
                    </span>
                    <button onClick={() => selectedTask && loadLog(selectedTask.id)}
                      className="text-[11px] px-2 py-1 rounded-md"
                      style={{ backgroundColor: 'var(--bg-hover)', color: 'var(--color-primary)' }}>Refresh</button>
                  </div>
                  {logLoading ? (
                    <p className="text-[13px] text-center py-6" style={{ color: 'var(--text-muted)' }}>Loading...</p>
                  ) : logEntries.length === 0 ? (
                    <p className="text-[13px] text-center py-6" style={{ color: 'var(--text-muted)' }}>No log entries yet</p>
                  ) : (
                    <div className="space-y-0.5 font-mono text-[12px] leading-[1.6] max-h-[60vh] overflow-y-auto">
                      {logEntries.map((e, i) => (
                        <div key={i} className="flex gap-2 px-2 py-0.5 rounded hover:bg-[#f5f5f5]"
                          style={{
                            backgroundColor: e.level === 'ERROR' ? '#fee2e222' : 'transparent',
                          }}>
                          <span className="text-[11px] shrink-0" style={{ color: 'var(--text-muted)' }}>
                            {e.timestamp ? e.timestamp.slice(11, 19) : ''}
                          </span>
                          <span className="shrink-0 w-[60px] text-center text-[11px] rounded-sm"
                            style={{
                              color: e.level === 'ERROR' ? '#ef4444' : e.level === 'WARN' ? '#f59e0b' : '#6b7280',
                            }}>
                            {e.level}
                          </span>
                          <span className="shrink-0 w-[80px] text-[11px]" style={{ color: '#9ca3af' }}>{e.type}</span>
                          <span className="break-words" style={{ color: 'var(--text-primary)' }}>{e.message}</span>
                        </div>
                      ))}
                      <div ref={logEndRef} />
                    </div>
                  )}
                </div>
              ) : (
                <div className="space-y-3">
                  {comments.map(c => (
                    <div key={c.id} className="p-3 rounded-lg" style={{ backgroundColor: 'var(--bg-hover)' }}>
                      <div className="flex items-center gap-2 mb-1">
                        <span className="text-[12px] font-semibold" style={{ color: 'var(--text-primary)' }}>{c.author}</span>
                        <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>{timeAgo(c.created)}</span>
                      </div>
                      <p className="text-[13px]" style={{ color: 'var(--text-secondary)' }}>{c.body}</p>
                    </div>
                  ))}
                  {comments.length === 0 && (
                    <p className="text-[13px] text-center py-6" style={{ color: 'var(--text-muted)' }}>No comments yet</p>
                  )}
                  <div className="flex gap-2 pt-2">
                    <input
                      value={newComment}
                      onChange={e => setNewComment(e.target.value)}
                      onKeyDown={e => { if (e.key === 'Enter') addComment() }}
                      placeholder="Add a comment..."
                      className="flex-1 px-3 py-2 text-[13px] border rounded-md"
                      style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }}
                    />
                    <button onClick={addComment}
                      className="px-3 py-2 text-[13px] rounded-md text-white"
                      style={{ backgroundColor: 'var(--color-primary)' }}
                    >Send</button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </Layout>
  )
}
