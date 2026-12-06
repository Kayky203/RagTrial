import { useMemo } from 'react'
import { CorrectnessTrendChart } from '../components/Charts'
import { Empty, Loading } from '../components/States'
import { StatTile } from '../components/StatTile'
import { CATEGORY_LABEL, CRITERION_LABEL, dateTime, ms, pct } from '../lib/format'
import { CATEGORIES, CRITERIA, caseFailed, correctnessTrendData, latestRun } from '../lib/metrics'
import { loadRun, useAsync } from '../lib/data'
import { href } from '../lib/route'
import type { Case, Category, RunIndexEntry, Summary } from '../types'

function failReason(c: Case): string {
  if (c.must_include_missing.length > 0) {
    const items = c.must_include_missing.map((item) =>
      Array.isArray(item) ? '[' + item.join(' | ') + ']' : item,
    )
    return `Faltou: ${items.join(', ')}`
  }
  if (c.error) return c.error.split('\n')[0]
  if (c.judge) return c.judge.reason
  return 'falhou'
}

function CategoryRows({ summary }: { summary: Summary }) {
  const cats = CATEGORIES.filter((c) => summary.by_category[c])
  if (!cats.length) return <Empty title="Sem casos julgados" />
  return (
    <div className="cat-rows" role="list">
      {cats.map((cat) => {
        const st = summary.by_category[cat]!
        const cr = st.pass_rate.correctness
        const n = st.n_judged
        const k = cr !== null ? Math.round(cr * n) : null
        const barPct = cr !== null ? cr * 100 : 0
        // show faithfulness + relevance for fact/synthesis; refusal_ok for no_answer
        const extraCriteria = (
          cat === 'no_answer' ? (['refusal_ok'] as const) : (['faithfulness', 'relevance'] as const)
        ).filter((k2) => st.pass_rate[k2] !== null)
        return (
          <div key={cat} className="cat-row" role="listitem">
            <div className="cat-row-head">
              <span className="cat-row-label">{CATEGORY_LABEL[cat as Category]}</span>
              <span className="cat-row-score mono">{k !== null ? `${k}/${n}` : '–'}</span>
              <div className="cat-badges">
                {extraCriteria.map((k2) => {
                  const r = st.pass_rate[k2]!
                  const rPct = Math.round(r * 100)
                  const cls = r >= 1 ? 'pass' : r <= 0 ? 'fail' : ''
                  return (
                    <span
                      key={k2}
                      className={`cat-badge ${cls}`}
                      title={CRITERION_LABEL[k2]}
                    >
                      {CRITERION_LABEL[k2].slice(0, 3)} {rPct}%
                    </span>
                  )
                })}
              </div>
            </div>
            <div
              className="cat-bar-track"
              role="progressbar"
              aria-label={`${CATEGORY_LABEL[cat as Category]} correção`}
              aria-valuenow={Math.round(barPct)}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div className="cat-bar-fill" style={{ width: `${barPct}%` }} />
            </div>
          </div>
        )
      })}
    </div>
  )
}

export function Overview({ runs, corpusId }: { runs: RunIndexEntry[]; corpusId: string }) {
  const latest = useMemo(() => latestRun(runs), [runs])
  const s = latest.summary
  const c = latest.config
  const trendPts = useMemo(() => correctnessTrendData(runs), [runs])
  const runState = useAsync(() => loadRun(latest.id, corpusId), `${corpusId}/${latest.id}`)

  const failedCases = useMemo(() => {
    if (runState.status !== 'ok') return []
    return runState.data.cases.filter(caseFailed)
  }, [runState])

  return (
    <>
      <section className="panel" aria-labelledby="latest-title">
        <div className="panel-head">
          <div>
            <h2 id="latest-title">
              Último run: <span className="mono">{latest.id}</span>
            </h2>
            <span className="sub">
              {dateTime(latest.timestamp)} · top_k {c.top_k} · {c.chunk_strategy}/{c.chunk_size} ·
              prompt {c.prompt_version} · juiz {c.judge_prompt_version}
            </span>
          </div>
          <a href={href('cases', { run: latest.id, corpus: corpusId })}>Ver casos →</a>
        </div>
        <div className="tiles">
          <StatTile label="Casos" value={String(s.n_cases)} />
          <StatTile label="Julgados" value={String(s.n_judged)} />
          <StatTile label="Erros" value={String(s.n_errors)} />
          <StatTile label="Latência média" value={ms(s.avg_latency_ms)} />
          {CRITERIA.filter((k) => s.pass_rate[k] !== null).map((k) => (
            <StatTile
              key={k}
              label={CRITERION_LABEL[k]}
              value={pct(s.pass_rate[k])}
              color={k === 'correctness' ? 'var(--chart-line)' : undefined}
            />
          ))}
        </div>
      </section>

      <section className="panel" aria-labelledby="trend-title">
        <div className="panel-head">
          <h2 id="trend-title">Correção por run</h2>
          <span className="sub">
            {runs.length} run(s) · rótulo = mudança de config · linha tracejada = corpus/dataset novo
          </span>
        </div>
        {runs.length >= 2 ? (
          <CorrectnessTrendChart data={trendPts} />
        ) : (
          <Empty title="Só um run até agora">
            <p>Rode outro eval para ver a evolução.</p>
          </Empty>
        )}
      </section>

      <div className="grid-2">
        <section className="panel" aria-labelledby="cat-title">
          <div className="panel-head">
            <h2 id="cat-title">Por categoria</h2>
            <span className="sub mono">{latest.id}</span>
          </div>
          <CategoryRows summary={s} />
        </section>

        <section className="panel" aria-labelledby="fail-title">
          <div className="panel-head">
            <h2 id="fail-title">Falhou neste run</h2>
            {runState.status === 'ok' && (
              <span className="sub">{failedCases.length} caso(s)</span>
            )}
          </div>
          {runState.status === 'loading' && <Loading label="Carregando casos…" />}
          {runState.status === 'error' && (
            <p className="sub" style={{ margin: 0 }}>
              Erro ao carregar casos.
            </p>
          )}
          {runState.status === 'ok' && failedCases.length === 0 && (
            <Empty title="Nenhuma falha" />
          )}
          {runState.status === 'ok' && failedCases.length > 0 && (
            <ul className="fail-list">
              {failedCases.map((fc) => (
                <li key={fc.id} className="fail-item">
                  <a href={href('cases', { run: latest.id, case: fc.id, corpus: corpusId })} className="mono fail-id">
                    {fc.id}
                  </a>
                  <p className="fail-question">{fc.question}</p>
                  <p className="fail-reason">{failReason(fc)}</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </>
  )
}
