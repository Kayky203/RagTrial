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

/** POST /chat. throws ApiError on non-2xx. */
export async function postChat(
  base: string,
  question: string,
  corpusId?: string,
): Promise<ChatResponse> {
  const body: Record<string, unknown> = { question }
  if (corpusId) body.corpus_id = corpusId
  const r = await fetch(`${base}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) {
    const bd = (await r.json().catch(() => null)) as Record<string, unknown> | null
    // bd.mensagem = novo formato alta_demanda; bd.error = formato legado
    const msg =
      typeof bd?.mensagem === 'string'
        ? bd.mensagem
        : typeof bd?.error === 'string'
          ? bd.error
          : `HTTP ${r.status}`
    const retryAfter = typeof bd?.retry_after === 'number' ? bd.retry_after : undefined
    throw new ApiError(r.status, msg, retryAfter)
  }
  return r.json() as Promise<ChatResponse>
}

// --- chat-log api ---

export interface LogContextItem {
  text: string
  score: number
  source?: string
  page?: number | null
}

export interface ChatVerdict {
  faithfulness: boolean
  relevance: boolean
  correctness: boolean | null
  reason: string
}

export interface ChatLogEntry {
  id: string
  ts: string
  corpus: string
  question: string
  answer: string
  contexts: LogContextItem[]
  model_used: string
  config: Record<string, unknown>
  judge?: ChatVerdict | null
}

export interface SaveCaseResult {
  case_id: string
  corpus: string
}

/** GET /chat-log?corpus=&limit=. returns null when chat log is disabled (404). */
export async function getChatLog(
  base: string,
  corpus: string,
  limit = 5,
): Promise<ChatLogEntry[] | null> {
  const r = await fetch(`${base}/chat-log?corpus=${encodeURIComponent(corpus)}&limit=${limit}`)
  if (r.status === 404) return null
  if (!r.ok) throw new ApiError(r.status, `HTTP ${r.status}`)
  return r.json() as Promise<ChatLogEntry[]>
}

/** POST /chat-log/{id}/judge */
export async function judgeEntry(
  base: string,
  id: string,
  corpus: string,
  expected?: string,
): Promise<ChatLogEntry> {
  const r = await fetch(
    `${base}/chat-log/${encodeURIComponent(id)}/judge?corpus=${encodeURIComponent(corpus)}`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ expected: expected || null }),
    },
  )
  if (!r.ok) {
    const bd = (await r.json().catch(() => null)) as Record<string, unknown> | null
    throw new ApiError(r.status, typeof bd?.erro === 'string' ? bd.erro : `HTTP ${r.status}`)
  }
  return r.json() as Promise<ChatLogEntry>
}

/** POST /chat-log/{id}/save-case */
export async function saveCase(
  base: string,
  id: string,
  corpus: string,
  expected: string,
  category: string,
): Promise<SaveCaseResult> {
  const r = await fetch(
    `${base}/chat-log/${encodeURIComponent(id)}/save-case?corpus=${encodeURIComponent(corpus)}`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ expected, category }),
    },
  )
  if (!r.ok) {
    const bd = (await r.json().catch(() => null)) as Record<string, unknown> | null
    throw new ApiError(r.status, typeof bd?.erro === 'string' ? bd.erro : `HTTP ${r.status}`)
  }
  return r.json() as Promise<SaveCaseResult>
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
