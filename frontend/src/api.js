// Thin fetch wrapper for the backend API. No auth headers anywhere.
const BASE = '/api'

export async function listChats() {
  const r = await fetch(`${BASE}/chats`)
  return r.json()
}

export async function createChat(title = 'New chat') {
  const r = await fetch(`${BASE}/chats`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title }),
  })
  return r.json()
}

export async function renameChat(chatId, title) {
  const r = await fetch(`${BASE}/chats/${chatId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title }),
  })
  return r.json()
}

export async function deleteChat(chatId) {
  const r = await fetch(`${BASE}/chats/${chatId}`, { method: 'DELETE' })
  return r.json()
}

export async function getMessages(chatId) {
  const r = await fetch(`${BASE}/chats/${chatId}/messages`)
  return r.json()
}

export async function getSources(chatId) {
  const r = await fetch(`${BASE}/chats/${chatId}/sources`)
  return r.json()
}

export async function deleteSource(chatId, sourceId) {
  const r = await fetch(`${BASE}/chats/${chatId}/sources/${sourceId}`, { method: 'DELETE' })
  return r.json()
}

export async function ingestFiles(chatId, files) {
  const form = new FormData()
  form.append('chat_id', chatId)
  for (const f of files) form.append('files', f)
  const r = await fetch(`${BASE}/ingest/files`, { method: 'POST', body: form })
  return r.json()
}

export async function ingestDb(chatId, dialect, connectionString, label) {
  const r = await fetch(`${BASE}/ingest/db`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ chat_id: chatId, dialect, connection_string: connectionString, label }),
  })
  return r.json()
}

export async function streamChat(chatId, message, onToken, onDone, onError) {
  try {
    const resp = await fetch(`${BASE}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ chat_id: chatId, message }),
    })
    if (!resp.ok || !resp.body) {
      onError(`Server error: ${resp.status}`)
      return
    }
    const reader = resp.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n\n')
      buffer = lines.pop()
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue
        const payload = JSON.parse(line.slice(6))
        if (payload.type === 'token') onToken(payload.content)
        else if (payload.type === 'done') onDone(payload.cited_sources || [])
      }
    }
  } catch (e) {
    onError(String(e))
  }
}
