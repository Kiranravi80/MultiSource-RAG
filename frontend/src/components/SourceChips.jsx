import React from 'react'

const TYPE_ICON = {
  pdf: '📄', docx: '📄', pptx: '📊', csv: '📈', xlsx: '📈',
  image: '🖼️', audio: '🎵', video: '🎬',
  sqlite_file: '🗄️', postgres_db: '🗄️', mysql_db: '🗄️', sqlite_db: '🗄️',
}

export default function SourceChips({ sources, onRemove }) {
  if (!sources || sources.length === 0) return null
  return (
    <div className="source-chips">
      {sources.map((s) => (
        <div className="source-chip" key={s.source_id}>
          <span className={`status-dot status-${s.status}`} title={s.status}></span>
          <span>{TYPE_ICON[s.type] || '📎'}</span>
          <span>{s.filename}</span>
          {s.status === 'ready' && <span style={{ color: '#64748b' }}>({s.chunk_count} chunks)</span>}
          {s.status === 'error' && <span style={{ color: '#f87171' }} title={s.error_message}>failed</span>}
          <button onClick={() => onRemove(s.source_id)} title="Remove source">✕</button>
        </div>
      ))}
    </div>
  )
}
