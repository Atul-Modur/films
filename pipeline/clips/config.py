"""clips.yaml, merged with the shared settings it borrows from config.yaml (llm backend, models dict)."""
from pathlib import Path
import yaml
from .. import config as main_config

ROOT = Path(__file__).resolve().parent.parent.parent

def load():
    main = main_config.load()
    with open(ROOT / "clips.yaml", encoding="utf-8") as f:
        c = yaml.safe_load(f) or {}
    c.setdefault("sources", [])
    # llm.ask() reads cfg["llm"] and cfg["models"][key]; the clips models are added to the shared dict
    c["llm"] = main.get("llm", {})
    c["models"] = {**main.get("models", {}), **(c.get("models") or {})}
    return c
