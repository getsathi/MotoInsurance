"""Runtime settings, read from backend/.env (see .env.example). Reloadable at runtime from the admin UI."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv, set_key

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "moto.db"
ENV_PATH = BASE_DIR.parent / ".env"


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    APP_NAME = "koVAI Insurance Company - MOTO Renewal Workbench"

    def __init__(self) -> None:
        load_dotenv(ENV_PATH, override=True)
        # LLM provider: "openai_compatible" (TCS GenAI Lab / LiteLLM gateway) | "anthropic" (Claude) | "none"
        self.LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai_compatible").strip().lower()
        self.AI_ENABLED = _bool("AI_ENABLED", True)
        self.LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "60"))

        # Anthropic / Claude. Blank key -> SDK falls back to `ant auth login` credentials.
        self.ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
        self.ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-opus-5-5").strip()
        self.ANTHROPIC_EFFORT = os.getenv("ANTHROPIC_EFFORT", "low").strip()
        self.ANTHROPIC_FALLBACKS = _bool("ANTHROPIC_FALLBACKS", True)

        # OpenAI-compatible gateway
        self.GENAI_API_BASE_URL = os.getenv("GENAI_API_BASE_URL", "").strip().rstrip("/")
        self.GENAI_API_KEY = os.getenv("GENAI_API_KEY", "").strip()
        self.GENAI_MODEL = os.getenv("GENAI_MODEL", "azure/genailab-maas-gpt-4.1-mini").strip()
        self.GENAI_VERIFY_SSL = _bool("GENAI_VERIFY_SSL", False)

    @property
    def model_name(self) -> str:
        if self.LLM_PROVIDER == "anthropic":
            return self.ANTHROPIC_MODEL
        if self.LLM_PROVIDER == "openai_compatible":
            return self.GENAI_MODEL
        return "template-engine"


settings = Settings()


def mask(key: str) -> str:
    return f"{key[:3]}…{key[-4:]}" if len(key) > 10 else ("set" if key else "")


def update_env(values: dict[str, str]) -> None:
    """Persist values to backend/.env and reload settings in place (no restart needed)."""
    if not ENV_PATH.exists():
        ENV_PATH.write_text("", encoding="utf-8")
    for k, v in values.items():
        set_key(str(ENV_PATH), k, v, quote_mode="never")
        os.environ[k] = v
    settings.__init__()
