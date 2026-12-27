import { useState, useEffect } from 'react'
import './App.css'
import {
  Dashboard,
  Database,
  Brain,
  Server,
  Activity,
  Play,
  AlertCircle,
  RefreshCw,
  FileText,
  X
} from './components/icons'
import TeachView from './TeachView'

const API_BASE = 'http://127.0.0.1:5055'

function App() {
  const [activeTab, setActiveTab] = useState('teach')
  const [showNotifications, setShowNotifications] = useState(false)
  const [notifications, setNotifications] = useState([])
  const [isRunning, setIsRunning] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [menuPage, setMenuPage] = useState(null)

  const [pipelineRunning, setPipelineRunning] = useState(false)
  const [pipelineProgress, setPipelineProgress] = useState(0)
  const [pipelineForm, setPipelineForm] = useState({
    behavior_type: 'user_engagement',
    duration_hours: 24,
    event_count: 120
  })

  const [events, setEvents] = useState([])
  const [aggregates, setAggregates] = useState([])
  const [models, setModels] = useState([])

  const addNotification = (message, type = 'info') => {
    const id = Date.now()
    setNotifications(prev => [...prev, { id, message, type }])
  }

  const fetchInitialData = async () => {
    try {
      const [eventsRes, aggregatesRes, modelsRes] = await Promise.all([
        fetch(`${API_BASE}/api/data/events`),
        fetch(`${API_BASE}/api/data/aggregates`),
        fetch(`${API_BASE}/api/models`)
      ])
      if (eventsRes.ok) {
        const data = await eventsRes.json()
        setEvents(data.events || [])
      }
      if (aggregatesRes.ok) {
        const data = await aggregatesRes.json()
        setAggregates(data.aggregates || [])
      }
      if (modelsRes.ok) {
        const data = await modelsRes.json()
        setModels(data.models || [])
        if ((data.models || []).length > 0) setIsRunning(true)
      }
    } catch {
      // backend might not be running yet
    }
  }

  useEffect(() => {
    fetchInitialData()
  }, [])

  const runPipeline = async () => {
    setPipelineRunning(true)
    setPipelineProgress(0)

    try {
      // Monitor stage (auto-collects by default)
      const monitorRes = await fetch(`${API_BASE}/api/pipeline/monitor`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(pipelineForm)
      })
      if (!monitorRes.ok) throw new Error('Monitor stage failed')
      const monitorData = await monitorRes.json()
      setEvents(monitorData.monitor.events || [])
      setPipelineProgress(25)
      addNotification(`Generated ${monitorData.monitor.event_count} events`, 'success')

      // Aggregate stage
      const aggregateRes = await fetch(`${API_BASE}/api/pipeline/aggregate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({})
      })
      if (!aggregateRes.ok) throw new Error('Aggregate stage failed')
      const aggregateData = await aggregateRes.json()
      setAggregates(aggregateData.aggregator.rows || [])
      setPipelineProgress(55)
      addNotification(`Aggregated ${aggregateData.aggregator.rows_written} rows`, 'success')

      // Train stage
      const trainRes = await fetch(`${API_BASE}/api/pipeline/train`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({})
      })
      if (!trainRes.ok) throw new Error('Train stage failed')
      const trainData = await trainRes.json()
      if (trainData.trainer.model) {
        setModels(prev => [trainData.trainer.model, ...prev])
      }
      setPipelineProgress(80)
      addNotification('Model trained', 'success')

      // Deploy stage
      const deployRes = await fetch(`${API_BASE}/api/pipeline/deploy`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({})
      })
      if (!deployRes.ok) throw new Error('Deploy stage failed')
      setPipelineProgress(100)
      addNotification('Pipeline complete — model deployed', 'success')
      setIsRunning(true)

    } catch (error) {
      addNotification(`Error: ${error.message}`, 'error')
    } finally {
      setPipelineRunning(false)
    }
  }

  const markAsRead = (id) => setNotifications(prev => prev.filter(n => n.id !== id))
  const clearNotifications = () => setNotifications([])

  return (
    <div className="app">
      <div className="sidebar">
        <div className="sidebar-header">
          <span className="logo">AI2ML</span>
        </div>
        <nav className="nav-menu">
          <button
            className={`nav-item ${activeTab === 'teach' ? 'active' : ''}`}
            onClick={() => setActiveTab('teach')}
          >
            <Brain /><span>Teach</span>
          </button>
          <button
            className={`nav-item ${activeTab === 'dashboard' ? 'active' : ''}`}
            onClick={() => setActiveTab('dashboard')}
          >
            <Dashboard /><span>Dashboard</span>
          </button>
          <button
            className={`nav-item ${activeTab === 'events' ? 'active' : ''}`}
            onClick={() => setActiveTab('events')}
          >
            <Database /><span>Events</span>
          </button>
          <button
            className={`nav-item ${activeTab === 'models' ? 'active' : ''}`}
            onClick={() => setActiveTab('models')}
          >
            <Brain /><span>Models</span>
          </button>
          <div className="nav-section-title">Pipeline</div>
          <button
            className={`nav-item ${activeTab === 'pipeline' ? 'active' : ''}`}
            onClick={() => setActiveTab('pipeline')}
          >
            <Activity /><span>Pipeline Control</span>
          </button>
        </nav>
      </div>

      <div className="main-content">
        <header className="top-bar">
          <div className="breadcrumb">
            <span className="page-title">{activeTab.toUpperCase()}</span>
          </div>
          <div className="pipeline-status">
            <span className={`status-indicator ${isRunning ? 'running' : 'idle'}`}>●</span>
            <span>{isRunning ? 'Active' : 'Idle'}</span>
          </div>
          <div className="top-bar-actions">
            <div
              className="notifications-btn"
              onClick={() => setShowNotifications(!showNotifications)}
            >
              <AlertCircle />
              {notifications.length > 0 && (
                <span className="notification-badge">{notifications.length}</span>
              )}
            </div>
            <button className="hamburger-btn" onClick={() => setMenuOpen(true)}>
              <span /><span /><span />
            </button>
          </div>
        </header>

        <div className="content-area">
          {activeTab === 'teach' && <TeachView api={API_BASE} />}
          {activeTab === 'dashboard' && (
            <DashboardView
              isRunning={isRunning}
              eventsCount={events.length}
              aggregatesCount={aggregates.length}
              modelsCount={models.length}
              latestModel={models[0] || null}
              onRunPipeline={() => setActiveTab('pipeline')}
              onRefresh={fetchInitialData}
            />
          )}
          {activeTab === 'events' && (
            <EventsView events={events} onRefresh={fetchInitialData} />
          )}
          {activeTab === 'models' && (
            <ModelsView models={models} />
          )}
          {activeTab === 'pipeline' && (
            <PipelineView
              pipelineRunning={pipelineRunning}
              pipelineProgress={pipelineProgress}
              pipelineForm={pipelineForm}
              setPipelineForm={setPipelineForm}
              runPipeline={runPipeline}
            />
          )}
        </div>
      </div>

      {showNotifications && (
        <div className="notification-panel" onClick={clearNotifications}>
          <div className="notification-list" onClick={e => e.stopPropagation()}>
            {notifications.length === 0 ? (
              <p className="empty-state">No notifications</p>
            ) : notifications.map(n => (
              <div
                key={n.id}
                className={`notification-item ${n.type}`}
                onClick={() => markAsRead(n.id)}
              >
                <span className="notification-icon">{n.type === 'error' ? '✗' : '✓'}</span>
                <span className="notification-message">{n.message}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {menuOpen && (
        <HamburgerMenu
          page={menuPage}
          onPageSelect={setMenuPage}
          onClose={() => { setMenuOpen(false); setMenuPage(null) }}
        />
      )}
    </div>
  )
}

// ── Dashboard View ──────────────────────────────────────────────────────────
function DashboardView({ isRunning, eventsCount, aggregatesCount, modelsCount, latestModel, onRunPipeline, onRefresh }) {
  const savings = latestModel?.metrics?.estimated_cost_savings
  const mlCoverage = latestModel?.metrics?.delegatable_event_ratio

  return (
    <div className="dashboard">
      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-icon activity"><Database /></div>
          <div className="stat-info">
            <div className="stat-value">{eventsCount}</div>
            <div className="stat-label">Total Events</div>
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-icon aggregates"><FileText /></div>
          <div className="stat-info">
            <div className="stat-value">{aggregatesCount}</div>
            <div className="stat-label">Aggregates</div>
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-icon models"><Brain /></div>
          <div className="stat-info">
            <div className="stat-value">{modelsCount}</div>
            <div className="stat-label">Models</div>
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-icon pipeline"><Server /></div>
          <div className="stat-info">
            <div className="stat-value">{isRunning ? 'Active' : 'Idle'}</div>
            <div className="stat-label">Pipeline</div>
          </div>
        </div>
      </div>

      {latestModel && (
        <div className="savings-card">
          <h3>Latest model — {latestModel.model_name} · v{latestModel.version}</h3>
          <div className="savings-metrics">
            <div className="savings-metric">
              <div className="value">
                {savings !== undefined ? `${Math.round(savings * 100)}%` : '—'}
              </div>
              <div className="label">Est. cost savings</div>
            </div>
            <div className="savings-metric">
              <div className="value">
                {mlCoverage !== undefined ? `${Math.round(mlCoverage * 100)}%` : '—'}
              </div>
              <div className="label">ML-routable requests</div>
            </div>
            <div className="savings-metric">
              <div className="value">{latestModel.metrics?.event_types_covered || 0}</div>
              <div className="label">Event types learned</div>
            </div>
          </div>
        </div>
      )}

      <div className="quick-actions">
        <button className="action-card" onClick={onRunPipeline}>
          <Play />
          <div className="action-info">
            <span className="action-title">Run Pipeline</span>
            <span className="action-desc">Monitor → Aggregate → Train → Deploy</span>
          </div>
        </button>
        <button className="action-card" onClick={onRefresh}>
          <RefreshCw />
          <div className="action-info">
            <span className="action-title">Refresh Data</span>
            <span className="action-desc">Reload from backend storage</span>
          </div>
        </button>
      </div>
    </div>
  )
}

// ── Events View ─────────────────────────────────────────────────────────────
function EventsView({ events, onRefresh }) {
  const llmCount  = events.filter(e => e.metadata?.llm_used === true).length
  const cacheHits = events.filter(e => e.payload?.cache_hit === true).length
  const other     = events.length - llmCount - cacheHits

  return (
    <div className="events-view">
      <div className="events-stats">
        <div><strong>{events.length}</strong> Total</div>
        <div><strong>{llmCount}</strong> LLM</div>
        <div><strong>{cacheHits}</strong> Cache hit</div>
        <div><strong>{other}</strong> Other</div>
        <button className="refresh-btn" onClick={onRefresh}>Refresh</button>
      </div>

      {events.length === 0 ? (
        <p className="empty-state">No events yet. Run the pipeline to generate data.</p>
      ) : (
        <div className="events-table">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Type</th>
                <th>Behavior</th>
                <th>User</th>
                <th>Cache Hit</th>
                <th>Resolution</th>
              </tr>
            </thead>
            <tbody>
              {events.slice(0, 50).map(event => (
                <tr key={event.id}>
                  <td>{event.id?.substring(0, 12)}</td>
                  <td className={`type-${event.type}`}>{event.type}</td>
                  <td>{event.behavior_type}</td>
                  <td>{event.user_id}</td>
                  <td>{event.payload?.cache_hit ? '✓' : '✗'}</td>
                  <td className={`resolution-${event.payload?.resolution}`}>
                    {event.payload?.resolution}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

// ── Models View ─────────────────────────────────────────────────────────────
function ModelsView({ models }) {
  return (
    <div className="models-view">
      <div className="model-list">
        {models.length === 0 ? (
          <p className="empty-state">No models trained yet. Run the pipeline first.</p>
        ) : (
          models.map(model => (
            <div key={model.model_id} className="model-card">
              <div className="model-header">
                <div className="model-info">
                  <span className="model-name">{model.model_name}</span>
                  <span className="model-status">{model.framework}</span>
                </div>
                <span className={`model-badge ${model.status}`}>{model.status}</span>
              </div>
              <div className="model-details">
                <span>Version: {model.version}</span>
                <span>Trained: {new Date(model.created_at).toLocaleDateString()}</span>
                <span>Rows: {model.metrics?.training_rows}</span>
              </div>

              {model.metrics && (
                <div className="model-metrics">
                  <h4>Performance</h4>
                  <div className="metrics-grid">
                    <div className="metric-item">
                      <div className="metric-value">
                        {Math.round((model.metrics.estimated_cost_savings || 0) * 100)}%
                      </div>
                      <div className="metric-label">Est. savings</div>
                    </div>
                    <div className="metric-item">
                      <div className="metric-value">
                        {Math.round((model.metrics.delegatable_event_ratio || 0) * 100)}%
                      </div>
                      <div className="metric-label">ML coverage</div>
                    </div>
                    <div className="metric-item">
                      <div className="metric-value">
                        {model.metrics.event_types_covered || 0}
                      </div>
                      <div className="metric-label">Event types</div>
                    </div>
                  </div>
                </div>
              )}

              {model.rules && Object.keys(model.rules).length > 0 && (
                <div className="rules-table">
                  <h4>Routing Rules</h4>
                  <div className="events-table">
                    <table>
                      <thead>
                        <tr>
                          <th>Event Type</th>
                          <th>Route To</th>
                          <th>Confidence</th>
                          <th>Est. Saving</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(model.rules).map(([type, rule]) => (
                          <tr key={type}>
                            <td className={`type-${type}`}>{type}</td>
                            <td className={rule.route_to === 'ml' ? 'resolution-accepted' : 'type-generation'}>
                              {rule.route_to.toUpperCase()}
                            </td>
                            <td>{Math.round(rule.confidence * 100)}%</td>
                            <td>{Math.round(rule.estimated_cost_saving * 100)}%</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  )
}

// ── Pipeline View ───────────────────────────────────────────────────────────
function PipelineView({ pipelineRunning, pipelineProgress, pipelineForm, setPipelineForm, runPipeline }) {
  const stages = ['Monitor', 'Aggregate', 'Train', 'Deploy']
  const stagesDone = Math.floor((pipelineProgress / 100) * stages.length)

  return (
    <div className="pipeline-view">
      <div className="pipeline-full-form">
        <div className="form-group">
          <label htmlFor="behavior_type">Behavior Type</label>
          <select
            id="behavior_type"
            value={pipelineForm.behavior_type}
            onChange={e => setPipelineForm({ ...pipelineForm, behavior_type: e.target.value })}
          >
            <option value="user_engagement">User Engagement</option>
            <option value="request_routing">Request Routing</option>
            <option value="error_handling">Error Handling</option>
            <option value="content_generation">Content Generation</option>
          </select>
        </div>

        <div className="form-group">
          <label htmlFor="duration_hours">Observation Window (hours)</label>
          <input
            type="number"
            id="duration_hours"
            value={pipelineForm.duration_hours}
            onChange={e => setPipelineForm({ ...pipelineForm, duration_hours: parseInt(e.target.value) })}
            min="1"
          />
        </div>

        <div className="form-group">
          <label htmlFor="event_count">Target Event Count</label>
          <input
            type="number"
            id="event_count"
            value={pipelineForm.event_count}
            onChange={e => setPipelineForm({ ...pipelineForm, event_count: parseInt(e.target.value) })}
            min="10"
          />
        </div>

        <button className="run-btn" onClick={runPipeline} disabled={pipelineRunning}>
          <Play />
          {pipelineRunning ? 'Running…' : 'Run Full Pipeline'}
        </button>
      </div>

      {(pipelineRunning || pipelineProgress > 0) && (
        <div className="pipeline-progress">
          <div className="progress-bar">
            <div className="progress-fill" style={{ width: `${pipelineProgress}%` }} />
          </div>
          <div className="progress-stages">
            {stages.map((stage, i) => (
              <span
                key={stage}
                className={`stage-pill ${i < stagesDone ? 'done' : i === stagesDone && pipelineRunning ? 'active' : ''}`}
              >
                {i < stagesDone ? '✓ ' : '○ '}{stage}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

// ── Hamburger Menu ──────────────────────────────────────────────────────────
function HamburgerMenu({ page, onPageSelect, onClose }) {
  const menuItems = [
    { id: 'readme',  icon: '📄', label: 'Readme' },
    { id: 'contact', icon: '✉',  label: 'Contact' },
    { id: 'pr',      icon: '⑂',  label: 'Contributing / PR' },
    { id: 'github',  icon: '⌥',  label: 'GitHub' }
  ]

  const pages = {
    readme: (
      <div className="menu-page">
        <h2>About AI2ML</h2>
        <p>
          A large language model teaches a small model, and the small model takes over the
          work that repeats.
        </p>
        <p>
          In Teach, an LLM answers first, a small model learns from its answers and then
          answers by itself whenever it is sure. The pipeline below only counts which kinds of
          requests repeat, on made-up samples.
        </p>
        <h3>How the pipeline works</h3>
        <ul>
          <li><strong>Monitor</strong> — makes sample events (types, tokens, latency)</li>
          <li><strong>Collect</strong> — validates and persists events</li>
          <li><strong>Aggregate</strong> — detects patterns, computes repeat scores</li>
          <li><strong>Train</strong> — works out routing rules from the counts</li>
          <li><strong>Deploy</strong> — routes in real time: ML or LLM?</li>
        </ul>
        <h3>Quick start</h3>
        <ul>
          <li><code>pip install -r requirements.txt</code></li>
          <li><code>python3 server.py</code> — API on port 5055</li>
          <li><code>python3 main.py</code> — full demo loop</li>
        </ul>
      </div>
    ),
    contact: (
      <div className="menu-page">
        <h2>Contact</h2>
        <p>
          Questions, feedback, or ideas are very welcome — whether you've found a bug,
          want to suggest a new routing strategy, or want to discuss the approach.
        </p>
        <a href="mailto:info@bruncsoft.com" className="contact-email">
          ✉&nbsp; info@bruncsoft.com
        </a>
        <p style={{ marginTop: '16px' }}>
          This is also the right address for feature requests, integration proposals,
          and general discussion about AI2ML.
        </p>
      </div>
    ),
    pr: (
      <div className="menu-page">
        <h2>Contributing / PR</h2>
        <p>
          Code contributions are welcome as GitHub pull requests.
          Proposal-style PRs (design without full implementation) are also encouraged.
        </p>
        <h3>What we're looking for</h3>
        <ul>
          <li>New routing strategies and aggregation logic</li>
          <li>Richer ML backends (scikit-learn, ONNX, etc.)</li>
          <li>Infrastructure and observability integrations</li>
          <li>Bug fixes and performance improvements</li>
        </ul>
        <h3>How to submit</h3>
        <ul>
          <li>Fork the repo on GitHub</li>
          <li>Make your changes with clear, focused commits</li>
          <li>Open a PR with a short description of what and why</li>
          <li>Or open a proposal PR — describe the idea without full code</li>
        </ul>
        <h3>License note</h3>
        <p>
          Commercial use is allowed with attribution. You may not resell AI2ML
          as a standalone product. See the{' '}
          <a href="https://github.com/Bruncsoft/AI2ML/blob/main/LICENSE" target="_blank" rel="noreferrer">
            LICENSE
          </a>{' '}
          file for full terms.
        </p>
      </div>
    ),
    github: (
      <div className="menu-page">
        <h2>GitHub</h2>
        <p>All source files, issues, and releases are on GitHub.</p>
        <a
          href="https://github.com/Bruncsoft/AI2ML"
          target="_blank"
          rel="noreferrer"
          className="contact-email"
        >
          ⌥&nbsp; github.com/Bruncsoft/AI2ML
        </a>
        <p style={{ marginTop: '16px' }}>
          The repository includes the full pipeline — backend agents, storage layer,
          Flask API server, and this React frontend.
        </p>
      </div>
    )
  }

  return (
    <div className="menu-overlay" onClick={onClose}>
      <div className="menu-panel" onClick={e => e.stopPropagation()}>
        <div className="menu-header">
          {page ? (
            <button className="back-btn" onClick={() => onPageSelect(null)}>← Back</button>
          ) : (
            <span className="menu-logo">AI2ML</span>
          )}
          <button className="close-btn" onClick={onClose}><X /></button>
        </div>

        {page ? pages[page] : (
          <nav className="menu-nav">
            {menuItems.map(item => (
              <button key={item.id} onClick={() => onPageSelect(item.id)}>
                <span className="menu-icon">{item.icon}</span>
                <span>{item.label}</span>
              </button>
            ))}
          </nav>
        )}
      </div>
    </div>
  )
}

export default App
