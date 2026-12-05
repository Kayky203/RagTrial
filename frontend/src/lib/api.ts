// chat api client + demo-mode helpers. pure functions for testability.

export interface ChatContext {
  text: string
  score: number
  source?: string
  page?: number | null
}

export interface ChatResponse {
  answer: string
  contexts: ChatContext[]
  answer_model: string
  latency_ms: number
}

export interface DemoCase {
  question: string
  answer: string
  contexts: ChatContext[]
}

export interface DemoChat {
  cases: DemoCase[]
}

export class ApiError extends Error {
  readonly status: number
  readonly retryAfter: number | undefined

  constructor(status: number, message: string, retryAfter?: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.retryAfter = retryAfter
  }
}

/** returns true if the backend /health endpoint responds ok within the given timeout. */
export async function checkHealth(base: string, signal?: AbortSignal): Promise<boolean> {
  try {
    const r = await fetch(`${base}/health`, { signal })
    return r.ok
  } catch {
    return false
  }
}

/** POST /chat. throws ApiError on non-2xx. */
export async function postChat(base: string, question: string): Promise<ChatResponse> {
  const r = await fetch(`${base}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  })
  if (!r.ok) {
    const body = (await r.json().catch(() => null)) as Record<string, unknown> | null
    const msg = typeof body?.error === 'string' ? body.error : `HTTP ${r.status}`
    const retryAfter = typeof body?.retry_after === 'number' ? body.retry_after : undefined
    throw new ApiError(r.status, msg, retryAfter)
  }
  return r.json() as Promise<ChatResponse>
}

/** pick the best matching demo case; falls back to first case or empty answer. */
export function demoAnswer(question: string, demo: DemoChat): ChatResponse {
  const q = question.toLowerCase().trim()
  const c =
    demo.cases.find((d) => d.question.toLowerCase() === q) ??
    demo.cases.find(
      (d) => d.question.toLowerCase().includes(q) || q.includes(d.question.toLowerCase()),
    ) ??
    demo.cases[0]
  return {
    answer: c?.answer ?? 'Sem resposta disponível no modo demo.',
    contexts: c?.contexts ?? [],
    answer_model: 'demo',
    latency_ms: 0,
  }
}
