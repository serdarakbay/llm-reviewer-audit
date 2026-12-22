"""Load config.yaml and .env."""

from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
LOCAL_MODELS = ROOT / "models.local.yaml"  # the user's own reviewers (git-ignored), written by the `ui` command


def load_config(path: Path | None = None, local: Path = LOCAL_MODELS) -> dict:
    """config.yaml, plus the reviewers of models.local.yaml whose name is not taken."""
    load_dotenv(ROOT / ".env")
    path = path or ROOT / "config.yaml"
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if local.exists():
        own = (yaml.safe_load(local.read_text(encoding="utf-8")) or {}).get("reviewers") or {}
        cfg["reviewers"] = own | cfg["reviewers"]
    return cfg
