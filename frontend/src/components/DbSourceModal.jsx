import React, { useState } from 'react'

export default function DbSourceModal({ onClose, onSubmit }) {
  const [dialect, setDialect] = useState('postgres')
  const [connStr, setConnStr] = useState('')
  const [label, setLabel] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const placeholderFor = (d) => {
    if (d === 'postgres') return 'postgresql://user:password@host:5432/dbname'
    if (d === 'mysql') return 'mysql+pymysql://user:password@host:3306/dbname'
    return 'sqlite:////absolute/path/to/file.db'
  }

  const submit = async () => {
    if (!connStr.trim()) {
      setError('Connection string is required.')
      return
    }
    setLoading(true)
    setError('')
    try {
      await onSubmit({ dialect, connectionString: connStr.trim(), label: label.trim() || undefined })
      onClose()
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()}>
        <h3>Add database source</h3>
        <label>Database type</label>
        <select value={dialect} onChange={(e) => setDialect(e.target.value)}>
          <option value="postgres">PostgreSQL</option>
          <option value="mysql">MySQL</option>
          <option value="sqlite">SQLite</option>
        </select>
        <label>Connection string</label>
        <input
          value={connStr}
          onChange={(e) => setConnStr(e.target.value)}
          placeholder={placeholderFor(dialect)}
        />
        <label>Label (optional)</label>
        <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. sales_db" />
        {error && <div className="modal-error">{error}</div>}
        <div className="modal-actions">
          <button className="btn-secondary" onClick={onClose}>Cancel</button>
          <button className="btn-primary" onClick={submit} disabled={loading}>
            {loading ? 'Connecting…' : 'Connect'}
          </button>
        </div>
        <p style={{ fontSize: 11, color: '#64748b', marginTop: 12 }}>
          Only read-only queries will ever be executed against this database. Schema + sample rows
          are stored locally; your actual data is never copied out.
        </p>
      </div>
    </div>
  )
}
