/** Confirmed donors against the target. The mark shows the units really needed. */
export default function ProgressBar({ confirmed, target, needed }) {
  const width = Math.min(100, (confirmed / target) * 100);
  return (
    <div>
      <div
        className="progress"
        role="progressbar"
        aria-label="Confirmed donors"
        aria-valuemin={0}
        aria-valuemax={target}
        aria-valuenow={confirmed}
      >
        <div className="progress-fill" style={{ width: `${width}%` }} />
        <div className="progress-mark" style={{ left: `${(needed / target) * 100}%` }} />
      </div>
      <p className="hint">
        {needed} units are needed. More donors are booked than that, because some do not come or
        cannot donate.
      </p>
    </div>
  );
}
