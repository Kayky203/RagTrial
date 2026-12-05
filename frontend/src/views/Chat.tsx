import { useEffect, useRef, useState } from 'react'
import type { ChatContext, ChatResponse, DemoChat } from '../lib/api'
import { ApiError, checkHealth, demoAnswer, postChat } from '../lib/api'

type Mode = 'loading' | 'live' | 'demo'

interface Message {
  role: 'user' | 'assistant'
  content: string
  contexts?: ChatContext[]
  model?: string
  latency?: number
  error?: string
}

const BASE = import.meta.env.VITE_API_URL ?? ''

const SUGGESTIONS = [
  'Qual a experiência profissional do Kayky?',
  'Com quais tecnologias o Kayky trabalhou?',
  'Qual a formação acadêmica do Kayky?',
  'Kayky tem experiência com machine learning?',
]

function Sources({ contexts }: { contexts: ChatContext[] }) {
  if (!contexts.length) return null
  return (
    <details className="sources">
      <summary>Fontes ({contexts.length})</summary>
      <ol className="contexts">
        {contexts.map((c, i) => (
          <li key={i}>
            <p className="prose">{c.text}</p>
            <span className="sub score">
              {c.source && (
                <>{c.source}{c.page != null ? `, p.${c.page}` : ''} · </>
              )}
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

export function Chat() {
  const [mode, setMode] = useState<Mode>('loading')
  const [demo, setDemo] = useState<DemoChat | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [waiting, setWaiting] = useState(false)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!BASE) {
      setMode('demo')
      return
    }
    const ctrl = new AbortController()
    const id = setTimeout(() => ctrl.abort(), 3000)
    checkHealth(BASE, ctrl.signal).then((ok) => {
      clearTimeout(id)
      setMode(ok ? 'live' : 'demo')
    })
    return () => {
      ctrl.abort()
      clearTimeout(id)
    }
  }, [])

  useEffect(() => {
    if (mode !== 'demo') return
    fetch(`${import.meta.env.BASE_URL}data/demo-chat.json`)
      .then((r) => (r.ok ? (r.json() as Promise<DemoChat>) : null))
      .then((data) => setDemo(data))
      .catch(() => {})
  }, [mode])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, waiting])

  async function submit(question: string) {
    const q = question.trim()
    if (!q || waiting) return
    setInput('')
    setMessages((prev) => [...prev, { role: 'user', content: q }])
    setWaiting(true)
    try {
      let res: ChatResponse
      if (mode === 'live') {
        res = await postChat(BASE, q)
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
      <section className="panel">
        <div className="state">
          <div className="spinner" aria-hidden="true" />
          Iniciando…
        </div>
      </section>
    )
  }

  return (
    <section className="panel" aria-label="Chat sobre a experiência do Kayky">
      {mode === 'demo' && (
        <div className="demo-banner" role="status">
          <strong>modo demo</strong> — sem servidor; respostas do dataset de evals.
        </div>
      )}
      <p className="chat-notice sub">
        Sem memória: cada pergunta é independente — o contexto não é compartilhado entre mensagens.
      </p>

      {messages.length === 0 && (
        <div className="chat-suggestions" aria-label="Sugestões de perguntas">
          {SUGGESTIONS.map((s) => (
            <button key={s} className="chip" onClick={() => submit(s)}>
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
            placeholder="Faça uma pergunta sobre a experiência do Kayky…"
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
