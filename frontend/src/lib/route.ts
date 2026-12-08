// hash routing (#/casos?run=x): sem reescrita de servidor (funciona no GitHub Pages)
import { useEffect, useState } from 'react'

export type View = 'chat' | 'visao-geral' | 'comparar' | 'casos' | 'documentos'
export interface Route {
  view: View
  params: URLSearchParams
}

const VIEWS: View[] = ['chat', 'visao-geral', 'comparar', 'casos', 'documentos']

export function parseHash(hash: string): Route {
  const [path, query = ''] = hash.replace(/^#\/?/, '').split('?')
  const view = (VIEWS as string[]).includes(path) ? (path as View) : 'chat'
  return { view, params: new URLSearchParams(query) }
}

export function href(view: View, params: Record<string, string | undefined> = {}): string {
  const q = new URLSearchParams(
    Object.entries(params).filter((e): e is [string, string] => !!e[1]),
  ).toString()
  return `#/${view}${q ? `?${q}` : ''}`
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseHash(window.location.hash))
  useEffect(() => {
    const on = () => setRoute(parseHash(window.location.hash))
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return route
}

export function navigate(view: View, params: Record<string, string | undefined> = {}) {
  window.location.hash = href(view, params)
}
