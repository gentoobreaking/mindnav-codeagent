import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { apiClient } from '../api/client'

export function LoginPage() {
  const navigate = useNavigate()
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const handleLogin = async () => {
    if (!password.trim()) return
    setLoading(true)
    setError('')

    const data = await apiClient.login(password)
    if (data?.token) {
      localStorage.setItem('token', data.token)
      navigate('/')
    } else {
      setError('密碼錯誤')
    }
    setLoading(false)
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') handleLogin()
  }

  return (
    <div className="flex items-center justify-center min-h-screen bg-gradient-to-br from-[#667eea] to-[#764ba2]">
      <div className="bg-white p-10 rounded-xl shadow-[0_8px_32px_rgba(0,0,0,.15)] w-[340px] text-center">
        <h1 className="text-[22px] font-semibold mb-2 text-[#333]">🔐 MindNav 專案儀表板</h1>
        <p className="text-[#666] text-sm mb-6">請輸入密碼以檢視系統處理中的專案</p>

        <input
          type="password"
          value={password}
          onChange={e => setPassword(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="密碼"
          className="w-full px-4 py-3 text-[15px] border border-[#ddd] rounded-lg outline-none focus:border-[--color-primary]"
          disabled={loading}
        />

        <button
          onClick={handleLogin}
          disabled={loading}
          className="w-full mt-3 py-3 text-[15px] text-white bg-[--color-primary] border-0 rounded-lg cursor-pointer hover:bg-[--color-primary-hover] disabled:opacity-50"
        >
          {loading ? '驗證中...' : '登入'}
        </button>

        {error && <p className="text-[#e74c3c] text-[13px] mt-2">{error}</p>}
      </div>
    </div>
  )
}