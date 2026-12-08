import { useRef, useState } from 'react'
import { ErrorBadge, VerdictBadge } from '../components/Badge'
import { CaseDrawer } from '../components/CaseDrawer'
import { ChatLogDrawer } from '../components/ChatLogDrawer'
import { Empty, ErrorState, Loading } from '../components/States'
import { CATEGORY_LABEL } from '../lib/format'
import { loadRun, useAsync } from '../lib/data'
import { CATEGORIES, CRITERIA, caseFailed, verdict } from '../lib/metrics'
import { navigate } from '../lib/route'
import type { ChatLogEntry } from '../lib/api'
import { getChatLog } from '../lib/api'
import { CHAT_LOG } from '../lib/strings'
import type { Category, Run, RunIndexEntry } from '../types'

const BASE = import.meta.env.VITE_API_URL ?? ''
const IS_DEMO = import.meta.env.VITE_DEMO === 'true' || !BASE

interface Filters {
  run: string
  cat?: string
  failed?: string
  case?: string
}

export function Cases({
  runs,
  params,
  corpusId,
}: {
  runs: RunIndexEntry[]
  params: URLSearchParams
  corpusId: string
}) {
  const ids = runs.map((r) => r.id)
  const f: Filters = {
    run: ids.includes(params.get('run') ?? '') ? params.get('run')! : ids[0],
    cat: params.get('cat') ?? undefined,
    failed: params.get('failed') ?? undefined,
    case: params.get('case') ?? undefined,
  }
  const set = (next: Partial<Filters>) => navigate('casos', { ...f, ...next, corpus: corpusId })
  const state = useAsync(() => loadRun(f.run, corpusId), `${corpusId}/${f.run}`)

  return (
    <>
      {!IS_DEMO && <ChatLogSection corpusId={corpusId} />}
      <section className="panel" aria-label="Filtros">
        <div className="controls">
          <label className="field">
            Run
            <select value={f.run} onChange={(e) => set({ run: e.target.value, case: undefined })}>
              {ids.map((id) => (
                <option key={id}>{id}</option>
              ))}
            </select>
          </label>
          <label className="field">
            Categoria
            <select value={f.cat ?? ''} onChange={(e) => set({ cat: e.target.value || undefined })}>
              <option value="">Todas</option>
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {CATEGORY_LABEL[c]}
                </option>
              ))}
            </select>
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={f.failed === '1'}
              onChange={(e) => set({ failed: e.target.checked ? '1' : undefined })}
            />
            Só falhas e erros
          </label>
        </div>
      </section>
      {state.status === 'loading' && <Loading />}
      {state.status === 'error' && <ErrorState message={state.error} />}
      {state.status === 'ok' && <CaseTable run={state.data} f={f} set={set} />}
    </>
  )
}

function CaseTable({ run, f, set }: { run: Run; f: Filters; set: (n: Partial<Filters>) => void }) {
  const rows = run.cases.filter(
    (c) => (!f.cat || c.category === f.cat) && (f.failed !== '1' || caseFailed(c)),
  )
  const open = run.cases.find((c) => c.id === f.case) ?? null
  // ref para devolver foco à linha que abriu o drawer
  const activeRowRef = useRef<HTMLTableRowElement | null>(null)

  function openCase(id: string, rowEl: HTMLTableRowElement) {
    activeRowRef.current = rowEl
    set({ case: id })
  }

  return (
    <section className="panel" aria-labelledby="cases-title">
      <div className="panel-head">
        <h2 id="cases-title">Casos</h2>
        <span className="sub" aria-live="polite">
          {rows.length} de {run.cases.length}
        </span>
      </div>
      {rows.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">ID</th>
                <th scope="col" className="col-cat">Categoria</th>
                <th scope="col">Pergunta</th>
                <th scope="col">Veredito</th>
                <th scope="col" className="col-chevron" aria-hidden="true" />
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr
                  key={c.id}
                  className="clickable"
                  tabIndex={0}
                  onClick={(e) => openCase(c.id, e.currentTarget)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') openCase(c.id, e.currentTarget)
                  }}
                >
                  <td>
                    <button
                      className="row-link"
                      tabIndex={-1}
                      onClick={(e) => {
                        e.stopPropagation()
                        openCase(c.id, e.currentTarget.closest('tr') as HTMLTableRowElement)
                      }}
                    >
                      {c.id}
                    </button>
                  </td>
                  <td className="col-cat">{CATEGORY_LABEL[c.category as Category]}</td>
                  <td>
                    <div className="question">{c.question}</div>
                  </td>
                  <td>
                    <div className="badges">
                      {c.error ? (
                        <ErrorBadge />
                      ) : (
                        CRITERIA.filter((k) => verdict(c, k) !== 'na').map((k) => (
                          <VerdictBadge key={k} criterion={k} verdict={verdict(c, k)} />
                        ))
                      )}
                    </div>
                  </td>
                  <td className="col-chevron" aria-hidden="true">
                    <span className="row-chevron">›</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty title="Nenhum caso com esses filtros" />
      )}
      <CaseDrawer
        c={open}
        onClose={() => set({ case: undefined })}
        returnRef={activeRowRef as React.RefObject<HTMLElement | null>}
      />
    </section>
  )
}

function ChatLogSection({ corpusId }: { corpusId: string }) {
  const state = useAsync(() => getChatLog(BASE, corpusId, 5), `chat-log/${corpusId}`)
  const [openEntry, setOpenEntry] = useState<ChatLogEntry | null>(null)
  const [entries, setEntries] = useState<ChatLogEntry[] | null>(null)
  const activeRowRef = useRef<HTMLTableRowElement | null>(null)

  // sync entries from async state on first load
  if (state.status === 'ok' && entries === null) {
    setEntries(state.data)
  }

  // null = disabled (404), [] = enabled but empty, [...] = has entries
  if (state.status === 'loading' || state.status === 'error') return null
  if (state.data === null) return null  // chat log disabled

  const rows = entries ?? state.data ?? []

  return (
    <section className="panel" aria-labelledby="chat-log-title">
      <div className="panel-head">
        <h2 id="chat-log-title">{CHAT_LOG.sectionTitle}</h2>
        <span
          className="sub chat-log-help"
          title={CHAT_LOG.helpText}
          aria-label={CHAT_LOG.helpText}
        >
          ?
        </span>
      </div>
      {rows.length === 0 ? (
        <p className="sub" style={{ padding: '0 0 8px' }}>{CHAT_LOG.noEntries}</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Hora</th>
                <th scope="col">Pergunta</th>
                <th scope="col">Fidelidade</th>
                <th scope="col">Relevância</th>
                <th scope="col" className="col-chevron" aria-hidden="true" />
              </tr>
            </thead>
            <tbody>
              {rows.map((e) => (
                <tr
                  key={e.id}
                  className="clickable"
                  tabIndex={0}
                  onClick={(ev) => { activeRowRef.current = ev.currentTarget; setOpenEntry(e) }}
                  onKeyDown={(ev) => {
                    if (ev.key === 'Enter') { activeRowRef.current = ev.currentTarget; setOpenEntry(e) }
                  }}
                >
                  <td style={{ whiteSpace: 'nowrap', fontSize: '12px', color: 'var(--text-2)' }}>
                    {new Date(e.ts).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}
                  </td>
                  <td><div className="question">{e.question}</div></td>
                  <td>
                    {e.judge != null
                      ? <span className={e.judge.faithfulness ? 'badge-pass' : 'badge-fail'}>
                          {e.judge.faithfulness ? '✓' : '✗'}
                        </span>
                      : <span className="sub">—</span>}
                  </td>
                  <td>
                    {e.judge != null
                      ? <span className={e.judge.relevance ? 'badge-pass' : 'badge-fail'}>
                          {e.judge.relevance ? '✓' : '✗'}
                        </span>
                      : <span className="sub">—</span>}
                  </td>
                  <td className="col-chevron" aria-hidden="true">
                    <span className="row-chevron">›</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <ChatLogDrawer
        entry={openEntry}
        corpus={corpusId}
        onClose={() => setOpenEntry(null)}
        onSaved={() => setOpenEntry(null)}
      />
    </section>
  )
}
