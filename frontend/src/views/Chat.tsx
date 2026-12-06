import { useEffect, useMemo, useRef, useState } from 'react'
import type { ChatContext, ChatResponse, CorpusMeta, DemoChat } from '../lib/api'
import { ApiError, demoAnswer, postChat } from '../lib/api'
import type { Mode } from '../App'

interface Message {
  role: 'user' | 'assistant'
  content: string
  contexts?: ChatContext[]
  model?: string
  latency?: number
  error?: string
}

const BASE = import.meta.env.VITE_API_URL ?? ''

function Sources({ contexts }: { contexts: ChatContext[] }) {
  if (!contexts.length) return null
  return (
    <details className="sources">
      <summary>Fontes ({contexts.length})</summary>
      <ol className="contexts">
        {contexts.map((c, i) => (
          <li key={i}>
            <p className="prose">{c.text}</p>
            <span className="score sub">
              {c.source && (
                <span className="source-chip">
                  {c.source}{c.page != null ? `, p.${c.page}` : ''}
                </span>
              )}{' '}
              score: {c.score.toFixed(2)}
            </span>
          </li>
        ))}
      </ol>
    </details>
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

interface ChatProps {
  corpusId: string
  corpora: CorpusMeta[]
  mode: Mode
}

export function Chat({ corpusId, corpora, mode }: ChatProps) {
  // per-corpus message history: keyed by corpusId
  const [messagesMap, setMessagesMap] = useState<Record<string, Message[]>>({})
  const messages = useMemo(() => messagesMap[corpusId] ?? [], [messagesMap, corpusId])

  // per-corpus demo data: keyed by corpusId
  const [demoMap, setDemoMap] = useState<Record<string, DemoChat>>({})
  const demo = demoMap[corpusId] ?? null

  const [input, setInput] = useState('')
  const [waiting, setWaiting] = useState(false)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  // reset input and scroll when corpus switches
  useEffect(() => {
    setInput('')
  }, [corpusId])

  // load per-corpus demo-chat.json when in demo mode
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
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, waiting])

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
      {mode === 'demo' && (
        <div className="demo-banner" role="status">
          <strong>modo demo</strong> — sem servidor; respostas do dataset de evals.
        </div>
      )}
      <p className="chat-notice sub">
        Sem memória: cada pergunta é independente — o contexto não é compartilhado entre mensagens.
      </p>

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
        className="chat-messages"
        aria-live="polite"
        aria-label="Mensagens"
        aria-atomic="false"
        aria-relevant="additions"
      >
        {messages.map((m, i) => (
          <div key={i} className={`message message-${m.role}`}>
            {m.role === 'user' ? (
              <div className="message-bubble">{m.content}</div>
            ) : (
              <div className="message-bubble">
                {m.error ? (
                  <span className="error-inline" role="alert">
                    {m.error}
                  </span>
                ) : (
                  <>
                    <p className="prose">{m.content}</p>
                    {m.contexts && <Sources contexts={m.contexts} />}
                    {m.model && m.model !== 'demo' && (
                      <span className="sub msg-meta">
                        {m.model} · {m.latency}ms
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
            placeholder={`Faça uma pergunta sobre ${corpusName}…`}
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
            className="btn send-btn"
            onClick={() => void submit(input)}
            disabled={waiting || !input.trim()}
            aria-label="Enviar pergunta"
          >
            {waiting ? '…' : 'Enviar'}
          </button>
        </div>
        {messages.length > 0 && (
          <button className="btn clear-btn" onClick={() => setMessages([])}>
            Limpar conversa
          </button>
        )}
      </div>
    </section>
  )
}
