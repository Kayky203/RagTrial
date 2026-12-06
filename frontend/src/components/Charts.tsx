import {
  CartesianGrid,
  LabelList,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { CorrectnessTrendPoint } from '../lib/metrics'

const TICKS = [0, 25, 50, 75, 100]

const axisProps = {
  stroke: 'var(--axis)',
  tick: { fill: 'var(--text-2)', fontSize: 11 },
  tickLine: false,
} as const

function yAxis() {
  return (
    <YAxis
      domain={[0, 100]}
      ticks={TICKS}
      tickFormatter={(v: number) => `${v}%`}
      axisLine={false}
      width={40}
      {...axisProps}
    />
  )
}

type TooltipPayload = { payload?: CorrectnessTrendPoint }

function CorrectnessTrendTooltip(props: {
  active?: boolean
  payload?: ReadonlyArray<TooltipPayload>
}) {
  const { active, payload } = props
  if (!active || !payload?.length) return null
  const d = payload[0].payload
  if (!d) return null
  return (
    <div className="chart-tooltip">
      <strong className="mono">{d.runId}</strong>
      <div style={{ marginTop: 2 }}>
        {d.pct !== null ? `${d.pct.toFixed(1)}%` : '–'}{' '}
        <span style={{ color: 'var(--text-2)', fontSize: '0.8em' }}>({d.klabel})</span>
      </div>
      {d.configDiff !== 'primeiro run' && d.configDiff !== 'sem mudanças' && (
        <pre style={{ margin: '6px 0 0', whiteSpace: 'pre-wrap', fontSize: '0.75rem', color: 'var(--text-2)' }}>
          {d.configDiff}
        </pre>
      )}
    </div>
  )
}

function CorrectnessTrendTable({ data }: { data: CorrectnessTrendPoint[] }) {
  return (
    <details className="as-table">
      <summary>Ver como tabela</summary>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Run</th>
              <th scope="col">Mudança</th>
              <th scope="col" className="num">
                Correção
              </th>
              <th scope="col" className="num">
                k/n
              </th>
            </tr>
          </thead>
          <tbody>
            {data.map((d) => (
              <tr key={d.runId}>
                <th scope="row" className="mono">
                  {d.runId}
                </th>
                <td>{d.label !== d.runId ? d.label : '–'}</td>
                <td className="num">{d.pct !== null ? `${d.pct.toFixed(1)}%` : '–'}</td>
                <td className="num">{d.klabel}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

export function CorrectnessTrendChart({ data }: { data: CorrectnessTrendPoint[] }) {
  const labelMap = Object.fromEntries(data.map((d) => [d.runId, d.label]))
  const changePoints = data.filter((d) => d.markerChange)
  return (
    <figure>
      <div className="chart" role="img" aria-label="Correção por run">
        <ResponsiveContainer>
          <LineChart data={data} margin={{ top: 24, right: 24, left: 0, bottom: 20 }}>
            <CartesianGrid vertical={false} stroke="var(--border)" />
            <XAxis
              dataKey="runId"
              tickFormatter={(id: string) => labelMap[id] ?? id}
              padding={{ left: 24, right: 24 }}
              angle={-25}
              textAnchor="end"
              height={52}
              {...axisProps}
            />
            {yAxis()}
            <Tooltip
              cursor={{ stroke: 'var(--axis)' }}
              content={(p) => <CorrectnessTrendTooltip {...p} />}
            />
            {changePoints.map((d) => (
              <ReferenceLine
                key={d.runId}
                x={d.runId}
                stroke="var(--warn-line)"
                strokeDasharray="4 2"
                strokeWidth={1.5}
              />
            ))}
            <Line
              type="linear"
              dataKey="pct"
              stroke="var(--chart-line)"
              strokeWidth={2}
              dot={{ r: 4, strokeWidth: 2, stroke: 'var(--surface)', fill: 'var(--chart-line)' }}
              activeDot={{ r: 6, strokeWidth: 2, stroke: 'var(--surface)', fill: 'var(--chart-line)' }}
              connectNulls
              isAnimationActive={false}
            >
              <LabelList
                dataKey="klabel"
                position="top"
                style={{ fontSize: 10, fill: 'var(--text-2)' }}
              />
            </Line>
          </LineChart>
        </ResponsiveContainer>
      </div>
      <CorrectnessTrendTable data={data} />
    </figure>
  )
}
