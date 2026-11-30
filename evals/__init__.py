"""eval tooling. run from repo root: uv run --project backend python -m evals.<module>"""

import sys
from pathlib import Path

# make backend's `app` package importable
_BACKEND = str(Path(__file__).resolve().parents[1] / "backend")
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)
