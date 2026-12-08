import { useEffect, useMemo, useRef, useState } from 'react'
import type { ChatContext, ChatResponse, CorpusMeta, DemoChat } from '../lib/api'
import { ApiError, demoAnswer, postChat } from '../lib/api'
import type { Mode } from '../App'
import { MarkdownContent } from '../components/MarkdownContent'
import { href } from '../lib/route'

interface Message {
  role: 'user' | 'assistant'
  content: string
  contexts?: ChatContext[]
  model?: string
  latency?: number
  error?: string
}

const BASE = import.meta.env.VITE_API_URL ?? ''

function SendIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M12 19V5M5 12l7-7 7 7" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
    </svg>
  )
}

function DocsToggle({
  contexts,
  msgIdx,
  corpusId,
}: {
  contexts: ChatContext[]
  msgIdx: number
  corpusId: string
}) {
  const [open, setOpen] = useState(false)
  // dedupe by (source, page), preserve retrieval order
  const seen = new Set<string>()
  const chips = contexts.filter((c) => {
    if (!c.source) return false
    const key = `${c.source}\0${c.page ?? ''}`
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })
  if (!chips.length) return null
  const panelId = `docs-${msgIdx}`
  return (
    <div className="docs-toggle">
      <button
        type="button"
        className="docs-toggle-btn"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((v) => !v)}
      >
        Documentos consultados ({chips.length})
        <svg
          className={`chevron${open ? ' chevron-open' : ''}`}
          width="14" height="14" viewBox="0 0 24 24" fill="none"
          aria-hidden="true"
        >
          <path d="M9 18l6-6-6-6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
        </svg>
      </button>
      {open && (
        <div id={panelId} className="source-chips">
          {chips.map((c, i) => (
            <a
              key={i}
              className="source-chip source-chip--link"
              href={href('docs', {
                corpus: corpusId,
                doc: c.source,
                page: c.page != null ? String(c.page) : undefined,
              })}
            >
              {c.source}{c.page != null ? `, p.${c.page}` : ''}
            </a>
          ))}
        </div>
      )}
    </div>
  )
}

function formatLatency(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`
}

function TypingDots() {
  return (
    <span className="typing" aria-label="carregando resposta">
      <span aria-hidden="true" />
      <span aria-hidden="true" />
      <span aria-hidden="true" />
    </span>
  )
}

interface ChatProps {
  corpusId: string
  corpora: CorpusMeta[]
  mode: Mode
}

export function Chat({ corpusId, corpora, mode }: ChatProps) {
  const [messagesMap, setMessagesMap] = useState<Record<string, Message[]>>({})
  const messages = useMemo(() => messagesMap[corpusId] ?? [], [messagesMap, corpusId])

  const [demoMap, setDemoMap] = useState<Record<string, DemoChat>>({})
  const demo = demoMap[corpusId] ?? null

  const [input, setInput] = useState('')
  const [waiting, setWaiting] = useState(false)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const bottomRef = useRef<HTMLDivElement>(null)
  const messagesBoxRef = useRef<HTMLDivElement>(null)
  // true quando o usuário rolou para cima manualmente
  const userScrolledUp = useRef(false)

  useEffect(() => {
    setInput('')
  }, [corpusId])

  useEffect(() => {
    if (mode !== 'demo' || demoMap[corpusId]) return
    fetch(`${import.meta.env.BASE_URL}data/${corpusId}/demo-chat.json`)
      .then((r) => (r.ok ? (r.json() as Promise<DemoChat>) : null))
      .then((data) => {
        if (data) setDemoMap((prev) => ({ ...prev, [corpusId]: data }))
      })
      .catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, corpusId])

  useEffect(() => {
    if (!userScrolledUp.current) {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
    }
  }, [messages, waiting])

  function handleMessagesScroll() {
    const el = messagesBoxRef.current
    if (!el) return
    // considera "no fundo" quando distância até o fim é < 60px
    userScrolledUp.current = el.scrollHeight - el.scrollTop - el.clientHeight > 60
  }

  const corpus = corpora.find((c) => c.id === corpusId)
  const suggestions = corpus?.suggested_questions ?? []
  const corpusName = corpus?.name ?? corpusId

  function setMessages(updater: Message[] | ((prev: Message[]) => Message[])) {
    setMessagesMap((prev) => {
      const current = prev[corpusId] ?? []
      const next = typeof updater === 'function' ? updater(current) : updater
      return { ...prev, [corpusId]: next }
    })
  }

  async function submit(question: string) {
    const q = question.trim()
    if (!q || waiting) return
    // nova mensagem do usuário → sempre rolar para o fim
    userScrolledUp.current = false
    setInput('')
    setMessages((prev) => [...prev, { role: 'user', content: q }])
    setWaiting(true)
    try {
      let res: ChatResponse
      if (mode === 'live') {
        res = await postChat(BASE, q, corpusId)
      } else {
        await new Promise<void>((resolve) => setTimeout(resolve, 300))
        res = demoAnswer(q, demo ?? { cases: [] })
      }
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.answer,
          contexts: res.contexts,
          model: res.answer_model,
          latency: res.latency_ms,
        },
      ])
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : 'Erro ao conectar ao servidor.'
      setMessages((prev) => [...prev, { role: 'assistant', content: '', error: msg }])
    } finally {
      setWaiting(false)
      setTimeout(() => inputRef.current?.focus(), 0)
    }
  }

  if (mode === 'loading') {
    return (
      <section className="panel panel--chat">
        <div className="state">
          <div className="spinner" aria-hidden="true" />
          Iniciando…
        </div>
      </section>
    )
  }

  return (
    <section className="panel panel--chat" aria-label={`Chat sobre ${corpusName}`}>
      {messages.length === 0 && suggestions.length > 0 && (
        <div className="chat-suggestions" aria-label="Sugestões de perguntas">
          {suggestions.map((s) => (
            <button key={s} className="chip" onClick={() => void submit(s)}>
              {s}
            </button>
          ))}
        </div>
      )}

      <div
        ref={messagesBoxRef}
        className="chat-messages"
        aria-live="polite"
        aria-label="Mensagens"
        aria-atomic="false"
        aria-relevant="additions"
        onScroll={handleMessagesScroll}
      >
        {messages.map((m, i) => (
          <div key={i} className={`message message-${m.role}`}>
            {m.role === 'user' ? (
              <div className="message-bubble">{m.content}</div>
            ) : (
              <div className="message-bubble">
                <span className="msg-label">Evals</span>
                {m.error ? (
                  <span className="error-inline" role="alert">
                    {m.error}
                  </span>
                ) : (
                  <>
                    <div className="msg-answer">
                    <MarkdownContent>{m.content}</MarkdownContent>
                  </div>
                    {m.contexts && (
                      <DocsToggle contexts={m.contexts} msgIdx={i} corpusId={corpusId} />
                    )}
                    {m.model && m.model !== 'demo' && m.latency != null && (
                      <span className="msg-meta">
                        {m.model} · {formatLatency(m.latency)}
                      </span>
                    )}
                  </>
                )}
              </div>
            )}
          </div>
        ))}
        {waiting && (
          <div className="message message-assistant" aria-live="assertive">
            <div className="message-bubble">
              <span className="msg-label">Evals</span>
              <TypingDots />
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <div className="chat-footer">
        <div className="chat-input-row">
          <label htmlFor="chat-input" className="skip">
            Sua pergunta
          </label>
          <textarea
            id="chat-input"
            ref={inputRef}
            className="chat-textarea"
            value={input}
            placeholder={`Pergunte sobre os documentos de ${corpusName}…`}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                void submit(input)
              }
            }}
            disabled={waiting}
            maxLength={500}
            rows={2}
            aria-label="Sua pergunta"
          />
          <button
            className="send-btn"
            onClick={() => void submit(input)}
            disabled={waiting || !input.trim()}
            aria-label="Enviar pergunta"
          >
            {waiting ? (
              <span style={{ fontSize: 18, lineHeight: 1 }}>…</span>
            ) : (
              <SendIcon />
            )}
          </button>
        </div>
        {messages.length > 0 && (
          <button className="clear-btn" onClick={() => setMessages([])}>
            Limpar conversa
          </button>
        )}
        {mode === 'demo' && (
          <p className="demo-footnote">
            Demonstração com dados fictícios. Nenhum PDF real é consultado.
          </p>
        )}
      </div>
    </section>
  )
}
