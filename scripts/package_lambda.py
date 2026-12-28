"""Copies the files that the Lambda functions need to ``build/lambda``.

Run it before ``sam build``. The rest of ``backend`` stays out of the package,
above all ``.env``, the local database and the tests.
"""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "backend"
TARGET = ROOT / "build" / "lambda"


def main() -> None:
    if TARGET.exists():
        shutil.rmtree(TARGET)
    TARGET.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".env*")
    for folder in ("app", "config"):
        shutil.copytree(SOURCE / folder, TARGET / folder, ignore=ignore)
    shutil.copy2(SOURCE / "requirements.txt", TARGET)
    print(f"Lambda source ready: {TARGET}")


if __name__ == "__main__":
    main()
