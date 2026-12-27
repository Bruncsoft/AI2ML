import { useState, useEffect } from 'react'

// AI teaches ML: make a task, give it texts, and watch the small model take over from the LLM.
export default function TeachView({ api }) {
  const [state, setState] = useState(null)
  const [error, setError] = useState('')
  const [form, setForm] = useState({ name: '', instruction: '', labels: '' })
  const [open, setOpen] = useState('')
  const [texts, setTexts] = useState('')
  const [answers, setAnswers] = useState([])
  const [busy, setBusy] = useState('')

  const call = async (method, path, body) => {
    let res
    try {
      res = await fetch(api + path, {
        method,
        headers: body ? { 'Content-Type': 'application/json' } : undefined,
        body: body && JSON.stringify(body)
      })
    } catch {
      throw new Error('The server does not answer. Start it with python3 server.py.')
    }
    const data = await res.json()
    if (!data.success) throw new Error(data.error)
    return data
  }
  const load = () => call('GET', '/api/tasks').then(setState)
  useEffect(() => { load().catch(e => setError(e.message)) }, [])

  const run = async (work) => {
    setError('')
    try { await work() } catch (e) { setError(e.message) }
    setBusy('')
    load().catch(() => {})
  }
  const create = (e) => {
    e.preventDefault()
    run(async () => {
      const { task } = await call('POST', '/api/tasks', { ...form, labels: form.labels.split(',') })
      setForm({ name: '', instruction: '', labels: '' })
      setOpen(task.name)
      setAnswers([])
    })
  }
  const ask = (e) => {
    e.preventDefault()
    const lines = texts.split('\n').map(t => t.trim()).filter(Boolean)
    run(async () => {
      setAnswers([])
      for (const [i, text] of lines.entries()) {
        setBusy(`${i + 1} of ${lines.length}`)
        const { answer } = await call('POST', `/api/tasks/${open}/ask`, { text })
        setAnswers(prev => [{ text, ...answer }, ...prev])
      }
    })
  }
  const remove = (name) => {
    if (!window.confirm(`Delete ${name} with everything it learned?`)) return
    run(async () => { await call('DELETE', `/api/tasks/${name}`); setOpen('') })
  }

  const percent = (n) => `${Math.round((n || 0) * 100)}%`
  const task = state?.tasks.find(t => t.name === open)

  return (
    <div className="models-view teach">
      {error && <p className="teach-error" role="alert">{error}</p>}
      {state && (
        <p className="teach-note">
          The LLM is <strong>{state.llm.model}</strong>, asked {state.llm.calls_today} of at most{' '}
          {state.llm.max_calls_per_day} times today.
        </p>
      )}

      <div className="model-list">
        {state?.tasks.map(t => (
          <div key={t.name} className="model-card">
            <div className="model-header">
              <div className="model-info">
                <span className="model-name">{t.name}</span>
                <span className="model-status">{t.labels.join(', ')}</span>
              </div>
              <span className={`model-badge ${t.ready ? 'deployed' : 'trained'}`}>
                {t.ready ? 'answers by itself' : 'learning'}
              </span>
            </div>
            <div className="model-details">
              <span>Learned from {t.examples} answers of the LLM</span>
              <span>LLM calls saved: {percent(t.llm_calls_saved)}</span>
              {t.exam && <span>When sure, it agrees with the LLM in {t.ready ? percent(t.exam.agreement_when_sure) : 'too few cases'}</span>}
            </div>
            <div className="teach-row">
              <button className="refresh-btn" onClick={() => { setOpen(t.name); setAnswers([]) }}>Ask</button>
              <button className="refresh-btn" onClick={() => remove(t.name)}>Delete</button>
            </div>
          </div>
        ))}
      </div>

      {task && (
        <form className="pipeline-full-form" onSubmit={ask}>
          <div className="form-group">
            <label htmlFor="texts">Texts for {task.name}, one on each line</label>
            <textarea id="texts" rows="6" value={texts} onChange={e => setTexts(e.target.value)} required />
          </div>
          <button className="run-btn" disabled={!!busy}>{busy || 'Ask'}</button>
          {answers.length > 0 && (
            <div className="events-table">
              <table>
                <thead><tr><th>Text</th><th>Answer</th><th>Who answered</th></tr></thead>
                <tbody>
                  {answers.map((a, i) => (
                    <tr key={answers.length - i}>
                      <td>{a.text.slice(0, 90)}</td>
                      <td>{a.label}</td>
                      <td>{a.by === 'ml' ? `small model, ${percent(a.confidence)} sure` : 'LLM'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </form>
      )}

      <form className="pipeline-full-form" onSubmit={create}>
        <h3>New task</h3>
        <div className="form-group">
          <label htmlFor="name">Name</label>
          <input id="name" value={form.name} placeholder="mail" onChange={e => setForm({ ...form, name: e.target.value })} required />
        </div>
        <div className="form-group">
          <label htmlFor="instruction">What should the LLM decide?</label>
          <input id="instruction" value={form.instruction} placeholder="What kind of email is this?" onChange={e => setForm({ ...form, instruction: e.target.value })} required />
        </div>
        <div className="form-group">
          <label htmlFor="labels">Possible answers, with commas between them</label>
          <input id="labels" value={form.labels} placeholder="order, complaint, spam" onChange={e => setForm({ ...form, labels: e.target.value })} required />
        </div>
        <button className="run-btn">Create</button>
      </form>
    </div>
  )
}
