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
  remaining?: number | null
}

/** resposta de GET /limits */
export type LimitsResponse =
  | { public_mode: false }
  | { public_mode: true; limit: number; remaining: number | null }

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
  readonly code: string | undefined  // campo "code" do corpo de erro (ex.: "ip_limit")

  constructor(status: number, message: string, retryAfter?: number, code?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.retryAfter = retryAfter
    this.code = code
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
    const code = typeof bd?.code === 'string' ? bd.code : undefined
    throw new ApiError(r.status, msg, retryAfter, code)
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

/** GET /limits. retorna null em qualquer erro (rede, 404, 5xx). */
export async function getLimits(base: string): Promise<LimitsResponse | null> {
  try {
    const r = await fetch(`${base}/limits`)
    if (!r.ok) return null
    return r.json() as Promise<LimitsResponse>
  } catch {
    return null
  }
}

/**
 * determina o sub-modo inicial no Pages a partir da resposta de /limits.
 * 'live' somente se public_mode=true e remaining>0; caso contrário 'demo'.
 */
export function parseLimitsMode(resp: LimitsResponse | null): 'live' | 'demo' {
  if (!resp || !resp.public_mode) return 'demo'
  const r = resp as { public_mode: true; limit: number; remaining: number | null }
  return r.remaining != null && r.remaining > 0 ? 'live' : 'demo'
}

/**
 * determina se um erro de submitLive deve acionar troca automática para demo.
 * 'limit' = esgotou cota (429 ip_limit/global_limit);
 * 'failure' = indisponível (rede/5xx);
 * null = outro erro (mostrar ao usuário, permanecer em live).
 */
export function liveAutoSwitch(e: unknown): 'limit' | 'failure' | null {
  if (e instanceof ApiError) {
    if (e.status === 429 && (e.code === 'ip_limit' || e.code === 'global_limit')) return 'limit'
    if (e.status === 0 || e.status === 404 || e.status >= 500) return 'failure'
    return null
  }
  return 'failure'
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
