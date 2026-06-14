import { ReactNode } from 'react'

interface CardProps {
  children: ReactNode
  className?: string
}

export function Card({ children, className = '' }: CardProps) {
  return (
    <div
      className={`rounded-[10px] p-5 shadow-[0_2px_8px_rgba(0,0,0,.06)] ${className}`}
      style={{ backgroundColor: 'var(--bg-card)' }}
    >
      {children}
    </div>
  )
}

interface StatCardProps {
  label: string
  value: number | string
  color: 'total' | 'done' | 'progress' | 'pending' | 'skip'
}

const colorMap = {
  total: 'bg-[--color-card-total]',
  done: 'bg-[--color-card-done]',
  progress: 'bg-[--color-card-progress]',
  pending: 'bg-[--color-card-pending]',
  skip: 'bg-[--color-card-skip]',
}

export function StatCard({ label, value, color }: StatCardProps) {
  return (
    <div className={`${colorMap[color]} text-white p-4 rounded-[10px] text-center`}>
      <div className="text-[28px] font-bold">{value}</div>
      <div className="text-[13px] opacity-90 mt-1">{label}</div>
    </div>
  )
}