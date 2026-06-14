import { useEffect, useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { Layout } from '../components/Layout'
import { isAuthenticated } from '../api/client'

interface KeyEntry {
  name: string
  value: string
  value_preview: string
  is_set: boolean
  is_sensitive: boolean
  category: string
  description: string
  provider_url: string
  has_runtime_value: boolean
  has_file_value: boolean
}

interface Category {
  id: string
  label: string
}

interface KeysData {
  keys: KeyEntry[]
  categories: Category[]
}

const CATEGORY_ICONS: Record<string, string> = {
  llm: '🤖',
  tools: '🔧',
  messaging: '💬',
  settings: '⚙️',
}

function displayPreview(val: string): string {
  return val || '(empty)'
}

function EmptyState({ onAdd }: { onAdd: (name: string) => void }) {
  const [showInput, setShowInput] = useState(false)
  const [newName, setNewName] = useState('')

  return (
    <div className="text-center py-[60px]">
      <p className="text-[#999] mb-4">沒有符合的金鑰記錄</p>
      {!showInput ? (
        <button
          onClick={() => setShowInput(true)}
          className="px-4 py-2 text-[13px] bg-[--color-primary] text-white rounded-md hover:bg-[--color-primary-hover]"
        >
          + 新增金鑰
        </button>
      ) : (
        <form
          onSubmit={e => { e.preventDefault(); if (newName.trim()) { onAdd(newName.trim()); setShowInput(false); setNewName('') } }}
          className="flex gap-2 justify-center"
        >
          <input
            value={newName}
            onChange={e => setNewName(e.target.value.toUpperCase())}
            placeholder="KEY_NAME"
            className="px-3 py-2 text-[13px] border border-[#ddd] rounded-md outline-none focus:border-[--color-primary] w-[200px]"
          />
          <button type="submit" className="px-4 py-2 text-[13px] bg-[--color-primary] text-white rounded-md">新增</button>
          <button type="button" onClick={() => setShowInput(false)} className="px-4 py-2 text-[13px] text-[#666]">取消</button>
        </form>
      )}
    </div>
  )
}

export function ApiKeysPage() {
  const navigate = useNavigate()
  const [data, setData] = useState<KeysData | null>(null)
  const [loading, setLoading] = useState(true)
  const [activeCategory, setActiveCategory] = useState<string>('all')
  const [showRare, setShowRare] = useState(false)
  const [editingKey, setEditingKey] = useState<KeyEntry | null>(null)
  const [editValue, setEditValue] = useState('')
  const [showRaw, setShowRaw] = useState<string | null>(null)
  const [message, setMessage] = useState<{ type: 'ok' | 'err'; text: string } | null>(null)

  const loadKeys = useCallback(async () => {
    setLoading(true)
    try {
      const res = await fetch('/api/v1/keys', {
        headers: { Authorization: `Bearer ${localStorage.getItem('token') || ''}` },
      })
      const d = await res.json()
      if (d.success) setData(d.data)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!isAuthenticated()) { navigate('/login'); return }
    loadKeys()
  }, [navigate, loadKeys])

  const showMsg = (type: 'ok' | 'err', text: string) => {
    setMessage({ type, text })
    setTimeout(() => setMessage(null), 3000)
  }

  const handleSave = async () => {
    if (!editingKey || !editValue) return
    try {
      const res = await fetch('/api/v1/keys', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${localStorage.getItem('token') || ''}`,
        },
        body: JSON.stringify({ name: editingKey.name, value: editValue }),
      })
      const d = await res.json()
      if (d.success) {
        showMsg('ok', `✅ ${editingKey.name} 已更新`)
        setEditingKey(null)
        setEditValue('')
        loadKeys()
      } else {
        showMsg('err', `❌ ${d.error}`)
      }
    } catch {
      showMsg('err', '❌ 儲存失敗')
    }
  }

  const handleDelete = async (name: string) => {
    if (!confirm(`確定要刪除 ${name} 嗎？`)) return
    try {
      const res = await fetch(`/api/v1/keys/${encodeURIComponent(name)}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${localStorage.getItem('token') || ''}` },
      })
      const d = await res.json()
      if (d.success) {
        showMsg('ok', `✅ ${name} 已刪除`)
        loadKeys()
      } else {
        showMsg('err', `❌ ${d.error}`)
      }
    } catch {
      showMsg('err', '❌ 刪除失敗')
    }
  }

  const handleAddNew = (name: string) => {
    setEditingKey({
      name, value: '', value_preview: '',
      is_set: false, is_sensitive: true,
      category: 'settings', description: '', provider_url: '',
      has_runtime_value: false, has_file_value: false,
    })
    setEditValue('')
  }

  const filteredKeys = data
    ? data.keys.filter(k => {
        if (activeCategory !== 'all' && k.category !== activeCategory) return false
        if (!showRare) {
          const knownRare = new Set(['CODER_MODEL', 'DOC_MODEL', 'PM_MODEL', 'LLM_FALLBACK_URLS'])
          const meta = data.keys.find(m => m.name === k.name)
          if (!meta?.description && !k.is_set && !knownRare.has(k.name)) return false
        }
        return true
      })
    : []

  return (
    <Layout title="🔑 API Keys" onRefresh={loadKeys}>
      {message && (
        <div className={`mb-4 px-4 py-2 rounded-md text-[13px] ${message.type === 'ok' ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-700'}`}>
          {message.text}
        </div>
      )}

      {/* Category tabs */}
      <div className="flex flex-wrap items-center gap-2 mb-4">
        <button
          onClick={() => setActiveCategory('all')}
          className={`px-3 py-1.5 text-[12px] rounded-md font-medium transition-all ${
            activeCategory === 'all'
              ? 'bg-[--color-primary] text-white'
              : 'bg-[#f0f0f0] text-[#666] hover:bg-[#e5e5e5]'
          }`}
        >
          All
        </button>
        {data?.categories.map(cat => (
          <button
            key={cat.id}
            onClick={() => setActiveCategory(cat.id)}
            className={`px-3 py-1.5 text-[12px] rounded-md font-medium transition-all ${
              activeCategory === cat.id
                ? 'bg-[--color-primary] text-white'
                : 'bg-[#f0f0f0] text-[#666] hover:bg-[#e5e5e5]'
            }`}
          >
            {CATEGORY_ICONS[cat.id] || '📦'} {cat.label}
          </button>
        ))}
        <label className="flex items-center gap-1.5 ml-auto text-[12px] text-[#666] cursor-pointer">
          <input
            type="checkbox"
            checked={showRare}
            onChange={e => setShowRare(e.target.checked)}
            className="accent-[--color-primary]"
          />
          顯示未使用的變數
        </label>
      </div>

      {loading ? (
        <p className="text-center text-[#999] py-[60px]">載入中...</p>
      ) : filteredKeys.length === 0 ? (
        <EmptyState onAdd={handleAddNew} />
      ) : (
        <div className="space-y-6">
          {/* Group by category */}
          {(activeCategory === 'all' ? data!.categories : data!.categories.filter(c => c.id === activeCategory)).map(cat => {
            const catKeys = filteredKeys.filter(k => k.category === cat.id)
            if (catKeys.length === 0) return null
            return (
              <div key={cat.id}>
                <h3 className="text-[14px] font-semibold text-[#555] mb-2">
                  {CATEGORY_ICONS[cat.id] || '📦'} {cat.label}
                  <span className="text-[11px] font-normal text-[#999] ml-2">({catKeys.length})</span>
                </h3>
                <div className="bg-white rounded-[10px] shadow-[0_2px_8px_rgba(0,0,0,.06)] overflow-hidden">
                  <table className="w-full">
                    <thead>
                      <tr className="border-b border-[#eee]">
                        <th className="text-left px-3.5 py-2.5 text-[12px] font-semibold text-[#555] bg-[#f8f9fa] w-[200px]">金鑰</th>
                        <th className="text-left px-3.5 py-2.5 text-[12px] font-semibold text-[#555] bg-[#f8f9fa]">值</th>
                        <th className="text-left px-3.5 py-2.5 text-[12px] font-semibold text-[#555] bg-[#f8f9fa]">說明</th>
                        <th className="text-left px-3.5 py-2.5 text-[12px] font-semibold text-[#555] bg-[#f8f9fa] w-[160px]">操作</th>
                      </tr>
                    </thead>
                    <tbody>
                      {catKeys.map(k => (
                        <tr key={k.name} className="hover:bg-[#f8f9ff] border-b border-[#eee]">
                          <td className="px-3.5 py-2.5">
                            <div className="flex items-center gap-2">
                              <span className={`inline-block w-2 h-2 rounded-full ${k.is_set ? 'bg-green-500' : 'bg-red-300'}`} />
                              <span className="text-[13px] font-mono text-[#667eea] font-medium">{k.name}</span>
                            </div>
                          </td>
                          <td className="px-3.5 py-2.5">
                            {k.is_set ? (
                              <div>
                                <code className="text-[12px] bg-[#f5f5f5] px-2 py-0.5 rounded font-mono text-[#888]">
                                  {showRaw === k.name ? k.value : displayPreview(k.value_preview)}
                                </code>
                                {k.is_sensitive && (
                                  <button
                                    onClick={() => setShowRaw(showRaw === k.name ? null : k.name)}
                                    className="ml-1.5 text-[11px] text-[--color-primary] hover:underline bg-transparent border-0 cursor-pointer"
                                  >
                                    {showRaw === k.name ? '隱藏' : '顯示'}
                                  </button>
                                )}
                              </div>
                            ) : (
                              <span className="text-[12px] text-[#ccc] italic">未設定</span>
                            )}
                          </td>
                          <td className="px-3.5 py-2.5">
                            <div className="text-[12px] text-[#555]">{k.description || '—'}</div>
                            {k.provider_url && (
                              <a
                                href={k.provider_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="text-[11px] text-[--color-primary] hover:underline"
                              >
                                🔗 前往取得
                              </a>
                            )}
                          </td>
                          <td className="px-3.5 py-2.5">
                            <div className="flex gap-2">
                              <button
                                onClick={() => { setEditingKey(k); setEditValue('') }}
                                className="text-[12px] text-[--color-primary] hover:underline bg-transparent border-0 cursor-pointer"
                              >
                                {k.is_set ? '編輯' : '設定'}
                              </button>
                              {k.is_set && (
                                <button
                                  onClick={() => handleDelete(k.name)}
                                  className="text-[12px] text-[#e74c3c] hover:underline bg-transparent border-0 cursor-pointer"
                                >
                                  刪除
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )
          })}

          {/* Add new key button at bottom */}
          {activeCategory === 'all' && (
            <div className="text-center">
              <button
                onClick={() => setEditingKey({
                  name: '', value: '', value_preview: '',
                  is_set: false, is_sensitive: true,
                  category: 'settings', description: '', provider_url: '',
                  has_runtime_value: false, has_file_value: false,
                })}
                className="px-4 py-2 text-[13px] bg-[--color-primary] text-white rounded-md hover:bg-[--color-primary-hover]"
              >
                + 新增金鑰
              </button>
            </div>
          )}
        </div>
      )}

      {/* Edit modal */}
      {editingKey && (
        <div className="fixed inset-0 bg-black/40 z-[999] flex items-center justify-center" onClick={() => setEditingKey(null)}>
          <div className="bg-white rounded-xl w-[480px] shadow-[0_8px_40px_rgba(0,0,0,.2)] z-[1000] m-4" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between px-6 py-4 border-b border-[#eee]">
              <h2 className="font-semibold text-[15px]">
                {editingKey.name ? `編輯 ${editingKey.name}` : '新增金鑰'}
              </h2>
              <button onClick={() => setEditingKey(null)} className="text-[#999] hover:text-[#333] text-xl bg-transparent border-0 cursor-pointer p-1">✕</button>
            </div>
            <form onSubmit={e => { e.preventDefault(); handleSave() }} className="p-6 space-y-4">
              {!editingKey.name && (
                <div>
                  <label className="block text-[13px] font-medium text-[#555] mb-1">金鑰名稱</label>
                  <input
                    value={editingKey.name}
                    onChange={e => setEditingKey(prev => prev ? { ...prev, name: e.target.value.toUpperCase().replace(/[^A-Za-z0-9_]/g, '') } : prev)}
                    placeholder="MY_API_KEY"
                    className="w-full px-3 py-2 text-[13px] border border-[#ddd] rounded-md outline-none focus:border-[--color-primary]"
                    autoFocus
                  />
                </div>
              )}
              <div>
                <label className="block text-[13px] font-medium text-[#555] mb-1">值</label>
                <textarea
                  value={editValue}
                  onChange={e => setEditValue(e.target.value)}
                  placeholder="請輸入金鑰值..."
                  rows={3}
                  className="w-full px-3 py-2 text-[13px] border border-[#ddd] rounded-md outline-none focus:border-[--color-primary] font-mono"
                  autoFocus={!!editingKey.name}
                />
              </div>
              {editingKey.description && (
                <p className="text-[12px] text-[#888]">{editingKey.description}</p>
              )}
              <div className="flex gap-2 justify-end pt-2">
                <button type="button" onClick={() => setEditingKey(null)} className="px-4 py-2 text-[13px] border border-[#ddd] rounded-md text-[#666] hover:bg-[#f5f5f5]">
                  取消
                </button>
                <button type="submit" className="px-4 py-2 text-[13px] bg-[--color-primary] text-white rounded-md hover:bg-[--color-primary-hover]">
                  儲存
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </Layout>
  )
}
