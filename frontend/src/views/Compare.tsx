import { Empty, ErrorState, Loading } from '../components/States'
import { CATEGORY_LABEL, CRITERION_LABEL, formatDelta, ms, pct } from '../lib/format'
import { loadRun, useAsync } from '../lib/data'
import { compareRuns, configDiff, criterionDeltas, groupFlips, summarize, type Flip } from '../lib/metrics'
import { href, navigate } from '../lib/route'
import type { Category, Run, RunIndexEntry } from '../types'

export function Compare({
  runs,
  params,
  corpusId,
}: {
  runs: RunIndexEntry[]
  params: URLSearchParams
  corpusId: string
}) {
  if (runs.length < 2) {
    return (
      <section className="panel">
        <Empty title="Precisa de pelo menos 2 runs para comparar" />
      </section>
    )
  }
  const ids = runs.map((r) => r.id)
  const a = ids.includes(params.get('a') ?? '') ? params.get('a')! : ids[1]
  const b = ids.includes(params.get('b') ?? '') ? params.get('b')! : ids[0]
  const set = (next: { a?: string; b?: string }) =>
    navigate('comparar', { a, b, ...next, corpus: corpusId })

  return (
    <>
      <section className="panel" aria-label="Escolher runs">
        <div className="controls">
          <RunSelect label="Base (A)" value={a} ids={ids} onChange={(v) => set({ a: v })} />
          <button className="btn" onClick={() => set({ a: b, b: a })} aria-label="Inverter A e B">
            ⇄ Inverter
          </button>
          <RunSelect label="Candidato (B)" value={b} ids={ids} onChange={(v) => set({ b: v })} />
        </div>
      </section>
      <CompareBody a={a} b={b} corpusId={corpusId} />
    </>
  )
}

function RunSelect(props: { label: string; value: string; ids: string[]; onChange: (v: string) => void }) {
  return (
    <label className="field">
      {props.label}
      <select value={props.value} onChange={(e) => props.onChange(e.target.value)}>
        {props.ids.map((id) => (
          <option key={id}>{id}</option>
        ))}
      </select>
    </label>
  )
}

function CompareBody({ a, b, corpusId }: { a: string; b: string; corpusId: string }) {
  const state = useAsync(
    () => Promise.all([loadRun(a, corpusId), loadRun(b, corpusId)]),
    `${corpusId}/${a}|${b}`,
  )
  if (state.status === 'loading') return <Loading />
  if (state.status === 'error') return <ErrorState message={state.error} />
  const [ra, rb] = state.data
  if (a === b) {
    return (
      <section className="panel">
        <Empty title="Escolha dois runs diferentes" />
      </section>
    )
  }
  return <CompareResult a={ra} b={rb} corpusId={corpusId} />
}

function CompareResult({ a, b, corpusId }: { a: Run; b: Run; corpusId: string }) {
  // summaries recomputed from cases, like evals/compare.py
  const sa = summarize(a.cases)
  const sb = summarize(b.cases)
  const diff = configDiff(a.config, b.config)
  const rows = criterionDeltas(sa, sb)
  const cmp = compareRuns(a, b)

  return (
    <>
      <div className="grid-2">
        <section className="panel" aria-labelledby="cfg-title">
          <div className="panel-head">
            <h2 id="cfg-title">Configuração</h2>
          </div>
          {diff.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Campo</th>
                    <th scope="col">{a.id}</th>
                    <th scope="col">{b.id}</th>
                  </tr>
                </thead>
                <tbody>
                  {diff.map((d) => (
                    <tr key={d.key}>
                      <th scope="row" className="mono">
                        {d.key}
                      </th>
                      <td className="mono">{String(d.a)}</td>
                      <td className="mono">{String(d.b)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="sub">Configurações idênticas.</p>
          )}
        </section>
        <section className="panel" aria-labelledby="counts-title">
          <div className="panel-head">
            <h2 id="counts-title">Contagens</h2>
          </div>
          <dl className="kv">
            <dt>Casos</dt>
            <dd>
              {sa.n_cases} → {sb.n_cases}
            </dd>
            <dt>Julgados</dt>
            <dd>
              {sa.n_judged} → {sb.n_judged}
            </dd>
            <dt>Erros</dt>
            <dd>
              {sa.n_errors} → {sb.n_errors}
            </dd>
            <dt>Latência média</dt>
            <dd>
              {ms(sa.avg_latency_ms)} → {ms(sb.avg_latency_ms)}
            </dd>
          </dl>
        </section>
      </div>

      <section className="panel" aria-labelledby="delta-title">
        <div className="panel-head">
          <h2 id="delta-title">Taxa de aprovação por critério</h2>
          <span className="sub">delta em pontos percentuais (B − A)</span>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Escopo</th>
                <th scope="col">Critério</th>
                <th scope="col" className="num">
                  {a.id}
                </th>
                <th scope="col" className="num">
                  {b.id}
                </th>
                <th scope="col" className="num">
                  Delta
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={`${r.scope}-${r.criterion}`}>
                  <td>{r.scope === 'all' ? 'Geral' : CATEGORY_LABEL[r.scope as Category]}</td>
                  <td>{CRITERION_LABEL[r.criterion]}</td>
                  <td className="num">{pct(r.a)}</td>
                  <td className="num">{pct(r.b)}</td>
                  <td className="num">
                    <Delta pp={r.delta} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <div className="grid-2">
        <FlipPanel title="Falha → passa" flips={cmp.fixed} run={b.id} corpusId={corpusId} />
        <FlipPanel title="Passa → falha" flips={cmp.broken} run={b.id} corpusId={corpusId} />
      </div>

      {(cmp.errored.length > 0 || cmp.onlyA.length > 0 || cmp.onlyB.length > 0) && (
        <section className="panel" aria-labelledby="nc-title">
          <h2 id="nc-title">Não comparados</h2>
          <dl className="kv" style={{ marginTop: 8 }}>
            {cmp.errored.length > 0 && (
              <>
                <dt>Com erro em um dos runs</dt>
                <dd className="mono">{cmp.errored.join(', ')}</dd>
              </>
            )}
            {cmp.onlyA.length > 0 && (
              <>
                <dt>Só em {a.id}</dt>
                <dd className="mono">{cmp.onlyA.join(', ')}</dd>
              </>
            )}
            {cmp.onlyB.length > 0 && (
              <>
                <dt>Só em {b.id}</dt>
                <dd className="mono">{cmp.onlyB.join(', ')}</dd>
              </>
            )}
          </dl>
        </section>
      )}
    </>
  )
}

function Delta({ pp }: { pp: number | null }) {
  if (pp === null || pp === 0) return <span>{formatDelta(pp)}</span>
  const up = pp > 0
  return (
    <span className={up ? 'delta-up' : 'delta-down'}>
      <span aria-hidden="true">{up ? '▲ ' : '▼ '}</span>
      {formatDelta(pp)}
    </span>
  )
}

function FlipPanel({
  title,
  flips,
  run,
  corpusId,
}: {
  title: string
  flips: Flip[]
  run: string
  corpusId: string
}) {
  const groups = groupFlips(flips)
  return (
    <section className="panel" aria-label={title}>
      <div className="panel-head">
        <h2>{title}</h2>
        <span className="sub">{groups.length} caso(s)</span>
      </div>
      {groups.length ? (
        <ul className="flip-list">
          {groups.map((g) => (
            <li key={g.caseId}>
              <a className="mono" href={href('casos', { run, case: g.caseId, corpus: corpusId })}>
                {g.caseId}
              </a>
              : {g.criteria.map((k) => CRITERION_LABEL[k]).join(', ')}
            </li>
          ))}
        </ul>
      ) : (
        <p className="sub">Nenhum.</p>
      )}
    </section>
  )
}
