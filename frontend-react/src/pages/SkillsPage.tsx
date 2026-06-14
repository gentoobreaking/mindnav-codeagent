import { useEffect, useState, useCallback, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { Layout } from '../components/Layout'
import { isAuthenticated } from '../api/client'

interface Skill {
  name: string
  description: string
  category: string
  version: string
  enabled: boolean
  status: string
  body_preview: string
  emoji: string
  triggers: string[] | string
  type: string
  body?: string
  source_role?: string
  trigger_pattern?: string
  usage_count?: number
  success_rate?: number
  applicable_roles?: string[]
}

interface Profile {
  role: string
  model: string
  authorized_skills: string[]
}

export function SkillsPage() {
  const navigate = useNavigate()
  const [skills, setSkills] = useState<Skill[]>([])
  const [categories, setCategories] = useState<string[]>([])
  const [profiles, setProfiles] = useState<Profile[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [activeCategory, setActiveCategory] = useState('')
  const [view, setView] = useState<'browse' | 'profiles'>('browse')
  const [detailSkill, setDetailSkill] = useState<Skill | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [promoteRole, setPromoteRole] = useState('')
  const [promoting, setPromoting] = useState(false)
  const [message, setMessage] = useState('')

  const token = () => localStorage.getItem('token') || ''

  const loadSkills = useCallback(async () => {
    try {
      const params = new URLSearchParams()
      if (search) params.set('search', search)
      if (activeCategory) params.set('category', activeCategory)
      const res = await fetch(`/api/v1/skills?${params}`, {
        headers: { Authorization: `Bearer ${token()}` },
      })
      const data = await res.json()
      if (data.success) setSkills(data.data.skills)
    } catch { /* ignore */ }
  }, [search, activeCategory])

  const loadCategories = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/skills/categories', {
        headers: { Authorization: `Bearer ${token()}` },
      })
      const data = await res.json()
      if (data.success) setCategories(data.data.categories)
    } catch { /* ignore */ }
  }, [])

  const loadProfiles = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/skills/profiles', {
        headers: { Authorization: `Bearer ${token()}` },
      })
      const data = await res.json()
      if (data.success) setProfiles(data.data.profiles)
    } catch { /* ignore */ }
  }, [])

  const loadAll = useCallback(async () => {
    setLoading(true)
    await Promise.all([loadSkills(), loadCategories(), loadProfiles()])
    setLoading(false)
  }, [loadSkills, loadCategories, loadProfiles])

  useEffect(() => {
    if (!isAuthenticated()) { navigate('/login', { replace: true }); return }
    loadAll()
  }, [navigate, loadAll])

  const showDetail = useCallback(async (name: string) => {
    setDetailLoading(true)
    setDetailSkill(null)
    try {
      const res = await fetch(`/api/v1/skills/detail?name=${encodeURIComponent(name)}`, {
        headers: { Authorization: `Bearer ${token()}` },
      })
      const data = await res.json()
      if (data.success) setDetailSkill(data.data)
    } catch { /* ignore */ }
    setDetailLoading(false)
  }, [])

  const handleToggle = useCallback(async (name: string) => {
    try {
      const res = await fetch(`/api/v1/skills/${encodeURIComponent(name)}/toggle`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token()}`, 'Content-Type': 'application/json' },
      })
      const data = await res.json()
      if (data.success) {
        setSkills(prev => prev.map(s => s.name === name ? { ...s, enabled: data.data.enabled, status: data.data.status } : s))
        if (detailSkill?.name === name) setDetailSkill(prev => prev ? { ...prev, enabled: data.data.enabled, status: data.data.status } : null)
      }
    } catch { /* ignore */ }
  }, [detailSkill])

  const handlePromote = useCallback(async (skillName: string) => {
    if (!promoteRole) return
    setPromoting(true)
    try {
      const res = await fetch(`/api/v1/skills/${encodeURIComponent(skillName)}/promote`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token()}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ role: promoteRole }),
      })
      const data = await res.json()
      if (data.success) {
        setMessage(`✅ "${skillName}" → ${promoteRole} 推廣成功`)
        setPromoteRole('')
        loadProfiles()
      } else {
        setMessage(`❌ ${data.error || '推廣失敗'}`)
      }
    } catch {
      setMessage('❌ 推廣失敗')
    }
    setPromoting(false)
  }, [promoteRole, loadProfiles])

  const handleUpdateSkills = useCallback(async (role: string, skills: string[]) => {
    try {
      const res = await fetch(`/api/v1/skills/profiles/${encodeURIComponent(role)}/authorized-skills`, {
        method: 'PUT',
        headers: { Authorization: `Bearer ${token()}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ authorized_skills: skills }),
      })
      const data = await res.json()
      if (data.success) {
        setProfiles(prev => prev.map(p => p.role === role ? { ...p, authorized_skills: skills } : p))
        setMessage(`✅ ${role} authorized_skills 已更新`)
      } else {
        setMessage(`❌ ${data.error || '更新失敗'}`)
      }
    } catch {
      setMessage('❌ 更新失敗')
    }
  }, [])

  const allSkillNames = useMemo(() => skills.map(s => s.name).sort(), [skills])

  const filteredSkills = useMemo(() => {
    let result = skills
    if (activeCategory) result = result.filter(s => s.category.toLowerCase() === activeCategory.toLowerCase())
      if (search) {
        const q = search.toLowerCase()
        result = result.filter(s => s.name.toLowerCase().includes(q) || s.description.toLowerCase().includes(q))
      }
    return result
  }, [skills, activeCategory, search])

  if (loading) {
    return (
      <Layout title="🛠 Skills" onLogout={() => { localStorage.removeItem('token'); navigate('/login') }}>
        <p className="text-center py-[60px]" style={{ color: 'var(--text-muted)' }}>載入中...</p>
      </Layout>
    )
  }

  return (
    <Layout title="🛠 Skills" onRefresh={loadAll} onLogout={() => { localStorage.removeItem('token'); navigate('/login') }}>
      {message && (
        <div className="mb-4 px-4 py-3 rounded-lg text-[13px]" style={{ backgroundColor: message.startsWith('✅') ? '#e8f5e9' : '#ffebee', color: message.startsWith('✅') ? '#2e7d32' : '#c62828' }}>
          {message}
          <button onClick={() => setMessage('')} className="ml-3 text-[11px] opacity-60 bg-transparent border-0 cursor-pointer">✕</button>
        </div>
      )}

      <div className="flex gap-2 mb-5">
        <button onClick={() => setView('browse')} className="px-4 py-2 text-[13px] rounded-md transition-all border"
          style={{ borderColor: 'var(--border-color)', backgroundColor: view === 'browse' ? 'var(--color-primary)' : 'transparent', color: view === 'browse' ? '#fff' : 'var(--text-secondary)' }}>
          📖 Skill Browser
        </button>
        <button onClick={() => setView('profiles')} className="px-4 py-2 text-[13px] rounded-md transition-all border"
          style={{ borderColor: 'var(--border-color)', backgroundColor: view === 'profiles' ? 'var(--color-primary)' : 'transparent', color: view === 'profiles' ? '#fff' : 'var(--text-secondary)' }}>
          👥 Profile Manager
        </button>
      </div>

      {view === 'browse' && (
        <>
          <div className="mb-4 flex items-center gap-3 flex-wrap">
            <input
              placeholder="搜尋技能名稱或描述..."
              value={search}
              onChange={e => setSearch(e.target.value)}
              className="px-3 py-1.5 text-[13px] border rounded-md flex-1 min-w-[200px] max-w-[400px]"
              style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }}
            />
            <div className="flex gap-1.5 flex-wrap">
              <button onClick={() => setActiveCategory('')} className="px-3 py-1 text-[12px] rounded-full border transition-all"
                style={{ borderColor: 'var(--border-color)', backgroundColor: !activeCategory ? 'var(--color-primary)' : 'transparent', color: !activeCategory ? '#fff' : 'var(--text-secondary)' }}>
                全部
              </button>
              {categories.map(cat => (
                <button key={cat} onClick={() => setActiveCategory(activeCategory === cat ? '' : cat)} className="px-3 py-1 text-[12px] rounded-full border transition-all"
                  style={{ borderColor: 'var(--border-color)', backgroundColor: activeCategory === cat ? 'var(--color-primary)' : 'transparent', color: activeCategory === cat ? '#fff' : 'var(--text-secondary)' }}>
                  {cat}
                </button>
              ))}
            </div>
          </div>

          <div className="text-[12px] mb-3" style={{ color: 'var(--text-muted)' }}>
            共 {filteredSkills.length} 個技能
          </div>

          {filteredSkills.length === 0 ? (
            <div className="text-center py-20" style={{ color: 'var(--text-muted)' }}>
              <p className="text-[15px]">沒有符合條件的技能</p>
            </div>
          ) : (
            <div className="space-y-2">
              {filteredSkills.map(skill => (
                <div key={skill.name} className="border rounded-lg overflow-hidden transition-all hover:shadow-sm"
                  style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-card)' }}>
                  <div className="flex items-center gap-3 px-4 py-3">
                    <span className="text-[18px]">{skill.emoji || '📦'}</span>
                    <button onClick={() => showDetail(skill.name)} className="flex-1 text-left min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-[14px] font-semibold" style={{ color: 'var(--text-primary)' }}>{skill.name}</span>
                        <span className="text-[10px] px-1.5 py-0.5 rounded font-mono" style={{ backgroundColor: 'color-mix(in srgb, var(--color-primary), transparent 85%)', color: 'var(--color-primary)' }}>
                          v{skill.version}
                        </span>
                        <span className="text-[10px] px-1.5 py-0.5 rounded" style={{ backgroundColor: skill.type === 'auto' ? '#fff3e0' : '#e3f2fd', color: skill.type === 'auto' ? '#e65100' : '#1565c0' }}>
                          {skill.type}
                        </span>
                        <span className="text-[10px] px-1.5 py-0.5 rounded" style={{ backgroundColor: '#f3e5f5', color: '#7b1fa2' }}>
                          {skill.category}
                        </span>
                      </div>
                      <div className="text-[12px] mt-1 line-clamp-1" style={{ color: 'var(--text-secondary)' }}>
                        {skill.description || skill.body_preview?.slice(0, 120) || ''}
                      </div>
                    </button>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className={`text-[11px] px-2 py-0.5 rounded-full ${skill.enabled ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>
                        {skill.enabled ? '啟用' : '停用'}
                      </span>
                      <button onClick={() => handleToggle(skill.name)}
                        className={`w-10 h-5 rounded-full relative transition-all ${skill.enabled ? 'bg-green-500' : 'bg-gray-300'}`}>
                        <span className={`absolute top-0.5 w-4 h-4 bg-white rounded-full shadow transition-all ${skill.enabled ? 'left-5' : 'left-0.5'}`} />
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {view === 'profiles' && (
        <div className="space-y-4">
          {profiles.map(profile => (
            <ProfileEditor key={profile.role} profile={profile} allSkills={allSkillNames} onSave={handleUpdateSkills} />
          ))}
        </div>
      )}

      {detailSkill && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setDetailSkill(null)}>
          <div className="max-w-2xl w-full mx-4 max-h-[85vh] overflow-y-auto rounded-xl shadow-2xl" style={{ backgroundColor: 'var(--bg-card)' }} onClick={e => e.stopPropagation()}>
            <div className="sticky top-0 flex items-center justify-between px-6 py-4 border-b" style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-card)' }}>
              <div className="flex items-center gap-3">
                <span className="text-[24px]">{detailSkill.emoji || '📦'}</span>
                <div>
                  <h2 className="text-[16px] font-bold" style={{ color: 'var(--text-primary)' }}>{detailSkill.name}</h2>
                  <div className="flex gap-1.5 mt-0.5">
                    <span className="text-[10px] px-1.5 py-0.5 rounded font-mono" style={{ backgroundColor: 'color-mix(in srgb, var(--color-primary), transparent 85%)', color: 'var(--color-primary)' }}>v{detailSkill.version}</span>
                    <span className="text-[10px] px-1.5 py-0.5 rounded" style={{ backgroundColor: '#f3e5f5', color: '#7b1fa2' }}>{detailSkill.category}</span>
                    <span className="text-[10px] px-1.5 py-0.5 rounded" style={{ backgroundColor: detailSkill.type === 'auto' ? '#fff3e0' : '#e3f2fd', color: detailSkill.type === 'auto' ? '#e65100' : '#1565c0' }}>{detailSkill.type}</span>
                  </div>
                </div>
              </div>
              <button onClick={() => setDetailSkill(null)} className="text-[20px] opacity-50 hover:opacity-100 bg-transparent border-0 cursor-pointer">&times;</button>
            </div>

            <div className="px-6 py-4 space-y-4">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider mb-1" style={{ color: 'var(--text-muted)' }}>描述</div>
                <p className="text-[13px]" style={{ color: 'var(--text-primary)' }}>{detailSkill.description || '無描述'}</p>
              </div>

              {detailSkill.triggers && (
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-wider mb-1" style={{ color: 'var(--text-muted)' }}>觸發條件</div>
                  <div className="flex flex-wrap gap-1">
                    {(Array.isArray(detailSkill.triggers) ? detailSkill.triggers : String(detailSkill.triggers).split(',')).map((t, i) => (
                      <span key={i} className="text-[11px] px-2 py-0.5 rounded-full border" style={{ borderColor: 'var(--border-color)', color: 'var(--text-secondary)' }}>{t.trim()}</span>
                    ))}
                  </div>
                </div>
              )}

              {detailSkill.applicable_roles && detailSkill.applicable_roles.length > 0 && (
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-wider mb-1" style={{ color: 'var(--text-muted)' }}>適用角色</div>
                  <div className="flex flex-wrap gap-1">
                    {detailSkill.applicable_roles.map(r => (
                      <span key={r} className="text-[11px] px-2 py-0.5 rounded-full" style={{ backgroundColor: r === '*' ? '#e8f5e9' : '#f3e5f5', color: r === '*' ? '#2e7d32' : '#7b1fa2' }}>
                        {r === '*' ? '所有角色' : r}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {detailSkill.source_role && (
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-wider mb-1" style={{ color: 'var(--text-muted)' }}>來源角色</div>
                  <span className="text-[12px] px-2 py-0.5 rounded" style={{ backgroundColor: '#e3f2fd', color: '#1565c0' }}>{detailSkill.source_role}</span>
                </div>
              )}

              {detailSkill.type === 'auto' && (
                <div className="flex gap-4">
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wider mb-1" style={{ color: 'var(--text-muted)' }}>使用次數</div>
                    <span className="text-[14px] font-bold" style={{ color: 'var(--text-primary)' }}>{detailSkill.usage_count}</span>
                  </div>
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wider mb-1" style={{ color: 'var(--text-muted)' }}>成功率</div>
                    <span className="text-[14px] font-bold" style={{ color: detailSkill.success_rate && detailSkill.success_rate >= 0.8 ? '#2e7d32' : '#e65100' }}>
                      {detailSkill.success_rate != null ? `${Math.round(detailSkill.success_rate * 100)}%` : '-'}
                    </span>
                  </div>
                </div>
              )}

              <div className="flex items-center gap-3 py-2">
                <span className="text-[13px] font-semibold" style={{ color: 'var(--text-primary)' }}>狀態：</span>
                <span className={`text-[12px] px-2 py-0.5 rounded-full ${detailSkill.enabled ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>
                  {detailSkill.enabled ? '已啟用' : '已停用'}
                </span>
                <button onClick={() => handleToggle(detailSkill.name)}
                  className="text-[12px] px-3 py-1 rounded-md border" style={{ borderColor: 'var(--border-color)', color: 'var(--text-secondary)' }}>
                  切換
                </button>
              </div>

              <div>
                <div className="flex items-center gap-2 mb-2">
                  <span className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: 'var(--text-muted)' }}>推廣到角色</span>
                  <select value={promoteRole} onChange={e => setPromoteRole(e.target.value)}
                    className="px-2 py-1 text-[12px] border rounded" style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }}>
                    <option value="">選擇角色...</option>
                    {profiles.map(p => <option key={p.role} value={p.role}>{p.role}</option>)}
                  </select>
                  <button onClick={() => handlePromote(detailSkill.name)} disabled={!promoteRole || promoting}
                    className="px-3 py-1 text-[12px] rounded-md text-white disabled:opacity-50" style={{ backgroundColor: 'var(--color-primary)' }}>
                    {promoting ? '推廣中...' : '🚀 Promote'}
                  </button>
                </div>
              </div>

              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider mb-1" style={{ color: 'var(--text-muted)' }}>內容預覽</div>
                <div className="border rounded-lg p-4 max-h-[300px] overflow-y-auto text-[12px] leading-relaxed whitespace-pre-wrap font-mono"
                  style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-secondary)' }}>
                  {(detailSkill.body || detailSkill.body_preview || '').slice(0, 3000)}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {detailLoading && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="px-6 py-4 rounded-lg text-[13px]" style={{ backgroundColor: 'var(--bg-card)', color: 'var(--text-secondary)' }}>載入中...</div>
        </div>
      )}
    </Layout>
  )
}

function ProfileEditor({ profile, allSkills, onSave }: {
  profile: Profile
  allSkills: string[]
  onSave: (role: string, skills: string[]) => void
}) {
  const [open, setOpen] = useState(false)
  const [editingSkills, setEditingSkills] = useState<string[]>([])

  useEffect(() => { setEditingSkills([...profile.authorized_skills]) }, [profile.authorized_skills])

  const toggleSkill = (sk: string) => {
    setEditingSkills(prev => prev.includes(sk) ? prev.filter(s => s !== sk) : [...prev, sk])
  }

  const changed = editingSkills.join(',') !== profile.authorized_skills.join(',')

  return (
    <div className="border rounded-lg overflow-hidden" style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-card)' }}>
      <div className="flex items-center gap-3 px-4 py-3">
        <span className="text-[14px] font-bold w-24" style={{ color: 'var(--color-primary)' }}>{profile.role.toUpperCase()}</span>
        <span className="text-[12px] flex-1 truncate" style={{ color: 'var(--text-secondary)' }}>{profile.model}</span>
        <span className="text-[12px] px-2 py-0.5 rounded-full" style={{ backgroundColor: 'color-mix(in srgb, var(--color-primary), transparent 85%)', color: 'var(--color-primary)' }}>
          {profile.authorized_skills.length} skills
        </span>
        <button onClick={() => setOpen(!open)}
          className="text-[11px] px-2 py-1 rounded border" style={{ borderColor: 'var(--border-color)', color: 'var(--text-secondary)' }}>
          {open ? '▲ 收起' : '▼ 編輯'}
        </button>
      </div>
      {open && (
        <div className="border-t px-4 py-3" style={{ borderColor: 'var(--border-color)' }}>
          <div className="text-[12px] mb-2" style={{ color: 'var(--text-muted)' }}>authorized_skills:</div>
          <div className="flex flex-wrap gap-1.5 mb-3">
            {editingSkills.map(sk => (
              <span key={sk} className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px]" style={{ backgroundColor: 'color-mix(in srgb, var(--color-primary), transparent 88%)', color: 'var(--color-primary)' }}>
                {sk}
                <button onClick={() => toggleSkill(sk)} className="text-[10px] opacity-60 hover:opacity-100 bg-transparent border-0 cursor-pointer">✕</button>
              </span>
            ))}
          </div>
          <details className="mb-3">
            <summary className="text-[12px] cursor-pointer" style={{ color: 'var(--color-primary)' }}>+ 新增技能</summary>
            <div className="mt-2 max-h-[200px] overflow-y-auto border rounded p-2" style={{ borderColor: 'var(--border-color)' }}>
              <input
                placeholder="篩選技能..."
                className="w-full px-2 py-1 text-[12px] border rounded mb-2"
                style={{ borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-input)', color: 'var(--text-primary)' }}
                onChange={e => {
                  const q = e.target.value.toLowerCase()
                  document.querySelectorAll('.skill-check-item').forEach(el => {
                    const label = el.querySelector('label')?.textContent?.toLowerCase() || ''
                    ;(el as HTMLElement).style.display = label.includes(q) ? '' : 'none'
                  })
                }}
              />
              {allSkills.filter(sk => !editingSkills.includes(sk)).map(sk => (
                <div key={sk} className="skill-check-item">
                  <label className="flex items-center gap-2 px-2 py-1 text-[12px] cursor-pointer hover:bg-[#f5f5f5] rounded">
                    <input type="checkbox" checked={false} onChange={() => toggleSkill(sk)} className="accent-[--color-primary]" />
                    {sk}
                  </label>
                </div>
              ))}
            </div>
          </details>
          {changed && (
            <button onClick={() => onSave(profile.role, editingSkills)}
              className="px-4 py-1.5 text-[12px] rounded-md text-white" style={{ backgroundColor: 'var(--color-primary)' }}>
              💾 儲存
            </button>
          )}
        </div>
      )}
    </div>
  )
}
