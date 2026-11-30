import { CRITERION_LABEL, CRITERION_SHORT } from '../lib/format'
import type { Criterion, Verdict } from '../lib/metrics'

const ICON: Record<Verdict, string> = { pass: '✓', fail: '✗', na: '–', error: '!' }
const WORD: Record<Verdict, string> = {
  pass: 'passou',
  fail: 'falhou',
  na: 'não avaliado',
  error: 'erro',
}

export function VerdictBadge({ criterion, verdict }: { criterion: Criterion; verdict: Verdict }) {
  const label = CRITERION_LABEL[criterion]
  return (
    <span className={`badge ${verdict}`} title={`${label}: ${WORD[verdict]}`}>
      <span className="badge-icon" aria-hidden="true">
        {ICON[verdict]}
      </span>
      <span className="label-full">{label}</span>
      <span className="label-short" aria-hidden="true">
        {CRITERION_SHORT[criterion]}
      </span>
      <span className="skip">
        <span className="label-short">{label}</span>: {WORD[verdict]}
      </span>
    </span>
  )
}

export function ErrorBadge() {
  return (
    <span className="badge error">
      <span className="badge-icon" aria-hidden="true">
        !
      </span>
      erro
    </span>
  )
}
