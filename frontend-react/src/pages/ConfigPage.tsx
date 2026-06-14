import { useEffect, useState, useCallback, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { Layout } from '../components/Layout'
import { isAuthenticated } from '../api/client'
import { TransitionsEditor } from '../components/TransitionsEditor'
import { ConfigStatusPanel } from '../components/ConfigStatusPanel'

interface Tab { id: string; label: string }
interface SchemaEntry { type: string; label: string; hint: string }
type Schema = Record<string, Record<string, SchemaEntry>>

export function ConfigPage() {
  const navigate = useNavigate()
  const [tabs, setTabs] = useState<Tab[]>([])
  const [activeTab, setActiveTab] = useState('')
  const [schema, setSchema] = useState<Schema>({})
  const [config, setConfig] = useState<Record<string, unknown>>({})
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState<{type: 'ok'|'err', text: string} | null>(null)
  const [importing, setImporting] = useState(false)

  const loadConfig = useCallback(async () => {
    const res = await fetch('/api/v1/config', {
      headers: { Authorization: `Bearer ${localStorage.getItem('token') || ''}` },
    })
    const data = await res.json()
    if (data.success) {
      setTabs(data.data.tabs)
      setSchema(data.data.schema)
      setConfig(data.data.config)
      if (!activeTab && data.data.tabs.length > 0) {
        setActiveTab(data.data.tabs[0].id)
      }
    }
  }, [])

  useEffect(() => {
    if (!isAuthenticated()) { navigate('/login'); return }
    loadConfig()
  }, [navigate, loadConfig])

  const handleSave = async () => {
    setSaving(true)
    setMessage(null)
    try {
      const res = await fetch('/api/v1/config', {
        method: 'PUT',
        headers: {
          Authorization: `Bearer ${localStorage.getItem('token') || ''}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(config),
      })
      const data = await res.json()
      setMessage({ type: data.success ? 'ok' : 'err', text: data.success ? '✅ 儲存成功' : `❌ ${data.error}` })
    } catch {
      setMessage({ type: 'err', text: '❌ 儲存失敗' })
    } finally {
      setSaving(false)
    }
  }

  const handleReset = async () => {
    if (!confirm('確定要重置 config 嗎？會自動備份原檔。')) return
    setSaving(true)
    try {
      const res = await fetch('/api/v1/config/reset', { method: 'POST', headers: { Authorization: `Bearer ${localStorage.getItem('token') || ''}` } })
      const data = await res.json()
      if (data.success) {
        setConfig({})
        setMessage({ type: 'ok', text: '✅ 已重置（備份：' + data.data.backup + '）' })
      } else {
        setMessage({ type: 'err', text: '❌ 重置失敗' })
      }
    } finally {
      setSaving(false)
    }
  }

  const handleExport = async () => {
    const res = await fetch('/api/v1/config/export', { headers: { Authorization: `Bearer ${localStorage.getItem('token') || ''}` } })
    const data = await res.json()
    if (data.success) {
      const blob = new Blob([JSON.stringify(data.data, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url; a.download = 'agents-config.json'; a.click()
      URL.revokeObjectURL(url)
    }
  }

  const handleImport = async () => {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = '.json'
    input.onchange = async (e) => {
      const file = (e.target as HTMLInputElement).files?.[0]
      if (!file) return
      setImporting(true)
      try {
        const text = await file.text()
        const data = JSON.parse(text)
        const res = await fetch('/api/v1/config/import', {
          method: 'POST',
          headers: { Authorization: `Bearer ${localStorage.getItem('token') || ''}`, 'Content-Type': 'application/json' },
          body: JSON.stringify(data),
        })
        const result = await res.json()
        if (result.success) {
          await loadConfig()
          setMessage({ type: 'ok', text: '✅ Import 成功' })
        } else {
          setMessage({ type: 'err', text: '❌ ' + result.error })
        }
      } catch {
        setMessage({ type: 'err', text: '❌ Invalid JSON file' })
      } finally {
        setImporting(false)
      }
    }
    input.click()
  }

  const updateConfig = (path: string[], value: unknown) => {
    setConfig(prev => {
      const next = JSON.parse(JSON.stringify(prev))
      let cur: Record<string, unknown> = next
      for (let i = 0; i < path.length - 1; i++) {
        if (!(path[i] in cur)) cur[path[i]] = {}
        cur = cur[path[i]] as Record<string, unknown>
      }
      cur[path[path.length - 1]] = value
      return next
    })
  }

  // Override for status tab - no config needed
  const tabFields = activeTab === 'status' ? {} : schema[activeTab] || {}
  const tabConfig = config || {}

  const allModels: string[] = useMemo(() => {
    const m = new Set<string>()
    const fb = (tabConfig as any)?.fallback?.default
    if (Array.isArray(fb)) fb.forEach((x: string) => m.add(x))
    const agents = (tabConfig as any)?.agents || {}
    Object.values(agents).forEach((a: any) => { if (a?.model) m.add(a.model) })
    return Array.from(m)
  }, [config])

  const allSkills: string[] = useMemo(() => {
    const s = new Set<string>()
    const agents = (tabConfig as any)?.agents || {}
    Object.values(agents).forEach((a: any) => {
      if (Array.isArray(a?.authorized_skills)) a.authorized_skills.forEach((sk: string) => s.add(sk))
    })
    return Array.from(s).sort()
  }, [config])

  return (
    <Layout title="⚙️ Config" onRefresh={loadConfig}>
      {message && (
        <div className={`mb-4 px-4 py-3 rounded-lg text-[13px] ${message.type === 'ok' ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-700'}`}>
          {message.text}
        </div>
      )}

      <div className="flex gap-2 mb-4">
        <button
          onClick={handleSave}
          disabled={saving}
          className="px-4 py-2 text-[13px] bg-[--color-primary] text-white rounded-md hover:bg-[--color-primary-hover] disabled:opacity-50"
        >
          💾 儲存
        </button>
        <button onClick={handleReset} disabled={saving} className="px-4 py-2 text-[13px] border border-[#ddd] rounded-md bg-white hover:bg-[#f5f5f5]">
          🔄 Reset to Defaults
        </button>
        <button onClick={handleExport} className="px-4 py-2 text-[13px] border border-[#ddd] rounded-md bg-white hover:bg-[#f5f5f5]">
          📤 Export JSON
        </button>
        <button onClick={handleImport} disabled={importing} className="px-4 py-2 text-[13px] border border-[#ddd] rounded-md bg-white hover:bg-[#f5f5f5]">
          📥 Import JSON
        </button>
      </div>

      <div className="bg-white rounded-[10px] shadow-[0_2px_8px_rgba(0,0,0,.06)] overflow-hidden">
        <div className="flex border-b border-[#eee] overflow-x-auto">
          {tabs.map(tab => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`px-5 py-3 text-[13px] whitespace-nowrap border-b-2 -mb-px transition-all ${
                activeTab === tab.id
                  ? 'border-[--color-primary] text-[--color-primary] font-semibold'
                  : 'border-transparent text-[#888] hover:text-[#555]'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="p-6 overflow-y-auto max-h-[60vh]">
          {activeTab === 'status' ? (
            <ConfigStatusPanel />
          ) : (
            <>
              {Object.entries(tabFields).map(([key, field]) => (
                <ConfigSection
              key={key}
              path={[key]}
              fieldKey={key}
              field={field}
              value={(tabConfig as Record<string, unknown>)[key]}
              onChange={updateConfig}
              depth={0}
              allModels={allModels}
              allSkills={allSkills}
                />
              ))}
            </>
          )}
        </div>
      </div>
    </Layout>
  )
}

function ConfigSection({
  path, fieldKey, field, value, onChange, depth, allModels, allSkills,
}: {
  path: string[]
  fieldKey: string
  field: { type: string; label: string; hint: string }
  value: unknown
  onChange: (path: string[], value: unknown) => void
  depth: number
  allModels?: string[]
  allSkills?: string[]
}) {
  const [expanded, setExpanded] = useState(depth === 0)

  if (field.type === 'agents') {
    return (
      <AgentsEditor
        label={field.label}
        hint={field.hint}
        agents={value as Record<string, Record<string, unknown>> | undefined}
        onChange={(agents) => onChange(path, agents)}
        allModels={allModels || []}
        allSkills={allSkills || []}
      />
    )
  }

  if (field.type === 'dict' && value && typeof value === 'object') {
    const entries = Object.entries(value as Record<string, unknown>)
    const isSW = fieldKey === 'supervisor_workflow'
    return (
      <div className="mb-6">
        <button
          onClick={() => setExpanded(v => !v)}
          className="flex items-center gap-2 w-full text-left"
        >
          <span className="text-[14px] font-semibold text-[#333]">{field.label || fieldKey}</span>
          <span className="text-[11px] text-[#999]">{expanded ? '▲' : '▼'}</span>
          {field.hint && <span className="text-[11px] text-[#bbb]">— {field.hint}</span>}
        </button>
        {expanded && (
          <div className="ml-4 mt-2 space-y-2 border-l-2 border-[#eee] pl-4">
            {entries.map(([k, v]) => {
              if (isSW && k === 'transitions' && v && typeof v === 'object') {
                return (
                  <TransitionsEditor
                    key={k}
                    label="Transitions"
                    hint="狀態轉換規則流程圖"
                    value={v as Record<string, string[]>}
                    onChange={(val) => onChange([...path, k], val)}
                  />
                )
              }
              return (
                <DictField key={k} parentPath={path} fieldKey={k} value={v} onChange={onChange} depth={depth + 1} />
              )
            })}
          </div>
        )}
      </div>
    )
  }

  if (field.type === 'list') {
    const list = Array.isArray(value) ? value : []
    return (
      <div className="mb-4">
        <div className="text-[13px] font-semibold text-[#555] mb-1">{field.label || fieldKey}</div>
        {field.hint && <p className="text-[11px] text-[#999] mb-2">{field.hint}</p>}
        <div className="space-y-1">
          {list.map((item, i) => (
            <div key={i} className="flex items-center gap-2">
              <span className="text-[12px] text-[#999] w-4">{i + 1}.</span>
              <input
                type="text"
                value={String(item)}
                onChange={e => {
                  const next = [...list]
                  next[i] = e.target.value
                  onChange(path, next)
                }}
                className="flex-1 px-2 py-1 text-[13px] border border-[#ddd] rounded outline-none focus:border-[--color-primary]"
              />
              <button
                onClick={() => onChange(path, list.filter((_, idx) => idx !== i))}
                className="text-[11px] text-[#e74c3c] bg-transparent border-0 cursor-pointer hover:underline"
              >
                ✕
              </button>
            </div>
          ))}
          <button
            onClick={() => onChange(path, [...list, ''])}
            className="text-[12px] text-[--color-primary] bg-transparent border-0 cursor-pointer hover:underline"
          >
            + 新增
          </button>
        </div>
      </div>
    )
  }

  return null
}

function DictField({
  parentPath, fieldKey, value, onChange, depth,
}: {
  parentPath: string[]
  fieldKey: string
  value: unknown
  onChange: (path: string[], value: unknown) => void
  depth: number
}) {
  const path = [...parentPath, fieldKey]

  if (typeof value === 'boolean') {
    return (
      <div className="flex items-center gap-3 py-1">
        <span className="text-[13px] text-[#555] w-44">{fieldKey}</span>
        <label className="relative inline-flex items-center cursor-pointer">
          <input
            type="checkbox"
            checked={value}
            onChange={e => onChange(path, e.target.checked)}
            className="sr-only peer"
          />
          <div className="w-9 h-5 bg-[#ddd] peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border after:border-[#ccc] after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-[--color-primary]"></div>
        </label>
        <span className="text-[11px] text-[#999]">{value ? 'true' : 'false'}</span>
      </div>
    )
  }

  if (typeof value === 'number') {
    return (
      <div className="flex items-center gap-3 py-1">
        <span className="text-[13px] text-[#555] w-44">{fieldKey}</span>
        <input
          type="number"
          value={value}
          onChange={e => onChange(path, parseFloat(e.target.value) || 0)}
          className="w-32 px-2 py-1 text-[13px] border border-[#ddd] rounded outline-none focus:border-[--color-primary]"
        />
      </div>
    )
  }

  if (typeof value === 'string') {
    return (
      <div className="flex items-center gap-3 py-1">
        <span className="text-[13px] text-[#555] w-44">{fieldKey}</span>
        <input
          type="text"
          value={value}
          onChange={e => onChange(path, e.target.value)}
          className="flex-1 px-2 py-1 text-[13px] border border-[#ddd] rounded outline-none focus:border-[--color-primary]"
        />
      </div>
    )
  }

  if (Array.isArray(value)) {
    const move = (i: number, dir: -1 | 1) => {
      const j = i + dir
      if (j < 0 || j >= value.length) return
      const next = [...value]
      ;[next[i], next[j]] = [next[j], next[i]]
      onChange(path, next)
    }
    return (
      <div className="py-1">
        <div className="flex items-center gap-2 mb-1">
          <span className="text-[13px] text-[#555]">{fieldKey}</span>
          <button
            onClick={() => onChange(path, [...value, ''])}
            className="ml-2 text-[11px] text-[--color-primary] bg-transparent border-0 cursor-pointer hover:underline"
          >
            + 新增
          </button>
        </div>
        <div className="ml-4 mt-1 space-y-1">
          {value.map((item, i) => (
            <div key={i} className="flex items-center gap-1">
              <button
                onClick={() => move(i, -1)}
                disabled={i === 0}
                className="text-[10px] text-[#999] bg-transparent border-0 cursor-pointer disabled:opacity-20 hover:text-[#555]"
              >
                ▲
              </button>
              <button
                onClick={() => move(i, 1)}
                disabled={i === value.length - 1}
                className="text-[10px] text-[#999] bg-transparent border-0 cursor-pointer disabled:opacity-20 hover:text-[#555]"
              >
                ▼
              </button>
              <span className="text-[11px] text-[#999] w-4">{i + 1}.</span>
              <input
                type="text"
                value={typeof item === 'string' ? item : JSON.stringify(item)}
                onChange={e => {
                  const next = [...value]
                  next[i] = e.target.value
                  onChange(path, next)
                }}
                className="flex-1 px-2 py-1 text-[12px] border border-[#ddd] rounded outline-none focus:border-[--color-primary]"
              />
              <button
                onClick={() => onChange(path, value.filter((_, idx) => idx !== i))}
                className="text-[11px] text-[#e74c3c] bg-transparent border-0 cursor-pointer hover:underline"
              >
                ✕
              </button>
            </div>
          ))}
        </div>
      </div>
    )
  }

  if (typeof value === 'object' && value !== null) {
    const [expanded, setExpanded] = useState(false)
    const entries = Object.entries(value as Record<string, unknown>)
    return (
      <div className="py-1">
        <button onClick={() => setExpanded(v => !v)} className="flex items-center gap-2">
          <span className="text-[13px] font-medium text-[#555]">{fieldKey}</span>
          <span className="text-[11px] text-[#999]">{expanded ? '▲' : '▼'} ({entries.length} keys)</span>
        </button>
        {expanded && (
          <div className="ml-4 mt-1 space-y-1 border-l-2 border-[#eee] pl-3">
            {entries.map(([k, v]) => (
              <DictField key={k} parentPath={path} fieldKey={k} value={v} onChange={onChange} depth={depth + 1} />
            ))}
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="flex items-center gap-3 py-1">
      <span className="text-[13px] text-[#555] w-44">{fieldKey}</span>
      <span className="text-[12px] text-[#999]">{String(value)}</span>
    </div>
  )
}

function AgentsEditor({
  label, hint, agents, onChange, allModels, allSkills,
}: {
  label: string
  hint: string
  agents?: Record<string, Record<string, unknown>>
  onChange: (agents: Record<string, Record<string, unknown>>) => void
  allModels: string[]
  allSkills: string[]
}) {
  const [expanded, setExpanded] = useState(true)
  const [skillOpen, setSkillOpen] = useState<string | null>(null)
  const agentList = agents || {}
  const ROLES = ['po', 'pm', 'architect', 'coder', 'security', 'qa', 'doc', 'researcher', 'devops']

  const updateAgent = (role: string, patch: Record<string, unknown>) => {
    onChange({ ...agentList, [role]: { ...agentList[role], ...patch } })
  }

  const toggleSkill = (role: string, skill: string) => {
    const current: string[] = (agentList[role]?.authorized_skills as string[]) || []
    const next = current.includes(skill)
      ? current.filter(s => s !== skill)
      : [...current, skill]
    updateAgent(role, { ...agentList[role], authorized_skills: next })
  }

  return (
    <div className="mb-4">
      <button onClick={() => setExpanded(v => !v)} className="flex items-center gap-2 mb-2">
        <span className="text-[14px] font-semibold text-[#333]">{label}</span>
        <span className="text-[11px] text-[#999]">{expanded ? '▲' : '▼'}</span>
        {hint && <span className="text-[11px] text-[#bbb]">— {hint}</span>}
      </button>
      {expanded && (
        <div className="space-y-3">
          {ROLES.map(role => {
            const agent = agentList[role] || {}
            const model = (agent.model as string) || ''
            const skills = (agent.authorized_skills as string[]) || []
            return (
              <div key={role} className="border border-[#eee] rounded-lg p-3 bg-[#fafafa]">
                <div className="flex items-center gap-3 mb-2 flex-wrap">
                  <span className="text-[13px] font-bold text-[#555] w-20">{role.toUpperCase()}</span>
                  <select
                    value={model}
                    onChange={e => updateAgent(role, { ...agent, model: e.target.value })}
                    className="flex-1 min-w-[200px] px-2 py-1 text-[12px] border border-[#ddd] rounded outline-none focus:border-[--color-primary] bg-white"
                  >
                    <option value="">-- 選擇 model --</option>
                    {allModels.map(m => (
                      <option key={m} value={m}>{m.length > 50 ? m.slice(0, 50) + '…' : m}</option>
                    ))}
                  </select>
                </div>
                <div className="ml-24 space-y-1 relative">
                  <div className="text-[11px] text-[#999] mb-1">authorized_skills:</div>
                  <div className="flex flex-wrap gap-1 mb-1">
                    {skills.map(sk => (
                      <span key={sk} className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] bg-[#667eea]/10 text-[#667eea]">
                        {sk}
                        <button onClick={() => toggleSkill(role, sk)} className="text-[10px] opacity-60 hover:opacity-100 bg-transparent border-0 cursor-pointer">✕</button>
                      </span>
                    ))}
                  </div>
                  <div className="relative">
                    <button
                      onClick={() => setSkillOpen(skillOpen === role ? null : role)}
                      className="text-[11px] text-[--color-primary] bg-transparent border-0 cursor-pointer hover:underline"
                    >
                      {skillOpen === role ? '收起' : '+ 選擇 skill'}
                    </button>
                    {skillOpen === role && (
                      <div className="absolute left-0 top-full mt-1 z-10 bg-white border border-[#ddd] rounded-lg shadow-lg p-2 min-w-[200px] max-h-[200px] overflow-y-auto">
                        {allSkills.length === 0 && <div className="text-[11px] text-[#bbb] p-2">暫無可用 skill</div>}
                        {allSkills.map(sk => (
                          <label key={sk} className="flex items-center gap-2 px-2 py-1 text-[12px] cursor-pointer hover:bg-[#f5f5f5] rounded">
                            <input
                              type="checkbox"
                              checked={skills.includes(sk)}
                              onChange={() => toggleSkill(role, sk)}
                              className="accent-[--color-primary]"
                            />
                            {sk}
                          </label>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}