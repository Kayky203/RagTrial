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

/** caso guiado da demo estática (formato novo: array plano) */
export interface DemoGuideCase {
  id: string
  category: string
  question: string
  answer: string
  sources: ChatContext[]
}

export interface Sugestao {
  title: string
  text: string
}

export interface CorpusMeta {
  id: string
  name: string
  description: string
  suggested_questions: string[]
  sugestoes?: Sugestao[]
  nome_curto?: string
}

export interface DocEntry {
  file: string
  title: string
  type: 'pdf' | 'md'
  pages?: number
  description?: string
}

export interface DocManifest {
  corpus_id: string
  fictional: boolean
  docs: DocEntry[]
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

/** GET /corpora. throws ApiError on non-2xx. */
export async function getCorpora(base: string): Promise<CorpusMeta[]> {
  const r = await fetch(`${base}/corpora`)
  if (!r.ok) throw new ApiError(r.status, `HTTP ${r.status}`)
  return r.json() as Promise<CorpusMeta[]>
}

/** POST /chat. throws ApiError on non-2xx or network error. */
export async function postChat(
  base: string,
  question: string,
  corpusId?: string,
): Promise<ChatResponse> {
  const body: Record<string, unknown> = { question }
  if (corpusId) body.corpus_id = corpusId
  let r: Response
  try {
    r = await fetch(`${base}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'Erro de rede ao conectar ao servidor.')
  }
  if (!r.ok) {
    const bd = (await r.json().catch(() => null)) as Record<string, unknown> | null
    // bd.mensagem = novo formato alta_demanda; bd.error = formato legado; bd.message = public limits
    const msg =
      typeof bd?.mensagem === 'string'
        ? bd.mensagem
        : typeof bd?.message === 'string'
          ? bd.message
          : typeof bd?.error === 'string'
            ? bd.error
            : `HTTP ${r.status}`
    const retryAfter = typeof bd?.retry_after === 'number' ? bd.retry_after : undefined
    throw new ApiError(r.status, msg, retryAfter)
  }
  return r.json() as Promise<ChatResponse>
}

/**
 * returns true for errors that should trigger a live→demo fallback:
 * network errors (status 0) and 5xx server errors.
 * 429 and 4xx are NOT fallback — they should be shown to the user.
 */
export function isFallbackError(e: unknown): boolean {
  if (e instanceof ApiError) return e.status === 0 || e.status >= 500
  return true
}

// --- judge-chat api ---

export interface JudgeChatVerdict {
  faithfulness: boolean
  relevance: boolean
  reason: string
}

/** POST /judge-chat — stateless reference-free judge. */
export async function judgeChat(
  base: string,
  question: string,
  answer: string,
  contexts: string[],
): Promise<JudgeChatVerdict> {
  const r = await fetch(`${base}/judge-chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, answer, contexts }),
  })
  if (!r.ok) {
    const bd = (await r.json().catch(() => null)) as Record<string, unknown> | null
    throw new ApiError(r.status, typeof bd?.erro === 'string' ? bd.erro : `HTTP ${r.status}`)
  }
  return r.json() as Promise<JudgeChatVerdict>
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
