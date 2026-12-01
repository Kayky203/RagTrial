import { useEffect, useState } from 'react'
import { Empty, ErrorState, Loading } from './components/States'
import { loadIndex, useAsync } from './lib/data'
import { href, useRoute, type View } from './lib/route'
import { Cases } from './views/Cases'
import { Chat } from './views/Chat'
import { Compare } from './views/Compare'
import { Overview } from './views/Overview'

const NAV: { view: View; label: string }[] = [
  { view: 'chat', label: 'Chat' },
  { view: 'overview', label: 'Visão geral' },
  { view: 'compare', label: 'Comparar' },
  { view: 'cases', label: 'Casos' },
]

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
      // storage unavailable: theme just won't persist
    }
  }, [theme])
  const next = () => setTheme((t) => (t === null ? 'light' : t === 'light' ? 'dark' : null))
  return [theme, next]
}

export default function App() {
  const route = useRoute()
  const index = useAsync(loadIndex, 'index')
  const [theme, nextTheme] = useTheme()
  const themeLabel = theme === 'light' ? 'claro' : theme === 'dark' ? 'escuro' : 'sistema'

  return (
    <>
      <a className="skip" href="#main">
        Pular para o conteúdo
      </a>
      <header className="header">
        <div className="header-inner">
          <div className="brand">
            Evals<small>RAG sobre a experiência do Kayky</small>
          </div>
          <nav className="nav" aria-label="Seções">
            {NAV.map((n) => (
              <a key={n.view} href={href(n.view)} aria-current={route.view === n.view ? 'page' : undefined}>
                {n.label}
              </a>
            ))}
          </nav>
          <button className="btn" onClick={nextTheme} aria-label={`Tema: ${themeLabel}. Trocar tema`}>
            Tema: {themeLabel}
          </button>
        </div>
      </header>
      <main id="main" tabIndex={-1}>
        {index.status === 'loading' && <Loading label="Carregando runs…" />}
        {index.status === 'error' && (
          <ErrorState message={index.error}>
            <p>
              Gere os dados com <code>npm run sync-data</code> (copia <code>evals/results</code> para{' '}
              <code>public/data</code>).
            </p>
          </ErrorState>
        )}
        {index.status === 'ok' && index.data.runs.length === 0 && (
          <Empty title="Nenhum run ainda">
            <p>
              Rode <code>uv run --project backend python -m evals.run --name baseline</code> e depois{' '}
              <code>npm run sync-data</code>.
            </p>
          </Empty>
        )}
        {route.view === 'chat' && <Chat />}
        {index.status === 'ok' && index.data.runs.length > 0 && (
          <>
            {route.view === 'overview' && <Overview runs={index.data.runs} />}
            {route.view === 'compare' && <Compare runs={index.data.runs} params={route.params} />}
            {route.view === 'cases' && <Cases runs={index.data.runs} params={route.params} />}
          </>
        )}
      </main>
    </>
  )
}
