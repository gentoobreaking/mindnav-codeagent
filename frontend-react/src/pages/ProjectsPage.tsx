import { useEffect, useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { Layout } from '../components/Layout'
import { Card } from '../components/Card'
import { apiClient, isAuthenticated, logout } from '../api/client'
import type { Project } from '../types'

export function ProjectsPage() {
  const navigate = useNavigate()
  const [projects, setProjects] = useState<Project[]>([])
  const [loading, setLoading] = useState(true)

  const loadProjects = useCallback(async () => {
    const data = await apiClient.getProjects()
    if (data) {
      setProjects(data.projects)
    }
    setLoading(false)
  }, [])

  useEffect(() => {
    if (!isAuthenticated()) {
      navigate('/login')
      return
    }
    loadProjects()
  }, [navigate, loadProjects])

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  if (loading) {
    return (
      <Layout title="📊 MindNav CodeAgent 專案儀表板" onLogout={handleLogout}>
        <p className="text-center py-[60px]" style={{ color: 'var(--text-muted)' }}>載入中...</p>
      </Layout>
    )
  }

  return (
    <Layout title="📊 MindNav CodeAgent 專案儀表板" onRefresh={loadProjects} onLogout={handleLogout}>
      {!projects.length ? (
        <div className="text-center py-[60px] text-[15px]" style={{ color: 'var(--text-muted)' }}>
          📂 尚無專案 — 請在 Telegram Bot 使用 /set_project 加入專案
        </div>
      ) : (
        <>
          <h2 className="text-[16px] mb-4" style={{ color: 'var(--text-secondary)' }}>
            📁 系統管理的專案（{projects.length} 個）
          </h2>
          <div className="grid grid-cols-[repeat(auto-fill,minmax(280px,1fr))] gap-4">
            {projects.map(p => {
              const s = p.task_summary
              return (
                <Card
                  key={p.slug}
                  className="cursor-pointer hover:-translate-y-0.5 transition-all border-2 border-transparent hover:border-[--color-primary]"
                >
                  <div onClick={() => navigate(`/project/${p.slug}`)}>
                    <h3 className="text-[16px] mb-1.5" style={{ color: 'var(--text-primary)' }}>📁 {p.name}</h3>
                    <p className="text-[12px] mb-2.5" style={{ color: 'var(--text-muted)' }}>
                      {p.path}
                      {s.total ? ` · ${s.total} 個任務` : ' · 尚無任務'}
                    </p>
                    <div className="flex gap-2 text-[12px]">
                      <span className="px-2 py-0.5 rounded-[10px]" style={{ backgroundColor: 'var(--status-done-bg)', color: 'var(--status-done-text)' }}>
                        ✅ {s.done}
                      </span>
                      <span className="px-2 py-0.5 rounded-[10px]" style={{ backgroundColor: 'var(--status-progress-bg)', color: 'var(--status-progress-text)' }}>
                        🔄 {s.in_progress}
                      </span>
                      <span className="px-2 py-0.5 rounded-[10px]" style={{ backgroundColor: 'var(--status-pending-bg)', color: 'var(--status-pending-text)' }}>
                        ⏳ {s.pending}
                      </span>
                    </div>
                  </div>
                </Card>
              )
            })}
          </div>
        </>
      )}
    </Layout>
  )
  }