const WIDTH = 640;
const HEIGHT = 200;
const PAD = { left: 44, right: 16, top: 16, bottom: 28 };

/**
 * A small line chart. `points` is a list of { label, value } with values from
 * `min` to `max`. The dashed line is an optional reference value.
 */
export default function LineChart({ points, min, max, reference, title }) {
  const x = (index) =>
    PAD.left +
    (points.length > 1 ? index / (points.length - 1) : 0.5) * (WIDTH - PAD.left - PAD.right);
  const y = (value) =>
    PAD.top + (1 - (value - min) / (max - min)) * (HEIGHT - PAD.top - PAD.bottom);
  const ticks = [min, (min + max) / 2, max];

  return (
    <svg className="chart" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={title}>
      {ticks.map((tick) => (
        <g key={tick}>
          <line className="grid" x1={PAD.left} x2={WIDTH - PAD.right} y1={y(tick)} y2={y(tick)} />
          <text x={PAD.left - 8} y={y(tick) + 4} textAnchor="end">
            {tick.toFixed(2)}
          </text>
        </g>
      ))}
      {reference ? (
        <line
          className="reference"
          x1={PAD.left}
          x2={WIDTH - PAD.right}
          y1={y(reference)}
          y2={y(reference)}
        />
      ) : null}
      <polyline points={points.map((p, i) => `${x(i)},${y(p.value)}`).join(" ")} />
      {points.map((point, index) => (
        <circle key={point.label} cx={x(index)} cy={y(point.value)} r="4">
          <title>{`${point.label}: ${point.value.toFixed(3)}`}</title>
        </circle>
      ))}
      <text x={PAD.left} y={HEIGHT - 6}>
        Oldest
      </text>
      <text x={WIDTH - PAD.right} y={HEIGHT - 6} textAnchor="end">
        Newest
      </text>
    </svg>
  );
}
