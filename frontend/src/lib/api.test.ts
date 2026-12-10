import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, checkHealth, demoAnswer, isFallbackError, postChat } from './api'
import type { DemoChat } from './api'

const DEMO: DemoChat = {
  cases: [
    {
      question: 'o que kayky fez?',
      answer: 'Trabalhou em X',
      contexts: [{ text: 'ctx', score: 0.9 }],
    },
    { question: 'outra pergunta', answer: 'Outra resposta', contexts: [] },
  ],
}

beforeEach(() => {
  vi.unstubAllGlobals()
})

describe('checkHealth', () => {
  it('returns false when fetch throws (server unreachable)', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('connection refused')))
    expect(await checkHealth('http://localhost:9999')).toBe(false)
  })

  it('returns false when server returns non-ok', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false }))
    expect(await checkHealth('http://localhost:8000')).toBe(false)
  })

  it('returns true when /health returns ok', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true }))
    expect(await checkHealth('http://localhost:8000')).toBe(true)
  })
})

describe('postChat', () => {
  it('returns ChatResponse on success', async () => {
    const response = {
      answer: 'oi',
      contexts: [{ text: 'ctx', score: 0.9 }],
      answer_model: 'm',
      latency_ms: 100,
    }
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, json: () => Promise.resolve(response) }),
    )
    expect(await postChat('http://api', 'oi')).toEqual(response)
  })

  it('throws ApiError with status and retry_after on 429', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 429,
        json: () => Promise.resolve({ error: 'muitas requisições', retry_after: 30 }),
      }),
    )
    const err = await postChat('http://api', 'q').catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(429)
    expect(err.retryAfter).toBe(30)
    expect(err.message).toBe('muitas requisições')
  })

  it('throws ApiError on 503 with retry_after', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 503,
        json: () => Promise.resolve({ error: 'serviço indisponível', retry_after: 3600 }),
      }),
    )
    const err = await postChat('http://api', 'q').catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(503)
    expect(err.retryAfter).toBe(3600)
  })

  it('handles non-json error body gracefully', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 500,
        json: () => Promise.reject(new Error('not json')),
      }),
    )
    const err = await postChat('http://api', 'q').catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(500)
    expect(err.message).toBe('HTTP 500')
    expect(err.retryAfter).toBeUndefined()
  })

  it('wraps network errors as ApiError with status 0', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('failed to fetch')))
    const err = await postChat('http://api', 'q').catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(0)
  })

  it('reads message from public-limits 429 response body', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 429,
        json: () =>
          Promise.resolve({ code: 'ip_limit', message: 'Limite diário de perguntas por IP atingido.' }),
      }),
    )
    const err = await postChat('http://api', 'q').catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(429)
    expect(err.message).toBe('Limite diário de perguntas por IP atingido.')
  })
})

describe('isFallbackError', () => {
  it('returns true for network error (status 0)', () => {
    expect(isFallbackError(new ApiError(0, 'rede'))).toBe(true)
  })

  it('returns true for 5xx ApiError', () => {
    expect(isFallbackError(new ApiError(500, 'err'))).toBe(true)
    expect(isFallbackError(new ApiError(503, 'err'))).toBe(true)
  })

  it('returns false for 429 ApiError', () => {
    expect(isFallbackError(new ApiError(429, 'too many'))).toBe(false)
  })

  it('returns false for 422 ApiError', () => {
    expect(isFallbackError(new ApiError(422, 'invalid'))).toBe(false)
  })

  it('returns true for non-ApiError', () => {
    expect(isFallbackError(new TypeError('network'))).toBe(true)
  })
})

describe('demoAnswer', () => {
  it('matches by exact question (case-insensitive)', () => {
    const r = demoAnswer('O QUE KAYKY FEZ?', DEMO)
    expect(r.answer).toBe('Trabalhou em X')
    expect(r.contexts).toEqual([{ text: 'ctx', score: 0.9 }])
    expect(r.answer_model).toBe('demo')
    expect(r.latency_ms).toBe(0)
  })

  it('falls back to first case when no match', () => {
    const r = demoAnswer('pergunta sem correspondência', DEMO)
    expect(r.answer).toBe('Trabalhou em X')
  })

  it('returns default message when cases is empty', () => {
    const r = demoAnswer('q', { cases: [] })
    expect(r.answer).toBe('Sem resposta disponível no modo demo.')
    expect(r.contexts).toEqual([])
  })
})
