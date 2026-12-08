import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import type { Case, Category, Judge, Run, RunConfig } from '../types'
import { formatDelta, pct } from './format'
import {
  caseFailed,
  categoryData,
  compareRuns,
  configDiff,
  criterionDeltas,
  groupFlips,
  summarize,
  trendData,
  verdict,
} from './metrics'

// python-generated fixture: the ts summary must match the backend's byte for byte
const sample: Run = JSON.parse(
  readFileSync(new URL('../../../evals/results/sample.json', import.meta.url), 'utf8'),
)

const CONFIG: RunConfig = {
  answer_model: 'a',
  judge_model: 'j',
  prompt_version: 'answer_v1',
  judge_prompt_version: 'judge_v1',
  chunk_strategy: 'section',
  chunk_size: 500,
  top_k: 4,
  corpus_id: 'kayky',
  corpus_hash: '',
  pdf_extract_mode: 'layout',
  dataset_version: '',
}

const J = (c = true, f: boolean | null = true, r: boolean | null = true, refusal: boolean | null = null): Judge => ({
  correctness: c,
  faithfulness: f,
  relevance: r,
  refusal_ok: refusal,
  reason: 'x',
})

function mk(id: string, judge: Judge | null, category: Category = 'fact', error: string | null = null, latency: number | null = 100): Case {
  return {
    id,
    category,
    question: 'q',
    expected: 'e',
    answer: '',
    contexts: [],
    must_include_missing: [],
    must_not_include_found: [],
    judge,
    latency_ms: latency,
    cached: false,
    error,
  }
}

function run(id: string, cases: Case[], config = CONFIG, timestamp = '2026-11-30T00:00:00Z'): Run {
  return { id, timestamp, config, cases, summary: summarize(cases) }
}

describe('summarize (mirror of app/schemas.py)', () => {
  it('matches the python summary of sample.json', () => {
    expect(summarize(sample.cases)).toEqual(sample.summary)
  })

  it('excludes errored cases from rates and counts them separately', () => {
    const s = summarize([
      mk('a', J()),
      mk('b', J(false, false)),
      mk('c', J(false, null, null)), // deterministic fail: only correctness evaluated
      mk('d', null, 'fact', 'boom', null),
      mk('e', J(true, true, true, true), 'no_answer', null, 200),
      mk('f', J(false, true, true, false), 'no_answer', null, 600),
      mk('g', null, 'no_answer', 'quota', null),
    ])
    expect([s.n_cases, s.n_errors, s.n_judged]).toEqual([7, 2, 5])
    expect(s.pass_rate).toEqual({ correctness: 0.4, faithfulness: 0.75, relevance: 1, refusal_ok: 0.5 })
    expect(s.avg_latency_ms).toBe(220) // (100+100+100+200+600)/5
    expect(s.by_category.fact?.pass_rate.refusal_ok).toBeNull()
    expect(s.by_category.synthesis).toBeUndefined()
  })

  it('handles empty input', () => {
    const s = summarize([])
    expect(s.n_cases).toBe(0)
    expect(s.avg_latency_ms).toBeNull()
    expect(s.pass_rate.correctness).toBeNull()
  })
})

describe('compare (mirror of evals/compare.py)', () => {
  const a = run('run-001', [
    mk('c1', J(false)),
    mk('c2', J()),
    mk('c3', J()),
    mk('c4', J(false, null, null)),
    mk('c5', null, 'fact', 'boom'),
    mk('n1', J(true, true, true, false), 'no_answer'),
    mk('gone', J()),
  ])
  const b = run(
    'run-002',
    [
      mk('c1', J()),
      mk('c2', J(false, false)),
      mk('c3', J()),
      mk('c4', J()),
      mk('c5', J()),
      mk('n1', J(true, true, true, true), 'no_answer'),
      mk('new', J()),
    ],
    { ...CONFIG, top_k: 8 },
  )

  it('finds flips in both directions, skipping null and errored', () => {
    const cmp = compareRuns(a, b)
    const key = (f: { caseId: string; criterion: string }) => `${f.caseId}:${f.criterion}`
    expect(cmp.fixed.map(key).sort()).toEqual(['c1:correctness', 'c4:correctness', 'n1:refusal_ok'])
    expect(cmp.broken.map(key).sort()).toEqual(['c2:correctness', 'c2:faithfulness'])
    expect(cmp.errored).toEqual(['c5'])
    expect(cmp.onlyA).toEqual(['gone'])
    expect(cmp.onlyB).toEqual(['new'])
    expect(groupFlips(cmp.broken)).toEqual([{ caseId: 'c2', criteria: ['correctness', 'faithfulness'] }])
  })

  it('computes per-criterion deltas in percentage points', () => {
    const rows = criterionDeltas(a.summary, b.summary)
    const all = rows.find((r) => r.scope === 'all' && r.criterion === 'correctness')!
    expect([all.a, all.b, all.delta]).toEqual([0.6667, 0.8571, 19])
    const fact = rows.filter((r) => r.scope === 'fact').map((r) => r.criterion)
    expect(fact).toEqual(['correctness', 'faithfulness', 'relevance']) // refusal_ok null on both: skipped
    expect(rows.find((r) => r.scope === 'no_answer' && r.criterion === 'refusal_ok')?.delta).toBe(100)
  })

  it('delta is null when one side is missing', () => {
    const onlyFacts = run('x', [mk('c', J())])
    const withNa = run('y', [mk('c', J()), mk('n', J(true, true, true, true), 'no_answer')])
    const row = criterionDeltas(onlyFacts.summary, withNa.summary).find(
      (r) => r.scope === 'all' && r.criterion === 'refusal_ok',
    )!
    expect([row.a, row.b, row.delta]).toEqual([null, 1, null])
  })

  it('diffs config', () => {
    expect(configDiff(a.config, b.config)).toEqual([{ key: 'top_k', a: 4, b: 8 }])
    expect(configDiff(a.config, a.config)).toEqual([])
  })
})

describe('verdicts and chart data', () => {
  it('maps verdicts', () => {
    expect(verdict(mk('a', J(true, null)), 'faithfulness')).toBe('na')
    expect(verdict(mk('a', J(false)), 'correctness')).toBe('fail')
    expect(verdict(mk('a', null, 'fact', 'boom'), 'correctness')).toBe('error')
    expect(caseFailed(mk('a', J()))).toBe(false)
    expect(caseFailed(mk('a', J(true, false)))).toBe(true)
    expect(caseFailed(mk('a', null, 'fact', 'boom'))).toBe(true)
  })

  it('trend is oldest first, in percent', () => {
    const entry = (id: string, ts: string, c: number) => ({
      id,
      timestamp: ts,
      config: CONFIG,
      summary: { ...sample.summary, pass_rate: { ...sample.summary.pass_rate, correctness: c } },
    })
    const pts = trendData([entry('new', '2026-12-02T00:00:00Z', 1), entry('old', '2026-12-01T00:00:00Z', 0.9583)])
    expect(pts.map((p) => p.label)).toEqual(['old', 'new'])
    expect(pts[0].correctness).toBe(95.8)
  })

  it('category data skips absent categories', () => {
    const s = summarize([mk('a', J()), mk('n', J(true, true, true, false), 'no_answer')])
    expect(categoryData(s).map((p) => [p.label, p.refusal_ok])).toEqual([
      ['fact', null],
      ['no_answer', 0],
    ])
  })

  it('formats', () => {
    expect(pct(0.9583)).toBe('95.8%')
    expect(pct(null)).toBe('–')
    expect(formatDelta(4.2)).toBe('+4.2 pp')
    expect(formatDelta(-19)).toBe('−19.0 pp')
    expect(formatDelta(0)).toBe('=')
  })
})
