"""All settings in one place. Override any of them with environment variables."""
import os
from dataclasses import dataclass, field

MODES = ("baseline", "rule", "ml")


def _env(name: str, default: str):
    return field(default_factory=lambda: os.getenv(name, default))


@dataclass(frozen=True)
class Config:
    mode: str = _env("REAGENT_MODE", "baseline")      # baseline | rule | ml
    provider: str = _env("REAGENT_PROVIDER", "ollama")
    model: str = _env("REAGENT_MODEL", "qwen2.5-coder:7b")
    db_path: str = _env("REAGENT_DB", "data/sales.db")
    log_path: str = _env("REAGENT_LOG", "logs/runs.jsonl")
    classifier: str = _env("REAGENT_CLASSIFIER", "")   # "package.module:ClassName" for ml mode
    max_retries: int = field(default_factory=lambda: int(os.getenv("REAGENT_MAX_RETRIES", "2")))
    seed: int = 42
    timeout_s: float = 5.0
    max_rows: int = 200

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}, got {self.mode!r}")
        if self.max_retries < 0:
            raise ValueError("max_retries must be >= 0")
