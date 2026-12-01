import json

from backend.app.config import ROOT
from backend.app.main import app

if __name__ == "__main__":
    (ROOT / "packages/shared-types/openapi.json").write_text(
        json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8",
    )
