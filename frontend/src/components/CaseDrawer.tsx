import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { CATEGORY_LABEL, ms } from '../lib/format'
import { CRITERIA, verdict } from '../lib/metrics'
import type { Case } from '../types'
import { VerdictBadge } from './Badge'
import { MarkdownContent } from './MarkdownContent'

export function CaseDrawer({
  c,
  onClose,
  returnRef,
}: {
  c: Case | null
  onClose: () => void
  returnRef?: React.RefObject<HTMLElement | null>
}) {
  const [closing, setClosing] = useState(false)
  const prevC = useRef<Case | null>(null)
  const panelRef = useRef<HTMLDivElement>(null)

  // foca o painel ao abrir sem rolar o container
  useEffect(() => {
    if (c && !closing) {
      prevC.current = c
      panelRef.current?.focus({ preventScroll: true })
    }
  }, [c, closing])

  // esc fecha o painel
  useEffect(() => {
    if (!c) return
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') triggerClose() }
    document.addEventListener('keydown', handler)
    return () => document.removeEventListener('keydown', handler)
  }, [c]) // eslint-disable-line react-hooks/exhaustive-deps

  function triggerClose() {
    setClosing(true)
  }

  function handleAnimEnd() {
    if (closing) {
      setClosing(false)
      onClose()
      // foco de volta ao elemento que abriu
      ;(returnRef?.current as HTMLElement | null)?.focus()
    }
  }

  // container alvo: .content-row dentro da janela
  const container = document.querySelector<HTMLElement>('.content-row')

  const isOpen = !!c || closing
  const displayed = c ?? prevC.current // mantém conteúdo durante animação de saída

  if (!isOpen || !container) return null

  return createPortal(
    // camada absoluta com overflow hidden: painel não estende área scrollável
    <div className="drawer-layer">
      {/* scrim cobre só o interior da janela */}
      <div
        className={`drawer-scrim${closing ? ' drawer-scrim--closing' : ''}`}
        onClick={triggerClose}
        aria-hidden="true"
      />
      {/* painel deslizante */}
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="drawer-title"
        tabIndex={-1}
        className={`drawer-panel${closing ? ' drawer-panel--closing' : ''}`}
        onAnimationEnd={handleAnimEnd}
      >
        {displayed && (
          <>
            <div className="drawer-head">
              <div>
                <h2 id="drawer-title" className="mono">{displayed.id}</h2>
                <span className="sub">
                  {CATEGORY_LABEL[displayed.category]} · latência {ms(displayed.latency_ms)}
                  {displayed.cached && ' (resposta em cache)'}
                  {displayed.model_used && ` · modelo: ${displayed.model_used}`}
                </span>
              </div>
              <button className="btn" onClick={triggerClose}>Fechar</button>
            </div>
            <div className="drawer-body">
              {displayed.error && (
                <div className="error-box" role="note">
                  <strong>Erro:</strong> <span className="mono">{displayed.error}</span>
                </div>
              )}
              <section>
                <h3>Pergunta</h3>
                <p className="prose">{displayed.question}</p>
              </section>
              <section>
                <h3>Resposta esperada</h3>
                <p className="prose">{displayed.expected}</p>
              </section>
              <section>
                <h3>Resposta</h3>
                {displayed.answer ? (
                  <div className="prose prose--md">
                    <MarkdownContent>{displayed.answer}</MarkdownContent>
                  </div>
                ) : (
                  <p className="prose">—</p>
                )}
              </section>
              <section>
                <h3>Avaliação</h3>
                <div className="badges">
                  {CRITERIA.map((k) => (
                    <VerdictBadge key={k} criterion={k} verdict={verdict(displayed, k)} />
                  ))}
                </div>
                {displayed.must_include_missing.length > 0 && (
                  <p>
                    Termos obrigatórios ausentes:{' '}
                    {displayed.must_include_missing.map((t, i) => {
                      const label = Array.isArray(t) ? '[' + t.join(' | ') + ']' : t
                      return (
                        <span key={label}>
                          {i > 0 && ', '}
                          <code>{label}</code>
                        </span>
                      )
                    })}
                  </p>
                )}
                {displayed.judge && <p className="prose">{displayed.judge.reason}</p>}
              </section>
              <section>
                <h3>Contextos recuperados ({displayed.contexts.length})</h3>
                {displayed.contexts.length ? (
                  <ol className="contexts">
                    {displayed.contexts.map((ctx, i) => (
                      <li key={i}>
                        <p className="prose">{ctx}</p>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p className="sub">Nenhum contexto.</p>
                )}
              </section>
            </div>
          </>
        )}
      </div>
    </div>,
    container,
  )
}
