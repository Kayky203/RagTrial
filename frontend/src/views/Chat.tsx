import { useEffect, useMemo, useRef, useState } from 'react'
import type { ChatContext, ChatResponse, CorpusMeta, DemoChat } from '../lib/api'
// ChatContext só é usado em SourceToggle — mantido
import { ApiError, demoAnswer, postChat } from '../lib/api'
import type { Mode } from '../App'
import { MarkdownContent } from '../components/MarkdownContent'
import { href } from '../lib/route'
import { CHAT } from '../lib/strings'

interface Message {
  role: 'user' | 'assistant'
  content: string
  contexts?: ChatContext[]
  model?: string
  latency?: number
  error?: string
  retryQuestion?: string   // pergunta original para o botão "Tentar novamente"
}

const BASE = import.meta.env.VITE_API_URL ?? ''

function SendIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M12 19V5M5 12l7-7 7 7" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/>
    </svg>
  )
}

function HeroIcon() {
  return (
    <svg width="64" height="64" viewBox="0 0 64 64" fill="none" aria-hidden="true">
      <rect width="64" height="64" rx="18" fill="var(--tint)"/>
      <path d="M18 21h28M18 31h22M18 41h16" stroke="var(--accent)" strokeWidth="3" strokeLinecap="round"/>
      <circle cx="48" cy="41" r="8" fill="var(--accent)"/>
      <path d="M45 41h6M48 38v6" stroke="white" strokeWidth="2.2" strokeLinecap="round"/>
    </svg>
  )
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

function formatLatency(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`
}

function SourceToggle({
  contexts,
  msgIdx,
  corpusId,
}: {
  contexts: ChatContext[]
  msgIdx: number
  corpusId: string
}) {
  const [open, setOpen] = useState(false)
  const seen = new Set<string>()
  const chips = contexts.filter((c) => {
    if (!c.source) return false
    const key = `${c.source}\0${c.page ?? ''}`
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })
  if (!chips.length) return null
  const panelId = `src-${msgIdx}`
  return (
    <div className="source-toggle">
      <button
        type="button"
        className="source-toggle-btn"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((v) => !v)}
      >
        Fontes ({chips.length})
        <svg
          className={`chevron${open ? ' chevron-open' : ''}`}
          width="12" height="12" viewBox="0 0 24 24" fill="none" aria-hidden="true"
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
              href={href('documentos', {
                corpus: corpusId,
                doc: c.source,
                page: c.page != null ? String(c.page) : undefined,
              })}
            >
              {c.source}{c.page != null ? ` p.${c.page}` : ''}
            </a>
          ))}
        </div>
      )}
    </div>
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
  const [slowWarning, setSlowWarning] = useState(false)
  const [demoBanner, setDemoBanner] = useState(false)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const bottomRef = useRef<HTMLDivElement>(null)
  const msgsRef = useRef<HTMLDivElement>(null)
  const userScrolledUp = useRef(false)
  const waitStartRef = useRef<number | null>(null)

  useEffect(() => { setInput(''); setSlowWarning(false) }, [corpusId])

  // mostra aviso após 10s aguardando
  useEffect(() => {
    if (!waiting) { setSlowWarning(false); waitStartRef.current = null; return }
    waitStartRef.current = Date.now()
    const id = setTimeout(() => setSlowWarning(true), 10_000)
    return () => clearTimeout(id)
  }, [waiting])

  useEffect(() => {
    if (mode !== 'demo' || demoMap[corpusId]) return
    fetch(`${import.meta.env.BASE_URL}data/${corpusId}/demo-chat.json`)
      .then((r) => (r.ok ? (r.json() as Promise<DemoChat>) : null))
      .then((data) => { if (data) setDemoMap((prev) => ({ ...prev, [corpusId]: data })) })
      .catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, corpusId])

  useEffect(() => {
    if (!userScrolledUp.current) {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
    }
  }, [messages, waiting])

  function handleScroll() {
    const el = msgsRef.current
    if (!el) return
    userScrolledUp.current = el.scrollHeight - el.scrollTop - el.clientHeight > 60
  }

  const corpus = corpora.find((c) => c.id === corpusId)
  const corpusName = corpus?.name ?? corpusId
  const sugestoes = corpus?.sugestoes ?? []
  // avisa se sugestoes não carregou (corpus.json pode estar desatualizado)
  useEffect(() => {
    if (corpus && sugestoes.length === 0) {
      console.warn(`[chat] corpus "${corpusId}" sem sugestoes; rode npm run sync-data`)
    }
  }, [corpus, corpusId, sugestoes.length])

  function setMessages(updater: Message[] | ((prev: Message[]) => Message[])) {
    setMessagesMap((prev) => {
      const current = prev[corpusId] ?? []
      const next = typeof updater === 'function' ? updater(current) : updater
      return { ...prev, [corpusId]: next }
    })
  }

  async function submit(question: string, fromSuggestion = false) {
    const q = question.trim()
    if (!q || waiting) return
    // em modo demo, input livre mostra banner em vez de responder
    if (mode === 'demo' && !fromSuggestion) {
      setDemoBanner(true)
      return
    }
    setDemoBanner(false)
    userScrolledUp.current = false
    setInput('')
    // reset altura do textarea
    if (inputRef.current) inputRef.current.style.height = 'auto'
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
      // fontes ficam nos chips inline; rail removido
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : 'Erro ao conectar ao servidor.'
      setMessages((prev) => [...prev, { role: 'assistant', content: '', error: msg, retryQuestion: q }])
    } finally {
      setWaiting(false)
      setTimeout(() => inputRef.current?.focus(), 0)
    }
  }

  const isEmpty = messages.length === 0 && !waiting

  return (
    <div className="chat-wrap" aria-label={`Chat sobre ${corpusName}`}>
      {/* área de mensagens / estado vazio */}
      {isEmpty ? (
        <div className="chat-empty">
          <HeroIcon />
          <span className="chat-evals-label">{CHAT.label}</span>
          <h2 className="chat-welcome">{CHAT.welcome}</h2>
          <p className="chat-subtitle">{CHAT.subtitle}</p>
          {sugestoes.length > 0 && (
            <div className="suggestion-cards">
              {sugestoes.map((s, i) => (
                <button key={i} className="suggestion-card" onClick={() => void submit(s.text, true)}>
                  <span className="suggestion-title">{s.title}</span>
                  <span className="suggestion-text">{s.text}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      ) : (
        <div
          ref={msgsRef}
          className="chat-messages"
          aria-live="polite"
          aria-label="Mensagens"
          aria-atomic="false"
          aria-relevant="additions"
          onScroll={handleScroll}
        >
          <div className="chat-messages-col">
          {messages.map((m, i) => (
            <div key={i} className={`message message-${m.role}`}>
              {m.role === 'user' ? (
                <div className="message-bubble">{m.content}</div>
              ) : (
                <div className="message-bubble message-bubble--asst">
                  <span className="msg-label">
                    {m.model === 'demo' ? CHAT.demoLabel : CHAT.msgLabel}
                  </span>
                  {m.error ? (
                    <div className="msg-error" role="alert">
                      <span>{m.error}</span>
                      {m.retryQuestion && (
                        <button
                          className="retry-btn"
                          onClick={() => void submit(m.retryQuestion!)}
                        >
                          Tentar novamente
                        </button>
                      )}
                    </div>
                  ) : (
                    <>
                      <div className="msg-answer">
                        <MarkdownContent>{m.content}</MarkdownContent>
                      </div>
                      {m.contexts && (
                        <SourceToggle contexts={m.contexts} msgIdx={i} corpusId={corpusId} />
                      )}
                      {m.model && m.model !== 'demo' && m.latency != null && (
                        <span className="msg-meta">{m.model} · {formatLatency(m.latency)}</span>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
          ))}
          {waiting && (
            <div className="message message-assistant" aria-live="assertive">
              <div className="message-bubble message-bubble--asst">
                <span className="msg-label">{CHAT.msgLabel}</span>
                <TypingDots />
                {slowWarning && (
                  <p className="slow-warning">
                    Ainda gerando… o modelo pode estar com alta demanda.
                  </p>
                )}
              </div>
            </div>
          )}
          <div ref={bottomRef} />
          </div>
        </div>
      )}

      {/* rodapé fixo: input + footer text */}
      <div className="chat-footer">
        <div className="chat-footer-col">
        {messages.length > 0 && (
          <button className="clear-btn" onClick={() => setMessages([])}>
            Nova conversa
          </button>
        )}
        <div className="chat-input-wrap">
          <label htmlFor="chat-input" className="skip">Sua pergunta</label>
          <textarea
            id="chat-input"
            ref={inputRef}
            className="chat-textarea"
            value={input}
            placeholder={`Pergunte sobre ${corpusName}…`}
            onChange={(e) => {
              setInput(e.target.value)
              if (demoBanner) setDemoBanner(false)
              // auto-crescimento: 1 linha min, 5 linhas max
              e.target.style.height = 'auto'
              e.target.style.height = `${Math.min(e.target.scrollHeight, 144)}px`
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                void submit(input)
              }
            }}
            disabled={waiting}
            maxLength={500}
            rows={1}
            aria-label="Sua pergunta"
          />
          <button
            className="send-btn"
            onClick={() => void submit(input)}
            disabled={waiting || !input.trim()}
            aria-label="Enviar pergunta"
          >
            {waiting ? <span className="send-spinner" aria-hidden="true" /> : <SendIcon />}
          </button>
        {demoBanner && (
          <div className="demo-banner" role="status">
            {CHAT.demoBanner}
          </div>
        )}
        </div>
        </div>
      </div>
    </div>
  )
}
