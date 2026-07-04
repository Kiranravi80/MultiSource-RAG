import React, { useRef, useState } from 'react'
import DbSourceModal from './DbSourceModal.jsx'

export default function ChatInputBar({ onSendMessage, onAttachFiles, onAddDbSource, disabled }) {
  const [text, setText] = useState('')
  const [pendingFiles, setPendingFiles] = useState([])
  const [dragOver, setDragOver] = useState(false)
  const [showDbModal, setShowDbModal] = useState(false)
  const fileInputRef = useRef(null)
  const textareaRef = useRef(null)

  const addFiles = (fileList) => {
    setPendingFiles((prev) => [...prev, ...Array.from(fileList)])
  }

  const removeFile = (idx) => {
    setPendingFiles((prev) => prev.filter((_, i) => i !== idx))
  }

  const handleSend = async () => {
    const trimmed = text.trim()
    if (!trimmed && pendingFiles.length === 0) return

    if (pendingFiles.length > 0) {
      await onAttachFiles(pendingFiles)
      setPendingFiles([])
    }
    if (trimmed) {
      onSendMessage(trimmed)
      setText('')
    }
    if (textareaRef.current) textareaRef.current.style.height = 'auto'
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const autoGrow = (e) => {
    setText(e.target.value)
    e.target.style.height = 'auto'
    e.target.style.height = Math.min(e.target.scrollHeight, 160) + 'px'
  }

  return (
    <div className="input-bar-wrap">
      {pendingFiles.length > 0 && (
        <div className="attached-files-preview">
          {pendingFiles.map((f, i) => (
            <div className="attached-file-chip" key={i}>
              📎 {f.name}
              <button onClick={() => removeFile(i)}>✕</button>
            </div>
          ))}
        </div>
      )}
      <div
        className={`input-bar ${dragOver ? 'dragover' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragOver(false)
          if (e.dataTransfer.files?.length) addFiles(e.dataTransfer.files)
        }}
      >
        <button className="icon-btn" title="Attach file" onClick={() => fileInputRef.current?.click()}>📎</button>
        <input
          ref={fileInputRef}
          type="file"
          multiple
          style={{ display: 'none' }}
          onChange={(e) => { if (e.target.files?.length) addFiles(e.target.files); e.target.value = '' }}
        />
        <button className="icon-btn" title="Add DB source" onClick={() => setShowDbModal(true)}>🗄️</button>
        <textarea
          ref={textareaRef}
          rows={1}
          placeholder="Ask a question, or drop a file/paste a DB connection…"
          value={text}
          onChange={autoGrow}
          onKeyDown={handleKeyDown}
          disabled={disabled}
        />
        <button className="send-btn" onClick={handleSend} disabled={disabled || (!text.trim() && pendingFiles.length === 0)}>
          Send
        </button>
      </div>
      <div className="hint-text">Drag & drop files anywhere in this box · PDF, DOCX, PPTX, XLSX, CSV, images, audio, video, SQLite files</div>

      {showDbModal && (
        <DbSourceModal
          onClose={() => setShowDbModal(false)}
          onSubmit={async ({ dialect, connectionString, label }) => {
            await onAddDbSource(dialect, connectionString, label)
          }}
        />
      )}
    </div>
  )
}
