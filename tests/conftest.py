"""Let pytest collect from a parent workspace before the wheel is installed."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
