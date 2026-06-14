const API_BASE = ''

function getToken(): string {
  return localStorage.getItem('token') || ''
}

async function api<T>(path: string, options: RequestInit = {}): Promise<T | null> {
  const token = getToken()
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {
        ...options.headers,
        Authorization: `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
    })
    if (res.status === 401) {
      localStorage.removeItem('token')
      window.location.href = '/login'
      return null
    }
    return res.json()
  } catch {
    return null
  }
}

export const apiClient = {
  get: <T>(path: string) => api<T>(path),

  post: <T>(path: string, body: unknown) =>
    api<T>(path, { method: 'POST', body: JSON.stringify(body) }),

  login: async (password: string): Promise<{ token: string } | null> => {
    try {
      const res = await fetch(`${API_BASE}/api/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password }),
      })
      if (!res.ok) return null
      return res.json()
    } catch {
      return null
    }
  },

  getProjects: async () => {
    const res = await api<{ data: import('../types').Project[] }>('/api/v1/projects')
    if (!res) return null
    return { projects: res.data }
  },

  getPendingTasks: async () => {
    const res = await api<{ data: import('../types').Task[] }>('/api/v1/tasks/pending?page=1&page_size=500')
    if (!res) return null
    return res.data
  },

  getProjectTasks: (slug: string) =>
    api<{ data: { tasks: import('../types').Task[]; summary: import('../types').TaskSummary } }>(
      `/api/v1/projects/${slug}/tasks`
    ).then(r => r ? r.data : null),

  getProjectBurndown: (slug: string) =>
    api<{ data: import('../types').BurndownData }>(`/api/v1/projects/${slug}/burndown`)
      .then(r => r ? r.data : null),

  getFile: (path: string): Promise<string | null> =>
    fetch(`/api/file/${path}`).then(r => (r.ok ? r.text() : null)),
}

export function isAuthenticated(): boolean {
  return !!getToken()
}

export function logout(): void {
  localStorage.removeItem('token')
  window.location.href = '/login'
}