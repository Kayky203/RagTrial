import { createPortal } from 'react-dom'
import { useEffect, useRef, useState } from 'react'
import type { SessionTurn } from '../lib/session'
import { judgeChat } from '../lib/api'
import { SESSION } from '../lib/strings'
import { MarkdownContent } from './MarkdownContent'

const BASE = import.meta.env.VITE_API_URL ?? ''

function VerdictBit({ label, value }: { label: string; value: boolean }) {
  const cls = value ? 'chat-verdict-pass' : 'chat-verdict-fail'
  return <span className={`chat-verdict-badge ${cls}`}>{label}: {value ? '✓' : '✗'}</span>
}

export function SessionDrawer({
  turn,
  onClose,
  onJudged,
}: {
  turn: SessionTurn | null
  onClose: () => void
  onJudged?: (id: string, verdict: SessionTurn['verdict']) => void
}) {
  const [closing, setClosing] = useState(false)
  const prevTurn = useRef<SessionTurn | null>(null)
  const panelRef = useRef<HTMLDivElement>(null)

  const [localVerdict, setLocalVerdict] = useState<SessionTurn['verdict']>(undefined)
  const [judging, setJudging] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    if (turn) {
      prevTurn.current = turn
      setLocalVerdict(turn.verdict)
      setErr(null)
      panelRef.current?.focus({ preventScroll: true })
    }
  }, [turn])

  useEffect(() => {
    if (!turn) return
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') triggerClose() }
    document.addEventListener('keydown', handler)
    return () => document.removeEventListener('keydown', handler)
  }, [turn]) // eslint-disable-line react-hooks/exhaustive-deps

  function triggerClose() { setClosing(true) }

  function handleAnimEnd() {
    if (closing) { setClosing(false); onClose() }
  }

  async function handleJudge() {
    const t = displayed
    if (!t || judging) return
    setJudging(true)
    setErr(null)
    try {
      const v = await judgeChat(BASE, t.question, t.answer, t.contexts.map((c) => c.text))
      setLocalVerdict(v)
      onJudged?.(t.id, v)
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Erro ao avaliar.')
    } finally {
      setJudging(false)
    }
  }

  const container = document.querySelector<HTMLElement>('.content-row')
  const isOpen = !!turn || closing
  const displayed = turn ?? prevTurn.current
  const verdict = localVerdict ?? displayed?.verdict

  if (!isOpen || !container) return null

  return createPortal(
    <div className="drawer-layer">
      <div
        className={`drawer-scrim${closing ? ' drawer-scrim--closing' : ''}`}
        onClick={triggerClose}
        aria-hidden="true"
      />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="session-drawer-title"
        tabIndex={-1}
        className={`drawer-panel${closing ? ' drawer-panel--closing' : ''}`}
        onAnimationEnd={handleAnimEnd}
      >
        {displayed && (
          <>
            <div className="drawer-head">
              <div>
                <h2 id="session-drawer-title" className="mono" style={{ fontSize: '0.95rem' }}>
                  {new Date(displayed.ts).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}
                </h2>
                <span className="sub">
                  {displayed.corpus}
                  {displayed.model_used && ` · ${SESSION.modelLabel}: ${displayed.model_used}`}
                </span>
              </div>
              <button className="btn" onClick={triggerClose}>Fechar</button>
            </div>

            <div className="drawer-body">
              <section>
                <h3>Pergunta</h3>
                <p className="prose">{displayed.question}</p>
              </section>

              <section>
                <h3>Resposta</h3>
                <div className="prose prose--md">
                  <MarkdownContent>{displayed.answer}</MarkdownContent>
                </div>
              </section>

              <section>
                <h3>Avaliação</h3>
                {verdict ? (
                  <>
                    <div className="badges" style={{ marginBottom: '10px' }}>
                      <VerdictBit label={SESSION.faithfulness} value={verdict.faithfulness} />
                      <VerdictBit label={SESSION.relevance} value={verdict.relevance} />
                    </div>
                    {verdict.reason && (
                      <p className="prose" style={{ fontSize: '13px', marginBottom: '10px' }}>
                        {verdict.reason}
                      </p>
                    )}
                  </>
                ) : (
                  <p className="sub" style={{ marginBottom: '8px' }}>{SESSION.refFree}</p>
                )}
                <button
                  className="btn btn--primary"
                  onClick={() => void handleJudge()}
                  disabled={judging}
                >
                  {judging ? SESSION.judging : SESSION.btnJudge}
                </button>
                {err && (
                  <div className="error-box" role="alert" style={{ marginTop: '8px' }}>
                    {err}
                  </div>
                )}
              </section>

              <section>
                <h3>Contextos recuperados ({displayed.contexts.length})</h3>
                {displayed.contexts.length ? (
                  <ol className="contexts">
                    {displayed.contexts.map((ctx, i) => (
                      <li key={i}>
                        <p className="prose">{ctx.text}</p>
                        {ctx.source && (
                          <span className="sub" style={{ fontSize: '11px' }}>
                            {ctx.source}{ctx.page != null ? ` p.${ctx.page}` : ''}
                          </span>
                        )}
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
