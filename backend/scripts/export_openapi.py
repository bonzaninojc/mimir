import json
from pathlib import Path

from mimir.main import app

path = Path(__file__).resolve().parents[2] / "packages/contracts/openapi.json"
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(app.openapi(), indent=2) + "\n")
