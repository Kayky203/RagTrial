import { ErrorBadge, VerdictBadge } from '../components/Badge'
import { CaseDrawer } from '../components/CaseDrawer'
import { Empty, ErrorState, Loading } from '../components/States'
import { CATEGORY_LABEL } from '../lib/format'
import { loadRun, useAsync } from '../lib/data'
import { CATEGORIES, CRITERIA, caseFailed, verdict } from '../lib/metrics'
import { navigate } from '../lib/route'
import type { Category, Run, RunIndexEntry } from '../types'

interface Filters {
  run: string
  cat?: string
  failed?: string
  case?: string
}

export function Cases({
  runs,
  params,
  corpusId,
}: {
  runs: RunIndexEntry[]
  params: URLSearchParams
  corpusId: string
}) {
  const ids = runs.map((r) => r.id)
  const f: Filters = {
    run: ids.includes(params.get('run') ?? '') ? params.get('run')! : ids[0],
    cat: params.get('cat') ?? undefined,
    failed: params.get('failed') ?? undefined,
    case: params.get('case') ?? undefined,
  }
  const set = (next: Partial<Filters>) => navigate('casos', { ...f, ...next, corpus: corpusId })
  const state = useAsync(() => loadRun(f.run, corpusId), `${corpusId}/${f.run}`)

  return (
    <>
      <section className="panel" aria-label="Filtros">
        <div className="controls">
          <label className="field">
            Run
            <select value={f.run} onChange={(e) => set({ run: e.target.value, case: undefined })}>
              {ids.map((id) => (
                <option key={id}>{id}</option>
              ))}
            </select>
          </label>
          <label className="field">
            Categoria
            <select value={f.cat ?? ''} onChange={(e) => set({ cat: e.target.value || undefined })}>
              <option value="">Todas</option>
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {CATEGORY_LABEL[c]}
                </option>
              ))}
            </select>
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={f.failed === '1'}
              onChange={(e) => set({ failed: e.target.checked ? '1' : undefined })}
            />
            Só falhas e erros
          </label>
        </div>
      </section>
      {state.status === 'loading' && <Loading />}
      {state.status === 'error' && <ErrorState message={state.error} />}
      {state.status === 'ok' && <CaseTable run={state.data} f={f} set={set} />}
    </>
  )
}

function CaseTable({ run, f, set }: { run: Run; f: Filters; set: (n: Partial<Filters>) => void }) {
  const rows = run.cases.filter(
    (c) => (!f.cat || c.category === f.cat) && (f.failed !== '1' || caseFailed(c)),
  )
  const open = run.cases.find((c) => c.id === f.case) ?? null

  return (
    <section className="panel" aria-labelledby="cases-title">
      <div className="panel-head">
        <h2 id="cases-title">Casos</h2>
        <span className="sub" aria-live="polite">
          {rows.length} de {run.cases.length}
        </span>
      </div>
      {rows.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">ID</th>
                <th scope="col" className="col-cat">
                  Categoria
                </th>
                <th scope="col">Pergunta</th>
                <th scope="col">Veredito</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.id} className="clickable" onClick={() => set({ case: c.id })}>
                  <td>
                    <button
                      className="row-link"
                      onClick={(e) => {
                        e.stopPropagation()
                        set({ case: c.id })
                      }}
                    >
                      {c.id}
                    </button>
                  </td>
                  <td className="col-cat">{CATEGORY_LABEL[c.category as Category]}</td>
                  <td>
                    <div className="question">{c.question}</div>
                  </td>
                  <td>
                    <div className="badges">
                      {c.error ? (
                        <ErrorBadge />
                      ) : (
                        CRITERIA.filter((k) => verdict(c, k) !== 'na').map((k) => (
                          <VerdictBadge key={k} criterion={k} verdict={verdict(c, k)} />
                        ))
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty title="Nenhum caso com esses filtros" />
      )}
      <CaseDrawer c={open} onClose={() => set({ case: undefined })} />
    </section>
  )
}
