"""Commands that train models and create forecasts and recommendations.

Training needs the packages in ``learning/requirements.txt``. They are
imported only when a training command runs.
"""

import argparse
from pathlib import Path

from app.commands.common import iso_week, local_deps, positive_int
from app.domain.errors import ConfigError
from app.ml.dataset import CSV_COLUMNS, export_history_csv

_WEAKER_CAMPAIGN_MODEL = "now in use, although not better than the simpler methods"


def register(subparsers: argparse._SubParsersAction) -> None:
    showup = subparsers.add_parser("train-showup", help="Train the show-up model.")
    showup.add_argument("--refresh", action="store_true", help="Write history.csv again first.")
    showup.set_defaults(run=_train_showup)

    rollback = subparsers.add_parser("model-rollback", help="Go back to the previous model.")
    rollback.add_argument("--kind", choices=["showup", "campaign"], default="showup")
    rollback.set_defaults(run=_rollback)

    seed = subparsers.add_parser("seed-campaigns", help="Add simulated past campaigns.")
    seed.add_argument("--campaigns", type=positive_int, default=400)
    seed.add_argument("--seed", type=int, default=42)
    seed.set_defaults(run=_seed_campaigns)

    campaign = subparsers.add_parser("train-campaign", help="Train the campaign turnout model.")
    campaign.set_defaults(run=_train_campaign)

    recommend = subparsers.add_parser("recommend", help="Recommend campaigns for a week.")
    recommend.add_argument("--week", type=iso_week, help="For example 2027-W02 (default: next).")
    recommend.set_defaults(run=_recommend)

    learn = subparsers.add_parser("learn", help="Run the whole weekly learning job.")
    learn.set_defaults(run=_learn)


def _learning_job():
    """The training code, or a helpful message when its packages are missing."""
    try:
        from learning import job
    except ImportError as exc:
        raise ConfigError(
            f"{exc.name} is missing. Run: pip install -r learning/requirements.txt"
        ) from None
    return job


def _train_showup(args: argparse.Namespace) -> int:
    from simulator.simulate import HISTORY_CSV_NAME, data_dir

    job = _learning_job()
    from learning.common import read_csv

    deps = local_deps()
    path = data_dir(deps) / HISTORY_CSV_NAME
    if args.refresh or not path.exists():
        export_history_csv(deps.repos, path)
    result = job.learn_showup(deps, read_csv(Path(path), CSV_COLUMNS))
    _print_table(
        ("", "AUC", "donors in top 10"),
        ("nearest first", result["baseline_auc"], result["top10_baseline"]),
        ("model", result["test_auc"], result["top10_model"]),
    )
    _print_result(result)
    return 0


def _train_campaign(args: argparse.Namespace) -> int:
    result = _learning_job().learn_campaign(local_deps())
    _print_table(
        ("method", "mean error", "best area found", "rank correlation"),
        ("R rules", "-", result["rule_top1_hit"], result["rule_spearman"]),
        ("M1 show-up sum", result["m1_mae"], result["m1_top1_hit"], result["m1_spearman"]),
        ("M2 model", result["mae"], result["model_top1_hit"], result["model_spearman"]),
    )
    _print_result(result, _WEAKER_CAMPAIGN_MODEL)
    return 0


def _print_result(result: dict, weaker: str = "saved, but not better, so not in use") -> None:
    print(f"Trained on {result['n_train']} rows, tested on {result['n_test']}.")
    state = "now in use" if result["promoted"] else weaker
    print(f"{result['version']}: {state}. data_source: simulated")


def _print_table(*rows: tuple) -> None:
    widths = [max(len(str(row[i])) for row in rows) for i in range(len(rows[0]))]
    for row in rows:
        print("  ".join(str(cell).ljust(width) for cell, width in zip(row, widths, strict=True)))


def _rollback(args: argparse.Namespace) -> int:
    version = local_deps().model_store.rollback(args.kind)
    print(f"Now in use: {version}")
    return 0


def _seed_campaigns(args: argparse.Namespace) -> int:
    from simulator.campaigns import seed_campaigns

    summary = seed_campaigns(local_deps(), args.campaigns, args.seed)
    print(f"Added {summary.campaigns} campaigns with {summary.donations} donations.")
    print(f"Written to {summary.csv_path}. data_source: simulated")
    return 0


def _recommend(args: argparse.Namespace) -> int:
    from app.services.campaigns import recommend
    from app.services.weeks import current_week, shift_week

    deps = local_deps()
    week = args.week or shift_week(current_week(deps.clock.now()), 1)
    recommendations = recommend(week, deps)
    if not recommendations:
        print(f"No campaign is recommended for {week}.")
    for rec in recommendations:
        print(
            f"{rec.blood_type.value:<4} {rec.area_id:<18} {rec.suggested_date:%a %d %b} "
            f"{rec.suggested_time}  expected {rec.expected_donors:>4}  R {rec.rule_score:.2f}  "
            f"({rec.method.value})"
        )
        print(f"     {rec.reason}")
    return 0


def _learn(args: argparse.Namespace) -> int:
    report = _learning_job().run_learning(local_deps())
    for name, result, weaker in (
        ("Show-up model", report.showup, "not better, not in use"),
        ("Campaign model", report.campaign, _WEAKER_CAMPAIGN_MODEL),
    ):
        if result:
            state = "now in use" if result["promoted"] else weaker
            print(f"{name}: {result['version']} ({state})")
    print(f"Learned buffers: {report.buffer or 'not enough data'}")
    print(
        f"Forecasts: {report.forecasts_written}, recommendations: {report.recommendations_written}"
    )
    for reason in report.skipped:
        print(f"Skipped {reason}")
    return 0
