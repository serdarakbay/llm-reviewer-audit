"""Load config.yaml and .env."""

from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
HOME = ROOT  # .env and models.local.yaml
if not (ROOT / "prompts").exists():  # installed with pip: prompts and config.yaml are inside the package (pyproject.toml)
    ROOT, HOME = Path(__file__).resolve().parent / "_data", Path.home() / ".reviewbench"
LOCAL_MODELS = HOME / "models.local.yaml"  # the user's own reviewers (git-ignored), written by the `ui` command


def load_config(path: Path | None = None, local: Path = LOCAL_MODELS) -> dict:
    """config.yaml, plus the reviewers of models.local.yaml whose name is not taken."""
    load_dotenv(HOME / ".env")
    path = path or ROOT / "config.yaml"
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if local.exists():
        own = (yaml.safe_load(local.read_text(encoding="utf-8")) or {}).get("reviewers") or {}
        cfg["reviewers"] = own | cfg["reviewers"]
    return cfg
