import { useEffect, useState, useCallback, useRef } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { Chart, registerables } from 'chart.js'
import { Layout } from '../components/Layout'
import { Card, StatCard } from '../components/Card'
import { FilterBar } from '../components/FilterBar'
import { PreviewModal } from '../components/PreviewModal'
import { apiClient, isAuthenticated } from '../api/client'
import type { Task, BurndownData, TaskSummary } from '../types'

Chart.register(...registerables)

const statusLabels: Record<string, string> = {
  done: '已完成',
  'in-progress': '進行中',
  pending: '待實作',
  skip: '已跳過',
}

const statusClass: Record<string, string> = {
  done: 'bg-[#d5f5e3] text-[#1e8449]',
  'in-progress': 'bg-[#fef9e7] text-[#b7950b]',
  pending: 'bg-[#eaeded] text-[#7f8c8d]',
  skip: 'bg-[#fadbd8] text-[#c0392b]',
}

const priorityLabel: Record<string, string> = {
  high: '⬆ 高',
  medium: '– 中',
  low: '⬇ 低',
}

type SortCol = 'id' | 'title' | 'status' | 'priority' | 'assignee' | 'ac' | 'updated'
type SortDir = 'asc' | 'desc'

export function ProjectDetailPage() {
  const { slug } = useParams<{ slug: string }>()
  const navigate = useNavigate()
  const [tasks, setTasks] = useState<Task[]>([])
  const [summary, setSummary] = useState<TaskSummary | null>(null)
  const [burndown, setBurndown] = useState<BurndownData | null>(null)
  const [loading, setLoading] = useState(true)
  const [sortCol, setSortCol] = useState<SortCol>('id')
  const [sortDir, setSortDir] = useState<SortDir>('asc')
  const [preview, setPreview] = useState<{ title: string; content: string | null; loading: boolean } | null>(null)
  const chartRef = useRef<HTMLCanvasElement>(null)
  const chartInstanceRef = useRef<Chart | null>(null)

  const loadProject = useCallback(async () => {
    if (!slug) return
    const [tasksData, burnData] = await Promise.all([
      apiClient.getProjectTasks(slug),
      apiClient.getProjectBurndown(slug),
    ])
    if (tasksData) {
      setTasks(tasksData.tasks)
      setSummary(tasksData.summary)
    }
    if (burnData) {
      setBurndown(burnData)
    }
    setLoading(false)
  }, [slug])

  useEffect(() => {
    if (!isAuthenticated()) {
      navigate('/login')
      return
    }
    loadProject()
  }, [navigate, loadProject])

  useEffect(() => {
    if (!burndown || !chartRef.current || !burndown.dates.length) return

    if (chartInstanceRef.current) {
      chartInstanceRef.current.destroy()
    }

    chartInstanceRef.current = new Chart(chartRef.current, {
      type: 'line',
      data: {
        labels: burndown.dates.map(d => d.slice(5)),
        datasets: [
          {
            label: '實際剩餘',
            data: burndown.actual,
            borderColor: '#667eea',
            backgroundColor: 'rgba(102,126,234,.1)',
            fill: true,
            tension: 0.3,
            pointRadius: 3,
          },
          {
            label: '理想線',
            data: burndown.ideal,
            borderColor: '#e74c3c',
            borderDash: [6, 4],
            pointRadius: 0,
            borderWidth: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: 'top' } },
        scales: {
          y: {
            beginAtZero: true,
            ticks: { stepSize: 1 },
          },
          x: { ticks: { maxTicksLimit: 20 } },
        },
      },
    })

    return () => {
      chartInstanceRef.current?.destroy()
    }
  }, [burndown])

  const handleSort = (col: SortCol) => {
    if (col === sortCol) {
      setSortDir(d => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortCol(col)
      setSortDir('asc')
    }
  }

  const sorted = [...tasks].sort((a, b) => {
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
  })

  const handleRowClick = async (task: Task) => {
    if (!task.file_path) return
    setPreview({ title: task.id, content: null, loading: true })
    const content = await apiClient.getFile(task.file_path)
    setPreview({ title: task.id, content, loading: false })
  }

  const Th = ({ col, label }: { col: SortCol; label: string }) => (
    <th
      onClick={() => handleSort(col)}
      className="text-left px-3.5 py-2.5 text-[13px] font-semibold text-[#555] bg-[#f8f9fa] cursor-pointer hover:bg-[#eef] whitespace-nowrap"
    >
      {label}
    </th>
  )

  if (loading) {
    return (
      <Layout title={`📊 ${slug} — 任務進度`}>
        <p className="text-center text-[#999] py-[60px]">載入中...</p>
      </Layout>
    )
  }

  if (!tasks.length) {
    return (
      <Layout title={`📊 ${slug} — 任務進度`} onRefresh={loadProject}>
        <button onClick={() => navigate('/')} className="mb-4 px-4 py-2 text-[13px] border border-[#ddd] rounded-md bg-white hover:bg-[#f5f5f5]">
          ← 回專案列表
        </button>
        <div className="text-center py-10 text-[#bbb] text-[14px]">📭 此專案尚無任務記錄</div>
      </Layout>
    )
  }

  return (
    <Layout title={`📊 ${slug} — 任務進度`} onRefresh={loadProject}>
      <button
        onClick={() => navigate('/')}
        className="mb-4 px-4 py-2 text-[13px] border border-[#ddd] rounded-md bg-white hover:bg-[#f5f5f5]"
      >
        ← 回專案列表
      </button>

      {summary && (
        <div className="grid grid-cols-[repeat(auto-fit,minmax(140px,1fr))] gap-3 mb-6">
          <StatCard label="全部任務" value={summary.total} color="total" />
          <StatCard label="已完成" value={summary.done} color="done" />
          <StatCard label="進行中" value={summary.in_progress} color="progress" />
          <StatCard label="待實作" value={summary.pending} color="pending" />
          <StatCard label="已跳過" value={summary.skipped} color="skip" />
        </div>
      )}

      {burndown && burndown.dates.length > 0 && (
        <Card className="mb-6">
          <h2 className="text-[16px] text-[#555] mb-4">🔥 燃盡圖 (Burndown Chart)</h2>
          <div className="h-[300px] relative">
            <canvas ref={chartRef} />
          </div>
        </Card>
      )}

      <FilterBar />
      <Card>
        <table className="w-full">
          <thead>
            <tr>
              <Th col="id" label="編號" />
              <Th col="title" label="標題" />
              <Th col="status" label="狀態" />
              <Th col="priority" label="優先級" />
              <Th col="assignee" label="負責人" />
              <Th col="ac" label="AC" />
              <Th col="updated" label="更新日期" />
            </tr>
          </thead>
          <tbody>
            {sorted.map(task => (
              <tr key={task.id} className="hover:bg-[#f8f9ff] border-b border-[#eee]">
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
                  <span className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-[12px] ${statusClass[task.status] || ''}`}>
                    {statusLabels[task.status] || task.status}
                  </span>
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
                <td className="px-3.5 py-2.5 text-[12px] text-[#999]">
                  {task.updated}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {preview && (
        <PreviewModal
          title={preview.title}
          content={preview.content}
          loading={preview.loading}
          onClose={() => setPreview(null)}
        />
      )}
    </Layout>
  )
}