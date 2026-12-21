"""Shared tracker vocabulary used by the API and Next.js."""

import json
from pathlib import Path

STAGES = tuple(json.loads((Path(__file__).resolve().parents[2] / "web/lib/stages.json").read_text()))
