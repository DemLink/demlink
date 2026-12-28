"""Architecture guardrail tests enforcing layer boundaries.

Core business logic (``app/services``, ``app/agent``, ``app/rules.py``,
``app/ml/predict.py``) and ``app/domain`` must remain independent of
cloud SDKs, HTTP frameworks, and concrete adapters.
"""

import ast
from pathlib import Path

FORBIDDEN_TOP_LEVEL = {"boto3", "requests", "fastapi", "mangum", "sqlite3"}
APP_ROOT = Path(__file__).resolve().parents[2] / "app"


def _iter_core_files() -> list[Path]:
    files: list[Path] = []
    for folder in ("domain", "ports", "services", "agent"):
        target = APP_ROOT / folder
        if target.exists():
            files.extend(target.rglob("*.py"))
    for single in (
        APP_ROOT / "rules.py",
        APP_ROOT / "deps.py",
        APP_ROOT / "ml" / "predict.py",
        APP_ROOT / "ml" / "features.py",
        APP_ROOT / "ml" / "dataset.py",
        APP_ROOT / "ml" / "campaign_model.py",
        APP_ROOT / "campaign_config.py",
        APP_ROOT / "recruitment_config.py",
        APP_ROOT / "localtime.py",
    ):
        if single.exists():
            files.append(single)
    return sorted(files)


def _find_forbidden_imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top in FORBIDDEN_TOP_LEVEL or alias.name.startswith("app.adapters"):
                    violations.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            top = node.module.split(".")[0]
            if top in FORBIDDEN_TOP_LEVEL or node.module.startswith("app.adapters"):
                violations.append(node.module)
    return violations


def test_architecture_imports() -> None:
    core_files = _iter_core_files()
    assert core_files, "Expected core files to exist for architecture check"
    failures: dict[str, list[str]] = {}
    for file_path in core_files:
        found = _find_forbidden_imports(file_path)
        if found:
            failures[str(file_path.relative_to(APP_ROOT.parent))] = found
    assert not failures, f"Forbidden imports in core modules: {failures}"
