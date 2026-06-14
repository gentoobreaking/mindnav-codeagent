import { useState, useEffect } from 'react'
import { VersionHistoryPanel } from '../components/VersionHistoryPanel'
import Editor from '@monaco-editor/react'
import { marked } from 'marked'

interface RoleInfo {
  name: string
  display_name: string
  file_count: number
}

interface FileInfo {
  name: string
  size: number
  modified: string
  exists: boolean
  has_backup: boolean
}

interface FileData {
  role: string
  filename: string
  content: string
  exists: boolean
  is_default?: boolean
}

const API_BASE = '/api/roles'

export function RoleManagerPage() {
  const [roles, setRoles] = useState<RoleInfo[]>([])
  const [selectedRole, setSelectedRole] = useState<string>('')
  const [files, setFiles] = useState<FileInfo[]>([])
  const [selectedFile, setSelectedFile] = useState<string>('')
  const [content, setContent] = useState<string>('')
  const [originalContent, setOriginalContent] = useState<string>('')
  const [isPreview, setIsPreview] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string>('')
  const [success, setSuccess] = useState<string>('')
  const [showHistory, setShowHistory] = useState(false)

  // Load roles on mount
  useEffect(() => {
    fetch(API_BASE)
      .then(res => res.json())
      .then(data => {
        setRoles(data.roles || [])
        if (data.roles?.length > 0) {
          setSelectedRole(data.roles[0].name)
        }
      })
      .catch(err => setError('Failed to load roles: ' + err.message))
  }, [])

  // Load files when role changes
  useEffect(() => {
    if (!selectedRole) return
    setSelectedFile('')
    setContent('')
    setOriginalContent('')
    
    fetch(`${API_BASE}/${selectedRole}/files`)
      .then(res => res.json())
      .then(data => setFiles(data.files || []))
      .catch(err => setError('Failed to load files: ' + err.message))
  }, [selectedRole])

  // Load file content when file is selected
  useEffect(() => {
    if (!selectedRole || !selectedFile) return
    
    setLoading(true)
    fetch(`${API_BASE}/${selectedRole}/files/${selectedFile}`)
      .then(res => {
        if (!res.ok) throw new Error('File not found')
        return res.json()
      })
      .then((data: FileData) => {
        setContent(data.content)
        setOriginalContent(data.content)
        setError('')
      })
      .catch(err => {
        setError('Failed to load file: ' + err.message)
        setContent('')
      })
      .finally(() => setLoading(false))
  }, [selectedRole, selectedFile])

  const handleSave = async () => {
    if (!selectedRole || !selectedFile) return
    
    // Validate first
    const validateRes = await fetch(
      `${API_BASE}/${selectedRole}/files/${selectedFile}/validate`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content })
      }
    )
    const validateData = await validateRes.json()
    
    if (!validateData.valid) {
      setIsSaving(false)
      const errors = validateData.errors.map((e: any) => e.message).join('; ')
      setError(`Validation failed: ${errors}`)
      return
    }
    
    // Show warnings if any
    if (validateData.warnings?.length > 0) {
      const warnings = validateData.warnings.map((w: any) => w.message).join('; ')
      setSuccess(`Note: ${warnings}`)
    }
    
    setIsSaving(true)
    setError('')
    setSuccess('')
    
    try {
      const res = await fetch(`${API_BASE}/${selectedRole}/files/${selectedFile}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content })
      })
      
      if (!res.ok) {
        const data = await res.json()
        throw new Error(data.detail || 'Failed to save')
      }
      
      const data = await res.json()
      setSuccess(`Saved successfully! ${data.backup_created ? 'Backup created.' : ''}`)
      setOriginalContent(content)
      
      // Refresh file list
      const filesRes = await fetch(`${API_BASE}/${selectedRole}/files`)
      const filesData = await filesRes.json()
      setFiles(filesData.files || [])
    } catch (err: any) {
      setError('Failed to save: ' + err.message)
    } finally {
      setIsSaving(false)
    }
  }

  const handleReset = async () => {
    if (!selectedRole || !selectedFile) return
    if (!confirm('Reset file to backup version?')) return
    
    setError('')
    setSuccess('')
    
    try {
      const res = await fetch(`${API_BASE}/${selectedRole}/files/${selectedFile}/reset`, {
        method: 'POST'
      })
      
      if (!res.ok) {
        const data = await res.json()
        throw new Error(data.detail || 'Failed to reset')
      }
      
      // Reload file content
      const contentRes = await fetch(`${API_BASE}/${selectedRole}/files/${selectedFile}`)
      const contentData = await contentRes.json()
      setContent(contentData.content)
      setOriginalContent(contentData.content)
      setSuccess('File reset to backup successfully!')
      
      // Refresh file list
      const filesRes = await fetch(`${API_BASE}/${selectedRole}/files`)
      const filesData = await filesRes.json()
      setFiles(filesData.files || [])
    } catch (err: any) {
      setError('Failed to reset: ' + err.message)
    }
  }

  const hasChanges = content !== originalContent

  const renderMarkdown = (md: string) => {
    try {
      return marked.parse(md) as string
    } catch {
      return '<p>Error rendering markdown</p>'
    }
  }

  return (
    <div className="min-h-screen bg-gray-900 text-gray-100 p-6">
      {/* Header */}
      <div className="mb-6">
        <h1 className="text-3xl font-bold">🎭 Role Manager</h1>
        <p className="text-gray-400 mt-1">Edit agent configuration files</p>
      </div>

      {/* Messages */}
      {error && (
        <div className="mb-4 p-3 bg-red-900/50 border border-red-700 rounded text-red-200">
          {error}
        </div>
      )}
      {success && (
        <div className="mb-4 p-3 bg-green-900/50 border border-green-700 rounded text-green-200">
          {success}
        </div>
      )}

      {/* Main Layout */}
      <div className="grid grid-cols-12 gap-4">
        {/* Role Sidebar */}
        <div className="col-span-2 bg-gray-800 rounded-lg p-4">
          <h2 className="text-lg font-semibold mb-3">Roles</h2>
          <div className="space-y-1">
            {roles.map(role => (
              <button
                key={role.name}
                onClick={() => setSelectedRole(role.name)}
                className={`w-full text-left px-3 py-2 rounded transition-colors ${
                  selectedRole === role.name
                    ? 'bg-blue-600 text-white'
                    : 'hover:bg-gray-700'
                }`}
              >
                <div className="font-medium">{role.display_name}</div>
                <div className="text-sm text-gray-400">{role.file_count} files</div>
              </button>
            ))}
          </div>
        </div>

        {/* File List */}
        <div className="col-span-2 bg-gray-800 rounded-lg p-4">
          <h2 className="text-lg font-semibold mb-3">Files</h2>
          {selectedRole ? (
            <div className="space-y-1">
              {files.map(file => (
                <button
                  key={file.name}
                  onClick={() => {
                    setSelectedFile(file.name)
                    setIsPreview(false)
                  }}
                  className={`w-full text-left px-3 py-2 rounded transition-colors ${
                    selectedFile === file.name
                      ? 'bg-blue-600 text-white'
                      : 'hover:bg-gray-700'
                  } ${!file.exists ? 'text-gray-500 italic' : ''}`}
                >
                  <div className="flex justify-between items-center">
                    <span>{file.name}</span>
                    {file.has_backup && (
                      <span className="text-xs text-yellow-500">.bak</span>
                    )}
                  </div>
                  {file.exists && (
                    <div className="text-xs text-gray-400">
                      {file.size} bytes
                    </div>
                  )}
                </button>
              ))}
            </div>
          ) : (
            <div className="text-gray-500 text-sm">Select a role first</div>
          )}
        </div>

        {/* Editor */}
        <div className="col-span-8 bg-gray-800 rounded-lg p-4">
          {selectedFile ? (
            <>
              {/* Toolbar */}
              <div className="flex justify-between items-center mb-3 pb-3 border-b border-gray-700">
                <div className="text-sm text-gray-400">
                  config/{selectedRole}/{selectedFile}
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={() => setIsPreview(false)}
                    className={`px-3 py-1 rounded ${
                      !isPreview ? 'bg-blue-600' : 'bg-gray-700 hover:bg-gray-600'
                    }`}
                  >
                    Edit
                  </button>
                  <button
                    onClick={() => setIsPreview(true)}
                    className={`px-3 py-1 rounded ${
                      isPreview ? 'bg-blue-600' : 'bg-gray-700 hover:bg-gray-600'
                    }`}
                  >
                    Preview
                  </button>
                  <button
                    onClick={handleReset}
                    disabled={!files.find(f => f.name === selectedFile)?.has_backup}
                    className="px-3 py-1 rounded bg-yellow-700 hover:bg-yellow-600 disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    Reset
                  </button>
                  <button
                    onClick={handleSave}
                    disabled={isSaving || !hasChanges}
                    className={`px-3 py-1 rounded ${
                      hasChanges
                        ? 'bg-green-700 hover:bg-green-600'
                        : 'bg-gray-700 opacity-50 cursor-not-allowed'
                    }`}
                  >
                    {isSaving ? 'Saving...' : 'Save'}
                  </button>
                  <button
                    onClick={() => setShowHistory(true)}
                    disabled={!selectedRole || !selectedFile}
                    className="px-3 py-1 bg-purple-700 hover:bg-purple-600 rounded"
                  >
                    History
                  </button>
                </div>
              </div>

              {loading ? (
                <div className="text-center py-8 text-gray-400">Loading...</div>
              ) : isPreview ? (
                <div
                  className="prose prose-invert max-w-none min-h-[500px] overflow-auto"
                  dangerouslySetInnerHTML={{ __html: renderMarkdown(content) }}
                />
              ) : (
                <Editor
                  height="500px"
                  defaultLanguage="markdown"
                  value={content}
                  onChange={(value) => setContent(value || '')}
                  theme="vs-dark"
                  options={{
                    minimap: { enabled: false },
                    fontSize: 14,
                    wordWrap: 'on',
                    scrollBeyondLastLine: false,
                    lineNumbers: 'on',
                    folding: true,
                    renderWhitespace: 'selection'
                  }}
                />
              )}

              {hasChanges && !isPreview && (
                <div className="mt-2 text-sm text-yellow-400">
                  Unsaved changes
                </div>
              )}
            </>
          ) : (
            <div className="text-center py-8 text-gray-500">
              Select a file to edit
            </div>
          )}
        </div>
      </div>

      {showHistory && (
        <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50 p-8">
          <div className="max-w-4xl w-full max-h-full">
            <VersionHistoryPanel
              role={selectedRole}
              filename={selectedFile}
              onClose={() => setShowHistory(false)}
            />
          </div>
        </div>
      )}
    </div>
  )
}
