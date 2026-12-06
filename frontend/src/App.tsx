import { useEffect, useMemo, useState } from 'react'
import { Empty, ErrorState, Loading } from './components/States'
import { checkHealth } from './lib/api'
import type { CorpusMeta } from './lib/api'
import { loadCorpora, loadIndex, useAsync } from './lib/data'
import { href, navigate, useRoute, type View } from './lib/route'
import { Cases } from './views/Cases'
import { Chat } from './views/Chat'
import { Compare } from './views/Compare'
import { Overview } from './views/Overview'

const BRAND_NAME = 'Evals'

const NAV: { view: View; label: string }[] = [
  { view: 'chat', label: 'Chat' },
  { view: 'overview', label: 'Visão geral' },
  { view: 'compare', label: 'Comparar' },
  { view: 'cases', label: 'Casos' },
]

const BASE = import.meta.env.VITE_API_URL ?? ''

export type Mode = 'loading' | 'live' | 'demo'

type Theme = 'light' | 'dark' | null // null = follow the os

function readTheme(): Theme {
  try {
    const t = localStorage.getItem('theme')
    return t === 'light' || t === 'dark' ? t : null
  } catch {
    return null
  }
}

function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(readTheme)
  useEffect(() => {
    const root = document.documentElement
    if (theme) root.dataset.theme = theme
    else delete root.dataset.theme
    try {
      if (theme) localStorage.setItem('theme', theme)
      else localStorage.removeItem('theme')
    } catch {
      // storage unavailable
    }
  }, [theme])
  const next = () => setTheme((t) => (t === null ? 'light' : t === 'light' ? 'dark' : null))
  return [theme, next]
}

function readStoredCorpus(): string {
  try {
    return localStorage.getItem('corpus') ?? 'kayky'
  } catch {
    return 'kayky'
  }
}

/* ── inline SVG icons ───────────────────────────────────────────────────── */
function LayersIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M2 7L12 2L22 7L12 12L2 7Z" stroke="white" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"/>
      <path d="M2 12L12 17L22 12" stroke="white" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"/>
      <path d="M2 17L12 22L22 17" stroke="white" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"/>
    </svg>
  )
}

function MoonIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
    </svg>
  )
}

function SunIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <circle cx="12" cy="12" r="4" stroke="white" strokeWidth="2"/>
      <path d="M12 2v2M12 20v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M2 12h2M20 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42" stroke="white" strokeWidth="2" strokeLinecap="round"/>
    </svg>
  )
}

/* ── App ────────────────────────────────────────────────────────────────── */
export default function App() {
  const route = useRoute()
  const [theme, nextTheme] = useTheme()
  const themeLabel = theme === 'light' ? 'claro' : theme === 'dark' ? 'escuro' : 'sistema'
  const [mode, setMode] = useState<Mode>('loading')

  const corpusParam = route.params.get('corpus')
  const corpusId = useMemo(() => corpusParam ?? readStoredCorpus(), [corpusParam])

  const corporaState = useAsync(loadCorpora, 'corpora')
  const corpora: CorpusMeta[] = corporaState.status === 'ok' ? corporaState.data : []

  const indexState = useAsync(() => loadIndex(corpusId), `index:${corpusId}`)

  useEffect(() => {
    if (!BASE) {
      setMode('demo')
      return
    }
    const ctrl = new AbortController()
    const id = setTimeout(() => ctrl.abort(), 3000)
    checkHealth(BASE, ctrl.signal).then((ok) => {
      clearTimeout(id)
      setMode(ok ? 'live' : 'demo')
    })
    return () => {
      ctrl.abort()
      clearTimeout(id)
    }
  }, [])

  function selectCorpus(id: string) {
    try {
      localStorage.setItem('corpus', id)
    } catch {
      // storage unavailable
    }
    navigate(route.view, { corpus: id })
  }

  return (
    <>
      <a className="skip" href="#main">
        Pular para o conteúdo
      </a>
      <header className="header">
        <div className="header-inner">
          {/* left: logo + brand */}
          <div className="header-left">
            <button
              className="logo-btn"
              aria-label="Ir para chat"
              onClick={() => navigate('chat', { corpus: corpusId })}
            >
              <LayersIcon />
            </button>
            <div className="brand">
              <span className="brand-name">{BRAND_NAME}</span>
              <span className="brand-sub">Chat com documentos</span>
            </div>
          </div>

          {/* center: corpus selector + nav */}
          <div className="header-center">
            {corpora.length > 1 && (
              <div className="corpus-selector" role="tablist" aria-label="Corpus">
                {corpora.map((c) => (
                  <button
                    key={c.id}
                    role="tab"
                    className={`corpus-tab${corpusId === c.id ? ' active' : ''}`}
                    aria-selected={corpusId === c.id}
                    aria-pressed={corpusId === c.id}
                    onClick={() => selectCorpus(c.id)}
                  >
                    {c.name}
                  </button>
                ))}
              </div>
            )}
            <nav className="nav" aria-label="Seções">
              {NAV.map((n) => (
                <a
                  key={n.view}
                  href={href(n.view, { corpus: corpusId })}
                  aria-current={route.view === n.view ? 'page' : undefined}
                >
                  {n.label}
                </a>
              ))}
            </nav>
          </div>

          {/* right: theme toggle */}
          <button
            className="theme-toggle"
            onClick={nextTheme}
            aria-label={`Tema atual: ${themeLabel}. Clique para alternar`}
          >
            {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
          </button>
        </div>
      </header>
      <main id="main" tabIndex={-1}>
        {route.view === 'chat' && (
          <Chat corpusId={corpusId} corpora={corpora} mode={mode} />
        )}
        {route.view !== 'chat' && indexState.status === 'loading' && (
          <Loading label="Carregando runs…" />
        )}
        {route.view !== 'chat' && indexState.status === 'error' && (
          <ErrorState message={indexState.error}>
            <p>
              Gere os dados com <code>npm run sync-data</code> (copia <code>evals/results</code>{' '}
              para <code>public/data</code>).
            </p>
          </ErrorState>
        )}
        {route.view !== 'chat' && indexState.status === 'ok' && (
          <>
            {indexState.data.runs.length === 0 && (
              <Empty title="Nenhum run ainda">
                <p>
                  Rode{' '}
                  <code>
                    uv run --project backend python -m evals.run --name baseline --corpus{' '}
                    {corpusId}
                  </code>{' '}
                  e depois <code>npm run sync-data</code>.
                </p>
              </Empty>
            )}
            {indexState.data.runs.length > 0 && (
              <>
                {route.view === 'overview' && (
                  <Overview runs={indexState.data.runs} corpusId={corpusId} />
                )}
                {route.view === 'compare' && (
                  <Compare
                    runs={indexState.data.runs}
                    params={route.params}
                    corpusId={corpusId}
                  />
                )}
                {route.view === 'cases' && (
                  <Cases
                    runs={indexState.data.runs}
                    params={route.params}
                    corpusId={corpusId}
                  />
                )}
              </>
            )}
          </>
        )}
      </main>
    </>
  )
}
