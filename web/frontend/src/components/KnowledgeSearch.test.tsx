import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { clearFetchCache } from '../api'
import KnowledgeSearch from './KnowledgeSearch'

afterEach(() => { cleanup(); clearFetchCache(); vi.unstubAllGlobals() })

function serve(data: unknown) {
  const fetch = vi.fn(async (_url: string) => ({ ok: true, status: 200, json: async () => ({
    ok: true, data, fetched_at: '2026-01-01', stale: false }) }))
  vi.stubGlobal('fetch', fetch)
  return fetch
}

it('searches only on submit and renders typed refs as inert text', async () => {
  const fetch = serve({ ok: true, query: 'momentum', count: 1, authority: 'none', hits: [{
    ref: 'negative_results:12', kind: 'negative_result', title: '<b>momentum crash</b>',
    family: 'momentum', status: 'DISCARD', created_at: '2026-11-20T00:00:00+00:00',
    snippet: 'crowded [momentum] unwinds', score: 1.2, authority: 'advisory' }] })
  render(<KnowledgeSearch />)
  expect(fetch).not.toHaveBeenCalled()
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search research knowledge' }),
    { target: { value: ' momentum & crash ' } })
  fireEvent.click(screen.getByRole('button', { name: 'Search' }))
  expect(await screen.findByText('<b>momentum crash</b>')).toBeTruthy()
  expect(screen.getByText('negative_results:12')).toBeTruthy()
  expect(screen.getByText('Failed / discarded')).toBeTruthy()
  expect(fetch.mock.calls[0][0]).toBe('/api/knowledge/search?limit=20&q=momentum%20%26%20crash')
})

it('reports an empty result and refuses an unexpected payload', async () => {
  serve({ ok: true, count: 0, authority: 'none', hits: [] })
  render(<KnowledgeSearch />)
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'nothing' } })
  fireEvent.click(screen.getByRole('button', { name: 'Search' }))
  expect(await screen.findByText(/No prior research matches/)).toBeTruthy()
  cleanup(); clearFetchCache()
  serve({ ok: true, authority: 'trusted', hits: [] })
  render(<KnowledgeSearch />)
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'other' } })
  fireEvent.click(screen.getByRole('button', { name: 'Search' }))
  expect(await screen.findByRole('alert')).toBeTruthy()
})
