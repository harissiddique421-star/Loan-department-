"""Assistant settings, read from environment variables only (never hard-coded keys).

Model names are defaults; Phase 8 adds admin-editable overrides stored in ai.setting.
"""
import os
from dataclasses import dataclass

DEFAULT_CHAT_MODEL = "gemini-3.8-flash"
DEFAULT_FAST_MODEL = "gemini-3.5-flash-lite"
DEFAULT_EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 768          # must match ai.kb_chunk.embedding vector(768) in the migration


def _flag(name, default="0"):
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    enabled: bool
    provider: str
    gemini_api_key: str
    chat_model: str
    fast_model: str
    embed_model: str
    embed_dim: int
    request_timeout: int

    @property
    def provider_configured(self):
        return self.provider == "gemini" and bool(self.gemini_api_key)


def load():
    return Settings(
        enabled=_flag("ASSISTANT_ENABLED"),
        provider=os.getenv("ASSISTANT_PROVIDER", "gemini").strip().lower(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        chat_model=os.getenv("ASSISTANT_CHAT_MODEL", DEFAULT_CHAT_MODEL).strip(),
        fast_model=os.getenv("ASSISTANT_FAST_MODEL", DEFAULT_FAST_MODEL).strip(),
        embed_model=os.getenv("ASSISTANT_EMBED_MODEL", DEFAULT_EMBED_MODEL).strip(),
        embed_dim=EMBED_DIM,
        request_timeout=int(os.getenv("ASSISTANT_TIMEOUT_SECONDS", "60")),
    )
