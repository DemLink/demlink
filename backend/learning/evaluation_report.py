"""Tables and charts of the policy evaluation. Everything is marked as simulated."""

import csv
import json
from dataclasses import asdict
from pathlib import Path

LABELS = {
    "donors_per_10_messages": "Donors per 10 messages",
    "messages_per_donation": "Messages per donation",
    "fill_rate": "Requests with enough donations",
    "booked_rate": "Requests fully booked",
    "mean_minutes_to_fill": "Minutes until fully booked",
    "escalation_rate": "Requests that needed staff help",
    "donations_per_unit": "Donations per needed unit",
    "exploit_donation_rate": "Donation rate, best scores",
    "explore_donation_rate": "Donation rate, new donors",
}
_CHARTS = tuple(LABELS)[:4] + ("mean_minutes_to_fill", "donations_per_unit")
_COLORS = {"baseline": "#898781", "model": "#2a78d6", "model_mixed": "#1baf7a"}


def write_report(results: dict[str, dict], settings, out: Path) -> str:
    """Save JSON, CSV and a PNG in ``out`` and return the comparison as text."""
    out.mkdir(parents=True, exist_ok=True)
    good = {name: result for name, result in results.items() if "error" not in result}
    summary = {
        "data_source": "simulated",
        "settings": asdict(settings),
        "policies": {name: result["metrics"] for name, result in good.items()},
        "errors": {name: r["error"] for name, r in results.items() if "error" in r},
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    rows = [row for result in good.values() for row in result["rows"]]
    if rows:
        with (out / "requests.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        _draw({name: result["metrics"] for name, result in good.items()}, out / "comparison.png")
    return _table(summary)


def _table(summary: dict) -> str:
    policies = summary["policies"]
    lines = [f"{'':<34}" + "".join(f"{name:>14}" for name in policies)]
    for key, label in LABELS.items():
        cells = ("-" if m[key] is None else m[key] for m in policies.values())
        lines.append(f"{label:<34}" + "".join(f"{cell:>14}" for cell in cells))
    lines += [f"{name} failed: {error}" for name, error in summary["errors"].items()]
    return "\n".join(lines)


def _draw(metrics: dict[str, dict], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 3, figsize=(12, 6.5))
    names = list(metrics)
    for axis, key in zip(axes.flat, _CHARTS, strict=True):
        values = [metrics[name][key] or 0 for name in names]
        bars = axis.bar(
            [name.replace("_", "\n") for name in names],
            values,
            color=[_COLORS[name] for name in names],
            width=0.6,
        )
        axis.bar_label(bars, fmt="%.4g")
        axis.set_title(LABELS[key], fontsize=11)
        axis.spines[["top", "right", "left"]].set_visible(False)
        axis.set_yticks([])
    fig.suptitle("Recruiting policies on the same simulated requests (simulated data)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
