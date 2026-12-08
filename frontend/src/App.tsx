import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { Empty, ErrorState, Loading } from './components/States'
import { checkHealth } from './lib/api'
import type { CorpusMeta } from './lib/api'
import { loadCorpora, loadDocManifest, loadIndex, useAsync } from './lib/data'
import { href, navigate, useRoute, type View } from './lib/route'
import { SessionContext } from './lib/session'
import type { SessionTurn, SessionVerdict } from './lib/session'
import { BRAND, ROUTE_TITLE, SIDEBAR } from './lib/strings'
import { Cases } from './views/Cases'
import { Chat } from './views/Chat'
import { Compare } from './views/Compare'
import { Docs } from './views/Docs'
import { Overview } from './views/Overview'

const BASE = import.meta.env.VITE_API_URL ?? ''

export type Mode = 'loading' | 'live' | 'demo'

function readStoredCorpus(): string {
  try { return localStorage.getItem('corpus') ?? 'kayky' } catch { return 'kayky' }
}

/* ── ícones do sidebar ──────────────────────────────────────────────────── */

function IconChat() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/>
    </svg>
  )
}

function IconOverview() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="3" y="12" width="4" height="9" rx="1" stroke="currentColor" strokeWidth="1.8"/>
      <rect x="10" y="7" width="4" height="14" rx="1" stroke="currentColor" strokeWidth="1.8"/>
      <rect x="17" y="3" width="4" height="18" rx="1" stroke="currentColor" strokeWidth="1.8"/>
    </svg>
  )
}

function IconCompare() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M9 18V6M15 18V6M4 12h6M14 12h6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"/>
    </svg>
  )
}

function IconCases() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2M9 5a2 2 0 0 0 2 2h2a2 2 0 0 0 2-2M9 5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"/>
      <path d="M9 12h6M9 16h4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"/>
    </svg>
  )
}

function IconDocs() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/>
      <path d="M14 2v6h6M9 13h6M9 17h4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"/>
    </svg>
  )
}

function IconChevron() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M9 18l6-6-6-6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
    </svg>
  )
}

/* ── App ────────────────────────────────────────────────────────────────── */
export default function App() {
  const route = useRoute()
  const [mode, setMode] = useState<Mode>('loading')
  const [chatOpen, setChatOpen] = useState(true)

  // in-memory session turns (cleared on page reload)
  const [sessionTurns, setSessionTurns] = useState<SessionTurn[]>([])
  const addTurn = useCallback((t: SessionTurn) => setSessionTurns((prev) => [...prev, t]), [])
  const updateVerdict = useCallback(
    (id: string, v: SessionVerdict) =>
      setSessionTurns((prev) => prev.map((t) => (t.id === id ? { ...t, verdict: v } : t))),
    [],
  )
  const sessionCtx = useMemo(
    () => ({ turns: sessionTurns, addTurn, updateVerdict }),
    [sessionTurns, addTurn, updateVerdict],
  )

  const corpusParam = route.params.get('corpus')
  const corpusId = useMemo(() => corpusParam ?? readStoredCorpus(), [corpusParam])

  const corporaState = useAsync(loadCorpora, 'corpora')
  const corpora: CorpusMeta[] = corporaState.status === 'ok' ? corporaState.data : []

  const indexState = useAsync(() => loadIndex(corpusId), `index:${corpusId}`)
  const docsState = useAsync(() => loadDocManifest(corpusId), `docs-manifest:${corpusId}`)
  const docCount = docsState.status === 'ok' ? docsState.data.docs.length : null

  const corpus = corpora.find((c) => c.id === corpusId)
  const corpusName = corpus?.name ?? corpusId

  useEffect(() => {
    if (import.meta.env.VITE_DEMO === 'true' || !BASE) { setMode('demo'); return }
    const ctrl = new AbortController()
    const id = setTimeout(() => ctrl.abort(), 3000)
    checkHealth(BASE, ctrl.signal).then((ok) => {
      clearTimeout(id)
      setMode(ok ? 'live' : 'demo')
    })
    return () => { ctrl.abort(); clearTimeout(id) }
  }, [])

  function selectCorpus(id: string) {
    try { localStorage.setItem('corpus', id) } catch { /* storage unavailable */ }
    navigate(route.view, { corpus: id })
  }

  const EVALS_NAV: { view: View; label: string; Icon: () => React.ReactElement }[] = [
    { view: 'visao-geral', label: 'Visão geral', Icon: IconOverview },
    { view: 'comparar',    label: 'Comparar',    Icon: IconCompare },
    { view: 'casos',       label: 'Casos',        Icon: IconCases },
  ]

  const isEvals = (route.view as View) !== 'chat' && (route.view as View) !== 'documentos'

  return (
    <SessionContext.Provider value={sessionCtx}>
    <div className="app-shell">
      <a className="skip" href="#main">Pular para o conteúdo</a>

      {/* ── sidebar ─────────────────────────────────────────────────────── */}
      <aside className="sidebar" aria-label="Navegação">
        {/* logo */}
        <div className="sidebar-logo">
          <img
            src={`${import.meta.env.BASE_URL}images/logo/bot.png`}
            width="32"
            height="32"
            alt="RagTrial"
            className="sidebar-logo-img"
          />
          <div className="sidebar-brand">
            <span className="sidebar-brand-name">{BRAND.name}</span>
            <span className="sidebar-brand-sub">{BRAND.sub}</span>
          </div>
        </div>

        {/* nav: seção 1 — chat */}
        <nav className="sidebar-nav" aria-label="Seções">
          <p className="sidebar-nav-label">{SIDEBAR.chatSection}</p>

          {/* Chat (expansível com subcorpora) */}
          <div>
            <button
              className={`sidebar-item${route.view === 'chat' ? ' sidebar-item--active' : ''}${chatOpen && corpora.length > 1 ? ' sidebar-item--open' : ''}`}
              onClick={() => {
                if (route.view !== 'chat') navigate('chat', { corpus: corpusId })
                setChatOpen((v) => !v)
              }}
            >
              <IconChat />
              <span>Chat</span>
              {corpora.length > 1 && <IconChevron />}
            </button>

            {corpora.length > 1 && (
              <div className={`sidebar-subnav-wrap${chatOpen ? ' open' : ''}`}>
                <div className="sidebar-subnav">
                  {corpora.map((c) => {
                    const active = route.view === 'chat' && corpusId === c.id
                    return (
                      <a
                        key={c.id}
                        href={href('chat', { corpus: c.id })}
                        className={`sidebar-subitem${active ? ' sidebar-subitem--active' : ''}`}
                        onClick={() => {
                          try { localStorage.setItem('corpus', c.id) } catch { /* ok */ }
                        }}
                      >
                        {c.name}
                      </a>
                    )
                  })}
                </div>
              </div>
            )}
          </div>

          {/* seção 2 — evolução do RAG */}
          <div
            className="sidebar-nav-section-head"
            title={SIDEBAR.evalsTooltip}
            aria-label={SIDEBAR.evalsTooltip}
          >
            <p className="sidebar-nav-label">{SIDEBAR.evalsSection}</p>
            <span className="sidebar-nav-subtext">{SIDEBAR.evalsSubtext}</span>
          </div>

          {EVALS_NAV.map(({ view, label, Icon }) => (
            <a
              key={view}
              href={href(view, { corpus: corpusId })}
              className={`sidebar-item${route.view === view ? ' sidebar-item--active' : ''}`}
            >
              <Icon />
              <span>{label}</span>
            </a>
          ))}
        </nav>

        {/* rodapé: hint + Documentos */}
        <div className="sidebar-bottom">
          {corpus?.nome_curto && (
            <p className="sidebar-docs-hint">
              Confira as respostas da {corpus.nome_curto} nos documentos originais.
            </p>
          )}
          <a
            href={href('documentos', { corpus: corpusId })}
            className={`sidebar-item${route.view === 'documentos' ? ' sidebar-item--active' : ''}`}
          >
            <IconDocs />
            <span>Documentos</span>
            {docCount != null && docCount > 0 && (
              <span className="sidebar-badge">{docCount}</span>
            )}
          </a>
        </div>
      </aside>

      {/* ── main wrapper ────────────────────────────────────────────────── */}
      <div className="main-wrap">
        {/* cabeçalho do conteúdo */}
        <header className="main-header">
          <div className="main-header-info">
            <h1 className="main-title">{ROUTE_TITLE[route.view] ?? ROUTE_TITLE['chat']}</h1>
            <span className="main-sub">{corpusName}</span>
          </div>

          <div className="main-header-right">
            {corpora.length > 1 && (
              <div className="main-corpus-seg" role="tablist" aria-label="Corpus">
                {corpora.map((c) => (
                  <button
                    key={c.id}
                    role="tab"
                    className={`main-corpus-tab${corpusId === c.id ? ' main-corpus-tab--active' : ''}`}
                    aria-selected={corpusId === c.id}
                    onClick={() => selectCorpus(c.id)}
                  >
                    {c.name}
                  </button>
                ))}
              </div>
            )}

          </div>
        </header>

        {/* linha de conteúdo */}
        <div className="content-row">
          {/* view chat */}
          {route.view === 'chat' && (
            <Chat corpusId={corpusId} corpora={corpora} mode={mode} />
          )}

          {/* view documentos */}
          {route.view === 'documentos' && (
            <Docs corpusId={corpusId} params={route.params} />
          )}

          {/* views de evals (visao-geral, comparar, casos) */}
          {isEvals && indexState.status === 'loading' && (
            <main id="main" tabIndex={-1}><Loading label="Carregando runs…" /></main>
          )}
          {isEvals && indexState.status === 'error' && (
            <main id="main" tabIndex={-1}>
              <ErrorState message={indexState.error}>
                <p>Gere os dados com <code>npm run sync-data</code>.</p>
              </ErrorState>
            </main>
          )}
          {isEvals && indexState.status === 'ok' && (
            <main id="main" tabIndex={-1}>
              {indexState.data.runs.length === 0 ? (
                <Empty title="Nenhum run ainda">
                  <p>
                    Rode{' '}
                    <code>uv run --project backend python -m evals.run --name baseline --corpus {corpusId}</code>{' '}
                    e depois <code>npm run sync-data</code>.
                  </p>
                </Empty>
              ) : (
                <>
                  {route.view === 'visao-geral' && (
                    <Overview runs={indexState.data.runs} corpusId={corpusId} />
                  )}
                  {route.view === 'comparar' && (
                    <Compare runs={indexState.data.runs} params={route.params} corpusId={corpusId} />
                  )}
                  {route.view === 'casos' && (
                    <Cases runs={indexState.data.runs} params={route.params} corpusId={corpusId} />
                  )}
                </>
              )}
            </main>
          )}

        </div>
      </div>
    </div>
    </SessionContext.Provider>
  )
}
