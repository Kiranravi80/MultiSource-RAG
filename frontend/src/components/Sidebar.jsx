import React, { useState } from 'react'

export default function Sidebar({ chats, activeChatId, onSelect, onNewChat, onRename, onDelete }) {
  const [editingId, setEditingId] = useState(null)
  const [editValue, setEditValue] = useState('')

  const startEdit = (chat) => {
    setEditingId(chat.chat_id)
    setEditValue(chat.title)
  }

  const commitEdit = (chatId) => {
    if (editValue.trim()) onRename(chatId, editValue.trim())
    setEditingId(null)
  }

  return (
    <div className="sidebar">
      <div className="sidebar-header">
        <button className="new-chat-btn" onClick={onNewChat}>+ New chat</button>
      </div>
      <div className="chat-list">
        {chats.map((chat) => (
          <div
            key={chat.chat_id}
            className={`chat-list-item ${chat.chat_id === activeChatId ? 'active' : ''}`}
            onClick={() => onSelect(chat.chat_id)}
          >
            {editingId === chat.chat_id ? (
              <input
                autoFocus
                value={editValue}
                onChange={(e) => setEditValue(e.target.value)}
                onBlur={() => commitEdit(chat.chat_id)}
                onKeyDown={(e) => e.key === 'Enter' && commitEdit(chat.chat_id)}
                onClick={(e) => e.stopPropagation()}
                style={{ background: '#0f1115', border: '1px solid #334155', borderRadius: 6, color: '#fff', padding: '3px 6px', width: '100%' }}
              />
            ) : (
              <span className="chat-title-text">{chat.title}</span>
            )}
            <div className="chat-item-actions">
              <button className="icon-btn-tiny" title="Rename" onClick={(e) => { e.stopPropagation(); startEdit(chat) }}>✏️</button>
              <button className="icon-btn-tiny" title="Delete" onClick={(e) => { e.stopPropagation(); onDelete(chat.chat_id) }}>🗑️</button>
            </div>
          </div>
        ))}
        {chats.length === 0 && (
          <div style={{ color: '#64748b', fontSize: 13, padding: 12 }}>No chats yet. Start a new one!</div>
        )}
      </div>
    </div>
  )
}
