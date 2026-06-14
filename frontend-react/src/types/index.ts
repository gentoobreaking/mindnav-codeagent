export interface Task {
  id: string
  title: string
  status: 'done' | 'in-progress' | 'pending' | 'skip' | 'blocked'
  priority: 'high' | 'medium' | 'low'
  assignee: string
  created: string
  updated: string
  ac_done: number
  ac_total: number
  file_path?: string
  project?: string
  failure_count?: number
}

export interface TaskSummary {
  total: number
  done: number
  in_progress: number
  pending: number
  skipped: number
}

export interface Project {
  slug: string
  name: string
  path: string
  created: string
  updated: string
  thread_ids: string[]
  task_summary: TaskSummary
}

export interface BurndownData {
  dates: string[]
  actual: number[]
  ideal: number[]
}

export interface ApiResponse<T> {
  success: boolean
  data: T
  error: string | null
}