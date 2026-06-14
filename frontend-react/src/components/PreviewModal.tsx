import { useEffect, useRef } from 'react'
import { marked } from 'marked'

interface PreviewModalProps {
  title: string
  content: string | null
  onClose: () => void
  loading?: boolean
}

export function PreviewModal({ title, content, onClose, loading }: PreviewModalProps) {
  const backdropRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', handleKey)
    return () => document.removeEventListener('keydown', handleKey)
  }, [onClose])

  const handleBackdropClick = (e: React.MouseEvent) => {
    if (e.target === backdropRef.current) onClose()
  }

  const htmlContent = content ? marked.parse(content) : ''

  return (
    <div
      ref={backdropRef}
      onClick={handleBackdropClick}
      className="fixed inset-0 bg-black/40 z-[999] flex items-start justify-center pt-[5%]"
    >
      <div className="bg-white rounded-xl w-[90%] max-h-[90vh] flex flex-col shadow-[0_8px_40px_rgba(0,0,0,.2)] z-[1000]">
        <div className="flex items-center justify-between px-6 py-4 border-b border-[#eee]">
          <span className="font-semibold text-[15px]">{title}</span>
          <button
            onClick={onClose}
            className="text-[#999] hover:text-[#333] text-xl bg-transparent border-0 cursor-pointer p-1"
          >
            ✕
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-6 leading-[1.7] text-[14px]">
          {loading && <p className="text-[#999]">載入中...</p>}
          {htmlContent && (
            <div
              dangerouslySetInnerHTML={{ __html: htmlContent as string }}
              className="prose"
            />
          )}
        </div>
      </div>
    </div>
  )
}