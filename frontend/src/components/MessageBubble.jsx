import React from 'react'
import ReactMarkdown from 'react-markdown'

export default function MessageBubble({ role, content, citedSources, isError }) {
  if (role === 'system') {
    return (
      <div className="msg-row">
        <div className={`msg-bubble ${isError ? 'error' : 'system'}`}>{content}</div>
      </div>
    )
  }

  return (
    <div className={`msg-row ${role}`}>
      <div className={`msg-bubble ${role}`}>
        <ReactMarkdown>{content || ''}</ReactMarkdown>
        {citedSources && citedSources.length > 0 && (
          <div className="cited-sources">
            {citedSources.map((c, i) => (
              <span className="cite-pill" key={i}>
                {c.filename}{c.location ? ` · ${c.location}` : ''}
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
