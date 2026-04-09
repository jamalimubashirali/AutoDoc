"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Central configuration for AutoDoc Agent.

    All values are loaded from environment variables or a .env file.
    """

    # ── GitHub ──────────────────────────────────────────
    github_webhook_secret: str = Field(
        ...,
        description="Shared secret for HMAC-SHA256 webhook signature verification",
    )
    github_token: str = Field(
        default="",
        description="GitHub PAT or App token for API calls",
    )

    # ── OpenRouter (LLM + Embeddings) ────────────────────
    openrouter_api_key: str = Field(default="", description="OpenRouter API key")
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1",
        description="OpenRouter API base URL",
    )
    chat_model: str = Field(
        default="minimax/minimax-m2.5:free",
        description="Chat/completion model identifier",
    )
    embedding_model: str = Field(
        default="nvidia/llama-nemotron-embed-vl-1b-v2:free",
        description="Embedding model identifier",
    )

    # ── Fallback (Google) ──────────────────────────────
    google_api_key: str = Field(default="", description="Optional Google API key for native fallback")
    fallback_chat_model: str = Field(
        default="gemini-2.5-flash",
        description="Fallback chat model (native)",
    )

    # ── Application ────────────────────────────────────
    log_level: str = Field(default="INFO", description="Logging level")
    environment: str = Field(default="development", description="Runtime environment")
    chroma_storage_path: str = Field(
        default="./chroma_data",
        description="Path to persistent ChromaDB storage",
    )
    repos_cache_dir: str = Field(
        default="./repos",
        description="Local directory to cache cloned repositories",
    )
    auto_merge_threshold: float = Field(
        default=0.85,
        ge=0.0,
        le=1.0,
        description="Confidence score threshold for auto-merging PRs",
    )

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }


# Singleton — import `settings` from this module
settings = Settings()
