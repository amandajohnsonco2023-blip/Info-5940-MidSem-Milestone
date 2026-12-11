"""Generate the planted notes once, then check them (BR-U5-14.3 to 14.5).

    uv run python scripts/generate_planted_set.py               write missing files, check all
    uv run python scripts/generate_planted_set.py --check       check only (no key needed)
    uv run python scripts/generate_planted_set.py --regenerate notes/ana_l3.md

Uses GEMINI_* from `.env` (your own key). Review the notes, edit if needed, rerun --check and
commit them. Not part of pytest or CI.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.evaluation.cli import generate_main  # noqa: E402

if __name__ == "__main__":
    sys.exit(generate_main())
