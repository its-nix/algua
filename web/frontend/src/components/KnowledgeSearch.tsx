import { useState } from 'react'
import type { FormEvent } from 'react'
import { useFetch } from '../api'
import type { ApiEnvelope } from '../types'

interface Hit {
  ref: string
  kind: string
  title: string
  family: string | null
  status: string | null
  created_at: string | null
  snippet: string
  authority: string
}
interface SearchResult { count: number; authority: 'none'; hits: Hit[] }

const kindLabels: Record<string, string> = {
  idea: 'Hypothesis', attempt: 'Attempt', negative_result: 'Failed / discarded',
  strategy: 'Strategy', gate: 'Gate verdict', finding: 'Finding', report: 'Run report',
  note: 'Note', inspiration: 'Source',
}
const object = (v: unknown): v is Record<string, unknown> =>
  typeof v === 'object' && v !== null && !Array.isArray(v)
const text = (v: unknown) => typeof v === 'string'

function isResult(v: unknown): v is SearchResult {
  return object(v) && v.authority === 'none' && Array.isArray(v.hits)
    && v.hits.every((h: unknown) => object(h) && text(h.ref) && text(h.kind) && text(h.title)
      && text(h.snippet) && text(h.authority))
}

/** One search over prior research: hypotheses, attempts, failures, gates, findings, sources. */
export default function KnowledgeSearch() {
  const [draft, setDraft] = useState('')
  const [query, setQuery] = useState('')
  const url = query ? `/api/knowledge/search?limit=20&q=${encodeURIComponent(query)}` : null
  const result = useFetch<ApiEnvelope<unknown>>(url)
  const submit = (event: FormEvent) => {
    event.preventDefault()
    setQuery(draft.trim().slice(0, 200))
  }
  const payload = result.data?.data
  return <section className="retained-results knowledge-search" aria-labelledby="knowledge-heading">
    <header className="retained-header">
      <h2 id="knowledge-heading" className="retained-heading">Research knowledge</h2>
      <p className="retained-caption" title="Prior hypotheses, failures, gate verdicts and findings.
        Nothing here qualifies a strategy.">Advisory only</p>
    </header>
    <form role="search" onSubmit={submit}>
      <input type="search" aria-label="Search research knowledge" value={draft} maxLength={200}
        placeholder="e.g. momentum crash" onChange={event => setDraft(event.target.value)} />
      <button type="submit" className="retained-action" disabled={!draft.trim()}>Search</button>
    </form>
    {url !== null && result.loading && <p className="retained-caption">Searching…</p>}
    {url !== null && result.error && <p className="retained-caption" role="alert">Search unavailable.</p>}
    {payload !== undefined && !isResult(payload)
      && <p className="retained-caption" role="alert">Unexpected search response.</p>}
    {isResult(payload) && (payload.hits.length === 0
      ? <p className="retained-caption">No prior research matches “{query}”.</p>
      : <ul className="retained-list" aria-label="Knowledge results">
        {payload.hits.map(hit => <li key={hit.ref} className="retained-list-item">
          <div className="retained-row" data-kind={hit.kind}>
            <span className="retained-row-main">
              <strong className="retained-row-title">{hit.title}</strong>
              <span className="retained-row-meta">{hit.snippet}</span>
              <span className="retained-row-meta">
                <code>{hit.ref}</code>{hit.family ? ` · ${hit.family}` : ''}
                {hit.created_at ? ` · ${hit.created_at.slice(0, 10)}` : ''}
              </span>
            </span>
            <span className="retained-outcome" title={`authority: ${hit.authority}`}>
              {kindLabels[hit.kind] ?? hit.kind}
            </span>
          </div>
        </li>)}
      </ul>)}
  </section>
}
