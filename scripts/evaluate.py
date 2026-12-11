"""Run the Margins evaluation on the committed planted set (NFR-5; BR-U5-15).

    uv run python scripts/evaluate.py [--manifest tests/fixtures/planted_set/manifest.toml]

Uses a scratch database in a temporary folder (never data/margins.db) and GEMINI_* from `.env`.
Writes reports/evaluation-<date>.md and prints a summary. Not part of pytest or CI.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.evaluation.cli import evaluate_main  # noqa: E402

if __name__ == "__main__":
    sys.exit(evaluate_main())
