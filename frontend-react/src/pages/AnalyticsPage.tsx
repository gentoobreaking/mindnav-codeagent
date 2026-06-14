import { useEffect, useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { Layout } from '../components/Layout'
import { isAuthenticated } from '../api/client'
import { Bar, Line } from 'react-chartjs-2'
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Title,
  Tooltip,
  Legend,
  Filler,
} from 'chart.js'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, BarElement, Title, Tooltip, Legend, Filler)

interface DailyStat {
  date: string
  session_count: number
  input_tokens: number
  output_tokens: number
  cost: number
  cache_hit: number
  success_count: number
  error_count: number
}

interface ModelStat {
  model: string
  sessions: number
  input_tokens: number
  output_tokens: number
  cost: number
}

interface Summary {
  total_sessions: number
  total_input_tokens: number
  total_output_tokens: number
  total_cost: number
  cache_hit_rate: number
  success_rate: number
  error_count: number
  days: number
}

interface AnalyticsData {
  summary: Summary
  daily: DailyStat[]
  models: ModelStat[]
}

const DAYS_OPTIONS = [7, 30, 90]

function fmt(n: number): string {
  if (n >= 1000000) return (n / 1000000).toFixed(1) + 'M'
  if (n >= 1000) return (n / 1000).toFixed(1) + 'K'
  return n.toLocaleString()
}

function fmtCost(n: number): string {
  if (n < 0.01) return '$' + n.toFixed(4)
  return '$' + n.toFixed(2)
}

export function AnalyticsPage() {
  const navigate = useNavigate()
  const [data, setData] = useState<AnalyticsData | null>(null)
  const [loading, setLoading] = useState(true)
  const [days, setDays] = useState(30)

  const loadData = useCallback(async () => {
    setLoading(true)
    try {
      const res = await fetch(`/api/v1/analytics/sessions?days=${days}`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('token') || ''}` },
      })
      const d = await res.json()
      if (d.success) setData(d.data)
    } finally {
      setLoading(false)
    }
  }, [days])

  useEffect(() => {
    if (!isAuthenticated()) { navigate('/login'); return }
    loadData()
  }, [navigate, loadData])

  const tokenChartData = data && data.daily.length > 0 ? {
    labels: data.daily.map(d => new Date(d.date).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })),
    datasets: [
      {
        label: 'Input Tokens',
        data: data.daily.map(d => d.input_tokens),
        backgroundColor: 'rgba(102, 126, 234, 0.7)',
        borderColor: '#667eea',
        borderWidth: 0,
        borderRadius: 3,
      },
      {
        label: 'Output Tokens',
        data: data.daily.map(d => d.output_tokens),
        backgroundColor: 'rgba(16, 185, 129, 0.7)',
        borderColor: '#10b981',
        borderWidth: 0,
        borderRadius: 3,
      },
    ],
  } : null

  const sessionChartData = data && data.daily.length > 0 ? {
    labels: data.daily.map(d => new Date(d.date).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })),
    datasets: [
      {
        label: 'Sessions',
        data: data.daily.map(d => d.session_count),
        fill: true,
        borderColor: '#667eea',
        backgroundColor: 'rgba(102, 126, 234, 0.1)',
        tension: 0.3,
        pointRadius: 3,
      },
    ],
  } : null

  return (
    <Layout title="📊 Analytics" onRefresh={loadData}>
      {/* Time range selector */}
      <div className="flex items-center gap-2 mb-5">
        <span className="text-[13px] font-medium" style={{ color: 'var(--text-muted)' }}>Time range:</span>
        {DAYS_OPTIONS.map(n => (
          <button key={n}
            onClick={() => setDays(n)}
            className="px-3 py-1.5 text-[12px] rounded-md font-medium transition-all"
            style={{
              backgroundColor: days === n ? 'var(--color-primary)' : '#f0f0f0',
              color: days === n ? '#fff' : '#666',
            }}
          >{n === 7 ? '7 days' : n === 30 ? '30 days' : '90 days'}</button>
        ))}
      </div>

      {loading ? (
        <p className="text-center py-[60px]" style={{ color: 'var(--text-muted)' }}>Loading...</p>
      ) : !data ? (
        <p className="text-center py-[60px]" style={{ color: 'var(--text-muted)' }}>No data</p>
      ) : (
        <div className="space-y-6">
          {/* Summary cards */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <SummaryCard label="Total Sessions" value={data.summary.total_sessions.toLocaleString()} icon="💬" />
            <SummaryCard label="Input Tokens" value={fmt(data.summary.total_input_tokens)} icon="📥" sub={fmt(data.summary.total_output_tokens) + ' output'} />
            <SummaryCard label="Est. Cost" value={fmtCost(data.summary.total_cost)} icon="💰" sub={(data.summary.success_rate * 100).toFixed(0) + '% success rate'} />
            <SummaryCard label="Avg Daily" value={(data.summary.total_sessions / Math.max(data.summary.days, 1)).toFixed(1)} icon="📊" sub={data.summary.days + ' day span'} />
          </div>

          {/* Token bar chart */}
          {tokenChartData && (
            <div className="rounded-xl shadow-sm p-5" style={{ backgroundColor: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
              <h3 className="text-[14px] font-semibold mb-4" style={{ color: 'var(--text-primary)' }}>Daily Token Usage</h3>
              <div className="h-[260px]">
                <Bar data={tokenChartData} options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: {
                    legend: { position: 'top', labels: { boxWidth: 12, padding: 12, font: { size: 11 } } },
                    tooltip: {
                      mode: 'index',
                      intersect: false,
                      callbacks: {
                        label: (ctx) => ctx.dataset.label + ': ' + fmt(ctx.parsed.y as number),
                      },
                    },
                  },
                  scales: {
                    x: { grid: { display: false }, ticks: { font: { size: 10 } } },
                    y: { beginAtZero: true, ticks: { font: { size: 10 }, callback: (v) => fmt(v as number) } },
                  },
                }} />
              </div>
            </div>
          )}

          {/* Session line chart */}
          {sessionChartData && (
            <div className="rounded-xl shadow-sm p-5" style={{ backgroundColor: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
              <h3 className="text-[14px] font-semibold mb-4" style={{ color: 'var(--text-primary)' }}>Daily Sessions</h3>
              <div className="h-[200px]">
                <Line data={sessionChartData} options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: { legend: { display: false } },
                  scales: {
                    x: { grid: { display: false }, ticks: { font: { size: 10 } } },
                    y: { beginAtZero: true, ticks: { font: { size: 10 }, stepSize: 1 } },
                  },
                }} />
              </div>
            </div>
          )}

          {/* Daily detail table */}
          <div className="rounded-xl shadow-sm overflow-hidden" style={{ backgroundColor: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
            <div className="px-5 py-3 border-b" style={{ borderColor: 'var(--border-color)' }}>
              <h3 className="text-[14px] font-semibold" style={{ color: 'var(--text-primary)' }}>Daily Breakdown</h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-[13px]">
                <thead>
                  <tr className="border-b" style={{ borderColor: 'var(--border-color)' }}>
                    <th className="text-left px-4 py-2.5 font-semibold" style={{ color: 'var(--text-muted)' }}>Date</th>
                    <th className="text-right px-4 py-2.5 font-semibold" style={{ color: 'var(--text-muted)' }}>Sessions</th>
                    <th className="text-right px-4 py-2.5 font-semibold" style={{ color: 'var(--text-muted)' }}>Input Tokens</th>
                    <th className="text-right px-4 py-2.5 font-semibold" style={{ color: 'var(--text-muted)' }}>Output Tokens</th>
                    <th className="text-right px-4 py-2.5 font-semibold" style={{ color: 'var(--text-muted)' }}>Cost</th>
                    <th className="text-right px-4 py-2.5 font-semibold" style={{ color: 'var(--text-muted)' }}>Success</th>
                  </tr>
                </thead>
                <tbody>
                  {data.daily.map(d => (
                    <tr key={d.date} className="border-b hover:bg-[#f8f9ff]" style={{ borderColor: 'var(--border-color)' }}>
                      <td className="px-4 py-2.5 font-medium" style={{ color: 'var(--text-primary)' }}>{d.date}</td>
                      <td className="px-4 py-2.5 text-right" style={{ color: 'var(--text-primary)' }}>{d.session_count}</td>
                      <td className="px-4 py-2.5 text-right font-mono" style={{ color: 'var(--text-secondary)' }}>{fmt(d.input_tokens)}</td>
                      <td className="px-4 py-2.5 text-right font-mono" style={{ color: 'var(--text-secondary)' }}>{fmt(d.output_tokens)}</td>
                      <td className="px-4 py-2.5 text-right font-mono" style={{ color: '#10b981' }}>{fmtCost(d.cost)}</td>
                      <td className="px-4 py-2.5 text-right">
                        <span style={{ color: d.error_count > 0 ? '#ef4444' : '#10b981' }}>
                          {d.success_count}/{d.session_count}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Per-model stats */}
          {data.models.length > 0 && (
            <div className="rounded-xl shadow-sm overflow-hidden" style={{ backgroundColor: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
              <div className="px-5 py-3 border-b" style={{ borderColor: 'var(--border-color)' }}>
                <h3 className="text-[14px] font-semibold" style={{ color: 'var(--text-primary)' }}>Per-Model Statistics</h3>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-[13px]">
                  <thead>
                    <tr className="border-b" style={{ borderColor: 'var(--border-color)' }}>
                      <th className="text-left px-4 py-2.5 font-semibold" style={{ color: 'var(--text-muted)' }}>Model</th>
                      <th className="text-right px-4 py-2.5 font-semibold" style={{ color: 'var(--text-muted)' }}>Sessions</th>
                      <th className="text-right px-4 py-2.5 font-semibold" style={{ color: 'var(--text-muted)' }}>Input</th>
                      <th className="text-right px-4 py-2.5 font-semibold" style={{ color: 'var(--text-muted)' }}>Output</th>
                      <th className="text-right px-4 py-2.5 font-semibold" style={{ color: 'var(--text-muted)' }}>Cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.models.map(m => (
                      <tr key={m.model} className="border-b hover:bg-[#f8f9ff]" style={{ borderColor: 'var(--border-color)' }}>
                        <td className="px-4 py-2.5 font-mono text-[12px]" style={{ color: 'var(--text-primary)' }}>{m.model}</td>
                        <td className="px-4 py-2.5 text-right" style={{ color: 'var(--text-primary)' }}>{m.sessions}</td>
                        <td className="px-4 py-2.5 text-right font-mono" style={{ color: 'var(--text-secondary)' }}>{fmt(m.input_tokens)}</td>
                        <td className="px-4 py-2.5 text-right font-mono" style={{ color: 'var(--text-secondary)' }}>{fmt(m.output_tokens)}</td>
                        <td className="px-4 py-2.5 text-right font-mono font-semibold" style={{ color: '#10b981' }}>{fmtCost(m.cost)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </Layout>
  )
}

function SummaryCard({ label, value, icon, sub }: { label: string; value: string; icon: string; sub?: string }) {
  return (
    <div className="rounded-xl shadow-sm p-4 flex flex-col gap-1" style={{ backgroundColor: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
      <div className="flex items-center gap-2">
        <span className="text-[18px]">{icon}</span>
        <span className="text-[11px] font-medium uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>{label}</span>
      </div>
      <span className="text-[22px] font-bold" style={{ color: 'var(--text-primary)' }}>{value}</span>
      {sub && <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>{sub}</span>}
    </div>
  )
}
