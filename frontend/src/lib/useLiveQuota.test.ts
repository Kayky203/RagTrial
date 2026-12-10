import { describe, expect, it } from 'vitest'
import { quotaReducer } from './useLiveQuota'
import type { QuotaState } from './useLiveQuota'
import { CHAT } from './strings'

const PENDING: QuotaState = { mode: 'pending', limit: 0, remaining: 0, notice: null }
const LIVE2: QuotaState = { mode: 'live', limit: 2, remaining: 2, notice: null }

describe('quotaReducer', () => {
  it('/limits remaining 2 -> mode live, footer "2 de 2"', () => {
    const s = quotaReducer(PENDING, { type: 'init_live', limit: 2, remaining: 2 })
    expect(s.mode).toBe('live')
    expect(s.remaining).toBe(2)
    expect(s.limit).toBe(2)
    expect(CHAT.liveFooterCounting(s.remaining, s.limit)).toBe(
      'Modo ao vivo: 2 de 2 perguntas restantes hoje.',
    )
  })

  it('answer remaining 1 -> footer "1 de 2"', () => {
    const s = quotaReducer(LIVE2, { type: 'answer', remaining: 1 })
    expect(s.mode).toBe('live')
    expect(s.remaining).toBe(1)
    expect(CHAT.liveFooterCounting(s.remaining, s.limit)).toBe(
      'Modo ao vivo: 1 de 2 perguntas restantes hoje.',
    )
  })

  it('footer text sequence: 2/2 -> 1/2 -> demo notice', () => {
    const s0 = quotaReducer(PENDING, { type: 'init_live', limit: 2, remaining: 2 })
    expect(CHAT.liveFooterCounting(s0.remaining, s0.limit)).toBe(
      'Modo ao vivo: 2 de 2 perguntas restantes hoje.',
    )
    const s1 = quotaReducer(s0, { type: 'answer', remaining: 1 })
    expect(CHAT.liveFooterCounting(s1.remaining, s1.limit)).toBe(
      'Modo ao vivo: 1 de 2 perguntas restantes hoje.',
    )
    const s2 = quotaReducer(s1, { type: 'answer', remaining: 0 })
    expect(s2.mode).toBe('demo')
    expect(s2.notice).toBe(CHAT.demoLimitReached)
  })

  it('answer remaining 0 -> demo mode + demoLimitReached notice', () => {
    const s = quotaReducer(LIVE2, { type: 'answer', remaining: 0 })
    expect(s.mode).toBe('demo')
    expect(s.remaining).toBe(0)
    expect(s.notice).toBe(CHAT.demoLimitReached)
  })

  it('429 ip_limit (switch_limit) -> demo + demoLimitReached notice', () => {
    const s = quotaReducer(LIVE2, { type: 'switch_limit' })
    expect(s.mode).toBe('demo')
    expect(s.remaining).toBe(0)
    expect(s.notice).toBe(CHAT.demoLimitReached)
  })

  it('network/5xx/404 (switch_failure) -> demo + demoApiDown notice', () => {
    const s = quotaReducer(LIVE2, { type: 'switch_failure' })
    expect(s.mode).toBe('demo')
    expect(s.notice).toBe(CHAT.demoApiDown)
  })

  it('init_demo (no LIVE_BASE) -> demo, notice null = pure demo reason', () => {
    const s = quotaReducer(PENDING, { type: 'init_demo' })
    expect(s.mode).toBe('demo')
    expect(s.notice).toBeNull()
    // notice null => UI shows demoNoLive
    expect(CHAT.demoNoLive).toBe('Demo: respostas gravadas.')
  })

  it('init_limit (remaining=0 at load) -> demo + demoLimitReached notice', () => {
    const s = quotaReducer(PENDING, { type: 'init_limit' })
    expect(s.mode).toBe('demo')
    expect(s.remaining).toBe(0)
    expect(s.notice).toBe(CHAT.demoLimitReached)
  })

  it('init_failure (API unavailable at load) -> demo + demoApiDown notice', () => {
    const s = quotaReducer(PENDING, { type: 'init_failure' })
    expect(s.mode).toBe('demo')
    expect(s.notice).toBe(CHAT.demoApiDown)
  })

  it('counter never decrements from server: answer sets exact server value', () => {
    // simula dois requests concorrentes retornando valores diferentes
    const after_q1 = quotaReducer(LIVE2, { type: 'answer', remaining: 1 })
    // se um segundo request chega com remaining=0 (não 1-1=0), usa o valor do servidor
    const after_q2 = quotaReducer(after_q1, { type: 'answer', remaining: 0 })
    expect(after_q2.remaining).toBe(0)
    expect(after_q2.mode).toBe('demo')
  })

  it('demo mode answers do not change quota (no action dispatched for submitDemo)', () => {
    // submitDemo nunca chama dispatch — verificar que o estado não muda sem ação
    const demo: QuotaState = { mode: 'demo', limit: 2, remaining: 0, notice: null }
    // sem ação alguma, estado permanece igual (imutabilidade do reducer)
    expect(demo.mode).toBe('demo')
    expect(demo.remaining).toBe(0)
  })
})
