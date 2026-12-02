// pure data helpers. summarize/stats mirror backend/app/schemas.py; deltas/flips mirror evals/compare.py
import type { Case, Category, PassRate, Run, RunConfig, RunIndexEntry, Stats, Summary } from '../types'

export const CRITERIA = ['correctness', 'faithfulness', 'relevance', 'refusal_ok'] as const
export type Criterion = (typeof CRITERIA)[number]
export const CATEGORIES: Category[] = ['fact', 'synthesis', 'no_answer']

const round = (x: number, digits: number) => {
  const f = 10 ** digits
  return Math.round(x * f) / f
}

// --- summaries ---

function applies(c: Case, k: Criterion): boolean {
  if (k === 'refusal_ok' && c.category !== 'no_answer') return false
  if (c.error !== null) return false // errors are not failures: excluded from rates
  return c.judge !== null && c.judge[k] !== null
}

export function stats(cases: Case[]): Stats {
  const pass_rate = {} as PassRate
  for (const k of CRITERIA) {
    const applicable = cases.filter((c) => applies(c, k))
    const passed = applicable.filter((c) => c.judge?.[k] === true).length
    pass_rate[k] = applicable.length ? round(passed / applicable.length, 4) : null
  }
  const latencies = cases
    .filter((c) => !c.cached)
    .map((c) => c.latency_ms)
    .filter((l): l is number => l !== null)
  const n_errors = cases.filter((c) => c.error !== null).length
  return {
    n_cases: cases.length,
    n_errors,
    n_judged: cases.length - n_errors,
    pass_rate,
    avg_latency_ms: latencies.length
      ? round(latencies.reduce((a, b) => a + b, 0) / latencies.length, 1)
      : null,
  }
}

export function summarize(cases: Case[]): Summary {
  const by_category: Summary['by_category'] = {}
  for (const cat of CATEGORIES) {
    const sub = cases.filter((c) => c.category === cat)
    if (sub.length) by_category[cat] = stats(sub)
  }
  return { ...stats(cases), by_category }
}

// --- verdicts ---

export type Verdict = 'pass' | 'fail' | 'na' | 'error'

export function verdict(c: Case, k: Criterion): Verdict {
  if (c.error !== null) return 'error'
  const v = c.judge?.[k]
  return v === true ? 'pass' : v === false ? 'fail' : 'na'
}

export function caseFailed(c: Case): boolean {
  return (
    c.error !== null ||
    c.must_include_missing.length > 0 ||
    CRITERIA.some((k) => c.judge?.[k] === false)
  )
}

// --- compare ---

export interface ConfigChange {
  key: keyof RunConfig
  a: RunConfig[keyof RunConfig]
  b: RunConfig[keyof RunConfig]
}

export function configDiff(a: RunConfig, b: RunConfig): ConfigChange[] {
  return (Object.keys(a) as (keyof RunConfig)[])
    .filter((k) => a[k] !== b[k])
    .map((k) => ({ key: k, a: a[k], b: b[k] }))
}

export interface DeltaRow {
  scope: 'all' | Category
  criterion: Criterion
  a: number | null
  b: number | null
  /** percentage points, b - a; null if either side is null */
  delta: number | null
}

function rateRows(scope: DeltaRow['scope'], sa?: Stats, sb?: Stats): DeltaRow[] {
  const rows: DeltaRow[] = []
  for (const k of CRITERIA) {
    const a = sa?.pass_rate[k] ?? null
    const b = sb?.pass_rate[k] ?? null
    if (a === null && b === null) continue
    rows.push({ scope, criterion: k, a, b, delta: a === null || b === null ? null : round((b - a) * 100, 1) })
  }
  return rows
}

export function criterionDeltas(a: Summary, b: Summary): DeltaRow[] {
  const rows = rateRows('all', a, b)
  for (const cat of CATEGORIES) {
    if (a.by_category[cat] || b.by_category[cat]) {
      rows.push(...rateRows(cat, a.by_category[cat], b.by_category[cat]))
    }
  }
  return rows
}

export interface Flip {
  caseId: string
  criterion: Criterion
  before: boolean
  after: boolean
}

export interface Comparison {
  flips: Flip[]
  fixed: Flip[] // fail -> pass
  broken: Flip[] // pass -> fail
  errored: string[] // errored in either run: no verdict to compare
  onlyA: string[]
  onlyB: string[]
}

export function compareRuns(a: Run, b: Run): Comparison {
  const casesB = new Map(b.cases.map((c) => [c.id, c]))
  const idsA = new Set(a.cases.map((c) => c.id))
  const flips: Flip[] = []
  const errored: string[] = []
  for (const x of a.cases) {
    const y = casesB.get(x.id)
    if (!y) continue
    if (x.error || y.error || !x.judge || !y.judge) {
      errored.push(x.id)
      continue
    }
    for (const k of CRITERIA) {
      const before = x.judge[k]
      const after = y.judge[k]
      // null = not evaluated / not applicable: never a flip
      if (before !== null && after !== null && before !== after) {
        flips.push({ caseId: x.id, criterion: k, before, after })
      }
    }
  }
  return {
    flips,
    fixed: flips.filter((f) => f.after),
    broken: flips.filter((f) => !f.after),
    errored,
    onlyA: a.cases.filter((c) => !casesB.has(c.id)).map((c) => c.id),
    onlyB: b.cases.filter((c) => !idsA.has(c.id)).map((c) => c.id),
  }
}

/** flips grouped by case, in first-seen order */
export function groupFlips(flips: Flip[]): { caseId: string; criteria: Criterion[] }[] {
  const groups = new Map<string, Criterion[]>()
  for (const f of flips) groups.set(f.caseId, [...(groups.get(f.caseId) ?? []), f.criterion])
  return [...groups].map(([caseId, criteria]) => ({ caseId, criteria }))
}

// --- chart data ---

export type RatePoint = { label: string } & Record<Criterion, number | null>

const toPct = (r: number | null) => (r === null ? null : round(r * 100, 1))

/** one point per run, oldest first */
export function trendData(runs: RunIndexEntry[]): RatePoint[] {
  return [...runs]
    .sort((x, y) => x.timestamp.localeCompare(y.timestamp))
    .map((r) => ({ label: r.id, ...ratesPct(r.summary.pass_rate) }))
}

export function categoryData(summary: Summary): RatePoint[] {
  return CATEGORIES.filter((c) => summary.by_category[c]).map((c) => ({
    label: c,
    ...ratesPct(summary.by_category[c]!.pass_rate),
  }))
}

function ratesPct(p: PassRate): Record<Criterion, number | null> {
  return {
    correctness: toPct(p.correctness),
    faithfulness: toPct(p.faithfulness),
    relevance: toPct(p.relevance),
    refusal_ok: toPct(p.refusal_ok),
  }
}

// --- latest run + correctness trend ---

/** extract trailing number from "run-008" → 8; non-numeric ids fall back to 0 */
export function runNumericId(id: string): number {
  const m = id.match(/(\d+)$/)
  return m ? parseInt(m[1], 10) : 0
}

/** latest run by highest numeric id suffix; ties broken by index order */
export function latestRun(runs: RunIndexEntry[]): RunIndexEntry {
  return [...runs].reduce((best, r) => (runNumericId(r.id) > runNumericId(best.id) ? r : best))
}

export interface CorrectnessTrendPoint {
  runId: string
  label: string      // x-tick: short config-change label vs previous run
  pct: number | null // correctness % (0-100)
  klabel: string     // "k/n" annotation
  configDiff: string // full config diff text for tooltip
  markerChange: boolean // dataset_version or corpus_hash changed
}

const TREND_KEYS: (keyof RunConfig)[] = [
  'top_k', 'prompt_version', 'corpus_hash', 'chunk_strategy', 'dataset_version',
]

function configTickLabel(prevCfg: RunConfig | null, cfg: RunConfig, runId: string): string {
  if (!prevCfg) return runId
  const diffs = configDiff(prevCfg, cfg).filter((d) => (TREND_KEYS as (keyof RunConfig)[]).includes(d.key))
  if (!diffs.length) return runId
  return diffs
    .map((d) => {
      if (d.key === 'top_k') return `k=${String(d.b)}`
      if (d.key === 'prompt_version') return String(d.b)
      if (d.key === 'chunk_strategy') return `cs=${String(d.b)}`
      if (d.key === 'dataset_version') return `ds=${String(d.b) || '?'}`
      if (d.key === 'corpus_hash') return 'corpus↑'
      return `${String(d.key)}↑`
    })
    .join(', ')
}

function configDiffText(prevCfg: RunConfig | null, cfg: RunConfig): string {
  if (!prevCfg) return 'primeiro run'
  const diffs = configDiff(prevCfg, cfg)
  if (!diffs.length) return 'sem mudanças'
  return diffs.map((d) => `${String(d.key)}: ${String(d.a)} → ${String(d.b)}`).join('\n')
}

/** one point per run, oldest first by numeric id; fallback to timestamp */
export function correctnessTrendData(runs: RunIndexEntry[]): CorrectnessTrendPoint[] {
  const sorted = [...runs].sort((a, b) => {
    const na = runNumericId(a.id), nb = runNumericId(b.id)
    return na !== nb ? na - nb : a.timestamp.localeCompare(b.timestamp)
  })
  return sorted.map((r, i) => {
    const prev = i > 0 ? sorted[i - 1] : null
    const pctVal = r.summary.pass_rate.correctness
    const n = r.summary.n_judged
    const k = pctVal !== null ? Math.round(pctVal * n) : null
    const prevCfg = prev?.config ?? null
    const markerChange =
      prev !== null &&
      ((prevCfg!.dataset_version || '') !== (r.config.dataset_version || '') ||
        (!!(prevCfg!.corpus_hash && r.config.corpus_hash) &&
          prevCfg!.corpus_hash !== r.config.corpus_hash))
    return {
      runId: r.id,
      label: configTickLabel(prevCfg, r.config, r.id),
      pct: pctVal !== null ? round(pctVal * 100, 1) : null,
      klabel: k !== null ? `${k}/${n}` : '–',
      configDiff: configDiffText(prevCfg, r.config),
      markerChange,
    }
  })
}
