import { useEffect, useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { Layout } from '../components/Layout'
import { FilterBar, applyFilters, type FilterState } from '../components/FilterBar'
import { PreviewModal } from '../components/PreviewModal'
import { apiClient, isAuthenticated } from '../api/client'
import type { Task } from '../types'

const statusLabels: Record<string, string> = {
  done: '已完成',
  'in-progress': '進行中',
  pending: '待實作',
  skip: '已跳過',
  blocked: '已封鎖 🚫',
}

const statusClass: Record<string, string> = {
  done: 'bg-[#d5f5e3] text-[#1e8449]',
  'in-progress': 'bg-[#fef9e7] text-[#b7950b]',
  pending: 'bg-[#eaeded] text-[#7f8c8d]',
  skip: 'bg-[#fadbd8] text-[#c0392b]',
  blocked: 'bg-red-600 text-white',
}

const priorityLabel: Record<string, string> = {
  high: '⬆ 高',
  medium: '– 中',
  low: '⬇ 低',
}

type SortCol = 'project' | 'id' | 'title' | 'status' | 'priority' | 'assignee' | 'ac'
type SortDir = 'asc' | 'desc'

interface TaskRun {
  id: number
  worker_id: string
  status: string
  started: string
  ended: string | null
  error: string | null
}

export function PendingTasksPage() {
  const navigate = useNavigate()
  const [tasks, setTasks] = useState<Task[]>([])
  const [loading, setLoading] = useState(true)
  const [sortCol, setSortCol] = useState<SortCol>('project')
  const [sortDir, setSortDir] = useState<SortDir>('asc')
  const [preview, setPreview] = useState<{ title: string; content: string | null; loading: boolean } | null>(null)
  const [history, setHistory] = useState<{ task_id: string; runs: TaskRun[] } | null>(null)
  const [filters, setFilters] = useState<FilterState>({ status: '', priority: '', search: '' })

  const loadPending = useCallback(async () => {
    const data = await apiClient.getPendingTasks()
    if (data) {
      setTasks(data)
    }
    setLoading(false)
  }, [])

  const fetchHistory = async (task_id: string) => {
    const token = localStorage.getItem('token') || ''
    const res = await fetch(`/api/v1/kanban/tasks/${task_id}/history`, {
      headers: { Authorization: `Bearer ${token}` }
    })
    const data = await res.json()
    if (data.success) {
      setHistory({ task_id, runs: data.data })
    }
  }

  useEffect(() => {
    if (!isAuthenticated()) {
      navigate('/login')
      return
    }
    loadPending()
  }, [navigate, loadPending])

  const handleSort = (col: SortCol) => {
    if (col === sortCol) {
      setSortDir(d => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortCol(col)
      setSortDir('asc')
    }
  }

  const filteredTasks = applyFilters(tasks, filters)

  const sorted = Array.isArray(filteredTasks) ? [...filteredTasks].sort((a, b) => {
    let va: string | number = ''
    let vb: string | number = ''
    if (sortCol === 'ac') {
      va = a.ac_total ? a.ac_done / a.ac_total : 0
      vb = b.ac_total ? b.ac_done / b.ac_total : 0
    } else if (sortCol === 'priority') {
      const p = { high: 3, medium: 2, low: 1 }
      va = p[a.priority] || 0
      vb = p[b.priority] || 0
    } else {
      va = (a[sortCol as keyof Task] as string) ?? ''
      vb = (b[sortCol as keyof Task] as string) ?? ''
    }
    if (typeof va === 'string') va = va.toLowerCase()
    if (typeof vb === 'string') vb = vb.toLowerCase()
    if (va < vb) return sortDir === 'asc' ? -1 : 1
    if (va > vb) return sortDir === 'asc' ? 1 : -1
    return 0
  }) : []

  const handleRowClick = async (task: Task) => {
    if (!task.file_path) return
    setPreview({ title: task.id, content: null, loading: true })
    const content = await apiClient.getFile(task.file_path)
    setPreview({ title: task.id, content, loading: false })
  }

  const Th = ({ col, label }: { col: SortCol; label: string }) => (
    <th
      onClick={() => handleSort(col)}
      className="text-left px-3.5 py-2.5 text-[13px] font-semibold text-[#555] bg-[#f8f9fa] cursor-pointer hover:bg-[#eef]"
    >
      {label}
    </th>
  )

  if (loading) {
    return (
      <Layout title="📋 待辦任務 — 所有專案">
        <p className="text-center text-[#999] py-[60px]">載入中...</p>
      </Layout>
    )
  }

  return (
    <Layout title="📋 待辦任務 — 所有專案" onRefresh={loadPending}>
      {!tasks.length ? (
        <div className="text-center py-[60px] text-[#999] text-[15px]">🎉 所有任務都已完成！</div>
      ) : (
        <>
          <div className="flex items-center gap-3 mb-3 text-[14px] text-[#555]">
            共 {tasks.length} 個未完成任務
          </div>
          <FilterBar onFilterChange={setFilters} />
          <div className="bg-white rounded-[10px] shadow-[0_2px_8px_rgba(0,0,0,.06)] overflow-hidden">
            <table className="w-full">
              <thead>
                <tr>
                  <Th col="project" label="專案" />
                  <Th col="id" label="編號" />
                  <Th col="title" label="標題" />
                  <Th col="status" label="狀態" />
                  <Th col="priority" label="優先級" />
                  <Th col="assignee" label="負責人" />
                  <Th col="ac" label="AC" />
                </tr>
              </thead>
              <tbody>
                {sorted.map(task => (
                  <tr
                    key={`${task.project}-${task.id}`}
                    className="hover:bg-[#f8f9ff] border-b border-[#eee]"
                  >
                    <td className="px-3.5 py-2.5 text-[13px]">
                      <button
                        onClick={() => navigate(`/project/${task.project}`)}
                        className="text-[--color-primary] hover:underline bg-transparent border-0 cursor-pointer text-[13px]"
                      >
                        {task.project}
                      </button>
                    </td>
                    <td className="px-3.5 py-2.5 text-[13px]">
                      <strong>
                        <button
                          onClick={() => handleRowClick(task)}
                          className="text-[#333] hover:underline bg-transparent border-0 cursor-pointer font-medium"
                        >
                          {task.id}
                        </button>
                      </strong>
                    </td>
                    <td className="px-3.5 py-2.5 text-[13px]">
                      <button
                        onClick={() => handleRowClick(task)}
                        className="text-[#333] hover:underline bg-transparent border-0 cursor-pointer"
                      >
                        {task.title}
                      </button>
                    </td>
                    <td className="px-3.5 py-2.5">
                      <div className="flex flex-wrap items-center gap-1">
                        <span className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-[12px] ${statusClass[task.status] || ''}`}>
                          {statusLabels[task.status] || task.status}
                        </span>
                        {task.failure_count && task.failure_count > 0 && (
                          <button
                            onClick={(e) => { e.stopPropagation(); fetchHistory(task.id) }}
                            className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                              task.failure_count >= 3
                                ? 'bg-red-600 text-white border-red-700'
                                : 'bg-orange-100 text-orange-700 border-orange-300'
                            }`}
                          >
                            {task.failure_count >= 3 ? '💥 CRASHED' : `⚠️ FAILED×${task.failure_count}`}
                          </button>
                        )}
                      </div>
                    </td>
                    <td className="px-3.5 py-2.5 text-[13px]">
                      <span className={task.priority === 'high' ? 'text-[#e74c3c]' : task.priority === 'low' ? 'text-[#27ae60]' : 'text-[#7f8c8d]'}>
                        {priorityLabel[task.priority] || task.priority}
                      </span>
                    </td>
                    <td className="px-3.5 py-2.5 text-[13px] text-[#7f8c8d]">
                      {task.assignee || '—'}
                    </td>
                    <td className="px-3.5 py-2.5">
                      {task.ac_total > 0 && (
                        <span className="inline-flex items-center gap-1 text-[12px]">
                          <span className="w-[50px] h-1.5 bg-[#eee] rounded-full overflow-hidden inline-block align-middle">
                            <span
                              className="h-full bg-[--color-success] block rounded-full"
                              style={{ width: `${Math.round((task.ac_done / task.ac_total) * 100)}%` }}
                            />
                          </span>
                          {task.ac_done}/{task.ac_total}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {preview && (
        <PreviewModal
          title={preview.title}
          content={preview.content}
          loading={preview.loading}
          onClose={() => setPreview(null)}
        />
      )}

      {history && (
        <div className="fixed inset-0 bg-black/50 z-[60] flex justify-end">
          <div className="w-[480px] bg-white h-full shadow-2xl flex flex-col">
            <div className="flex justify-between items-center px-6 py-4 border-b shrink-0">
              <h2 className="text-[15px] font-bold" style={{ color: 'var(--text-primary)' }}>
                Attempt History: {history.task_id}
              </h2>
              <button onClick={() => setHistory(null)} className="text-2xl" style={{ color: 'var(--text-muted)' }}>&times;</button>
            </div>

            <div className="flex-1 overflow-y-auto p-5 space-y-3">
              {history.runs.length === 0 ? (
                <p className="text-center py-10" style={{ color: 'var(--text-muted)' }}>No run history found.</p>
              ) : (
                history.runs.map((run, i) => (
                  <div key={run.id} className="border rounded-lg p-4" style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-card)' }}>
                    <div className="flex justify-between items-start mb-2">
                      <div className="flex items-center gap-2">
                        <span className={`inline-block w-2 h-2 rounded-full ${
                          run.status === 'completed' ? 'bg-green-500' :
                          run.status === 'failed' || run.status === 'crashed' ? 'bg-red-500' :
                          run.status === 'heartbeat_timeout' || run.status === 'timed_out' ? 'bg-orange-500' :
                          'bg-blue-500'
                        }`} />
                        <span className="text-[13px] font-bold" style={{ color: 'var(--text-primary)' }}>
                          {run.status === 'completed' ? 'Completed' :
                           run.status === 'failed' ? 'Failed' :
                           run.status === 'crashed' ? 'Crashed' :
                           run.status === 'heartbeat_timeout' ? 'Heartbeat Timeout' :
                           run.status === 'timed_out' ? 'Timed Out' :
                           run.status}
                        </span>
                      </div>
                      <span className="text-[11px] font-mono" style={{ color: 'var(--text-muted)' }}>#{i + 1}</span>
                    </div>
                    <div className="text-[12px] grid grid-cols-2 gap-x-3 gap-y-1" style={{ color: 'var(--text-secondary)' }}>
                      <span><strong>Worker:</strong> {run.worker_id}</span>
                      <span><strong>Started:</strong> {new Date(run.started).toLocaleString()}</span>
                      {run.ended && <span><strong>Ended:</strong> {new Date(run.ended).toLocaleString()}</span>}
                      {run.ended && (
                        <span><strong>Duration:</strong> {Math.round((new Date(run.ended).getTime() - new Date(run.started).getTime()) / 1000)}s</span>
                      )}
                    </div>
                    {run.error && (
                      <div className="mt-2 p-2.5 rounded-lg text-[12px] font-mono whitespace-pre-wrap"
                        style={{ backgroundColor: '#fef2f2', color: '#dc2626', border: '1px solid #fecaca' }}
                      >
                        {run.error}
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
      </Layout>
      )
      }