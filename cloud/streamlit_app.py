"""Public cloud entrypoint: intentionally cannot enable live mode."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import render_app

render_app(public_demo_only=True)
