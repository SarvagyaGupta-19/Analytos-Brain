import { useState, useEffect } from 'react'
import './App.css'

const API_BASE = window.location.hostname === 'localhost' ? 'http://localhost:8000' : ''

function App() {
  const [activeTab, setActiveTab] = useState('entities')
  const [stats, setStats] = useState(null)
  const [entities, setEntities] = useState(null)
  const [searchResults, setSearchResults] = useState(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [branches, setBranches] = useState([])
  const [changes, setChanges] = useState([])
  const [selectedType, setSelectedType] = useState('Product')
  const [diffData, setDiffData] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    fetchStats()
    fetchEntities()
    fetchBranches()
    fetchChanges()
  }, [])

  async function fetchStats() {
    try {
      const res = await fetch(`${API_BASE}/api/stats`)
      setStats(await res.json())
    } catch (e) { console.error('Stats fetch failed:', e) }
  }

  async function fetchEntities(type) {
    try {
      const url = type ? `${API_BASE}/api/entities?entity_type=${type}` : `${API_BASE}/api/entities`
      const res = await fetch(url)
      setEntities(await res.json())
    } catch (e) { console.error('Entities fetch failed:', e) }
  }

  async function fetchBranches() {
    try {
      const res = await fetch(`${API_BASE}/api/review/branches`)
      const data = await res.json()
      setBranches(data.branches || [])
    } catch (e) { console.error('Branches fetch failed:', e) }
  }

  async function fetchChanges() {
    try {
      const res = await fetch(`${API_BASE}/api/changes`)
      const data = await res.json()
      setChanges(data.changes || [])
    } catch (e) { console.error('Changes fetch failed:', e) }
  }

  async function handleSearch(e) {
    e.preventDefault()
    if (!searchQuery.trim()) return
    setLoading(true)
    try {
      const res = await fetch(`${API_BASE}/api/search?q=${encodeURIComponent(searchQuery)}`)
      setSearchResults(await res.json())
    } catch (e) { console.error('Search failed:', e) }
    setLoading(false)
  }

  async function fetchDiff(runId) {
    try {
      const res = await fetch(`${API_BASE}/api/review/diff/${runId}`)
      setDiffData(await res.json())
    } catch (e) { console.error('Diff fetch failed:', e) }
  }

  async function approveBranch(runId) {
    try {
      const res = await fetch(`${API_BASE}/api/review/approve/${runId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ actor: 'admin' })
      })
      if (res.ok) {
        fetchBranches()
        fetchChanges()
        fetchStats()
        fetchEntities()
      }
    } catch (e) { console.error('Approve failed:', e) }
  }

  async function rejectBranch(runId) {
    try {
      const res = await fetch(`${API_BASE}/api/review/reject/${runId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ actor: 'admin' })
      })
      if (res.ok) {
        fetchBranches()
        fetchChanges()
      }
    } catch (e) { console.error('Reject failed:', e) }
  }

  const entityTypes = ['Product', 'Feature', 'ProofPoint', 'Persona', 'ICPSegment', 'Person', 'EmailThread', 'Decision']

  return (
    <div className="app">
      <header className="header">
        <div className="header-inner">
          <div className="logo">
            <span className="logo-icon">◆</span>
            <h1>Analytos Brain</h1>
            <span className="logo-badge">OMNIGRAPH</span>
          </div>
          <nav className="nav">
            {[
              { key: 'entities', label: 'Entity Browser', icon: '◫' },
              { key: 'search', label: 'Search', icon: '⌕' },
              { key: 'review', label: 'Review', icon: '⎇' },
              { key: 'changes', label: 'Changes', icon: '⏱' },
            ].map(tab => (
              <button key={tab.key}
                className={`nav-btn ${activeTab === tab.key ? 'active' : ''}`}
                onClick={() => setActiveTab(tab.key)}>
                <span className="nav-icon">{tab.icon}</span>
                {tab.label}
              </button>
            ))}
          </nav>
        </div>
      </header>

      {stats && (
        <div className="stats-bar">
          <div className="stat"><span className="stat-value">{stats.total_entities}</span><span className="stat-label">Entities</span></div>
          <div className="stat"><span className="stat-value">{stats.total_edges}</span><span className="stat-label">Relationships</span></div>
          <div className="stat"><span className="stat-value">{stats.ingested_files}</span><span className="stat-label">Files Ingested</span></div>
          <div className="stat"><span className="stat-value">{stats.pending_reviews}</span><span className="stat-label">Pending Reviews</span></div>
          <div className="stat"><span className="stat-value">{stats.merged_runs}</span><span className="stat-label">Merged</span></div>
        </div>
      )}

      <main className="main">
        {activeTab === 'entities' && (
          <div className="panel">
            <div className="panel-header">
              <h2>Entity Browser</h2>
              <p>Browse approved knowledge from the Analytos Brain graph</p>
            </div>
            <div className="type-tabs">
              {entityTypes.map(type => (
                <button key={type}
                  className={`type-tab ${selectedType === type ? 'active' : ''}`}
                  onClick={() => { setSelectedType(type); fetchEntities(type) }}>
                  {type}
                  {entities?.summary?.[type] != null && (
                    <span className="type-count">{entities.summary[type]}</span>
                  )}
                </button>
              ))}
            </div>
            <div className="entity-grid">
              {(entities?.entities?.[selectedType] || []).map((entity, i) => (
                <EntityCard key={entity.slug || i} entity={entity} type={selectedType} />
              ))}
              {(entities?.entities?.[selectedType] || []).length === 0 && (
                <div className="empty-state">
                  <p>No {selectedType} entities found. Run the ingestion pipeline first.</p>
                </div>
              )}
            </div>
          </div>
        )}

        {activeTab === 'search' && (
          <div className="panel">
            <div className="panel-header">
              <h2>Knowledge Search</h2>
              <p>Hybrid search across all entity types (vector + BM25 + graph)</p>
            </div>
            <form className="search-form" onSubmit={handleSearch}>
              <input
                type="text"
                className="search-input"
                placeholder="Search for products, features, metrics, personas..."
                value={searchQuery}
                onChange={e => setSearchQuery(e.target.value)}
              />
              <button type="submit" className="search-btn" disabled={loading}>
                {loading ? '⟳' : '⌕'} Search
              </button>
            </form>
            {searchResults && (
              <div className="search-results">
                <p className="result-count">{searchResults.count} results for "{searchResults.query}"</p>
                {searchResults.results.map((r, i) => (
                  <div key={i} className="search-result">
                    <div className="result-header">
                      <span className="result-type">{r.entity_type}</span>
                      <span className="result-score">Score: {r.score}</span>
                    </div>
                    <h3 className="result-name">{r.name}</h3>
                    <p className="result-desc">{r.description}</p>
                    <div className="result-fields">
                      {r.matched_fields.map(f => (
                        <span key={f} className="field-tag">{f}</span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'review' && (
          <div className="panel">
            <div className="panel-header">
              <h2>HITL Review</h2>
              <p>Review and approve ingestion branches before merging to main</p>
            </div>
            {branches.length === 0 ? (
              <div className="empty-state"><p>No branches to review. Run the ingestion pipeline.</p></div>
            ) : (
              <div className="branch-list">
                {branches.map(b => (
                  <div key={b.run_id} className={`branch-card ${b.status}`}>
                    <div className="branch-header">
                      <div>
                        <span className="branch-name">⎇ {b.branch}</span>
                        <span className={`status-badge ${b.status}`}>{b.status}</span>
                      </div>
                      <span className="branch-time">{new Date(b.timestamp).toLocaleString()}</span>
                    </div>
                    <div className="branch-files">
                      {b.files_processed.map(f => (
                        <span key={f} className="file-tag">📄 {f}</span>
                      ))}
                    </div>
                    <div className="branch-actions">
                      <button className="btn btn-secondary" onClick={() => fetchDiff(b.run_id)}>
                        View Diff
                      </button>
                      {b.status === 'pending_review' && (
                        <>
                          <button className="btn btn-approve" onClick={() => approveBranch(b.run_id)}>
                            ✓ Approve & Merge
                          </button>
                          <button className="btn btn-reject" onClick={() => rejectBranch(b.run_id)}>
                            ✗ Reject
                          </button>
                        </>
                      )}
                    </div>
                    {diffData?.run_id === b.run_id && (
                      <DiffView diff={diffData} />
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'changes' && (
          <div className="panel">
            <div className="panel-header">
              <h2>Recent Changes</h2>
              <p>Audit trail of all ingestion runs, approvals, and merges</p>
            </div>
            <div className="changes-timeline">
              {changes.map(c => (
                <div key={c.run_id} className={`change-item ${c.status}`}>
                  <div className="change-dot"></div>
                  <div className="change-content">
                    <div className="change-header">
                      <span className={`status-badge ${c.status}`}>{c.status}</span>
                      <span className="change-branch">⎇ {c.branch}</span>
                      <span className="change-time">{new Date(c.timestamp).toLocaleString()}</span>
                    </div>
                    <div className="change-files">
                      {c.files_processed.map(f => (
                        <span key={f} className="file-tag">📄 {f}</span>
                      ))}
                    </div>
                    {c.merged_by && (
                      <p className="change-actor">Merged by <strong>{c.merged_by}</strong> at {new Date(c.merged_at).toLocaleString()}</p>
                    )}
                    {c.rejected_by && (
                      <p className="change-actor">Rejected by <strong>{c.rejected_by}</strong></p>
                    )}
                  </div>
                </div>
              ))}
              {changes.length === 0 && (
                <div className="empty-state"><p>No changes yet.</p></div>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  )
}

function EntityCard({ entity, type }) {
  const [expanded, setExpanded] = useState(false)

  const getTitle = () => {
    return entity.name || entity.title || entity.metric_name || entity.subject || entity.slug
  }

  const getSubtitle = () => {
    switch (type) {
      case 'Product': return entity.category || entity.tagline
      case 'Feature': return entity.benefit
      case 'ProofPoint': return `${entity.metric_value} — ${entity.context || ''}`
      case 'Persona': return entity.role_in_deal
      case 'ICPSegment': return entity.revenue_range
      case 'Person': return `${entity.role || ''} @ ${entity.organization || ''}`
      case 'EmailThread': return entity.summary
      case 'Decision': return entity.description
      default: return ''
    }
  }

  return (
    <div className={`entity-card ${expanded ? 'expanded' : ''}`} onClick={() => setExpanded(!expanded)}>
      <div className="card-header">
        <span className="card-type">{type}</span>
        {entity.approved_external && <span className="approved-badge">✓ External</span>}
        {entity.visibility === 'internal' && <span className="internal-badge">🔒 Internal</span>}
      </div>
      <h3 className="card-title">{getTitle()}</h3>
      <p className="card-subtitle">{getSubtitle()}</p>
      {expanded && (
        <div className="card-details">
          {Object.entries(entity).filter(([k]) => !['slug', 'createdAt', 'source_doc'].includes(k)).map(([key, value]) => (
            <div key={key} className="detail-row">
              <span className="detail-key">{key}</span>
              <span className="detail-value">
                {Array.isArray(value) ? value.join(', ') : String(value)}
              </span>
            </div>
          ))}
          <div className="detail-row source">
            <span className="detail-key">source</span>
            <span className="detail-value">{entity.source_doc}</span>
          </div>
        </div>
      )}
    </div>
  )
}

function DiffView({ diff }) {
  return (
    <div className="diff-view">
      <h4>Diff: {diff.branch}</h4>
      <div className="diff-summary">
        <span>+{diff.summary.total_nodes} nodes</span>
        <span>+{diff.summary.total_edges} edges</span>
      </div>
      <div className="diff-types">
        {Object.entries(diff.summary.node_types || {}).map(([type, count]) => (
          <div key={type} className="diff-type">
            <span className="diff-type-name">{type}</span>
            <span className="diff-type-count">+{count}</span>
          </div>
        ))}
      </div>
      <div className="diff-nodes">
        {Object.entries(diff.changes?.nodes_added || {}).map(([type, nodes]) => (
          <div key={type} className="diff-section">
            <h5>{type}</h5>
            {nodes.map((n, i) => (
              <div key={i} className="diff-node">
                <span className="diff-add">+</span>
                <span>{n.name || n.title || n.metric_name || n.subject || n.slug}</span>
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  )
}

export default App
