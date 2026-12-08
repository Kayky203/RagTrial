import { createPortal } from 'react-dom'
import { useEffect, useRef, useState } from 'react'
import type { ChatLogEntry, ChatVerdict } from '../lib/api'
import { judgeEntry, saveCase } from '../lib/api'
import { CHAT_LOG } from '../lib/strings'
import { MarkdownContent } from './MarkdownContent'

const BASE = import.meta.env.VITE_API_URL ?? ''

const CATEGORIES = ['fact', 'synthesis', 'no_answer'] as const
const CATEGORY_LABEL: Record<string, string> = {
  fact:       'Fato',
  synthesis:  'Síntese',
  no_answer:  'Sem resposta',
}

function VerdictBit({ label, value }: { label: string; value: boolean | null | undefined }) {
  if (value === null || value === undefined) return null
  const cls = value ? 'chat-verdict-pass' : 'chat-verdict-fail'
  return <span className={`chat-verdict-badge ${cls}`}>{label}: {value ? '✓' : '✗'}</span>
}

export function ChatLogDrawer({
  entry,
  corpus,
  onClose,
  onSaved,
  onJudged,
}: {
  entry: ChatLogEntry | null
  corpus: string
  onClose: () => void
  onSaved?: (caseId: string) => void
  onJudged?: (updated: ChatLogEntry) => void
}) {
  const [closing, setClosing] = useState(false)
  const prevEntry = useRef<ChatLogEntry | null>(null)
  const panelRef = useRef<HTMLDivElement>(null)

  const [localEntry, setLocalEntry] = useState<ChatLogEntry | null>(null)
  const [expected, setExpected] = useState('')
  const [category, setCategory] = useState<string>('fact')
  const [judging, setJudging] = useState(false)
  const [saving, setSaving] = useState(false)
  const [toast, setToast] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  // sync localEntry when entry prop changes
  useEffect(() => {
    if (entry) {
      prevEntry.current = entry
      setLocalEntry(entry)
      setExpected('')
      setErr(null)
      setToast(null)
      panelRef.current?.focus({ preventScroll: true })
    }
  }, [entry])

  useEffect(() => {
    if (!entry) return
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') triggerClose() }
    document.addEventListener('keydown', handler)
    return () => document.removeEventListener('keydown', handler)
  }, [entry]) // eslint-disable-line react-hooks/exhaustive-deps

  function triggerClose() { setClosing(true) }

  function handleAnimEnd() {
    if (closing) {
      setClosing(false)
      onClose()
    }
  }

  async function handleJudge() {
    if (!localEntry || judging) return
    setJudging(true)
    setErr(null)
    try {
      const updated = await judgeEntry(BASE, localEntry.id, corpus, expected || undefined)
      setLocalEntry(updated)
      onJudged?.(updated)
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Erro ao avaliar.')
    } finally {
      setJudging(false)
    }
  }

  async function handleSave() {
    if (!localEntry || saving || !expected.trim()) return
    setSaving(true)
    setErr(null)
    try {
      const result = await saveCase(BASE, localEntry.id, corpus, expected.trim(), category)
      const msg = CHAT_LOG.saveSuccess(result.case_id)
      setToast(msg)
      onSaved?.(result.case_id)
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Erro ao salvar.')
    } finally {
      setSaving(false)
    }
  }

  const container = document.querySelector<HTMLElement>('.content-row')
  const isOpen = !!entry || closing
  const displayed = localEntry ?? prevEntry.current

  if (!isOpen || !container) return null

  const verdict: ChatVerdict | null | undefined = displayed?.judge
  const hasExpected = expected.trim().length > 0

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
        aria-labelledby="chat-log-drawer-title"
        tabIndex={-1}
        className={`drawer-panel${closing ? ' drawer-panel--closing' : ''}`}
        onAnimationEnd={handleAnimEnd}
      >
        {displayed && (
          <>
            <div className="drawer-head">
              <div>
                <h2 id="chat-log-drawer-title" className="mono" style={{ fontSize: '0.95rem' }}>
                  {displayed.id}
                </h2>
                <span className="sub">
                  {new Date(displayed.ts).toLocaleString('pt-BR')}
                  {displayed.model_used && ` · ${CHAT_LOG.modelLabel}: ${displayed.model_used}`}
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
                <h3>{CHAT_LOG.labelExpected}</h3>
                <textarea
                  className="chat-textarea"
                  style={{ marginTop: '4px', borderRadius: '8px', width: '100%', boxSizing: 'border-box' }}
                  rows={3}
                  value={expected}
                  placeholder={CHAT_LOG.placeholderExpected}
                  onChange={(e) => setExpected(e.target.value)}
                />
              </section>

              <section>
                <h3>Resposta</h3>
                <div className="prose prose--md">
                  <MarkdownContent>{displayed.answer}</MarkdownContent>
                </div>
              </section>

              <section>
                <h3>Avaliação</h3>
                {!hasExpected && !verdict && (
                  <p className="sub" style={{ marginBottom: '8px' }}>{CHAT_LOG.refFree}</p>
                )}
                {verdict && (
                  <>
                    <div className="badges" style={{ marginBottom: '10px' }}>
                      <VerdictBit label={CHAT_LOG.faithfulness} value={verdict.faithfulness} />
                      <VerdictBit label={CHAT_LOG.relevance} value={verdict.relevance} />
                      <VerdictBit label={CHAT_LOG.correctness} value={verdict.correctness} />
                    </div>
                    {verdict.reason && (
                      <p className="prose" style={{ fontSize: '13px', marginBottom: '10px' }}>
                        {verdict.reason}
                      </p>
                    )}
                  </>
                )}
                <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                  <button
                    className="btn btn--primary"
                    onClick={() => void handleJudge()}
                    disabled={judging}
                  >
                    {judging ? CHAT_LOG.judging : CHAT_LOG.btnJudge}
                  </button>
                  <button
                    className="btn"
                    onClick={() => void handleSave()}
                    disabled={saving || !expected.trim()}
                    title={!expected.trim() ? 'Preencha a resposta esperada' : undefined}
                  >
                    {saving ? CHAT_LOG.saving : CHAT_LOG.btnSave}
                  </button>
                </div>
                {expected.trim() && (
                  <label className="field" style={{ marginTop: '10px' }}>
                    {CHAT_LOG.categoryLabel}
                    <select value={category} onChange={(e) => setCategory(e.target.value)}>
                      {CATEGORIES.map((c) => (
                        <option key={c} value={c}>{CATEGORY_LABEL[c]}</option>
                      ))}
                    </select>
                  </label>
                )}
                {err && (
                  <div className="error-box" role="alert" style={{ marginTop: '8px' }}>
                    {err}
                  </div>
                )}
                {toast && (
                  <div className="chat-log-toast" role="status" style={{ marginTop: '8px' }}>
                    {toast}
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
