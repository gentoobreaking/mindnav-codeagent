import { Routes, Route, Navigate } from 'react-router-dom'
import { LoginPage } from './pages/LoginPage'
import { ProjectsPage } from './pages/ProjectsPage'
import { PendingTasksPage } from './pages/PendingTasksPage'
import { ProjectDetailPage } from './pages/ProjectDetailPage'
import { SessionsPage } from './pages/SessionsPage'
import { LogsPage } from './pages/LogsPage'
import { ApiKeysPage } from './pages/ApiKeysPage'
import { ConfigPage } from './pages/ConfigPage'
import { AnalyticsPage } from './pages/AnalyticsPage'
import { WorkersPage } from './pages/WorkersPage'
import { TaskBoardPage } from './pages/TaskBoardPage'
import { SkillsPage } from './pages/SkillsPage'
import { GitHistoryPage } from './pages/GitHistoryPage'
import { RoleManagerPage } from './pages/RoleManagerPage'
import { SemanticClassifierPanel } from './components/SemanticClassifierPanel'
import { ThemeProvider } from './components/ThemeProvider'

export default function App() {
  return (
    <ThemeProvider>
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/analytics" element={<AnalyticsPage />} />
      <Route path="/" element={<ProjectsPage />} />
      <Route path="/pending" element={<PendingTasksPage />} />
      <Route path="/project/:slug" element={<ProjectDetailPage />} />
       <Route path="/sessions" element={<SessionsPage />} />
       <Route path="/workers" element={<WorkersPage />} />
       <Route path="/board" element={<TaskBoardPage />} />
       <Route path="/logs" element={<LogsPage />} />
      <Route path="/keys" element={<ApiKeysPage />} />
       <Route path="/config" element={<ConfigPage />} />
       <Route path="/skills" element={<SkillsPage />} />
       <Route path="/git" element={<GitHistoryPage />} />
       <Route path="/roles" element={<RoleManagerPage />} />
       <Route path="/semantic" element={<SemanticClassifierPanel />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    </ThemeProvider>
  )
}