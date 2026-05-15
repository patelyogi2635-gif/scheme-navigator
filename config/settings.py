"""
Central configuration — reads from .env via pydantic-settings.
"""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Project ───────────────────────────────────────────────
    PROJECT_NAME: str = "Government Scheme Navigator"
    VERSION: str = "1.0.0"

    # ── Paths ─────────────────────────────────────────────────
    BASE_DIR: Path = BASE_DIR
    RAW_DATA_DIR: Path = BASE_DIR / "data" / "raw"
    VECTORSTORE_DIR: Path = BASE_DIR / "vectorstore"
    LOGS_DIR: Path = BASE_DIR / "logs"

    # ── Groq LLM ──────────────────────────────────────────────
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    GROQ_TEMPERATURE: float = 0.1      # low = consistent/factual
    GROQ_MAX_TOKENS: int = 2048

    # ── ChromaDB ─────────────────────────────────────────────
    CHROMA_COLLECTION_NAME: str = "govt_schemes"
    RETRIEVAL_TOP_K: int = 20          # candidates before eligibility filter

    # ── Embeddings ────────────────────────────────────────────
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    EMBEDDING_BATCH_SIZE: int = 64

    # ── Scraper ───────────────────────────────────────────────
    SCRAPER_DELAY: float = 1.2
    MAX_PAGES_PER_CATEGORY: int = 5
    SCHEMES_PER_PAGE: int = 20

    def create_dirs(self) -> None:
        for d in [self.RAW_DATA_DIR, self.VECTORSTORE_DIR, self.LOGS_DIR]:
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.create_dirs()