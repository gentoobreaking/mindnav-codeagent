import { useState } from 'react'

interface FilterBarProps {
  onFilterChange?: (filters: FilterState) => void
}

export interface FilterState {
  status: string
  priority: string
  search: string
}

const statusMap: Record<string, string> = {
  done: '已完成',
  'in-progress': '進行中',
  pending: '待實作',
  skip: '已跳過',
}

const priorityMap: Record<string, string> = {
  high: '高',
  medium: '中',
  low: '低',
}

export function FilterBar({ onFilterChange }: FilterBarProps) {
  const [filters, setFilters] = useState<FilterState>({
    status: '',
    priority: '',
    search: '',
  })

  const handleChange = (key: keyof FilterState, value: string) => {
    const newFilters = { ...filters, [key]: value }
    setFilters(newFilters)
    onFilterChange?.(newFilters)
  }

  return (
    <div className="flex gap-2.5 mb-4 flex-wrap">
      <select
        value={filters.status}
        onChange={e => handleChange('status', e.target.value)}
        className="px-3 py-2 text-[13px] border border-[#ddd] rounded-md outline-none focus:border-[--color-primary]"
      >
        <option value="">全部狀態</option>
        {Object.entries(statusMap).map(([k, v]) => (
          <option key={k} value={k}>{v}</option>
        ))}
      </select>

      <select
        value={filters.priority}
        onChange={e => handleChange('priority', e.target.value)}
        className="px-3 py-2 text-[13px] border border-[#ddd] rounded-md outline-none focus:border-[--color-primary]"
      >
        <option value="">全部優先級</option>
        {Object.entries(priorityMap).map(([k, v]) => (
          <option key={k} value={k}>{v}</option>
        ))}
      </select>

      <input
        type="text"
        placeholder="搜尋任務..."
        value={filters.search}
        onChange={e => handleChange('search', e.target.value)}
        className="px-3 py-2 text-[13px] border border-[#ddd] rounded-md outline-none focus:border-[--color-primary] flex-1 min-w-[200px]"
      />
    </div>
  )
}

export function applyFilters<T extends { title: string; status: string; priority: string }>(
  items: T[],
  filters: FilterState
): T[] {
  return items.filter(item => {
    if (filters.status && item.status !== filters.status) return false
    if (filters.priority && item.priority !== filters.priority) return false
    if (filters.search) {
      const q = filters.search.toLowerCase()
      if (!item.title.toLowerCase().includes(q)) return false
    }
    return true
  })
}