export function StatTile({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div className="tile">
      <div className="tile-label">
        {color && <span className="swatch" style={{ background: color }} aria-hidden="true" />}
        {label}
      </div>
      <div className="tile-value">{value}</div>
    </div>
  )
}
