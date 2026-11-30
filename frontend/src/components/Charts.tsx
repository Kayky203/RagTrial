import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { CRITERION_LABEL, SERIES_COLOR } from '../lib/format'
import { CRITERIA, type Criterion, type RatePoint } from '../lib/metrics'

const TICKS = [0, 25, 50, 75, 100]
const fmtPct = (v: unknown) => (typeof v === 'number' ? `${v.toFixed(1)}%` : '–')

interface TooltipItem {
  dataKey?: unknown
  value?: unknown
}

function RateTooltip(props: {
  active?: boolean
  payload?: ReadonlyArray<TooltipItem>
  label?: unknown
  labelFormat: (l: string) => string
}) {
  const { active, payload, label, labelFormat } = props
  if (!active || !payload?.length) return null
  return (
    <div className="chart-tooltip">
      <strong>{labelFormat(String(label))}</strong>
      <ul>
        {payload.map((p) => {
          const k = p.dataKey as keyof typeof CRITERION_LABEL
          return (
            <li key={k}>
              <span className="swatch" style={{ background: SERIES_COLOR[k] }} aria-hidden="true" />
              <span>{CRITERION_LABEL[k]}</span>
              <span>{fmtPct(p.value)}</span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

const axisProps = {
  stroke: 'var(--axis)',
  tick: { fill: 'var(--text-2)', fontSize: 12 },
  tickLine: false,
} as const

function yAxis() {
  return (
    <YAxis
      domain={[0, 100]}
      ticks={TICKS}
      tickFormatter={(v: number) => `${v}%`}
      axisLine={false}
      width={44}
      {...axisProps}
    />
  )
}

/** legend in fixed series order (recharts sorts by name); swatch carries color, text stays ink */
const legend = (keys: readonly Criterion[]) => (
  <Legend
    content={() => (
      <ul className="legend">
        {keys.map((k) => (
          <li key={k}>
            <span className="swatch" style={{ background: SERIES_COLOR[k] }} aria-hidden="true" />
            {CRITERION_LABEL[k]}
          </li>
        ))}
      </ul>
    )}
  />
)

/** criteria present anywhere in the data (refusal_ok is absent without no_answer cases) */
const presentCriteria = (data: RatePoint[]) => CRITERIA.filter((k) => data.some((d) => d[k] !== null))

export function CategoryBars({ data, labelFormat }: { data: RatePoint[]; labelFormat: (l: string) => string }) {
  const keys = presentCriteria(data)
  return (
    <figure>
      <div className="chart" role="img" aria-label="Taxa de aprovação por critério em cada categoria">
        <ResponsiveContainer>
          <BarChart data={data} barGap={2} barCategoryGap="24%" margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--grid)" />
            <XAxis dataKey="label" tickFormatter={labelFormat} {...axisProps} />
            {yAxis()}
            <Tooltip
              cursor={{ fill: 'var(--surface-2)' }}
              content={(p) => <RateTooltip {...p} labelFormat={labelFormat} />}
            />
            {legend(keys)}
            {keys.map((k) => (
              <Bar
                key={k}
                dataKey={k}
                name={CRITERION_LABEL[k]}
                fill={SERIES_COLOR[k]}
                radius={[4, 4, 0, 0]}
                maxBarSize={24}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <RateTable data={data} first="Categoria" labelFormat={labelFormat} keys={keys} />
    </figure>
  )
}

export function TrendChart({ data }: { data: RatePoint[] }) {
  const keys = presentCriteria(data)
  const id = (l: string) => l
  return (
    <figure>
      <div className="chart" role="img" aria-label="Taxa de aprovação por critério ao longo dos runs">
        <ResponsiveContainer>
          <LineChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--grid)" />
            <XAxis dataKey="label" {...axisProps} padding={{ left: 16, right: 16 }} />
            {yAxis()}
            <Tooltip
              cursor={{ stroke: 'var(--axis)' }}
              content={(p) => <RateTooltip {...p} labelFormat={id} />}
            />
            {legend(keys)}
            {keys.map((k) => (
              <Line
                key={k}
                type="linear"
                dataKey={k}
                name={CRITERION_LABEL[k]}
                stroke={SERIES_COLOR[k]}
                strokeWidth={2}
                dot={{ r: 4, strokeWidth: 2, stroke: 'var(--surface)', fill: SERIES_COLOR[k] }}
                activeDot={{ r: 6, strokeWidth: 2, stroke: 'var(--surface)', fill: SERIES_COLOR[k] }}
                connectNulls
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <RateTable data={data} first="Run" labelFormat={id} keys={keys} />
    </figure>
  )
}

function RateTable({
  data,
  first,
  labelFormat,
  keys,
}: {
  data: RatePoint[]
  first: string
  labelFormat: (l: string) => string
  keys: readonly Criterion[]
}) {
  return (
    <details className="as-table">
      <summary>Ver como tabela</summary>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">{first}</th>
              {keys.map((k) => (
                <th key={k} scope="col" className="num">
                  {CRITERION_LABEL[k]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.map((d) => (
              <tr key={d.label}>
                <th scope="row">{labelFormat(d.label)}</th>
                {keys.map((k) => (
                  <td key={k} className="num">
                    {fmtPct(d[k])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}
