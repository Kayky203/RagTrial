import type { ReactNode } from 'react'

export function Loading({ label = 'Carregando…' }: { label?: string }) {
  return (
    <div className="state" role="status" aria-live="polite">
      <div className="spinner" aria-hidden="true" />
      {label}
    </div>
  )
}

export function ErrorState({ message, children }: { message: string; children?: ReactNode }) {
  return (
    <div className="state error" role="alert">
      <h2>Não foi possível carregar os dados</h2>
      <p className="mono">{message}</p>
      {children}
    </div>
  )
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="state">
      <h2>{title}</h2>
      {children}
    </div>
  )
}
