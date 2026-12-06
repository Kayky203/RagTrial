import { useEffect, useRef } from 'react'
import { CATEGORY_LABEL, ms } from '../lib/format'
import { CRITERIA, verdict } from '../lib/metrics'
import type { Case } from '../types'
import { VerdictBadge } from './Badge'
import { MarkdownContent } from './MarkdownContent'

/** native <dialog>: focus trap, esc to close and backdrop come for free */
export function CaseDrawer({ c, onClose }: { c: Case | null; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (c && !d.open) d.showModal()
    if (!c && d.open) d.close()
  }, [c])

  return (
    <dialog
      ref={ref}
      className="drawer"
      aria-labelledby="drawer-title"
      onClose={onClose}
      onClick={(e) => e.target === ref.current && onClose()} // click on backdrop
    >
      {c && (
        <>
          <div className="drawer-head">
            <div>
              <h2 id="drawer-title" className="mono">
                {c.id}
              </h2>
              <span className="sub">
                {CATEGORY_LABEL[c.category]} · latência {ms(c.latency_ms)}
              </span>
            </div>
            <button className="btn" onClick={onClose} autoFocus>
              Fechar
            </button>
          </div>
          <div className="drawer-body">
            {c.error && (
              <div className="error-box" role="note">
                <strong>Erro:</strong> <span className="mono">{c.error}</span>
              </div>
            )}
            <section>
              <h3>Pergunta</h3>
              <p className="prose">{c.question}</p>
            </section>
            <section>
              <h3>Resposta esperada</h3>
              <p className="prose">{c.expected}</p>
            </section>
            <section>
              <h3>Resposta</h3>
              {c.answer ? (
                <div className="prose prose--md">
                  <MarkdownContent>{c.answer}</MarkdownContent>
                </div>
              ) : (
                <p className="prose">—</p>
              )}
            </section>
            <section>
              <h3>Avaliação</h3>
              <div className="badges">
                {CRITERIA.map((k) => (
                  <VerdictBadge key={k} criterion={k} verdict={verdict(c, k)} />
                ))}
              </div>
              {c.must_include_missing.length > 0 && (
                <p>
                  Termos obrigatórios ausentes:{' '}
                  {c.must_include_missing.map((t, i) => {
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
              {c.judge && <p className="prose">{c.judge.reason}</p>}
            </section>
            <section>
              <h3>Contextos recuperados ({c.contexts.length})</h3>
              {c.contexts.length ? (
                <ol className="contexts">
                  {c.contexts.map((ctx, i) => (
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
    </dialog>
  )
}
