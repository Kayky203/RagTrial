import type { Category } from '../types'
import type { Criterion } from './metrics'

export const CRITERION_LABEL: Record<Criterion, string> = {
  correctness: 'Correção',
  faithfulness: 'Fidelidade',
  relevance: 'Relevância',
  refusal_ok: 'Recusa',
}

export const CRITERION_SHORT: Record<Criterion, string> = {
  correctness: 'Cor',
  faithfulness: 'Fid',
  relevance: 'Rel',
  refusal_ok: 'Rec',
}

export const CATEGORY_LABEL: Record<Category, string> = {
  fact: 'Fato',
  synthesis: 'Síntese',
  no_answer: 'Sem resposta',
}

/** 0.9583 -> "95.8%" */
export function pct(rate: number | null | undefined): string {
  return rate === null || rate === undefined ? '–' : `${(rate * 100).toFixed(1)}%`
}

/** percentage points -> "+4.2 pp", "=" for zero */
export function formatDelta(pp: number | null): string {
  if (pp === null) return '–'
  if (pp === 0) return '='
  return `${pp > 0 ? '+' : '−'}${Math.abs(pp).toFixed(1)} pp`
}

/** 820 -> "820 ms", 8960 -> "8,96 s" (avoids pt-BR "8.960" reading as a decimal) */
export function ms(v: number | null | undefined): string {
  if (v === null || v === undefined) return '–'
  if (v < 1000) return `${Math.round(v)} ms`
  return `${(v / 1000).toLocaleString('pt-BR', { maximumFractionDigits: 2 })} s`
}

export function dateTime(iso: string): string {
  return new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })
}

/** criterion -> css var of its fixed categorical slot (color follows the criterion, never rank) */
export const SERIES_COLOR: Record<Criterion, string> = {
  correctness: 'var(--series-1)',
  faithfulness: 'var(--series-2)',
  relevance: 'var(--series-3)',
  refusal_ok: 'var(--series-4)',
}
