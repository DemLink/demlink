"""Model versions and quality numbers for staff."""

from app.deps import Deps


def model_metrics(deps: Deps) -> dict:
    """Current models, their history and the learned buffer. Missing parts are ``None``."""
    buffer = deps.model_store.load("buffer") or {}
    return {
        "showup": _showup(deps),
        "campaign": _campaign(deps),
        "learned_buffer": buffer.get("buffers", {}),
    }


def _showup(deps: Deps) -> dict | None:
    names = ("test_auc", "baseline_auc", "top10_model", "top10_baseline", "n_train", "n_test")
    return _describe(deps, "showup", names, "test_auc")


def _campaign(deps: Deps) -> dict | None:
    names = ("mae", "m1_mae", "rule_top1_hit", "m1_top1_hit", "model_top1_hit", "n_train", "n_test")
    return _describe(deps, "campaign", names, "mae")


def _describe(deps: Deps, kind: str, names: tuple[str, ...], main: str) -> dict | None:
    history = deps.model_store.history(kind)
    if not history:
        return None
    current = deps.model_store.load(kind)
    # Without a promoted model, show the numbers of the last attempt.
    shown = current or history[-1]
    metrics = shown.get("metrics", {})
    return {
        "current_version": current["version"] if current else None,
        "trained_at": shown.get("trained_at"),
        **{name: metrics.get(name) for name in names},
        "history": [
            {
                "version": entry["version"],
                "trained_at": entry["trained_at"],
                "promoted": entry["metrics"].get("promoted", True),
                main: entry["metrics"].get(main),
            }
            for entry in history
        ],
    }
