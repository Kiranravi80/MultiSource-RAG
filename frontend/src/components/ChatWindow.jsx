import React, { useEffect, useRef, useState } from 'react'
import MessageBubble from './MessageBubble.jsx'
import ChatInputBar from './ChatInputBar.jsx'
import SourceChips from './SourceChips.jsx'
import { getMessages, getSources, ingestFiles, ingestDb, deleteSource, streamChat } from '../api.js'

export default function ChatWindow({ chatId, chatTitle }) {
  const [messages, setMessages] = useState([])
  const [sources, setSources] = useState([])
  const [streamingText, setStreamingText] = useState('')
  const [isStreaming, setIsStreaming] = useState(false)
  const [isSending, setIsSending] = useState(false)
  const scrollRef = useRef(null)

  useEffect(() => {
    if (!chatId) return
    loadAll()
    const interval = setInterval(refreshSources, 3000) // poll ingestion status
    return () => clearInterval(interval)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chatId])

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, streamingText])

  const loadAll = async () => {
    const [msgs, srcs] = await Promise.all([getMessages(chatId), getSources(chatId)])
    setMessages(msgs)
    setSources(srcs)
  }

  const refreshSources = async () => {
    if (!chatId) return
    const srcs = await getSources(chatId)
    setSources(srcs)
  }

  const pushLocalSystemMessage = (content, isError = false) => {
    setMessages((prev) => [...prev, { role: 'system', content, isError, timestamp: new Date().toISOString() }])
  }

  const handleAttachFiles = async (files) => {
    pushLocalSystemMessage(`⏳ Uploading ${files.length} file${files.length > 1 ? 's' : ''}…`)
    const res = await ingestFiles(chatId, files)
    for (const r of res.results || []) {
      if (r.ok) {
        pushLocalSystemMessage(`✅ Added "${r.filename}" (${r.chunk_count} chunks indexed)`)
      } else {
        pushLocalSystemMessage(`⚠️ Failed to ingest "${r.filename}": ${r.error}`, true)
      }
    }
    refreshSources()
  }

  const handleAddDbSource = async (dialect, connectionString, label) => {
    pushLocalSystemMessage(`⏳ Connecting to ${dialect} database…`)
    const r = await ingestDb(chatId, dialect, connectionString, label)
    if (r.ok) {
      pushLocalSystemMessage(`✅ Connected "${r.filename}" — introspected ${r.table_count} table(s)`)
    } else {
      pushLocalSystemMessage(`⚠️ Failed to connect: ${r.error}`, true)
      throw new Error(r.error)
    }
    refreshSources()
  }

  const handleSendMessage = async (text) => {
    setMessages((prev) => [...prev, { role: 'user', content: text, timestamp: new Date().toISOString() }])
    setIsSending(true)
    setIsStreaming(true)
    setStreamingText('')

    let finalText = ''
    await streamChat(
      chatId,
      text,
      (token) => {
        finalText += token
        setStreamingText(finalText)
      },
      (citedSources) => {
        setMessages((prev) => [...prev, { role: 'assistant', content: finalText, cited_sources: citedSources, timestamp: new Date().toISOString() }])
        setStreamingText('')
        setIsStreaming(false)
        setIsSending(false)
      },
      (err) => {
        pushLocalSystemMessage(`⚠️ ${err}`, true)
        setStreamingText('')
        setIsStreaming(false)
        setIsSending(false)
      }
    )
  }

  const handleRemoveSource = async (sourceId) => {
    await deleteSource(chatId, sourceId)
    refreshSources()
  }

  return (
    <div className="main-panel">
      <div className="chat-header">{chatTitle}</div>
      <SourceChips sources={sources} onRemove={handleRemoveSource} />
      <div className="messages-area" ref={scrollRef}>
        {messages.length === 0 && !isStreaming && (
          <div className="empty-state">
            <h2>Start the conversation</h2>
            <p>Drop a PDF, spreadsheet, image, audio/video file, or connect a database using the icons
            in the message box below — then ask anything about it.</p>
          </div>
        )}
        {messages.map((m, i) => (
          <MessageBubble
            key={i}
            role={m.role}
            content={m.content}
            citedSources={m.cited_sources}
            isError={m.isError}
          />
        ))}
        {isStreaming && (
          streamingText ? (
            <MessageBubble role="assistant" content={streamingText} />
          ) : (
            <div className="msg-row">
              <div className="msg-bubble assistant typing-dots">
                <span></span><span></span><span></span>
              </div>
            </div>
          )
        )}
      </div>
      <ChatInputBar
        onSendMessage={handleSendMessage}
        onAttachFiles={handleAttachFiles}
        onAddDbSource={handleAddDbSource}
        disabled={isSending}
      />
    </div>
  )
}
