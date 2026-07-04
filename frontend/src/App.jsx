import React, { useEffect, useState } from 'react'
import Sidebar from './components/Sidebar.jsx'
import ChatWindow from './components/ChatWindow.jsx'
import { listChats, createChat, renameChat, deleteChat } from './api.js'

export default function App() {
  const [chats, setChats] = useState([])
  const [activeChatId, setActiveChatId] = useState(null)

  useEffect(() => {
    init()
  }, [])

  const init = async () => {
    let list = await listChats()
    if (!list || list.length === 0) {
      const c = await createChat('New chat')
      list = [c]
    }
    setChats(list)
    const lastActive = localStorage.getItem('active_chat_id')
    const found = list.find((c) => c.chat_id === lastActive)
    setActiveChatId(found ? found.chat_id : list[0].chat_id)
  }

  const selectChat = (id) => {
    setActiveChatId(id)
    localStorage.setItem('active_chat_id', id)
  }

  const handleNewChat = async () => {
    const c = await createChat('New chat')
    setChats((prev) => [c, ...prev])
    selectChat(c.chat_id)
  }

  const handleRename = async (chatId, title) => {
    const updated = await renameChat(chatId, title)
    setChats((prev) => prev.map((c) => (c.chat_id === chatId ? updated : c)))
  }

  const handleDelete = async (chatId) => {
    await deleteChat(chatId)
    const remaining = chats.filter((c) => c.chat_id !== chatId)
    setChats(remaining)
    if (activeChatId === chatId) {
      if (remaining.length > 0) selectChat(remaining[0].chat_id)
      else handleNewChat()
    }
  }

  const activeChat = chats.find((c) => c.chat_id === activeChatId)

  return (
    <div className="app-shell">
      <Sidebar
        chats={chats}
        activeChatId={activeChatId}
        onSelect={selectChat}
        onNewChat={handleNewChat}
        onRename={handleRename}
        onDelete={handleDelete}
      />
      {activeChatId && (
        <ChatWindow key={activeChatId} chatId={activeChatId} chatTitle={activeChat?.title || 'Chat'} />
      )}
    </div>
  )
}
