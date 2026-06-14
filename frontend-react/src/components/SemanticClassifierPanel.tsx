import { useState, useEffect } from 'react'
import { Layout } from './Layout'
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  Title,
  Tooltip,
  Legend,
  type TooltipItem,
} from 'chart.js'
import { Bar } from 'react-chartjs-2'

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend)

interface ModelOption {
  id: string
  name: string
  provider: string
  latency_ms: number
  accuracy: number
  cost_per_1k: number
  context_window: number
}

const API_BASE = '/api/config/semantic-classifier'

function latencyColor(ms: number): string {
  if (ms < 100) return 'rgba(34,197,94,0.7)'
  if (ms < 200) return 'rgba(234,179,8,0.7)'
  return 'rgba(239,68,68,0.7)'
}

function accuracyColor(acc: number): string {
  if (acc >= 0.90) return 'rgba(59,130,246,0.7)'
  if (acc >= 0.80) return 'rgba(59,130,246,0.5)'
  return 'rgba(59,130,246,0.3)'
}

export function SemanticClassifierPanel() {
  const [models, setModels] = useState<ModelOption[]>([])
  const [selectedModelId, setSelectedModelId] = useState<string>('')
  const [fallbackEnabled, setFallbackEnabled] = useState(true)
  const [cacheEnabled, setCacheEnabled] = useState(true)
  const [cacheTTL, setCacheTTL] = useState(3600)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [testInput, setTestInput] = useState('')
  const [testResult, setTestResult] = useState<{
    intent: string
    confidence: number
    keywords: string[]
    model_used: string
  } | null>(null)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  useEffect(() => {
    Promise.all([
      fetch(`${API_BASE}/models`).then(r => r.json()),
      fetch(`${API_BASE}/current`).then(r => r.json()),
    ])
      .then(([modelsRes, configRes]) => {
        setModels(modelsRes.models || [])
        setSelectedModelId(configRes.current_model?.id || modelsRes.models?.[0]?.id || '')
        setFallbackEnabled(configRes.fallback_enabled ?? true)
        setCacheEnabled(configRes.cache_enabled ?? true)
        setCacheTTL(configRes.cache_ttl_seconds || 3600)
        setLoading(false)
      })
      .catch(() => {
        setError('Failed to load configuration')
        setLoading(false)
      })
  }, [])

  const handleSave = async () => {
    setSaving(true)
    setError('')
    setSuccess('')
    try {
      const res = await fetch(API_BASE, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model_id: selectedModelId,
          fallback_enabled: fallbackEnabled,
          cache_enabled: cacheEnabled,
          cache_ttl_seconds: cacheTTL,
        }),
      })
      const data = await res.json()
      if (data.success) {
        setSuccess('✅ Configuration saved')
      } else {
        setError('❌ ' + (data.detail || 'Save failed'))
      }
    } catch {
      setError('❌ Save failed')
    } finally {
      setSaving(false)
    }
  }

  const handleTest = async () => {
    if (!testInput.trim()) return
    setTesting(true)
    setTestResult(null)
    setError('')
    try {
      const res = await fetch(`${API_BASE}/test`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: testInput }),
      })
      const data = await res.json()
      if (data.intent) {
        setTestResult(data)
      } else {
        setError('❌ ' + (data.detail || 'Test failed'))
      }
    } catch {
      setError('❌ Test failed')
    } finally {
      setTesting(false)
    }
  }

  const selectedModel = models.find(m => m.id === selectedModelId) || null

  // Chart data: latency (ms) and accuracy (%) per model
  const chartData = {
    labels: models.map(m => m.name),
    datasets: [
      {
        label: 'Latency (ms)',
        data: models.map(m => m.latency_ms),
        backgroundColor: models.map(m => latencyColor(m.latency_ms)),
        borderColor: models.map(m => latencyColor(m.latency_ms).replace('0.7', '1')),
        borderWidth: 1,
        yAxisID: 'y',
      },
      {
        label: 'Accuracy (%)',
        data: models.map(m => Math.round(m.accuracy * 100)),
        backgroundColor: models.map(m => accuracyColor(m.accuracy)),
        borderColor: models.map(m => accuracyColor(m.accuracy).replace('0.7', '1')),
        borderWidth: 1,
        yAxisID: 'y1',
      },
    ],
  }

  const chartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { position: 'top' as const },
      title: {
        display: false,
      },
      tooltip: {
        callbacks: {
          label: (ctx: TooltipItem<'bar'>) =>
            ` ${ctx.dataset.label ?? ''}: ${ctx.parsed.y}`,
        },
      },
    },
    scales: {
      y: {
        type: 'linear' as const,
        position: 'left' as const,
        title: { display: true, text: 'Latency (ms)' },
        min: 0,
      },
      y1: {
        type: 'linear' as const,
        position: 'right' as const,
        title: { display: true, text: 'Accuracy (%)' },
        min: 0,
        max: 100,
        grid: { drawOnChartArea: false },
      },
    },
  }

  if (loading) {
    return <Layout title="🧠 Semantic Classifier"><div className="p-8 text-center">Loading...</div></Layout>
  }

  return (
    <Layout title="🧠 Semantic Classifier">
      {(error || success) && (
        <div className={`mb-4 px-4 py-3 rounded-lg text-[13px] ${error ? 'bg-red-50 text-red-700' : 'bg-green-50 text-green-700'}`}>
          {error || success}
        </div>
      )}

      {/* ── Model Selection ── */}
      <div className="bg-white rounded-[10px] shadow-[0_2px_8px_rgba(0,0,0,.06)] p-6 mb-4">
        <h2 className="text-lg font-semibold mb-4">🤖 Classification Model</h2>

        {/* Dropdown selector */}
        <div className="mb-4">
          <label className="block text-[13px] text-[#666] mb-1">Select model</label>
          <select
            value={selectedModelId}
            onChange={e => setSelectedModelId(e.target.value)}
            className="w-full max-w-md px-3 py-2 border border-[#ddd] rounded-md text-[13px] outline-none focus:border-[--color-primary] bg-white"
          >
            {models.map(model => (
              <option key={model.id} value={model.id}>
                {model.name} ({model.provider})
              </option>
            ))}
          </select>
        </div>

        {/* Model stats card */}
        {selectedModel && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[
              { label: 'Latency', value: `${selectedModel.latency_ms} ms`, color: selectedModel.latency_ms < 100 ? 'text-green-600' : selectedModel.latency_ms < 200 ? 'text-yellow-600' : 'text-red-600' },
              { label: 'Accuracy', value: `${Math.round(selectedModel.accuracy * 100)}%`, color: 'text-blue-600' },
              { label: 'Cost', value: `$${selectedModel.cost_per_1k}/1k tokens`, color: 'text-[#555]' },
              { label: 'Context', value: `${selectedModel.context_window.toLocaleString()} tokens`, color: 'text-[#555]' },
            ].map(item => (
              <div key={item.label} className="bg-[#f9f9f9] rounded-lg px-4 py-3">
                <div className="text-[11px] text-[#999] mb-1">{item.label}</div>
                <div className={`text-[15px] font-semibold ${item.color}`}>{item.value}</div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ── Performance Chart ── */}
      <div className="bg-white rounded-[10px] shadow-[0_2px_8px_rgba(0,0,0,.06)] p-6 mb-4">
        <h2 className="text-lg font-semibold mb-4">📊 Performance Comparison</h2>
        <div style={{ height: '280px' }}>
          <Bar data={chartData} options={chartOptions} />
        </div>
      </div>

      {/* ── Cache Settings ── */}
      <div className="bg-white rounded-[10px] shadow-[0_2px_8px_rgba(0,0,0,.06)] p-6 mb-4">
        <h2 className="text-lg font-semibold mb-4">⚡ Cache Settings</h2>

        <div className="space-y-4">
          <label className="flex items-center gap-3 cursor-pointer">
            <input
              type="checkbox"
              checked={cacheEnabled}
              onChange={e => setCacheEnabled(e.target.checked)}
              className="w-4 h-4 accent-[--color-primary]"
            />
            <span className="text-[13px]">Enable cache</span>
          </label>

          {cacheEnabled && (
            <div className="ml-7 flex items-center gap-3">
              <label className="text-[13px] text-[#666]">Cache TTL (seconds)</label>
              <input
                type="number"
                value={cacheTTL}
                onChange={e => setCacheTTL(Number(e.target.value))}
                className="px-2 py-1 border border-[#ddd] rounded text-[13px] w-28 outline-none focus:border-[--color-primary]"
                min={60}
                max={86400}
              />
            </div>
          )}

          <label className="flex items-center gap-3 cursor-pointer">
            <input
              type="checkbox"
              checked={fallbackEnabled}
              onChange={e => setFallbackEnabled(e.target.checked)}
              className="w-4 h-4 accent-[--color-primary]"
            />
            <span className="text-[13px]">Enable fallback to rule-based classification</span>
          </label>
        </div>
      </div>

      {/* ── Save Button ── */}
      <div className="flex gap-2 mb-6">
        <button
          onClick={handleSave}
          disabled={saving}
          className="px-5 py-2 text-[13px] bg-[--color-primary] text-white rounded-md hover:bg-[--color-primary-hover] disabled:opacity-50"
        >
          💾 {saving ? 'Saving...' : 'Save'}
        </button>
      </div>

      {/* ── Test ── */}
      <div className="bg-white rounded-[10px] shadow-[0_2px_8px_rgba(0,0,0,.06)] p-6">
        <h2 className="text-lg font-semibold mb-4">🧪 Test Classifier</h2>

        <div className="flex gap-2 mb-4">
          <input
            type="text"
            value={testInput}
            onChange={e => setTestInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && handleTest()}
            placeholder="Enter text to classify..."
            className="flex-1 px-3 py-2 border border-[#ddd] rounded-md text-[13px] outline-none focus:border-[--color-primary]"
          />
          <button
            onClick={handleTest}
            disabled={testing || !testInput.trim()}
            className="px-5 py-2 text-[13px] bg-[#666] text-white rounded-md hover:bg-[#555] disabled:opacity-50"
          >
            {testing ? 'Testing...' : 'Test'}
          </button>
        </div>

        {testResult && (
          <div className="p-4 bg-[#f5f5f5] rounded-lg space-y-1">
            {[
              { label: 'Intent', value: testResult.intent },
              { label: 'Confidence', value: `${(testResult.confidence * 100).toFixed(1)}%` },
              { label: 'Keywords', value: testResult.keywords?.join(', ') || '—' },
              { label: 'Model used', value: testResult.model_used },
            ].map(item => (
              <div key={item.label} className="text-[13px]">
                <span className="font-semibold text-[#555]">{item.label}: </span>
                <span className="text-[#333]">{item.value}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </Layout>
  )
}
