import { useState, useMemo } from 'react'

interface Props {
  label: string
  hint: string
  value?: Record<string, string[]>
  onChange: (v: Record<string, string[]>) => void
}

const ROLE_COLORS: Record<string, string> = {
  user: '#6366f1', po: '#8b5cf6', pm: '#ec4899',
  architect: '#f59e0b', coder: '#10b981', doc: '#3b82f6',
  researcher: '#06b6d4', qa: '#ef4444', devops: '#14b8a6',
  security: '#f97316',
}

const ALL_ROLES = ['user', 'po', 'pm', 'architect', 'coder', 'doc', 'researcher', 'qa', 'devops', 'security']

function getColor(role: string): string {
  return ROLE_COLORS[role.toLowerCase()] || '#6b7280'
}

function GraphView({ transitions }: { transitions: Record<string, string[]> }) {
  const { pos, w, h } = useMemo(() => {
    const allRoles = new Set<string>()
    for (const [from, tos] of Object.entries(transitions)) {
      allRoles.add(from)
      for (const t of tos) allRoles.add(t)
    }

    const inDegree: Record<string, number> = {}
    for (const r of allRoles) inDegree[r] = 0
    for (const tos of Object.values(transitions)) {
      for (const t of tos) { if (t in inDegree) inDegree[t]++ }
    }

    const layers: string[][] = []
    const done = new Set<string>()
    const rolesArr = Array.from(allRoles)
    let frontier = rolesArr.filter(r => inDegree[r] === 0)
    if (frontier.length === 0 && rolesArr.length > 0) frontier = [rolesArr[0]]
    while (frontier.length > 0) {
      layers.push(frontier)
      for (const r of frontier) done.add(r)
      const next: string[] = []
      for (const r of frontier) {
        for (const to of (transitions[r] || [])) {
          if (!done.has(to) && !next.includes(to)) next.push(to)
        }
      }
      for (const r of rolesArr) {
        if (!done.has(r) && !next.includes(r)) next.push(r)
      }
      frontier = next
    }

    const PAD = 60
    const GY = 100
    const pos: Record<string, { x: number; y: number }> = {}
    const maxInLayer = Math.max(...layers.map(l => l.length), 1)
    const maxW = 900

    layers.forEach((layer, li) => {
      const maxInRow = Math.min(layer.length, 5)
      const GW = Math.min(maxW / maxInRow, 160)
      const W = Math.min(GW - 20, 120)

      let rows: string[][]
      if (layer.length <= 5) {
        rows = [layer]
      } else {
        rows = []
        for (let i = 0; i < layer.length; i += 5) {
          rows.push(layer.slice(i, i + 5))
        }
      }

      rows.forEach((row, ri) => {
        const rowW = row.length * GW
        const startX = (Math.max(maxInLayer, layer.length) * GW - rowW) / 2 + PAD
        row.forEach((r, ci) => {
          pos[r] = { x: startX + ci * GW + W / 2, y: PAD + (li * GY) + ri * 70 + 25 }
        })
      })
    })

    const lastLayerY = Math.max(...Object.values(pos).map(p => p.y), 0)
    const maxX = Math.max(...Object.values(pos).map(p => p.x), 0)
    const width = Math.max(maxX + 100 + PAD, 500)
    const height = lastLayerY + 80
    return { pos, w: width, h: height }
  }, [transitions])

  return (
    <div style={{ display: 'inline-block', width: w + 'px', minWidth: '100%' }}>
      <svg width={w} height={h} style={{ display: 'block' }}>
        <defs>
          <marker id="arrowhead" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
            <path d="M0,0 L10,5 L0,10 Z" fill="#94a3b8" />
          </marker>
        </defs>
        {Object.entries(transitions).flatMap(([from, tos]) =>
          tos.map(to => {
            const fp = pos[from], tp = pos[to]
            if (!fp || !tp) return null
            const sx = fp.x, sy = fp.y + 20
            const ex = tp.x, ey = tp.y - 20
            const cy = (sy + ey) / 2
            if (sx === ex) {
              return <path key={`${from}->${to}`} d={`M${sx},${sy} L${ex},${ey}`} fill="none" stroke="#94a3b8" strokeWidth="2" markerEnd="url(#arrowhead)" />
            }
            return <path key={`${from}->${to}`} d={`M${sx},${sy} Q${(sx+ex)/2},${cy} ${ex},${ey}`} fill="none" stroke="#94a3b8" strokeWidth="2" markerEnd="url(#arrowhead)" />
          })
        )}
        {Object.entries(pos).map(([r, p]) => (
          <g key={r}>
            <rect x={p.x - 50} y={p.y - 20} width={100} height={40} rx="8" fill={getColor(r)} opacity="0.9" />
            <text x={p.x} y={p.y + 5} textAnchor="middle" fill="white" fontSize="12" fontWeight="600">
              {r.toUpperCase()}
            </text>
          </g>
        ))}
      </svg>
    </div>
  )
}

export function TransitionsEditor({ label, hint, value = {}, onChange }: Props) {
  const [newFrom, setNewFrom] = useState('user')
  const [newTo, setNewTo] = useState('')

  const transitions = value

  const addTransition = () => {
    if (!newFrom || !newTo) return
    const current = transitions[newFrom] || []
    if (current.includes(newTo)) return
    onChange({ ...transitions, [newFrom]: [...current, newTo] })
  }

  const removeTransition = (from: string, to: string) => {
    const current = transitions[from] || []
    onChange({ ...transitions, [from]: current.filter(t => t !== to) })
  }

  const removeFrom = (from: string) => {
    const next = { ...transitions }
    delete next[from]
    onChange(next)
  }

  return (
    <div className="mb-6">
      <div className="flex items-center gap-2 mb-2">
        <span className="text-[14px] font-semibold text-[#333]">{label}</span>
        {hint && <span className="text-[11px] text-[#bbb]">— {hint}</span>}
      </div>

      <div style={{ overflowX: 'scroll', border: '1px solid #eee', borderRadius: '10px', background: '#fff' }}>
        <GraphView transitions={transitions} />
      </div>

      <div className="bg-[#f8f9fa] border border-[#eee] rounded-lg p-4 mb-4">
        <div className="text-[12px] font-semibold text-[#555] mb-2">✏️ 新增 Transition</div>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-[11px] text-[#888]">從</span>
          <select
            value={newFrom}
            onChange={e => setNewFrom(e.target.value)}
            className="px-2 py-1.5 text-[12px] border border-[#ddd] rounded outline-none focus:border-[--color-primary] bg-white"
          >
            {ALL_ROLES.map(r => <option key={r} value={r}>{r.toUpperCase()}</option>)}
          </select>
          <span className="text-[12px] font-bold text-[#999]">→</span>
          <span className="text-[11px] text-[#888]">到</span>
          <select
            value={newTo}
            onChange={e => setNewTo(e.target.value)}
            className="px-2 py-1.5 text-[12px] border border-[#ddd] rounded outline-none focus:border-[--color-primary] bg-white"
          >
            <option value="">-- 選擇 --</option>
            {ALL_ROLES.filter(r => r !== newFrom).map(r => <option key={r} value={r}>{r.toUpperCase()}</option>)}
          </select>
          <button
            onClick={addTransition}
            disabled={!newTo}
            className="px-4 py-1.5 text-[12px] bg-[--color-primary] text-white rounded-md hover:bg-[--color-primary-hover] disabled:opacity-40"
          >
            ➕ 新增
          </button>
        </div>
      </div>

      <div className="space-y-2">
        <div className="text-[12px] font-semibold text-[#555] mb-1">📋 現有 Transition 列表</div>
        {Object.keys(transitions).length === 0 ? (
          <div className="text-[12px] text-[#bbb] italic">暫無 transition，請使用上方工具新增</div>
        ) : (
          Object.entries(transitions).map(([from, tos]) => (
            <div key={from} className="border border-[#eee] rounded-lg p-3 bg-[#fafafa]">
              <div className="flex items-center justify-between mb-2">
                <span className="text-[13px] font-bold text-[#555]" style={{ color: getColor(from) }}>◆ {from.toUpperCase()}</span>
                <button onClick={() => removeFrom(from)} className="text-[11px] text-[#e74c3c] bg-transparent border-0 cursor-pointer hover:underline">
                  移除此角色所有 transition
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {(tos || []).length === 0 ? (
                  <span className="text-[11px] text-[#bbb]">無目標</span>
                ) : (
                  (tos || []).map(to => (
                    <span
                      key={to}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] text-white"
                      style={{ backgroundColor: getColor(to) }}
                    >
                      {to.toUpperCase()}
                      <button
                        onClick={() => removeTransition(from, to)}
                        className="text-white/70 hover:text-white bg-transparent border-0 cursor-pointer text-[10px] ml-0.5"
                      >
                        ✕
                      </button>
                    </span>
                  ))
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  )
}
