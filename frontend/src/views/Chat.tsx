import { useEffect, useMemo, useRef, useState } from 'react'
import type { ChatContext, CorpusMeta, DemoGuideCase } from '../lib/api'
import { ApiError, isFallbackError, postChat } from '../lib/api'
import type { Mode } from '../App'
import { MarkdownContent } from '../components/MarkdownContent'
import { href } from '../lib/route'
import { useSession } from '../lib/session'
import { CHAT } from '../lib/strings'

interface Message {
  role: 'user' | 'assistant'
  content: string
  contexts?: ChatContext[]
  model?: string
  latency?: number
  error?: string
  retryQuestion?: string
  fallbackNotice?: string
}

const BASE = import.meta.env.VITE_API_URL ?? ''
const LIVE_BASE: string | null = import.meta.env.VITE_LIVE_API_URL ?? null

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
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    return <span className="typing-static" aria-label="carregando resposta">{CHAT.typingStatic}</span>
  }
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
  const { addTurn } = useSession()
  const [messagesMap, setMessagesMap] = useState<Record<string, Message[]>>({})
  const messages = useMemo(() => messagesMap[corpusId] ?? [], [messagesMap, corpusId])

  const [demoQueueMap, setDemoQueueMap] = useState<Record<string, DemoGuideCase[]>>({})
  const demoQueue = demoQueueMap[corpusId] ?? []

  const [input, setInput] = useState('')
  const [waiting, setWaiting] = useState(false)
  const [slowWarning, setSlowWarning] = useState(false)
  const [useLive, setUseLive] = useState(false)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const bottomRef = useRef<HTMLDivElement>(null)
  const msgsRef = useRef<HTMLDivElement>(null)
  const userScrolledUp = useRef(false)
  const waitStartRef = useRef<number | null>(null)
  const mountedRef = useRef(true)
  const demoTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const liveMinTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const requestIdRef = useRef(0)

  const prefersReduced = useMemo(
    () => window.matchMedia('(prefers-reduced-motion: reduce)').matches,
    [],
  )

  const isDemo = mode === 'demo'
  // quantas respostas já foram exibidas (= perguntas respondidas)
  const demoIdx = useMemo(
    () => messages.filter((m) => m.role === 'assistant').length,
    [messages],
  )
  const demoRemaining = demoQueue.slice(demoIdx)
  const isExhausted = demoQueue.length > 0 && demoIdx >= demoQueue.length

  useEffect(() => {
    setInput('')
    setSlowWarning(false)
    setWaiting(false)
    requestIdRef.current++
    if (demoTimerRef.current) { clearTimeout(demoTimerRef.current); demoTimerRef.current = null }
    if (liveMinTimerRef.current) { clearTimeout(liveMinTimerRef.current); liveMinTimerRef.current = null }
  }, [corpusId])

  // cleanup all timers on unmount
  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      if (demoTimerRef.current) clearTimeout(demoTimerRef.current)
      if (liveMinTimerRef.current) clearTimeout(liveMinTimerRef.current)
    }
  }, [])

  // mostra aviso após 10s aguardando (live mode)
  useEffect(() => {
    if (!waiting) { setSlowWarning(false); waitStartRef.current = null; return }
    waitStartRef.current = Date.now()
    const id = setTimeout(() => setSlowWarning(true), 10_000)
    return () => clearTimeout(id)
  }, [waiting])

  // carrega demo-chat.json (array plano DemoGuideCase[])
  useEffect(() => {
    if (mode !== 'demo' || corpusId in demoQueueMap) return
    fetch(`${import.meta.env.BASE_URL}data/${corpusId}/demo-chat.json`)
      .then((r) => (r.ok ? (r.json() as Promise<DemoGuideCase[]>) : null))
      .then((data) => {
        if (data) setDemoQueueMap((prev) => ({ ...prev, [corpusId]: data }))
      })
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
  useEffect(() => {
    if (corpus && sugestoes.length === 0 && !isDemo) {
      console.warn(`[chat] corpus "${corpusId}" sem sugestoes; rode npm run sync-data`)
    }
  }, [corpus, corpusId, sugestoes.length, isDemo])

  function setMessages(updater: Message[] | ((prev: Message[]) => Message[])) {
    setMessagesMap((prev) => {
      const current = prev[corpusId] ?? []
      const next = typeof updater === 'function' ? updater(current) : updater
      return { ...prev, [corpusId]: next }
    })
  }

  // submete ao backend (live mode)
  async function submit(question: string) {
    const q = question.trim()
    if (!q || waiting) return
    userScrolledUp.current = false
    setInput('')
    if (inputRef.current) inputRef.current.style.height = 'auto'
    setMessages((prev) => [...prev, { role: 'user', content: q }])
    setWaiting(true)
    const callStart = Date.now()
    const reqId = ++requestIdRef.current

    let apiRes: Awaited<ReturnType<typeof postChat>> | undefined
    let apiErr: string | undefined
    try {
      apiRes = await postChat(BASE, q, corpusId)
    } catch (e) {
      apiErr = e instanceof ApiError ? e.message : 'Erro ao conectar ao servidor.'
    }

    // keep typing indicator visible for at least 500 ms (150 ms with reduced motion)
    const minMs = prefersReduced ? 150 : 500
    const elapsed = Date.now() - callStart
    if (elapsed < minMs) {
      await new Promise<void>((resolve) => {
        liveMinTimerRef.current = setTimeout(() => { liveMinTimerRef.current = null; resolve() }, minMs - elapsed)
      })
    }

    if (!mountedRef.current || requestIdRef.current !== reqId) return

    if (apiRes) {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: apiRes!.answer, contexts: apiRes!.contexts, model: apiRes!.answer_model, latency: apiRes!.latency_ms },
      ])
      addTurn({
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        ts: new Date().toISOString(),
        corpus: corpusId,
        question: q,
        answer: apiRes!.answer,
        contexts: apiRes!.contexts,
        model_used: apiRes!.answer_model,
      })
    } else {
      setMessages((prev) => [...prev, { role: 'assistant', content: '', error: apiErr!, retryQuestion: q }])
    }
    setWaiting(false)
    setTimeout(() => inputRef.current?.focus(), 0)
  }

  // submete ao VITE_LIVE_API_URL em demo mode; fallback automático em erro de rede/5xx
  async function submitLive(question: string) {
    if (!LIVE_BASE || !question.trim() || waiting) return
    const q = question.trim()
    userScrolledUp.current = false
    setInput('')
    if (inputRef.current) inputRef.current.style.height = 'auto'
    setMessages((prev) => [...prev, { role: 'user', content: q }])
    setWaiting(true)
    const callStart = Date.now()
    const reqId = ++requestIdRef.current
    try {
      const apiRes = await postChat(LIVE_BASE, q, corpusId)
      const minMs = prefersReduced ? 150 : 500
      const elapsed = Date.now() - callStart
      if (elapsed < minMs) {
        await new Promise<void>((resolve) => {
          liveMinTimerRef.current = setTimeout(() => {
            liveMinTimerRef.current = null
            resolve()
          }, minMs - elapsed)
        })
      }
      if (!mountedRef.current || requestIdRef.current !== reqId) return
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: apiRes.answer,
          contexts: apiRes.contexts,
          model: apiRes.answer_model,
          latency: apiRes.latency_ms,
        },
      ])
      addTurn({
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        ts: new Date().toISOString(),
        corpus: corpusId,
        question: q,
        answer: apiRes.answer,
        contexts: apiRes.contexts,
        model_used: apiRes.answer_model,
      })
    } catch (e) {
      if (!mountedRef.current || requestIdRef.current !== reqId) return
      if (!isFallbackError(e)) {
        // 429 or 4xx: show the error message directly
        const msg = e instanceof ApiError ? e.message : 'Erro ao conectar ao servidor.'
        setMessages((prev) => [...prev, { role: 'assistant', content: '', error: msg }])
      } else {
        // network / 5xx: fall back to demo answer with notice
        const matched =
          demoQueue.find((c) => c.question.toLowerCase() === q.toLowerCase()) ??
          demoQueue.find(
            (c) => c.question.toLowerCase().includes(q.toLowerCase()) ||
                   q.toLowerCase().includes(c.question.toLowerCase()),
          ) ??
          null
        setMessages((prev) => [
          ...prev,
          {
            role: 'assistant',
            content: matched?.answer ?? CHAT.liveFallbackDefault,
            contexts: matched?.sources ?? [],
            model: 'demo',
            fallbackNotice: CHAT.liveFallbackNotice,
          },
        ])
      }
    }
    setWaiting(false)
    setTimeout(() => inputRef.current?.focus(), 0)
  }

  // responde com resposta gravada (demo mode), com atraso para animar os pontos
  function submitDemo(c: DemoGuideCase) {
    if (waiting) return
    userScrolledUp.current = false
    const reqId = ++requestIdRef.current
    setMessages((prev) => [...prev, { role: 'user', content: c.question }])
    setWaiting(true)
    const delay = prefersReduced
      ? 150
      : Math.min(Math.max(500 + 8 * c.answer.length, 600), 1400)
    demoTimerRef.current = setTimeout(() => {
      demoTimerRef.current = null
      if (!mountedRef.current || requestIdRef.current !== reqId) return
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: c.answer, contexts: c.sources, model: 'demo', latency: 0 },
      ])
      setWaiting(false)
    }, delay)
  }

  const isEmpty = messages.length === 0 && !waiting

  // deck de opções da demo — renderizado dentro da thread de mensagens
  function DemoOptionDeck() {
    if (!isDemo || isExhausted || waiting || demoRemaining.length === 0) return null
    return (
      <div className="demo-deck" role="group" aria-label="Escolha a próxima pergunta">
        <span className="demo-deck-label">{CHAT.demoNextLabel}</span>
        {demoRemaining.map((c) => (
          <button
            key={c.id}
            className="demo-option-chip"
            aria-label={`Perguntar: ${c.question}`}
            onClick={() => submitDemo(c)}
          >
            {c.question}
          </button>
        ))}
      </div>
    )
  }

  return (
    <div className="chat-wrap" aria-label={`Chat sobre ${corpusName}`}>
      {/* área de mensagens: estado vazio (live) ou thread completa */}
      {isEmpty && !isDemo ? (
        <div className="chat-empty">
          <HeroIcon />
          <span className="chat-evals-label">{CHAT.label}</span>
          <h2 className="chat-welcome">{CHAT.welcome}</h2>
          <p className="chat-subtitle">{CHAT.subtitle}</p>
          {sugestoes.length > 0 && (
            <div className="suggestion-cards">
              {sugestoes.map((s, i) => (
                <button key={i} className="suggestion-card" onClick={() => void submit(s.text)}>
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
            {/* saudação inline no modo demo (antes da primeira mensagem) */}
            {isDemo && isEmpty && (
              <div className="demo-greeting">
                <HeroIcon />
                <span className="chat-evals-label">{CHAT.label}</span>
                <h2 className="chat-welcome">{CHAT.welcome}</h2>
                <p className="chat-subtitle">{CHAT.subtitle}</p>
              </div>
            )}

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
                        {m.fallbackNotice && (
                          <span className="live-fallback-notice">{m.fallbackNotice}</span>
                        )}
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
                    <p className="slow-warning">{CHAT.slowWarning}</p>
                  )}
                </div>
              </div>
            )}

            {/* deck de opções dentro da thread */}
            <DemoOptionDeck />

            {/* mensagem de fim da demo */}
            {isDemo && isExhausted && (
              <div className="message message-assistant">
                <div className="message-bubble message-bubble--asst">
                  <span className="msg-label">{CHAT.demoLabel}</span>
                  <span>
                    {CHAT.demoEnd}{' '}
                    <a href={href('casos', { corpus: corpusId })} className="demo-end-link">
                      {CHAT.demoEndLink}
                    </a>
                  </span>
                </div>
              </div>
            )}

            <div ref={bottomRef} />
          </div>
        </div>
      )}

      {/* rodapé fixo */}
      <div className="chat-footer">
        <div className="chat-footer-col">
          {isDemo ? (
            <>
              {messages.length > 0 && (
                <button className="clear-btn" onClick={() => {
                  requestIdRef.current++
                  if (demoTimerRef.current) { clearTimeout(demoTimerRef.current); demoTimerRef.current = null }
                  setWaiting(false)
                  setMessages([])
                }}>
                  Nova conversa
                </button>
              )}
              <div className="demo-footer-row">
                <p className="demo-footer-note">{CHAT.demoNote}</p>
                {LIVE_BASE && (
                  <button
                    className="live-toggle-btn"
                    onClick={() => setUseLive((v) => !v)}
                    aria-pressed={useLive}
                  >
                    {useLive ? CHAT.liveToggleOn : CHAT.liveToggleOff}
                  </button>
                )}
              </div>
              {useLive && LIVE_BASE ? (
                <div className="chat-input-wrap">
                  <label htmlFor="chat-input-live" className="skip">Sua pergunta ao vivo</label>
                  <textarea
                    id="chat-input-live"
                    ref={inputRef}
                    className="chat-textarea"
                    placeholder="Envie uma pergunta ao vivo…"
                    value={input}
                    rows={1}
                    disabled={waiting}
                    onChange={(e) => {
                      setInput(e.target.value)
                      e.target.style.height = 'auto'
                      e.target.style.height = `${e.target.scrollHeight}px`
                    }}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void submitLive(input) }
                    }}
                  />
                  <button
                    className="send-btn"
                    onClick={() => void submitLive(input)}
                    disabled={waiting || !input.trim()}
                    aria-label="Enviar"
                  >
                    <SendIcon />
                  </button>
                </div>
              ) : (
                <div className="chat-input-wrap chat-input-wrap--disabled">
                  <label htmlFor="chat-input-demo" className="skip">Escolha uma pergunta</label>
                  <textarea
                    id="chat-input-demo"
                    className="chat-textarea"
                    placeholder="Escolha uma pergunta acima (demo)"
                    disabled
                    rows={1}
                    aria-label="Campo de texto desabilitado — escolha uma das opções acima"
                  />
                </div>
              )}
            </>
          ) : (
            <>
              {messages.length > 0 && (
                <button className="clear-btn" onClick={() => {
                  requestIdRef.current++
                  if (liveMinTimerRef.current) { clearTimeout(liveMinTimerRef.current); liveMinTimerRef.current = null }
                  setWaiting(false)
                  setMessages([])
                }}>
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
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
