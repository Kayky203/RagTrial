// static data: public/data/*.json, copied by `npm run sync-data`. relative urls work under any base
import { useEffect, useState } from 'react'
import type { CorpusMeta, DocManifest } from './api'
import type { Run, RunIndex } from '../types'

const url = (file: string) => `${import.meta.env.BASE_URL}data/${file}`

async function getJson<T>(file: string): Promise<T> {
  const res = await fetch(url(file))
  if (!res.ok) throw new Error(`${file}: HTTP ${res.status}`)
  return (await res.json()) as T
}

const runCache = new Map<string, Promise<Run>>()

export const loadCorpora = () => getJson<CorpusMeta[]>('corpora.json')
export const loadIndex = (corpusId: string) => getJson<RunIndex>(`${corpusId}/index.json`)
// manifest.json está em public/docs/ (separado de public/data/)
export const loadDocManifest = (corpusId: string) =>
  fetch(`${import.meta.env.BASE_URL}docs/${corpusId}/manifest.json`).then((r) => {
    if (!r.ok) throw new Error(`manifest: HTTP ${r.status}`)
    return r.json() as Promise<DocManifest>
  })

export function loadRun(id: string, corpusId: string): Promise<Run> {
  const key = `${corpusId}/${id}`
  if (!runCache.has(key)) {
    const p = getJson<Run>(`${corpusId}/${encodeURIComponent(id)}.json`)
    p.catch(() => runCache.delete(key)) // allow retry
    runCache.set(key, p)
  }
  return runCache.get(key)!
}

export type Async<T> =
  | { status: 'loading' }
  | { status: 'error'; error: string }
  | { status: 'ok'; data: T }

/** runs `load` whenever `key` changes; ignores stale responses */
export function useAsync<T>(load: () => Promise<T>, key: string): Async<T> {
  const [state, setState] = useState<{ key: string; value: Async<T> }>({
    key,
    value: { status: 'loading' },
  })
  useEffect(() => {
    let alive = true
    load().then(
      (data) => alive && setState({ key, value: { status: 'ok', data } }),
      (e: unknown) => alive && setState({ key, value: { status: 'error', error: String(e) } }),
    )
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- key identifies the request
  }, [key])
  return state.key === key ? state.value : { status: 'loading' }
}
