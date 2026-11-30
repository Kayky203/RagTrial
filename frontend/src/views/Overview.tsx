import { CategoryBars, TrendChart } from '../components/Charts'
import { Empty } from '../components/States'
import { StatTile } from '../components/StatTile'
import { CATEGORY_LABEL, CRITERION_LABEL, SERIES_COLOR, dateTime, ms, pct } from '../lib/format'
import { CRITERIA, categoryData, trendData } from '../lib/metrics'
import { href } from '../lib/route'
import type { Category, RunIndexEntry } from '../types'

const catLabel = (l: string) => CATEGORY_LABEL[l as Category] ?? l

export function Overview({ runs }: { runs: RunIndexEntry[] }) {
  const latest = runs[0]
  const s = latest.summary
  const c = latest.config
  return (
    <>
      <section className="panel" aria-labelledby="latest-title">
        <div className="panel-head">
          <div>
            <h2 id="latest-title">
              Último run: <span className="mono">{latest.id}</span>
            </h2>
            <span className="sub">
              {dateTime(latest.timestamp)} · top_k {c.top_k} · chunks {c.chunk_strategy}/{c.chunk_size} ·
              prompt {c.prompt_version} · juiz {c.judge_prompt_version}
            </span>
          </div>
          <a href={href('cases', { run: latest.id })}>Ver casos →</a>
        </div>
        <div className="tiles">
          <StatTile label="Casos" value={String(s.n_cases)} />
          <StatTile label="Julgados" value={String(s.n_judged)} />
          <StatTile label="Erros" value={String(s.n_errors)} />
          <StatTile label="Latência média" value={ms(s.avg_latency_ms)} />
        </div>
        <h3 className="tiles-title">Taxa de aprovação</h3>
        <div className="tiles">
          {CRITERIA.map((k) => (
            <StatTile key={k} label={CRITERION_LABEL[k]} value={pct(s.pass_rate[k])} color={SERIES_COLOR[k]} />
          ))}
        </div>
        <p className="sub" style={{ marginBottom: 0 }}>
          Taxas sobre casos julgados; erros não contam como falha.
        </p>
      </section>

      <div className="grid-2">
        <section className="panel" aria-labelledby="cat-title">
          <div className="panel-head">
            <h2 id="cat-title">Por categoria</h2>
            <span className="sub">{latest.id}</span>
          </div>
          {Object.keys(s.by_category).length ? (
            <CategoryBars data={categoryData(s)} labelFormat={catLabel} />
          ) : (
            <Empty title="Sem casos julgados" />
          )}
        </section>

        <section className="panel" aria-labelledby="trend-title">
          <div className="panel-head">
            <h2 id="trend-title">Evolução entre runs</h2>
            <span className="sub">{runs.length} run(s)</span>
          </div>
          {runs.length >= 2 ? (
            <TrendChart data={trendData(runs)} />
          ) : (
            <Empty title="Só um run até agora">
              <p>Rode outro eval para ver a evolução.</p>
            </Empty>
          )}
        </section>
      </div>
    </>
  )
}
