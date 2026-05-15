"""
Loguru-based logger.
Console  → colored, INFO+
File     → full DEBUG, auto-rotated
"""
import sys
from loguru import logger
from config.settings import settings


def _setup() -> None:
    logger.remove()

    # ── Console handler ───────────────────────────────────────
    logger.add(
        sys.stdout,
        colorize=True,
        format=(
            "<green>{time:HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan> | "
            "<level>{message}</level>"
        ),
        level="INFO",
    )

    # ── File handler ──────────────────────────────────────────
    logger.add(
        str(settings.LOGS_DIR / "pipeline.log"),
        rotation="10 MB",
        retention="7 days",
        compression="zip",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}",
        level="DEBUG",
        encoding="utf-8",
    )


_setup()

__all__ = ["logger"]